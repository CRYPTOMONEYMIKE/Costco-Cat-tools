#!/usr/bin/env python3
"""Between-run crash re-check for heavily promoted shortlist tokens (Dec 1 rule H).

Mike approved Dec 1 2026, 11:18 AM Pacific ("Do all suggestions"):
quick crash re-check between Red Flags runs on tokens that were heavily
promoted (10+ distinct accounts) on the previous run's shortlist (and
in research_work/early_leads.jsonl). MUUNGKEY was ~$160K at 2:27 AM PT
and had crashed by 4:56 AM PT — this is meant to catch that sooner.

  python3 crash_recheck.py latest-run-dir
  python3 crash_recheck.py run --prev-run-dir <dir> [--out path] [--dry-run]

GET-only public APIs: DexScreener tokens/v1 and GeckoTerminal 1-min OHLCV.
Never posts, never touches a wallet. Appends rows to
research_work/crash_rechecks.jsonl (append-only) unless --dry-run or
--out points somewhere else.

Each row: mint, ticker, prev high, current, low, drop %, crashed 70%+
bool, Pacific times, promoter count, sources.
"""
from __future__ import annotations

import argparse
import json
import re
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Dawson_Creek")
HERE = Path(__file__).resolve().parent
DRAFTS = HERE / "research_drafts"
WORK = HERE / "research_work"
DEFAULT_LOG = WORK / "crash_rechecks.jsonl"
EARLY_LEADS = WORK / "early_leads.jsonl"
HEAVY_MIN_ACCOUNTS = 10
CRASH_PCT = 70.0
UA = {"User-Agent": "Mozilla/5.0 research (read-only)", "Accept": "application/json"}
DX_URL = "https://api.dexscreener.com/tokens/v1/solana/{mint}"
GT_URL = ("https://api.geckoterminal.com/api/v2/networks/solana/pools/"
          "{pool}/ohlcv/minute?aggregate=1&limit=1000&currency=usd")


def now_pt(ts=None) -> datetime:
    if ts is None:
        return datetime.now(PT)
    if isinstance(ts, datetime):
        return ts.astimezone(PT) if ts.tzinfo else ts.replace(tzinfo=PT)
    if isinstance(ts, str):
        d = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=PT)
        return d.astimezone(PT)
    return datetime.fromtimestamp(float(ts), PT)


def iso_pt(ts=None) -> str:
    return now_pt(ts).isoformat(timespec="seconds")


def format_pt(ts=None) -> str:
    return now_pt(ts).strftime("%b %-d %-I:%M %p") + " PT"


