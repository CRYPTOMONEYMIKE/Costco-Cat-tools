#!/usr/bin/env python3
"""Factual 'higher-risk launch venue' line for Red Flags and dump-risk outputs.

Rates are drain-v1: among S15-alive pools with liquidity >= $25,000, old enough
that an S60 snapshot could exist, the share whose S60 liquidity was under $1,000
(missing S60 is not counted as drained in this headline rate — same definition
as scorecard section 20c). Recomputed from state.db; never a buy rule, never a
price prediction.

Mike approved Nov 29 2026, 11:23 PM Pacific ('Do all').
"""
from __future__ import annotations
import json, sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
RATES_PATH = HERE / "research_work" / "venue_warning_rates.json"
DB_PATH = HERE / "prepump_system" / "data" / "state.db"
DRAIN_LIQ = 1000
PRIMARY_S15_LIQ = 25000

# Canonical venue keys as stored on snapshots.dx_dex / pools.dex
HIGH_RISK_VENUES = {
    "meteoradbc": "Meteora DBC",
    "pumpswap": "PumpSwap",
}
COMPARE_VENUE = "pumpfun"
COMPARE_LABEL = "Pump.fun"
VENUE_ALIASES = {
    "meteora dbc": "meteoradbc",
    "meteora-dbc": "meteoradbc",
    "meteora_dbc": "meteoradbc",
    "pump swap": "pumpswap",
    "pump-swap": "pumpswap",
    "pump_swap": "pumpswap",
    "pump.fun": "pumpfun",
    "pumpfun": "pumpfun",
    "pump_fun": "pumpfun",
}

def normalize_venue(raw) -> str | None:
    if not raw: return None
    s = str(raw).strip().lower()
    if s in HIGH_RISK_VENUES or s == COMPARE_VENUE:
        return s
    return VENUE_ALIASES.get(s) or (s if s in HIGH_RISK_VENUES or s == COMPARE_VENUE else s)

def _pack_rows(rows):
    by = {}
    for r in rows:
        v = r["venue"] or "unknown"
        b = by.setdefault(v, {"n": 0, "drain60_under_1k": 0})
        b["n"] += 1
        s60 = r["s60_liq"]
        if s60 is not None and s60 < DRAIN_LIQ:
            b["drain60_under_1k"] += 1
    out = []
    for v, b in sorted(by.items(), key=lambda kv: -kv[1]["n"]):
        n = b["n"] or 1
        out.append({"venue": v, "n": b["n"], "drain60_under_1k": b["drain60_under_1k"],
                    "drain60_under_1k_pct": b["drain60_under_1k"] / n})
    tot_n = sum(x["n"] for x in out)
    tot_d = sum(x["drain60_under_1k"] for x in out)
    total = {"venue": "ALL", "n": tot_n, "drain60_under_1k": tot_d,
             "drain60_under_1k_pct": (tot_d / tot_n) if tot_n else None}
    return {"total": total, "by_venue": out}

def recompute(con=None, rows=None, as_of_label=None):
    """Return the drain-v1 primary-slice rates. `rows` is a test fixture of dicts
    with venue, s15_liq, s60_liq. Otherwise reads state.db read-only."""
    if rows is None:
        own = con is None
        if own:
            con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
            con.row_factory = sqlite3.Row
        try:
            q = """
            SELECT COALESCE(NULLIF(s15.dx_dex, ''), p.dex, 'unknown') AS venue,
                   s15.liq AS s15_liq, s60.liq AS s60_liq
            FROM snapshots s15
            LEFT JOIN pools p ON p.pool = s15.pool
            LEFT JOIN snapshots s60 ON s60.pool = s15.pool AND s60.stage='S60' AND IFNULL(s60.missed,0)=0
            WHERE s15.stage='S15' AND IFNULL(s15.missed,0)=0 AND s15.liq IS NOT NULL
              AND s15.ts < (strftime('%s','now') - 75*60)
            """
            raw = [dict(r) for r in con.execute(q).fetchall()]
        finally:
            if own:
                try: con.close()
                except Exception: pass
    else:
        raw = rows
    prim = [r for r in raw if (r.get("s15_liq") or 0) >= PRIMARY_S15_LIQ]
    packed = _pack_rows(prim)
    by = {r["venue"]: r for r in packed["by_venue"]}
    return {
        "definition": "drain-v1 primary slice: S15-alive, liq>=$25,000, old enough for an S60 snapshot; drained = S60 liq under $1,000 (missing S60 not counted as drained)",
        "as_of": as_of_label,
        "n_25k": packed["total"]["n"],
        "total": packed["total"],
        "by_venue": packed["by_venue"],
        "headline": {k: by.get(k) for k in list(HIGH_RISK_VENUES) + [COMPARE_VENUE]},
    }

