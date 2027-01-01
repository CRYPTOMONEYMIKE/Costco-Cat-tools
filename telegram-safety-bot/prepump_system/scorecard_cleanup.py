#!/usr/bin/env python3
"""Scorecard honesty fixes (paper/reporting only). Mike approved 2026-11-19, 11:18 PM Pacific.

Fixes the issues flagged in profit_edge_audit_2026-11-19.md:
  * Holder / RugCheck snapshots leak future data if treated as known at the stage time
    (S15 enrich lands ~+43 min of age, ~26 min after the S15 snapshot).
  * From-birth vs from-caller-call stats are separated, with 3% each-way costs applied.
  * Drain-v1 is a pre-registered observation (new config, no frozen file touched).
  * Size-aware $100/$500 impact is reported next to the flat 3% cost assumption.
  * Headline: no memecoin buy rule is net positive after costs (research/defense mode).

Does NOT edit frozen configs, frozen hashes, live alerts, or ledger rows.
Opens state.db read-only.

Usage:
  python3 /workspace/telegram/prepump_system/scorecard_cleanup.py
  (also imported by scorecard.py as md_sections(date))
"""
from __future__ import annotations

import json
import sqlite3
import statistics
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path("/workspace/telegram/prepump_system")
DB = ROOT / "data" / "state.db"
REPORTS = ROOT / "reports"
DRAIN_CFG = ROOT / "drain_v1_config.json"
CALLER_SCORES = ROOT / "data" / "caller_scores.json"
COST = 0.03  # each way
PT = ZoneInfo("America/Vancouver")

# Register (not freeze) the drain observation. This file is intentionally NOT in frozen_hashes.json.
DRAIN_SPEC = {
    "version": "drain-v1",
    "registered_pt": "2026-11-19 23:18",
    "status": "paper observation only — not a buy/sell rule, not frozen, no alerts",
    "definition": (
        "For every S15 snapshot with missed=0 and a liquidity value, record venue and whether "
        "liquidity at S30 and/or S60 is under $1,000 (drained) or the later snapshot is missing. "
        "Primary slice: S15 liq >= $25,000, matching the Nov 19 audit."
    ),
    "drain_liq_usd": 1000,
    "primary_s15_liq_usd": 25000,
    "stages": ["S30", "S60"],
}


def now_pt() -> datetime:
    return datetime.now(PT)


def iso() -> str:
    return now_pt().strftime("%Y-%m-%d %H:%M PT")


def ro_db():
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def pctile(xs, p):
    if not xs:
        return None
    xs = sorted(xs)
    i = min(len(xs) - 1, max(0, int(round((p / 100) * (len(xs) - 1)))))
    return xs[i]


def med(xs):
    return statistics.median(xs) if xs else None


def fmt_n(x, d=2):
    return "n/a" if x is None else f"{x:.{d}f}"


def fmt_pct(x, d=1):
    return "n/a" if x is None else f"{x * 100:.{d}f}%"


def net_after_costs(r, each_way=COST):
    """Round-trip: buy at * (1+c), sell at * (1-c). r is a simple return."""
    if r is None:
        return None
    return (1 + r) * (1 - each_way) / (1 + each_way) - 1


def ensure_drain_config():
    if not DRAIN_CFG.exists():
        DRAIN_CFG.write_text(json.dumps(DRAIN_SPEC, indent=2) + "\n")
    return DRAIN_SPEC


