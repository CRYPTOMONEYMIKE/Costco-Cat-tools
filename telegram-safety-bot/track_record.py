#!/usr/bin/env python3
"""Costco Cat ($CCAT) Safety Track Record ("Did our warnings come true?").

SQLite-backed verdict logger + 24h/7d outcome evaluator + historical backtest summary.
- Every live /scan verdict logs automatically to data/track_record.db (deduped within 6h per mint).
- Outcome evaluator (CLI: python3 track_record.py evaluate) checks 24h / 7d / latest performance
  using free DexScreener + GeckoTerminal APIs without posting anything on its own.
- Historical backtest reads our existing universe.jsonl (27k+ tracked mints) and state.db evals
  (4.4k+ evaluated pools) and labels them clearly as Historical Backtest separate from Live /scan.

All timestamps use America/Los_Angeles. Zero banned words in member-facing text.
"""
import argparse
import datetime as dt
import json
import os
import re
import sqlite3
import sys
import time
from zoneinfo import ZoneInfo

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB_PATH = os.path.join(HERE, "data", "track_record.db")
UNIVERSE_PATH = os.path.join(HERE, "rugger_study", "data", "universe.jsonl")
STATE_DB_PATH = os.path.join(HERE, "prepump_system", "data", "state.db")
BACKTEST_CACHE_PATH = os.path.join(HERE, "data", "track_record_backtest_cache.json")

PT_TZ = ZoneInfo("America/Los_Angeles")
CCAT_MINT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
NFA_LINE = "Not financial advice. DYOR. Not affiliated with Costco."
_BANNED_RE = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")
_UA = {"User-Agent": "CostcoCatSafetyBot/1.0 (+https://costcocat.com)"}

DEDUPE_WINDOW_SECS = 6 * 3600  # avoid duplicate rows if same CA is spammed within 6h


def _pt_now_str(ts=None):
    d = dt.datetime.fromtimestamp(ts if ts is not None else time.time(), tz=PT_TZ)
    return d.strftime("%b %-d, %Y · %-I:%M %p PT")


def _clean(text, fallback=""):
    s = str(text or fallback)
    s = _BANNED_RE.sub("high-risk", s)
    return re.sub(r"\s+", " ", s).strip()