def save_rates(rates, path=None):
    path = path or RATES_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rates, indent=2) + "\n")
    return path

def load_rates(path=None, fallback=None):
    path = path or RATES_PATH
    if path.exists():
        return json.loads(path.read_text())
    return fallback

def _pct_label(p, d=1):
    if p is None: return "n/a"
    return f"{p * 100:.{d}f}%"

def line_for_venue(venue, rates=None, *, short=False) -> str | None:
    """Factual higher-risk line, or None if the venue is not in the high-risk set."""
    key = normalize_venue(venue)
    if key not in HIGH_RISK_VENUES:
        return None
    rates = rates or load_rates() or {}
    headline = (rates.get("headline") or {})
    ours = headline.get(key) or {}
    cmp_ = headline.get(COMPARE_VENUE) or {}
    label = HIGH_RISK_VENUES[key]
    our_pct = _pct_label(ours.get("drain60_under_1k_pct"))
    cmp_pct = _pct_label(cmp_.get("drain60_under_1k_pct"))
    our_n = ours.get("n")
    cmp_n = cmp_.get("n")
    if short:
        return (f"Higher-risk launch venue: {label}. In our data, {our_pct} of {label} pools "
                f"with at least $25k liquidity at 15 minutes were under $1k by 60 minutes, "
                f"vs {cmp_pct} for {COMPARE_LABEL}.")
    n_bit = f" (n={our_n:,})" if our_n else ""
    c_bit = f" (n={cmp_n:,})" if cmp_n else ""
    return (f"Higher-risk launch venue: {label}. In our own measured drain-v1 data, "
            f"{our_pct} of {label} pools{n_bit} with at least $25k liquidity at 15 minutes "
            f"had fallen under $1k by 60 minutes, against {cmp_pct} for {COMPARE_LABEL}{c_bit}. "
            f"Not a prediction.")

def venue_from_decision(decision: dict) -> str | None:
    if not decision: return None
    for k in ("dx_dex", "dex", "venue", "launch_venue"):
        v = decision.get(k)
        if v: return normalize_venue(v)
    for nest in ("market", "pool", "pair", "token", "facts"):
        obj = decision.get(nest) or {}
        if isinstance(obj, dict):
            for k in ("dx_dex", "dex", "venue"):
                v = obj.get(k)
                if v: return normalize_venue(v)
    return None

def venue_for_mint(mint, con=None) -> str | None:
    if not mint: return None
    own = con is None
    if own:
        if not DB_PATH.exists(): return None
        con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
    try:
        r = con.execute(
            "SELECT COALESCE(NULLIF(p.dex,''), (SELECT s.dx_dex FROM snapshots s WHERE s.pool=p.pool AND s.dx_dex IS NOT NULL LIMIT 1)) AS venue "
            "FROM pools p WHERE p.mint=? AND (p.dex IS NOT NULL OR 1) LIMIT 1",
            (mint,),
        ).fetchone()
        return normalize_venue(r["venue"] if r else None)
    except Exception:
        return None
    finally:
        if own:
            try: con.close()
            except Exception: pass

def line_for_decision(decision, rates=None, *, short=True) -> str | None:
    return line_for_venue(venue_from_decision(decision), rates, short=short)

def line_for_mint(mint, rates=None, *, short=True, con=None) -> str | None:
    return line_for_venue(venue_for_mint(mint, con=con), rates, short=short)

if __name__ == "__main__":
    import datetime, zoneinfo
    tz = zoneinfo.ZoneInfo("America/Dawson_Creek")
    label = datetime.datetime.now(tz).strftime("%Y-%m-%d %H:%M %Z")
    rates = recompute(as_of_label=label)
    p = save_rates(rates)
    print("wrote", p)
    for k, lab in HIGH_RISK_VENUES.items():
        print(k, line_for_venue(k, rates))
    print("pumpfun", (rates.get("headline") or {}).get("pumpfun"))