def enrichment_lag(con, sample_cap=80000):
    out = {}
    for stage in ("S15", "S60", "S6h", "S24h"):
        rows = con.execute(
            """
            SELECT (e.ts - s.ts)/60.0 AS lag_min,
                   s.age_min,
                   (e.ts - (s.ts - COALESCE(s.age_min, 0)*60))/60.0 AS land_age_min
            FROM enrich e
            JOIN snapshots s ON e.pool = s.pool AND e.stage = s.stage
            WHERE e.stage = ? AND e.ts IS NOT NULL AND s.ts IS NOT NULL
              AND IFNULL(s.missed, 0) = 0
            LIMIT ?
            """,
            (stage, sample_cap),
        ).fetchall()
        lags = [r["lag_min"] for r in rows if r["lag_min"] is not None]
        lands = [r["land_age_min"] for r in rows if r["land_age_min"] is not None]
        out[stage] = {
            "n": len(lags),
            "lag_min_median": med(lags),
            "lag_min_p25": pctile(lags, 25),
            "lag_min_p75": pctile(lags, 75),
            "land_age_min_median": med(lands),
            "land_age_min_p25": pctile(lands, 25),
            "land_age_min_p75": pctile(lands, 75),
        }
    # trades_sum (organic_share sample) lag vs S15 snapshot
    ts_rows = con.execute(
        """
        SELECT (t.ts - s.ts)/60.0 AS lag_min,
               (t.ts - (s.ts - COALESCE(s.age_min, 0)*60))/60.0 AS land_age_min
        FROM trades_sum t
        JOIN snapshots s ON t.pool = s.pool AND t.stage = s.stage
        WHERE t.stage = 'S15' AND t.ts IS NOT NULL AND s.ts IS NOT NULL
          AND IFNULL(s.missed, 0) = 0
        LIMIT ?
        """,
        (sample_cap,),
    ).fetchall()
    lags = [r["lag_min"] for r in ts_rows if r["lag_min"] is not None]
    lands = [r["land_age_min"] for r in ts_rows if r["land_age_min"] is not None]
    out["S15_trades_sum"] = {
        "n": len(lags),
        "lag_min_median": med(lags),
        "land_age_min_median": med(lands),
        "lag_min_p25": pctile(lags, 25),
        "lag_min_p75": pctile(lags, 75),
    }
    return out


def drain_obs(con):
    """Pre-registered drain-v1 counts from existing snapshots. Cheap SQL only."""
    ensure_drain_config()
    rows = con.execute(
        """
        SELECT COALESCE(NULLIF(s15.dx_dex, ''), p.dex, 'unknown') AS venue,
               s15.liq AS s15_liq,
               s30.liq AS s30_liq,
               s60.liq AS s60_liq,
               CASE WHEN s30.pool IS NULL THEN 1 ELSE 0 END AS miss30,
               CASE WHEN s60.pool IS NULL THEN 1 ELSE 0 END AS miss60
        FROM snapshots s15
        LEFT JOIN pools p ON p.pool = s15.pool
        LEFT JOIN snapshots s30 ON s30.pool = s15.pool AND s30.stage = 'S30' AND IFNULL(s30.missed, 0) = 0
        LEFT JOIN snapshots s60 ON s60.pool = s15.pool AND s60.stage = 'S60' AND IFNULL(s60.missed, 0) = 0
        WHERE s15.stage = 'S15' AND IFNULL(s15.missed, 0) = 0 AND s15.liq IS NOT NULL
          AND s15.ts < (strftime('%s', 'now') - 75*60)
        """
    ).fetchall()
    # Only pools old enough that S60 could have been taken (~75 min after S15, plus slack).
    def pack(subset):
        by = {}
        for r in subset:
            v = r["venue"] or "unknown"
            by.setdefault(v, {"n": 0, "drain60_under_1k": 0, "drain60_under_1k_or_missing": 0,
                              "drain30_under_1k": 0, "drain30_under_1k_or_missing": 0})
            b = by[v]
            b["n"] += 1
            s30, s60 = r["s30_liq"], r["s60_liq"]
            if s30 is not None and s30 < 1000:
                b["drain30_under_1k"] += 1
            if s30 is None or s30 < 1000:
                b["drain30_under_1k_or_missing"] += 1
            if s60 is not None and s60 < 1000:
                b["drain60_under_1k"] += 1
            if s60 is None or s60 < 1000:
                b["drain60_under_1k_or_missing"] += 1
        out = []
        for v, b in sorted(by.items(), key=lambda kv: -kv[1]["n"]):
            n = b["n"] or 1
            out.append({
                "venue": v, "n": b["n"],
                "drain60_under_1k": b["drain60_under_1k"],
                "drain60_under_1k_pct": b["drain60_under_1k"] / n,
                "drain60_under_1k_or_missing": b["drain60_under_1k_or_missing"],
                "drain60_under_1k_or_missing_pct": b["drain60_under_1k_or_missing"] / n,
                "drain30_under_1k_pct": b["drain30_under_1k"] / n,
            })
        tot = {"venue": "ALL", "n": sum(x["n"] for x in out)}
        if tot["n"]:
            tot["drain60_under_1k"] = sum(x["drain60_under_1k"] for x in out)
            tot["drain60_under_1k_pct"] = tot["drain60_under_1k"] / tot["n"]
            tot["drain60_under_1k_or_missing"] = sum(x["drain60_under_1k_or_missing"] for x in out)
            tot["drain60_under_1k_or_missing_pct"] = tot["drain60_under_1k_or_missing"] / tot["n"]
            tot["drain30_under_1k_pct"] = sum(x["drain30_under_1k_pct"] * x["n"] for x in out) / tot["n"]
        return {"total": tot, "by_venue": out[:12]}

    all_rows = rows
    prim = [r for r in all_rows if (r["s15_liq"] or 0) >= 25000]
    return {"all_s15": pack(all_rows), "s15_liq_ge_25k": pack(prim), "n_all": len(all_rows), "n_25k": len(prim)}