def _connect(db_path=None):
    path = db_path or DEFAULT_DB_PATH
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    con = sqlite3.connect(path, timeout=5.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS verdicts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mint TEXT NOT NULL,
            chain TEXT NOT NULL DEFAULT 'solana',
            symbol TEXT NOT NULL DEFAULT '',
            name TEXT NOT NULL DEFAULT '',
            source TEXT NOT NULL DEFAULT 'scan',
            score INTEGER NOT NULL DEFAULT 0,
            risk_label TEXT NOT NULL DEFAULT 'MEDIUM',
            price_at_scan REAL,
            liq_at_scan REAL,
            mc_at_scan REAL,
            scanned_at REAL NOT NULL,
            eval_24h_at REAL,
            price_24h REAL,
            liq_24h REAL,
            outcome_24h TEXT,
            eval_7d_at REAL,
            price_7d REAL,
            liq_7d REAL,
            outcome_7d TEXT,
            last_eval_at REAL,
            last_price REAL,
            last_liq REAL,
            last_outcome TEXT
        )
        """
    )
    con.execute("CREATE INDEX IF NOT EXISTS idx_verdicts_mint_ts ON verdicts(mint, scanned_at)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_verdicts_scanned_at ON verdicts(scanned_at)")
    con.commit()
    return con


def normalize_risk_label(score, raw_label=None, mint=None):
    """Map /scan score & grade label into HIGH / MEDIUM / LOW / OFFICIAL."""
    if mint == CCAT_MINT:
        return "OFFICIAL"
    lbl = str(raw_label or "").upper()
    if "OFFICIAL" in lbl:
        return "OFFICIAL"
    if "HIGH" in lbl or "EXTREME" in lbl or "DANGER" in lbl or "CRITICAL" in lbl:
        return "HIGH"
    if "LOW" in lbl or "CLEAN" in lbl or "SAFER" in lbl:
        return "LOW"
    try:
        sc = int(round(float(score)))
    except (TypeError, ValueError):
        return "MEDIUM"
    if sc < 45:
        return "HIGH"
    if sc >= 75:
        return "LOW"
    return "MEDIUM"


def log_verdict(
    mint,
    chain="solana",
    symbol="",
    name="",
    score=0,
    risk_label=None,
    price=None,
    liq=None,
    mc=None,
    source="scan",
    scanned_at=None,
    db_path=None,
):
    """Record a live /scan or /check verdict. Dedupes same mint within 6 hours."""
    if not mint:
        return None
    ts = float(scanned_at if scanned_at is not None else time.time())
    r_lbl = normalize_risk_label(score, risk_label, mint=mint)
    con = _connect(db_path)
    try:
        row = con.execute(
            "SELECT id, scanned_at FROM verdicts WHERE mint = ? AND chain = ? ORDER BY scanned_at DESC LIMIT 1",
            (str(mint), str(chain or "solana").lower()),
        ).fetchone()
        if row and abs(ts - float(row["scanned_at"])) < DEDUPE_WINDOW_SECS:
            return int(row["id"])
        cur = con.execute(
            """
            INSERT INTO verdicts
              (mint, chain, symbol, name, source, score, risk_label,
               price_at_scan, liq_at_scan, mc_at_scan, scanned_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(mint),
                str(chain or "solana").lower(),
                _clean(symbol)[:24],
                _clean(name)[:64],
                str(source or "scan"),
                int(round(float(score or 0))),
                r_lbl,
                float(price) if price is not None else None,
                float(liq) if liq is not None else None,
                float(mc) if mc is not None else None,
                ts,
            ),
        )
        con.commit()
        return int(cur.lastrowid)
    finally:
        con.close()


def log_from_scan(data, scored, db_path=None):
    """Convenience hook called from safety_tools.scan_full(); never raises."""
    try:
        if not isinstance(data, dict) or not isinstance(scored, dict):
            return None
        dex = data.get("dex") or {}
        mint = data.get("mint") or data.get("address") or (dex.get("baseToken") or {}).get("address")
        if not mint:
            return None
        chain = str(data.get("chain") or dex.get("chainId") or "solana").lower()
        base = dex.get("baseToken") or {}
        symbol = base.get("symbol") or data.get("symbol") or ""
        name = base.get("name") or data.get("name") or symbol
        score = scored.get("score") if scored.get("score") is not None else scored.get("total", 0)
        raw_lbl = scored.get("label") or scored.get("grade_label") or ""
        price = dex.get("priceUsd")
        liq = (dex.get("liquidity") or {}).get("usd") if isinstance(dex.get("liquidity"), dict) else None
        mc = dex.get("marketCap") or dex.get("fdv")
        return log_verdict(
            mint=mint,
            chain=chain,
            symbol=symbol,
            name=name,
            score=score,
            risk_label=raw_lbl,
            price=float(price) if price not in (None, "") else None,
            liq=float(liq) if liq not in (None, "") else None,
            mc=float(mc) if mc not in (None, "") else None,
            source="scan",
            db_path=db_path,
        )
    except Exception:
        return None


def classify_outcome(price_at_scan, liq_at_scan, cur_price, cur_liq):
    """Classify price/liquidity outcome honestly."""
    if cur_price is None and cur_liq is None:
        return "no_data"
    if liq_at_scan and liq_at_scan > 0 and cur_liq is not None:
        liq_chg = (cur_liq - liq_at_scan) / liq_at_scan
        if liq_chg <= -0.80 or (liq_at_scan >= 2000 and cur_liq < 500):
            return "drained_or_crashed"
    if price_at_scan and price_at_scan > 0 and cur_price is not None:
        px_chg = (cur_price - price_at_scan) / price_at_scan
        if px_chg <= -0.80:
            return "drained_or_crashed"
        if px_chg <= -0.50:
            return "down_50"
    if liq_at_scan and liq_at_scan > 0 and cur_liq is not None:
        if (cur_liq - liq_at_scan) / liq_at_scan <= -0.50:
            return "down_50"
    return "held_up"