def _num(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        n = float(v)
        return n if n == n else None
    except (TypeError, ValueError):
        return None


def http_get_json(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def is_run_dir(path) -> bool:
    p = Path(path)
    return p.is_dir() and (
        (p / "x_scan" / "summary.json").exists()
        or (p / "gt_highs.json").exists()
        or (p / "candidates.json").exists()
    )


def list_run_dirs(root=None) -> list:
    root = Path(root or DRAFTS)
    if not root.exists():
        return []
    out = []
    for day in sorted(root.iterdir()):
        if not day.is_dir() or not re.match(r"\d{4}-\d{2}-\d{2}$", day.name):
            continue
        for run in sorted(day.iterdir()):
            if run.is_dir() and re.match(r"^\d{6}", run.name) and is_run_dir(run):
                out.append(run)
    return out


def latest_run_dir(root=None, *, before=None, exclude=None):
    """Return the most recent research run dir, or the one just before `before`.

    `before` may be a run-dir path or a datetime / ISO string. The routine
    can call this to find the previous run without hard-coding a path.
    """
    dirs = list_run_dirs(root)
    if exclude:
        ex = Path(exclude).resolve()
        dirs = [d for d in dirs if d.resolve() != ex]
    if before is None:
        return dirs[-1] if dirs else None
    # A filesystem path (including a CLI string) is a run-dir bound, not a timestamp.
    before_is_path = isinstance(before, Path) or (
        isinstance(before, str) and ("/" in before or "\\" in before or Path(before).exists())
    )
    if not before_is_path and isinstance(before, (datetime, str, int, float)):
        cut = now_pt(before)
        kept = []
        for d in dirs:
            try:
                day = d.parent.name
                hhmmss = d.name.split("-")[0]
                t = datetime.strptime(day + hhmmss, "%Y-%m-%d%H%M%S").replace(tzinfo=PT)
            except ValueError:
                continue
            if t < cut:
                kept.append(d)
        return kept[-1] if kept else None
    before_p = Path(before).resolve()
    prev = None
    for d in dirs:
        if d.resolve() == before_p:
            return prev
        prev = d
    # If `before` is not itself a listed run dir, treat it as an upper bound
    # by name (day, then HHMMSS).
    key = (before_p.parent.name, before_p.name)
    kept = [d for d in dirs if (d.parent.name, d.name) < key]
    return kept[-1] if kept else None


def _load_json(path, default=None):
    p = Path(path) if path else None
    if not p or not p.exists():
        return default
    try:
        return json.loads(p.read_text())
    except (json.JSONDecodeError, OSError):
        return default


def load_jsonl(path) -> list:
    p = Path(path) if path else None
    if not p or not p.exists():
        return []
    rows = []
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def shortlist_from_run(run_dir) -> list:
    """Mint rows from the previous run's X shortlist (summary.json, else candidates)."""
    run_dir = Path(run_dir)
    summary = _load_json(run_dir / "x_scan" / "summary.json") or {}
    rows = []
    for m in summary.get("mints") or []:
        if not isinstance(m, dict) or not m.get("mint"):
            continue
        tickers = m.get("tickers") or []
        ticker = tickers[0] if tickers else (m.get("ticker") or m.get("symbol"))
        promo = int(m.get("distinct_promoting_accounts") or 0)
        orig = int(m.get("distinct_original_accounts") or 0)
        rows.append({
            "mint": m["mint"],
            "ticker": ticker,
            "promoter_count": max(promo, orig, int(m.get("promoter_count") or 0)),
            "distinct_promoting_accounts": promo,
            "distinct_original_accounts": orig,
            "posts": m.get("posts"),
            "first_pt": m.get("first_pt"),
            "last_pt": m.get("last_pt"),
            "source": "x_scan/summary.json",
        })
    if rows:
        return rows
    cand = _load_json(run_dir / "candidates.json") or {}
    items = cand if isinstance(cand, list) else (cand.get("mints") or cand.get("candidates") or [])
    for m in items:
        if not isinstance(m, dict) or not m.get("mint"):
            continue
        rows.append({
            "mint": m["mint"],
            "ticker": m.get("ticker") or m.get("symbol"),
            "promoter_count": int(m.get("promoter_count") or m.get("distinct_promoting_accounts") or 0),
            "source": "candidates.json",
        })
    return rows


def early_lead_latest(path=None) -> dict:
    """Latest early_leads.jsonl row per mint, keeping earlier first/last post times."""
    latest = {}
    for r in load_jsonl(path or EARLY_LEADS):
        mint = r.get("mint")
        if not mint or not isinstance(r, dict):
            continue
        prev = latest.get(mint) or {}
        merged = dict(prev)
        merged.update({k: v for k, v in r.items() if v not in (None, "", [])})
        for k in ("first_post_pt", "first_pt", "last_post_pt", "last_pt", "window_pt", "ticker"):
            if prev.get(k) and not r.get(k):
                merged[k] = prev[k]
        latest[mint] = merged
    return latest


def early_lead_promo(path=None) -> dict:
    """Latest promoter_count per mint from early_leads.jsonl."""
    out = {}
    for mint, r in early_lead_latest(path).items():
        n = r.get("promoter_count")
        if n is None:
            continue
        try:
            out[mint] = int(n)
        except (TypeError, ValueError):
            continue
    return out


def _early_times(src):
    src = src or {}
    first = src.get("first_pt") or src.get("first_post_pt")
    last = src.get("last_pt") or src.get("last_post_pt")
    return first, last


def heavily_promoted(rows, early=None, *, min_accounts=HEAVY_MIN_ACCOUNTS, early_rows=None) -> list:
    early = early or {}
    early_rows = early_rows or {}
    out, seen = [], set()
    for r in rows or []:
        mint = r.get("mint")
        if not mint or mint in seen:
            continue
        n = max(int(r.get("promoter_count") or 0), int(early.get(mint) or 0))
        if n >= min_accounts:
            rec = dict(r)
            rec["promoter_count"] = n
            src = early_rows.get(mint) or {}
            if not rec.get("ticker"):
                rec["ticker"] = src.get("ticker")
            first, last = _early_times(src)
            rec.setdefault("first_pt", first)
            rec.setdefault("last_pt", last)
            out.append(rec)
            seen.add(mint)
    # Early leads that weren't on the shortlist but were heavily promoted.
    listed = {r["mint"] for r in out}
    by_mint = {r["mint"]: r for r in (rows or []) if r.get("mint")}
    for mint, n in early.items():
        if mint in listed or n < min_accounts:
            continue
        rec = dict(by_mint.get(mint) or {"mint": mint, "source": "early_leads.jsonl"})
        src = early_rows.get(mint) or {}
        rec["promoter_count"] = n
        rec["mint"] = mint
        rec.setdefault("ticker", src.get("ticker"))
        first, last = _early_times(src)
        rec.setdefault("first_pt", first)
        rec.setdefault("last_pt", last)
        out.append(rec)
    return out


def gt_highs_from_run(run_dir) -> dict:
    return _load_json(Path(run_dir) / "gt_highs.json") or {}


def pick_dex_pair(payload, mint):
    """Best Solana pair for mint from a DexScreener tokens/v1 list or wrapped response."""
    if isinstance(payload, dict) and "data" in payload and isinstance(payload["data"], list):
        pairs = payload["data"]
    elif isinstance(payload, dict) and "pairs" in payload:
        pairs = payload["pairs"] or []
    else:
        pairs = payload if isinstance(payload, list) else []
    valid = []
    for p in pairs:
        if not isinstance(p, dict):
            continue
        chain = (p.get("chainId") or p.get("chain") or "solana")
        if str(chain).lower() != "solana":
            continue
        addr = (p.get("baseToken") or {}).get("address") or p.get("baseAddress")
        if mint and addr and addr != mint:
            continue
        if p.get("pairAddress"):
            valid.append(p)
    if not valid:
        return None

    def liq(p):
        try:
            return float((p.get("liquidity") or {}).get("usd") or 0)
        except (TypeError, ValueError):
            return 0.0

    valid.sort(key=lambda p: (-liq(p), p["pairAddress"]))
    return valid[0]


def supply_from_pair(pair) -> float | None:
    if not pair:
        return None
    fdv, px = _num(pair.get("fdv")), _num(pair.get("priceUsd") or pair.get("price_usd"))
    if fdv is not None and px and px > 0:
        return fdv / px
    return None


def candles_from_gt(payload) -> list:
    if isinstance(payload, dict):
        data = payload.get("data") or {}
        attrs = data.get("attributes") if isinstance(data, dict) else {}
        lst = (attrs or {}).get("ohlcv_list") or payload.get("ohlcv_list") or []
    elif isinstance(payload, list):
        lst = payload
    else:
        lst = []
    out = []
    for c in lst or []:
        if not c or len(c) < 5:
            continue
        try:
            out.append([float(c[0]), float(c[1]), float(c[2]), float(c[3]), float(c[4])])
        except (TypeError, ValueError, IndexError):
            continue
    out.sort(key=lambda r: r[0])
    return out


def fdv_stats(candles, supply, fallback_high=None, fallback_high_ts=None, current_fdv=None,
              quote_symbol=None, converted=False):
    """prev high, current, low from 1-min candles x supply, plus DexScreener current.

    Dec 1 rule O: STONK / non-SOL-USD quote highs ignore a single-candle
    spike (>5x both neighbours).
    """
    spike_note = None
    try:
        import candle_spike as CSP
        candles, spike_note, _filt = CSP.apply_to_ohlcv(
            candles, quote_symbol, converted=converted,
        )
    except Exception:
        spike_note = None

    def _ts(v):
        if v is None:
            return None
        if isinstance(v, datetime):
            return v.timestamp()
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    high = _num(fallback_high)
    high_ts = _ts(fallback_high_ts)
    low = None
    low_ts = None
    last = _num(current_fdv)
    last_ts = None
    if candles and supply and supply > 0:
        for ts, _o, h, l, c in candles:
            hv, cv = h * supply, c * supply
            if high is None or hv > high:
                high, high_ts = hv, ts
            last, last_ts = cv, ts
        # Low is the trough at or after the high, not an earlier dip.
        high_cut = high_ts
        for ts, _o, h, l, c in candles:
            if high_cut is not None and ts < high_cut:
                continue
            lv = l * supply
            if low is None or lv < low:
                low, low_ts = lv, ts
    if current_fdv is not None:
        last = _num(current_fdv)
        last_ts = last_ts or time.time()
    if last is not None and (low is None or last < low):
        low, low_ts = last, last_ts
    drop = None
    if high and high > 0 and last is not None:
        drop = (high - last) / high * 100.0
    return {
        "prev_high_usd": high,
        "prev_high_pt": format_pt(high_ts) if high_ts is not None else None,
        "current_usd": last,
        "current_pt": format_pt(last_ts) if last_ts is not None else None,
        "low_usd": low,
        "low_pt": format_pt(low_ts) if low_ts is not None else None,
        "drop_pct": drop,
        "crashed_70": bool(drop is not None and drop >= CRASH_PCT),
        "spike_note": spike_note,
    }


def parse_run_high_time(label, run_dir):
    """Parse a run-dir high_time_pt like '3:45 AM' against the run's date."""
    if not label:
        return None
    day = Path(run_dir).parent.name if run_dir else None
    try:
        if day and re.match(r"\d{4}-\d{2}-\d{2}$", day):
            return datetime.strptime(f"{day} {label.strip()}", "%Y-%m-%d %I:%M %p").replace(tzinfo=PT)
        return datetime.strptime(label.strip(), "%I:%M %p").replace(tzinfo=PT)
    except ValueError:
        return None


def build_row(token, dx_payload, gt_payload, *, highs=None, now=None, prev_run_dir=None,
              fetch_status=None):
    mint = token["mint"]
    highs = highs or {}
    prev = highs.get(mint) or {}
    pair = pick_dex_pair(dx_payload, mint)
    supply = _num(prev.get("supply")) or supply_from_pair(pair)
    pool = (prev.get("pool") or (pair or {}).get("pairAddress"))
    ticker = token.get("ticker") or (pair or {}).get("baseToken", {}).get("symbol")
    current_fdv = _num((pair or {}).get("fdv"))
    quote_symbol = (
        token.get("quote_symbol")
        or (pair or {}).get("quoteToken", {}).get("symbol")
        or prev.get("quote_symbol")
    )
    candles = candles_from_gt(gt_payload)
    high_ts = parse_run_high_time(prev.get("high_time_pt"), prev_run_dir)
    stats = fdv_stats(candles, supply, fallback_high=prev.get("fdv_high"),
                      fallback_high_ts=high_ts, current_fdv=current_fdv,
                      quote_symbol=quote_symbol)
    sources = []
    if pair is not None:
        sources.append("DexScreener tokens/v1")
    if candles:
        sources.append("GeckoTerminal 1-min OHLCV")
    if prev.get("fdv_high") is not None:
        sources.append("previous run gt_highs.json")
    return {
        "mint": mint,
        "ticker": ticker,
        "prev_high_usd": stats["prev_high_usd"],
        "prev_high_pt": stats["prev_high_pt"],
        "current_usd": stats["current_usd"],
        "current_pt": stats["current_pt"] or format_pt(now),
        "low_usd": stats["low_usd"],
        "low_pt": stats["low_pt"],
        "drop_pct": stats["drop_pct"],
        "crashed_70": stats["crashed_70"],
        "checked_pt": format_pt(now),
        "checked_at": iso_pt(now),
        "promoter_count": token.get("promoter_count"),
        "sources": sources,
        "pool": pool,
        "prev_run_dir": str(prev_run_dir) if prev_run_dir else None,
        "fetch_status": fetch_status or "ok",
        "timezone": "America/Dawson_Creek",
        "note": "PRIVATE between-run crash re-check (Dec 1 rule H). Not a Telegram or X post.",
        "quote_symbol": quote_symbol,
        "spike_note": stats.get("spike_note"),
    }


def append_row(path, row):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
    return row


def fetch_pair_and_candles(mint, *, highs=None, fetch=None, sleep=None):
    """GET DexScreener then GeckoTerminal 1-min candles. fetch(url) is injectable."""
    fetch = fetch or http_get_json
    highs = highs or {}
    status = {"dex": None, "gt": None}
    dx = gt = None
    try:
        dx = fetch(DX_URL.format(mint=mint))
        status["dex"] = "ok"
    except Exception as e:
        status["dex"] = type(e).__name__
        dx = None
    pool = (highs.get(mint) or {}).get("pool")
    if not pool:
        pair = pick_dex_pair(dx, mint)
        pool = (pair or {}).get("pairAddress")
    if pool:
        if sleep:
            sleep(1.0)
        try:
            gt = fetch(GT_URL.format(pool=pool))
            status["gt"] = "ok"
        except Exception as e:
            status["gt"] = type(e).__name__
            gt = None
    else:
        status["gt"] = "no_pool"
    ok = status["dex"] == "ok" or status["gt"] == "ok"
    return dx, gt, ("ok" if ok else "fetch_failed"), status


def run(prev_run_dir, *, out=None, dry_run=False, now=None, fetch=None, sleep=None,
        early_leads=None, min_accounts=HEAVY_MIN_ACCOUNTS):
    """Re-check heavily promoted tokens from prev_run_dir. Returns rows (and writes unless dry_run)."""
    prev_run_dir = Path(prev_run_dir)
    now = now_pt(now)
    rows_in = shortlist_from_run(prev_run_dir)
    early_rows = early_lead_latest(early_leads)
    early = early_lead_promo(early_leads)
    tokens = heavily_promoted(rows_in, early, min_accounts=min_accounts, early_rows=early_rows)
    highs = gt_highs_from_run(prev_run_dir)
    out_path = Path(out or DEFAULT_LOG)
    results = []
    for i, tok in enumerate(tokens):
        dx, gt, st, detail = fetch_pair_and_candles(tok["mint"], highs=highs, fetch=fetch, sleep=sleep)
        row = build_row(tok, dx, gt, highs=highs, now=now, prev_run_dir=prev_run_dir,
                        fetch_status=detail if st != "ok" else "ok")
        if not dry_run:
            append_row(out_path, row)
            row = dict(row, written=True, path=str(out_path))
        else:
            row = dict(row, written=False, path=str(out_path))
        results.append(row)
        if sleep and i < len(tokens) - 1:
            sleep(1.0)
    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("latest-run-dir", help="Print the most recent research run dir")
    p.add_argument("--root", default=str(DRAFTS))
    p.add_argument("--before", default=None, help="Run dir path or ISO time; return the run just before it")
    r = sub.add_parser("run", help="Re-check heavily promoted tokens from the previous run (GET only)")
    r.add_argument("--prev-run-dir", required=True)
    r.add_argument("--out", default=None, help="JSONL path (default research_work/crash_rechecks.jsonl)")
    r.add_argument("--dry-run", action="store_true", help="Fetch and print rows; do not write")
    r.add_argument("--early-leads", default=str(EARLY_LEADS))
    args = ap.parse_args()
    if args.cmd == "latest-run-dir":
        d = latest_run_dir(args.root, before=args.before)
        print(str(d) if d else "")
        return
    rows = run(args.prev_run_dir, out=args.out, dry_run=args.dry_run, early_leads=args.early_leads,
               sleep=time.sleep)
    print(json.dumps({
        "n": len(rows),
        "crashed_70": sum(1 for r in rows if r.get("crashed_70")),
        "written": sum(1 for r in rows if r.get("written")),
        "dry_run": args.dry_run,
        "rows": rows,
    }, indent=2, default=str, ensure_ascii=False))


if __name__ == "__main__":
    main()