def _parse_ts(s):
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return float(s)
    s = str(s).strip()
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S.%f%z"):
        try:
            return datetime.strptime(s.replace("Z", "+00:00"), fmt).timestamp()
        except Exception:
            pass
    try:
        # '2026-11-10T02:14:21-07:00'
        return datetime.fromisoformat(s).timestamp()
    except Exception:
        return None


def caller_birth_vs_call(con):
    """Separate from-birth vs from-caller-call returns for scored caller posts. 3% costs applied."""
    if not CALLER_SCORES.exists():
        return {"n": 0, "error": "caller_scores.json missing"}
    d = json.loads(CALLER_SCORES.read_text())
    posts = []
    for c in d.get("callers") or []:
        for p in c.get("posts") or []:
            if p.get("mint"):
                posts.append({**p, "handle": c.get("handle")})
    mints = list({p["mint"] for p in posts})
    if not mints:
        return {"n": 0}
    # pools created_ts
    created = {}
    qmarks = ",".join("?" * len(mints))
    for r in con.execute(f"SELECT mint, MIN(created_ts) AS c FROM pools WHERE mint IN ({qmarks}) GROUP BY mint", mints):
        if r["c"]:
            created[r["mint"]] = float(r["c"])
    # price series for these mints only
    prices = {}
    for r in con.execute(f"SELECT mint, ts, price FROM prices WHERE mint IN ({qmarks}) AND price IS NOT NULL AND price > 0", mints):
        prices.setdefault(r["mint"], []).append((float(r["ts"]), float(r["price"])))
    for m in prices:
        prices[m].sort()

    def px_at(mint, t, tol=45 * 60):
        xs = prices.get(mint) or []
        if not xs or t is None:
            return None
        # nearest at or before t, else nearest after if within tol
        best, bd = None, None
        for ts, p in xs:
            dlt = abs(ts - t)
            if bd is None or dlt < bd:
                best, bd = p, dlt
            if ts > t + tol:
                break
        return best if bd is not None and bd <= max(tol, 3 * 3600) else None

    def first_px(mint):
        xs = prices.get(mint) or []
        return (xs[0][0], xs[0][1]) if xs else (None, None)

    from_call, from_birth, already, ages = [], [], [], []
    n_used = 0
    for p in posts:
        mint = p["mint"]
        t_call = _parse_ts(p.get("post_time_utc") or p.get("post_time"))
        t0, p0 = first_px(mint)
        if t0 is None and mint in created:
            t0 = created[mint]
            p0 = px_at(mint, t0, tol=30 * 60)
        if t_call is None or p0 is None:
            # fall back to stored pct_since_post only for from-call
            if p.get("pct_since_post") is not None:
                r = float(p["pct_since_post"]) / 100.0
                from_call.append(r)
            continue
        p_call = px_at(mint, t_call)
        p_24c = px_at(mint, t_call + 24 * 3600, tol=3 * 3600)
        p_24b = px_at(mint, (created.get(mint) or t0) + 24 * 3600, tol=3 * 3600)
        if p_call and p_call > 0 and p_24c and p_24c > 0:
            from_call.append(p_24c / p_call - 1)
            n_used += 1
        elif p.get("pct_since_post") is not None:
            from_call.append(float(p["pct_since_post"]) / 100.0)
        if p0 and p0 > 0 and p_24b and p_24b > 0:
            from_birth.append(p_24b / p0 - 1)
        if p0 and p0 > 0 and p_call and p_call > 0:
            already.append(p_call / p0 - 1)
            ages.append((t_call - (created.get(mint) or t0)) / 3600.0)

    def _cap(r, lo=-1.0, hi=20.0):
        if r is None:
            return None
        return lo if r < lo else hi if r > hi else r

    def summ(xs):
        if not xs:
            return {"n": 0}
        nets = [net_after_costs(r) for r in xs]
        # Means are winsorized at -100% / +20x (same cap as the Nov 19 audit). Medians are raw.
        xs_c = [_cap(r) for r in xs]
        nets_c = [_cap(r) for r in nets]
        return {
            "n": len(xs),
            "median_gross": med(xs),
            "mean_gross": sum(xs_c) / len(xs_c),
            "median_net_3pct": med(nets),
            "mean_net_3pct": sum(nets_c) / len(nets_c),
            "share_gross_pos": sum(1 for r in xs if r > 0) / len(xs),
            "share_net_pos": sum(1 for r in nets if r > 0) / len(nets),
            "n_capped_20x": sum(1 for r in xs if r > 20 or r < -1),
        }

    return {
        "posts_scored": len(posts),
        "posts_with_price_path": n_used,
        "from_caller_call_24h_or_stored": summ(from_call),
        "from_birth_24h": summ(from_birth),
        "already_happened_at_call": summ(already),
        "median_call_age_h": med(ages),
        "n_age": len(ages),
        "cost_model": "3% each way: net = (1+r)*(1-0.03)/(1+0.03)-1",
    }