def _default_market_fetcher(mint, chain="solana"):
    """Fetch current (price_usd, liq_usd) from DexScreener with GeckoTerminal fallback."""
    ch = (chain or "solana").lower()
    try:
        url = (
            f"https://api.dexscreener.com/tokens/v1/solana/{mint}"
            if ch == "solana"
            else f"https://api.dexscreener.com/latest/dex/tokens/{mint}"
        )
        r = requests.get(url, timeout=8, headers=_UA)
        if r.status_code == 200:
            js = r.json()
            pairs = js if isinstance(js, list) else (js.get("pairs") or [])
            if pairs:
                best = max(pairs, key=lambda p: float(((p.get("liquidity") or {}).get("usd") or 0)))
                px = best.get("priceUsd")
                lq = (best.get("liquidity") or {}).get("usd")
                return (float(px) if px is not None else None, float(lq) if lq is not None else None)
    except Exception:
        pass
    try:
        net = {"solana": "solana", "ethereum": "eth", "base": "base", "bsc": "bsc"}.get(ch, "solana")
        r = requests.get(
            f"https://api.geckoterminal.com/api/v2/networks/{net}/tokens/{mint}",
            timeout=8,
            headers=_UA,
        )
        if r.status_code == 200:
            attrs = ((r.json() or {}).get("data") or {}).get("attributes") or {}
            px = attrs.get("price_usd")
            lq = attrs.get("total_reserve_in_usd")
            return (float(px) if px is not None else None, float(lq) if lq is not None else None)
    except Exception:
        pass
    return None, None


def evaluate_outcomes(db_path=None, fetcher=None, max_batch=40, now_ts=None):
    """Evaluate due 24h / 7d / latest outcomes for logged verdicts."""
    now = float(now_ts if now_ts is not None else time.time())
    fetch_fn = fetcher or _default_market_fetcher
    con = _connect(db_path)
    updated_24h = updated_7d = updated_latest = errors = 0
    try:
        rows = con.execute(
            """
            SELECT * FROM verdicts
            WHERE (eval_24h_at IS NULL AND ? - scanned_at >= 86400)
               OR (eval_7d_at IS NULL AND ? - scanned_at >= 604800)
               OR (last_eval_at IS NULL AND ? - scanned_at >= 3600)
            ORDER BY scanned_at ASC
            LIMIT ?
            """,
            (now, now, now, int(max_batch)),
        ).fetchall()

        for row in rows:
            try:
                cur_px, cur_lq = fetch_fn(row["mint"], row["chain"])
            except Exception:
                errors += 1
                continue
            outcome = classify_outcome(row["price_at_scan"], row["liq_at_scan"], cur_px, cur_lq)
            age = now - float(row["scanned_at"])
            sets = ["last_eval_at = ?", "last_price = ?", "last_liq = ?", "last_outcome = ?"]
            vals = [now, cur_px, cur_lq, outcome]
            updated_latest += 1

            if row["eval_24h_at"] is None and age >= 86400:
                sets += ["eval_24h_at = ?", "price_24h = ?", "liq_24h = ?", "outcome_24h = ?"]
                vals += [now, cur_px, cur_lq, outcome]
                updated_24h += 1

            if row["eval_7d_at"] is None and age >= 604800:
                sets += ["eval_7d_at = ?", "price_7d = ?", "liq_7d = ?", "outcome_7d = ?"]
                vals += [now, cur_px, cur_lq, outcome]
                updated_7d += 1

            vals.append(row["id"])
            con.execute(f"UPDATE verdicts SET {', '.join(sets)} WHERE id = ?", vals)
        con.commit()
    finally:
        con.close()
    return {
        "checked": len(rows),
        "updated_24h": updated_24h,
        "updated_7d": updated_7d,
        "updated_latest": updated_latest,
        "errors": errors,
        "evaluated_at": _pt_now_str(now),
    }