def md_sections(date=None) -> str:
    date = date or now_pt().strftime("%Y-%m-%d")
    parts = [f"## 20. Scorecard honesty fixes (paper/reporting only, {date})\n"]
    parts.append(
        "**Research/defense mode: no memecoin buy rule tested in the Nov 19 2026 profit-edge audit "
        "was net positive after realistic costs.** t10exit / t10rf stay running for evidence; no new "
        "buy-rule variants. Wallet-copy is watch-only (hit rates were survivor-only). Nothing in this "
        "section is a live rule change or an alert.\n"
    )
    try:
        con = ro_db()
    except Exception as e:
        return "".join(parts) + f"\n(state.db unavailable: {e})\n"

    try:
        lag = enrichment_lag(con)
        parts.append("### 20a. When enrichment actually lands (holder lookahead)\n")
        parts.append(
            "RugCheck holder / top-10 / `lp_locked` fields are stored on the `enrich` row for a stage "
            "(e.g. S15), but the enrich timestamp is later than the snapshot. Using those fields as if "
            "they were known at +15 minutes is lookahead. The Nov 19 audit voided a grid that made that mistake.\n\n"
        )
        parts.append("| Stage | n (joined) | Median lag after snapshot | p25–p75 lag | Median age when enrich lands |\n|---|---:|---:|---:|---:|\n")
        for stage, s in lag.items():
            if not s.get("n"):
                parts.append(f"| `{stage}` | 0 | n/a | n/a | n/a |\n")
                continue
            parts.append(
                f"| `{stage}` | {s['n']:,} | {fmt_n(s.get('lag_min_median'), 1)} min | "
                f"{fmt_n(s.get('lag_min_p25'), 1)}–{fmt_n(s.get('lag_min_p75'), 1)} min | "
                f"{fmt_n(s.get('land_age_min_median'), 1)} min |\n"
            )
        s15 = lag.get("S15") or {}
        s60 = lag.get("S60") or {}
        tr = lag.get("S15_trades_sum") or {}
        parts.append(
            f"\n**Read-this-first:** S15 RugCheck (holders, top-10, lp_locked) lands at a median "
            f"**+{fmt_n(s15.get('land_age_min_median'), 0)} min** of pool age "
            f"(median **{fmt_n(s15.get('lag_min_median'), 1)} min after the S15 snapshot**). "
            f"S60 enrich, which t10exit/t10rf describe as “top-10 at +60 min”, lands at a median "
            f"**+{fmt_n(s60.get('land_age_min_median'), 0)} min** of age "
            f"({fmt_n(s60.get('lag_min_median'), 1)} min after the S60 snapshot). "
            f"The S15 trade sample (`trades_sum` / organic_share) lands at a median "
            f"**+{fmt_n(tr.get('land_age_min_median'), 0)} min** of age. "
            f"Do not claim a +15 entry that uses these fields.\n"
        )
    except Exception as e:
        parts.append(f"### 20a. When enrichment actually lands\n(unavailable: {e})\n")

    try:
        cv = caller_birth_vs_call(con)
        parts.append("\n### 20b. From-birth vs from-caller-call (3% each-way costs applied)\n")
        parts.append(
            "These are **not interchangeable**. “From-caller-call” starts at the post time (what a reader "
            "could have done after seeing the call). “From-birth” starts at the first stored price / launch "
            "time (includes the move that already happened before the call). Costs: buy 3% worse, sell 3% worse.\n\n"
        )
        if cv.get("error"):
            parts.append(f"(unavailable: {cv['error']})\n")
        else:
            fc, fb, al = cv.get("from_caller_call_24h_or_stored") or {}, cv.get("from_birth_24h") or {}, cv.get("already_happened_at_call") or {}
            parts.append("| Window | n | Median gross | Median net after 3% each way | Mean net after 3% each way (winsorized −100% / +20x) | Share net > 0 |\n|---|---:|---:|---:|---:|---:|\n")
            def row(name, s):
                if not s or not s.get("n"):
                    return f"| {name} | 0 | n/a | n/a | n/a | n/a |\n"
                return (
                    f"| {name} | {s['n']} | {fmt_pct(s['median_gross'])} | "
                    f"{fmt_pct(s['median_net_3pct'])} | {fmt_pct(s['mean_net_3pct'])} | "
                    f"{fmt_pct(s['share_net_pos'], 0)} |\n"
                )
            parts.append(row("From caller call (24h path, else stored pct_since_post)", fc))
            parts.append(row("From birth / first price (first 24h)", fb))
            parts.append(row("Already happened by the time of the call (birth → call)", al))
            parts.append(
                f"\nPosts scored: {cv.get('posts_scored')}; with a 24h price path from the call: "
                f"{cv.get('posts_with_price_path')}. Median pool age at the call: "
                f"{fmt_n(cv.get('median_call_age_h'), 1)} hours (n={cv.get('n_age')}). "
                f"Cost model: `{cv.get('cost_model')}`.\n"
            )
    except Exception as e:
        parts.append(f"\n### 20b. From-birth vs from-caller-call\n(unavailable: {e})\n")

    try:
        dr = drain_obs(con)
        parts.append("\n### 20c. Drain-v1 observation (pre-registered, not a buy rule)\n")
        parts.append(
            f"Config: `{DRAIN_CFG.name}` version `{DRAIN_SPEC['version']}` — paper observation only, "
            f"**not in frozen_hashes**, no alerts. Drain = liquidity under $1,000. "
            f"Primary slice: S15-alive pools with liq ≥ $25,000, old enough that an S60 snapshot could exist. "
            f"n (all S15)={dr['n_all']:,}; n (≥$25k)={dr['n_25k']:,}.\n\n"
        )
        prim = dr["s15_liq_ge_25k"]
        tot = prim.get("total") or {}
        parts.append(
            f"**Primary (≥$25k at S15):** among those with an S60 snapshot, "
            f"{fmt_pct(tot.get('drain60_under_1k_pct'))} had liq under $1k by S60 "
            f"({tot.get('drain60_under_1k', 0)}/{tot.get('n', 0)}). "
            f"Including missing S60 snapshots: {fmt_pct(tot.get('drain60_under_1k_or_missing_pct'))}.\n\n"
        )
        parts.append("| Venue | n (S15 liq≥$25k) | % liq<$1k at S60 (have S60 or known < $1k) | % drained or S60 missing |\n|---|---:|---:|---:|\n")
        for r in [tot] + (prim.get("by_venue") or [])[:8]:
            if not r or not r.get("n"):
                continue
            parts.append(
                f"| {r['venue']} | {r['n']:,} | {fmt_pct(r.get('drain60_under_1k_pct'))} | "
                f"{fmt_pct(r.get('drain60_under_1k_or_missing_pct'))} |\n"
            )
        parts.append("\nUse this as a Red Flag / defense line (high drain-risk venue), not as a buy filter to be tuned.\n")
    except Exception as e:
        parts.append(f"\n### 20c. Drain-v1 observation\n(unavailable: {e})\n")

    parts.append("\n### 20d. Costs: 3% each way, plus size-aware impact (reporting only)\n")
    parts.append(
        "Official exit-v1 / t10exit / t10rf profit figures already apply a **3% each-way** Solana cost "
        "(see section 0). That flat haircut **understates** losses on thin pools: a constant-product $100 / $500 "
        "clip often moves the price more than 3% when liquidity is draining, and 48% of ≥$25k-at-S15 pools "
        "in the audit had liquidity under $1k by +60 min (pair gone = 0). Size-aware impact columns are **not** "
        "written into frozen exit-v1 outcomes (those rows stay as registered). They belong next to the 3% number "
        "when reading EV, and in the Nov 19 audit size-aware grid (`edge_audit/s15_grid_sizeaware.csv`). "
        "No memecoin buy rule in that grid was positive at 3% each way.\n"
    )
    parts.append(
        "\n**Headline for this scorecard:** no memecoin buy rule positive; research/defense mode. "
        "Do not add wallet-copy alerts. Keep J6YE / 5tzt / E2x1 watch-only (their listed hit rate counted "
        "only pools that survived to +60).\n"
    )
    try:
        con.close()
    except Exception:
        pass
    return "".join(parts)


HEADLINE_ADDON = (
    "**Research/defense mode: no memecoin buy rule is net positive after costs.** "
    "t10exit/t10rf stay running for evidence; no new buy-rule variants. Not advice."
)

HONEST_LIMIT_ADDONS = [
    "- **Holder lookahead:** RugCheck S15 enrich lands ~26 min after the S15 snapshot (median pool age ~+43 min); S60 enrich lands ~31 min after the S60 snapshot (median age ~+93 min). Those holder / top-10 / lp_locked fields were not known at the stage time. See section 20a.",
    "- **From-birth vs from-caller-call** are reported separately in section 20b; both are also shown after 3% each-way costs.",
    "- **Flat 3% each-way costs** are applied to official profit figures (section 0) and to section 20b. They understate impact on thin/draining pools; see section 20d. Drain-v1 observation is in section 20c (not a frozen buy rule).",
]


def write_report(date=None):
    date = date or now_pt().strftime("%Y-%m-%d")
    REPORTS.mkdir(parents=True, exist_ok=True)
    ensure_drain_config()
    body = md_sections(date)
    s = (
        f"# Pre-pump scorecard cleanup — {date}\n"
        f"Generated {iso()}. PRIVATE, PAPER-ONLY. {HEADLINE_ADDON}\n\n"
        + body
        + "\n## Honest-limits addenda\n"
        + "\n".join(HONEST_LIMIT_ADDONS)
        + "\n"
    )
    md = REPORTS / f"scorecard_cleanup_{date}.md"
    js = REPORTS / f"scorecard_cleanup_{date}.json"
    md.write_text(s)
    js.write_text(json.dumps({"date": date, "generated": iso(), "headline": HEADLINE_ADDON}, indent=2))
    return s, md


if __name__ == "__main__":
    s, p = write_report()
    print(s)
    print(f"wrote {p}")