def historical_backtest_summary(universe_path=None, state_db_path=None, cache_path=None):
    """Summarize historical validation stats from universe.jsonl + state.db (cached on disk)."""
    upath = universe_path or UNIVERSE_PATH
    spath = state_db_path or STATE_DB_PATH
    cpath = cache_path or BACKTEST_CACHE_PATH

    if cpath and os.path.exists(cpath) and universe_path is None and state_db_path is None:
        try:
            with open(cpath, encoding="utf-8") as fh:
                cached = json.load(fh)
            if time.time() - float(cached.get("cached_at", 0)) < 86400:
                return cached
        except Exception:
            pass

    uni_total = uni_severe = uni_crash90 = 0
    severe_mints = set()
    tracked_mints = set()
    if upath and os.path.exists(upath):
        try:
            with open(upath, encoding="utf-8") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    d = json.loads(line)
                    m = d.get("mint")
                    if not m:
                        continue
                    uni_total += 1
                    tracked_mints.add(m)
                    is_sev = bool(d.get("rug") or d.get("crash90_ts") or d.get("rug_broad_ts"))
                    if d.get("crash90_ts"):
                        uni_crash90 += 1
                    if is_sev:
                        uni_severe += 1
                        severe_mints.add(m)
        except Exception:
            pass

    evals_total = evals_flagged = evals_unflagged = 0
    flagged_overlap = flagged_severe = unflagged_overlap = unflagged_severe = 0
    if spath and os.path.exists(spath):
        try:
            con = sqlite3.connect(f"file:{spath}?mode=ro", uri=True, timeout=3.0)
            cur = con.cursor()
            rows = cur.execute("SELECT mint, MAX(flagged) FROM evals GROUP BY mint").fetchall()
            con.close()
            for m, flg in rows:
                evals_total += 1
                if flg:
                    evals_flagged += 1
                    if m in tracked_mints:
                        flagged_overlap += 1
                        if m in severe_mints:
                            flagged_severe += 1
                else:
                    evals_unflagged += 1
                    if m in tracked_mints:
                        unflagged_overlap += 1
                        if m in severe_mints:
                            unflagged_severe += 1
        except Exception:
            pass

    out = {
        "available": bool(uni_total or evals_total),
        "universe_total": uni_total,
        "universe_severe_drops": uni_severe,
        "universe_crash90": uni_crash90,
        "universe_severe_pct": round((uni_severe / uni_total) * 100.0, 1) if uni_total else 0.0,
        "evals_total": evals_total,
        "evals_flagged": evals_flagged,
        "evals_unflagged": evals_unflagged,
        "flagged_overlap": flagged_overlap,
        "flagged_severe": flagged_severe,
        "flagged_severe_pct": round((flagged_severe / flagged_overlap) * 100.0, 1) if flagged_overlap else None,
        "unflagged_overlap": unflagged_overlap,
        "unflagged_severe": unflagged_severe,
        "unflagged_severe_pct": round((unflagged_severe / unflagged_overlap) * 100.0, 1) if unflagged_overlap else None,
        "cached_at": time.time(),
    }
    if cpath and universe_path is None and state_db_path is None and out["available"]:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(cpath)), exist_ok=True)
            with open(cpath + ".tmp", "w", encoding="utf-8") as fh:
                json.dump(out, fh)
            os.replace(cpath + ".tmp", cpath)
        except Exception:
            pass
    return out


def get_track_record_summary(days=7, db_path=None, include_backtest=True, universe_path=None, state_db_path=None, now_ts=None):
    """Build complete Live + Historical Safety Track Record summary."""
    now = float(now_ts if now_ts is not None else time.time())
    since = now - (max(1, int(days)) * 86400)
    con = _connect(db_path)
    try:
        all_rows = con.execute("SELECT * FROM verdicts").fetchall()
        win_rows = [r for r in all_rows if float(r["scanned_at"]) >= since]
    finally:
        con.close()

    def _agg(rows):
        counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0, "OFFICIAL": 0}
        eval_24h = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
        crashed_24h = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
        held_24h = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
        eval_7d = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
        crashed_7d = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}

        for r in rows:
            lbl = r["risk_label"] if r["risk_label"] in counts else "MEDIUM"
            counts[lbl] += 1
            if lbl in eval_24h and r["outcome_24h"] in ("drained_or_crashed", "down_50", "held_up"):
                eval_24h[lbl] += 1
                if r["outcome_24h"] == "drained_or_crashed":
                    crashed_24h[lbl] += 1
                elif r["outcome_24h"] == "held_up":
                    held_24h[lbl] += 1
            if lbl in eval_7d and r["outcome_7d"] in ("drained_or_crashed", "down_50", "held_up"):
                eval_7d[lbl] += 1
                if r["outcome_7d"] == "drained_or_crashed":
                    crashed_7d[lbl] += 1

        high_hit_pct = round((crashed_24h["HIGH"] / eval_24h["HIGH"]) * 100.0, 1) if eval_24h["HIGH"] else None
        low_held_pct = round((held_24h["LOW"] / eval_24h["LOW"]) * 100.0, 1) if eval_24h["LOW"] else None
        low_misses = crashed_24h["LOW"]
        high_held = held_24h["HIGH"]

        return {
            "total": len(rows),
            "counts": counts,
            "eval_24h": eval_24h,
            "eval_24h_total": sum(eval_24h.values()),
            "crashed_24h": crashed_24h,
            "held_24h": held_24h,
            "eval_7d": eval_7d,
            "crashed_7d": crashed_7d,
            "high_hit_pct": high_hit_pct,
            "low_held_pct": low_held_pct,
            "low_misses": low_misses,
            "high_held": high_held,
        }

    live_window = _agg(win_rows)
    live_all = _agg(all_rows)
    bt = historical_backtest_summary(universe_path=universe_path, state_db_path=state_db_path) if include_backtest else {"available": False}

    if live_window["eval_24h"]["HIGH"] > 0:
        plain = (
            f"Over the last {days} days, we logged {live_window['total']} live /scan checks. "
            f"Out of {live_window['eval_24h']['HIGH']} High-Risk warnings checked 24h later, "
            f"{live_window['crashed_24h']['HIGH']} ({live_window['high_hit_pct']}%) lost 80%+ of price or liquidity"
            + (f", and {live_window['low_misses']} Low-Risk coin(s) still crashed (honest misses)." if live_window["low_misses"] else ".")
        )
    elif live_window["total"] > 0:
        plain = (
            f"Live /scan tracking is active ({live_window['total']} scan(s) logged in the last {days} days). "
            f"24-hour outcome scores fill in automatically once logged coins pass the 24-hour mark. "
            f"Below you can also see our historical backtest across {bt.get('universe_total', 0):,} tracked Solana launches."
        )
    else:
        plain = (
            "Live /scan verdict logging is now turned on — every /scan automatically records the coin's score, price, "
            "and liquidity so we can grade our own accuracy 24 hours and 7 days later (hits AND misses). "
            + (
                f"In our historical database ({bt.get('universe_total', 0):,} tracked launches), "
                f"{bt.get('universe_severe_pct', 0)}% suffered an 80–90%+ crash or liquidity drain."
                if bt.get("available") else ""
            )
        )

    return {
        "ok": True,
        "days": int(days),
        "live_window": live_window,
        "live_all": live_all,
        "backtest": bt,
        "plain": plain,
        "checked_at": _pt_now_str(now),
    }


def format_track_record_report(summary):
    if not summary or not summary.get("ok"):
        return f"🟡 Safety Track Record unavailable right now.\n\n{NFA_LINE}"

    lw = summary["live_window"]
    la = summary["live_all"]
    bt = summary.get("backtest") or {}
    days = summary.get("days", 7)

    lines = [
        f"📊 Costco Cat Safety Track Record (Last {days} Days)",
        '"Did our warnings come true?" — Hits AND misses, out in the open.',
        "",
        f"Plain English: {summary['plain']}",
        "",
        "── Live /scan Verdicts ──",
        f"• Logged (last {days}d): {lw['total']:,} scans  (All-time: {la['total']:,})",
        f"  - 🔴 High Risk: {lw['counts']['HIGH']}  · 🟡 Medium: {lw['counts']['MEDIUM']}  · 🟢 Low Risk: {lw['counts']['LOW']}",
    ]

    if lw["eval_24h_total"] > 0:
        hi_ev = lw["eval_24h"]["HIGH"]
        hi_cr = lw["crashed_24h"]["HIGH"]
        hi_s = f"{hi_cr}/{hi_ev} ({lw['high_hit_pct']}%)" if hi_ev else "pending"
        lo_ev = lw["eval_24h"]["LOW"]
        lo_hd = lw["held_24h"]["LOW"]
        lo_s = f"{lo_hd}/{lo_ev} ({lw['low_held_pct']}%)" if lo_ev else "pending"
        lines.append(f"• 24h Outcomes Checked: {lw['eval_24h_total']:,}")
        lines.append(f"  - High-Risk warnings that crashed/drained 80%+: {hi_s}")
        lines.append(f"  - Low-Risk coins that held up at 24h: {lo_s}")
        lines.append(f"  - Honest misses (Low-Risk that crashed 80%+): {lw['low_misses']}  · High-Risk that held up: {lw['high_held']}")
    else:
        lines.append("• 24h Outcomes Checked: waiting for first logged /scan verdicts to reach 24h old")

    if bt.get("available"):
        lines.append("")
        lines.append("── Historical Backtest (Nov–Dec 2026 Collector Data) ──")
        lines.append(
            f"• Tracked Solana launches: {bt['universe_total']:,}  "
            f"(Severe drops / 90%+ crashes: {bt['universe_severe_drops']:,} · {bt['universe_severe_pct']}%)"
        )
        if bt.get("evals_total"):
            lines.append(
                f"• Collector Risk Evals: {bt['evals_total']:,} pools  "
                f"({bt['evals_flagged']:,} flagged · {bt['evals_unflagged']:,} unflagged)"
            )
            if bt.get("flagged_severe_pct") is not None and bt.get("unflagged_severe_pct") is not None:
                lines.append(
                    f"  - Cross-matched severe-drop rate: Flagged {bt['flagged_severe_pct']}% vs Unflagged {bt['unflagged_severe_pct']}%"
                )

    lines.append(f"• Updated: {summary['checked_at']}")
    lines.append("")
    lines.append(NFA_LINE)
    return "\n".join(lines)[:4000]


def trackrecord_full(arg="", db_path=None):
    days = 7
    a = (arg or "").strip().lower()
    if a in ("30", "30d", "month"):
        days = 30
    elif a in ("all", "alltime", "365"):
        days = 365
    elif a.isdigit():
        days = max(1, min(365, int(a)))
    summary = get_track_record_summary(days=days, db_path=db_path, include_backtest=True)
    txt = format_track_record_report(summary)
    return txt, summary


def trackrecord_reply(arg="", db_path=None):
    txt, _ = trackrecord_full(arg, db_path=db_path)
    return txt


def main(argv=None):
    p = argparse.ArgumentParser(description="Costco Cat Safety Track Record CLI")
    sub = p.add_subparsers(dest="cmd")

    p_ev = sub.add_parser("evaluate", help="Evaluate due 24h/7d outcomes for logged /scan verdicts")
    p_ev.add_argument("--db", default=DEFAULT_DB_PATH)
    p_ev.add_argument("--limit", type=int, default=40)

    p_sum = sub.add_parser("summary", help="Print plain-English track record summary")
    p_sum.add_argument("--db", default=DEFAULT_DB_PATH)
    p_sum.add_argument("--days", type=int, default=7)

    args = p.parse_args(argv)
    if args.cmd == "evaluate":
        res = evaluate_outcomes(db_path=args.db, max_batch=args.limit)
        print(json.dumps(res, indent=2))
        return 0
    if args.cmd == "summary":
        print(trackrecord_reply(str(args.days), db_path=args.db))
        return 0
    p.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
