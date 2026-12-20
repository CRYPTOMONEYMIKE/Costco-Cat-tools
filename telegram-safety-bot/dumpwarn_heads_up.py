#!/usr/bin/env python3
"""Dump-warning / dev-sell heads-up candidates for the Red Flags pipeline.

When a top-holder dump warning or a dev-sell warning fires on a coin people
are already talking about, write a factual heads-up candidate that the Red
Flags run reads (research_work/dumpwarn_heads_up_candidates.jsonl).

Nothing is posted by this helper. The Red Flags routine (rule H in the
addendum) publishes to the Costco Cat Telegram group (no handles) and to
X @early4lph4, following existing Red Flags rules.

Dec 1 2026 rule G (Mike: "Do all suggestions"): wording and snapshot-age
checks go through dump_warning.py (120-min max age; "balance fell", never
"sold"/"dumped"). This module does not keep a second age limit.

Dec 1 2026 rule M (Mike: "Add all suggestions"): dumpwarn_auto_hold.py
auto-holds a candidate (private, logged) when pool liquidity is under
$1,000 or the token has no ticker/symbol. Auto-held rows are never
"ready".

Mike approved Nov 29 2026, 11:23 PM Pacific ('Do all').
"""
from __future__ import annotations
import json, datetime, zoneinfo
from pathlib import Path

import dump_warning as DW
import dumpwarn_auto_hold as DAH

HERE = Path(__file__).resolve().parent
WORK = HERE / "research_work"
CANDIDATES_PATH = WORK / "dumpwarn_heads_up_candidates.jsonl"
POSTED_PATH = WORK / "dumpwarn_heads_up_posted.jsonl"
RUGWARN_LEDGER = HERE / "prepump_system" / "ledgers" / "rugwarn.jsonl"
TZ = zoneinfo.ZoneInfo("America/Dawson_Creek")

SIGNALS = {
    "topholder_dump_rpc", "topholder_dump_rc",
    "dev_sell_rpc", "dev_sell_rc",
}
TOPHOLDER_SIGNALS = {"topholder_dump_rpc", "topholder_dump_rc"}
DEV_SIGNALS = {"dev_sell_rpc", "dev_sell_rc"}
NFA = "NFA. Based on info at the time of this scan, which can change fast. Not an accusation, just a heads-up. DYOR."
SLEEP_START_H, SLEEP_END_H = 23, 8
DEDUPE_H = 24
MAX_READY_PER_RUN = 6
X_LIMIT = 280

def now_pt(ts=None):
    if ts is None:
        return datetime.datetime.now(TZ)
    if isinstance(ts, datetime.datetime):
        return ts.astimezone(TZ) if ts.tzinfo else ts.replace(tzinfo=TZ)
    return datetime.datetime.fromtimestamp(float(ts), TZ)

def in_sleep_window(now=None) -> bool:
    """True from 11:00 PM PT inclusive through 8:00 AM PT exclusive."""
    n = now_pt(now)
    return n.hour >= SLEEP_START_H or n.hour < SLEEP_END_H

def next_morning_iso(now=None) -> str:
    n = now_pt(now)
    day = n.date() if n.hour < SLEEP_END_H else (n + datetime.timedelta(days=1)).date()
    return datetime.datetime(day.year, day.month, day.day, SLEEP_END_H, 0, 0, tzinfo=TZ).isoformat()

def short_ca(mint: str) -> str:
    mint = (mint or "").strip()
    if len(mint) <= 10:
        return mint
    return mint[:6] + "…" + mint[-4:]

def x_char_len(text: str) -> int:
    """Reuse research_publish's counter when available; otherwise codepoint length."""
    try:
        import research_publish as RP
        return RP.x_char_len(text)
    except Exception:
        return len(text or "")

def passes_280(text: str) -> bool:
    return x_char_len(text) <= X_LIMIT

def minutes_window(facts: dict, t_warn_unix=None, now=None) -> int | None:
    if not facts: return None
    for k in ("refresh_gap_min", "minutes_since_ref", "window_min"):
        v = facts.get(k)
        if v is not None:
            try: return int(round(float(v)))
            except (TypeError, ValueError): pass
    return None

def sold_pct(facts: dict) -> float | None:
    if not facts: return None
    for k in ("change_pct", "top10_rel_change_pct", "amount_change_pct"):
        v = facts.get(k)
        if v is None: continue
        try:
            return abs(float(v))
        except (TypeError, ValueError):
            continue
    sellers = facts.get("wallets_reducing") or []
    pcts = []
    for s in sellers:
        for k in ("change_pct", "amount_change_pct"):
            if s.get(k) is not None:
                try: pcts.append(abs(float(s[k])))
                except (TypeError, ValueError): pass
    return max(pcts) if pcts else None

def wording(warning: dict, *, channel="x") -> str:
    """Factual heads-up. Never a price prediction. No handles. Truncated CA. NFA on X.

    Top-holder dump wording goes through dump_warning.wording_balance_fell
    (Dec 1 rule G): "one top wallet's balance fell X%", never "sold"/"dumped".
    """
    d = warning or {}
    facts = d.get("facts") or {}
    signal = d.get("signal") or ""
    mint = d.get("mint") or ""
    sym = d.get("symbol") or d.get("name") or short_ca(mint)
    t = now_pt(d.get("t_warn_unix"))
    t_label = t.strftime("%-I:%M %p") + " Pacific"
    pct = sold_pct(facts)
    mins = minutes_window(facts)
    pct_s = f"{pct:.0f}%" if pct is not None else "a large share of their tokens"
    window = f" in the last {mins} minutes" if mins is not None and mins > 0 else ""
    if signal in DEV_SIGNALS:
        lead = f"The creator wallet's token balance on {sym} fell {pct_s}{window}"
    else:
        lead = DW.wording_balance_fell(
            pct, n_wallets=DW.n_wallets_from_facts(facts),
            symbol=sym, window=window,
        )
    source = "live wallet balance check" if signal.endswith("_rpc") else "holder snapshot refresh"
    body = f"{lead} ({source} at {t_label}). CA {short_ca(mint)}."
    if channel == "x":
        text = body + "\n\n" + NFA
        if not passes_280(text):
            # drop the source clause if needed
            text = f"{lead} (at {t_label}). CA {short_ca(mint)}.\n\n{NFA}"
        if not passes_280(text):
            text = f"{lead}. CA {short_ca(mint)}.\n\n{NFA}"
        return text
    # Telegram: no handles, same facts, NFA still included, no character cap
    return body + "\n\n" + NFA

# ----- "being talked about"
def _mints_from_jsonl(path, keys=("mint",)):
    out = set()
    if not path or not Path(path).exists():
        return out
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line: continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            d = r.get("data") if isinstance(r, dict) and "data" in r else r
            if not isinstance(d, dict): continue
            for k in keys:
                v = d.get(k)
                if v: out.add(str(v))
    return out

def _mints_from_json(path, keys=("mint",)):
    out = set()
    p = Path(path) if path else None
    if not p or not p.exists(): return out
    try:
        obj = json.loads(p.read_text())
    except Exception:
        return out
    stack = [obj]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            for k in keys:
                v = cur.get(k)
                if v and k in cur: out.add(str(v))
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)
    return out

def talked_about_mints(*, extra=None, paths=None) -> set:
    """Coins already in Red Flags / caller watchlists, posted by a tracked caller, or in our collectors."""
    paths = paths or {}
    mints = set(extra or [])
    mints |= _mints_from_json(paths.get("redflags_posted") or WORK / "redflags_posted.json")
    mints |= _mints_from_jsonl(paths.get("redflags_queue") or WORK / "redflags_queue.jsonl")
    mints |= _mints_from_jsonl(paths.get("x_redflag_posts") or WORK / "x_redflag_posts.jsonl")
    mints |= _mints_from_jsonl(paths.get("cvr_events") or HERE / "observations" / "caller_vs_random" / "events.jsonl")
    watch = paths.get("watchlist") or HERE / "prepump_system" / "data" / "watchlist.json"
    if Path(watch).exists():
        try:
            wl = json.loads(Path(watch).read_text())
            for e in wl if isinstance(wl, list) else []:
                if isinstance(e, dict) and e.get("mint"):
                    mints.add(str(e["mint"]))
        except Exception:
            pass
    # prepump flags / late-party (collector watch)
    mints |= _mints_from_jsonl(paths.get("prepump_flags") or HERE / "prepump_system" / "ledgers" / "prepump_watch.jsonl")
    return {m for m in mints if m}

def load_recent_warnings(path=None, *, since_unix=None, rows=None):
    if rows is not None:
        out = []
        for d in rows:
            if (d or {}).get("signal") in SIGNALS:
                if since_unix is None or (d.get("t_warn_unix") or 0) >= since_unix:
                    out.append(d)
        return out
    path = Path(path or RUGWARN_LEDGER)
    out = []
    if not path.exists(): return out
    with open(path) as f:
        for line in f:
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("type") != "warning": continue
            d = r.get("data") or {}
            if d.get("signal") not in SIGNALS: continue
            if since_unix is not None and (d.get("t_warn_unix") or 0) < since_unix:
                continue
            out.append(d)
    return out

def _posted_mints_since(posted_rows, since_unix):
    seen = set()
    for r in posted_rows or []:
        d = r.get("data") if "data" in r and isinstance(r.get("data"), dict) else r
        t = d.get("t_warn_unix") or d.get("posted_unix") or d.get("ts_unix")
        mint = d.get("mint")
        if mint and (t is None or t >= since_unix):
            seen.add(str(mint))
    return seen

def load_jsonl(path):
    rows = []
    p = Path(path) if path else None
    if not p or not p.exists(): return rows
    with open(p) as f:
        for line in f:
            line = line.strip()
            if not line: continue
            try: rows.append(json.loads(line))
            except Exception: pass
    return rows

def warning_is_actionable(warning, *, now=None) -> dict:
    """Run dump_warning.check on a rugwarn row. ok=False means skip (stale or non-drop)."""
    facts = (warning or {}).get("facts") or {}
    snap = DW.snapshot_time_from_warning(warning, now=now)
    post = now_pt(now)
    before = after = None
    for row in (facts.get("wallets_reducing") or [facts]):
        if not isinstance(row, dict):
            continue
        if before is None and row.get("before") is not None:
            before = row.get("before")
        if after is None and row.get("after") is not None:
            after = row.get("after")
    return DW.check(
        snap, post,
        before_balance=before, after_balance=after,
        drop_pct=sold_pct(facts),
        n_wallets=DW.n_wallets_from_facts(facts),
    )


def build_candidates(warnings, talked, *, now=None, posted_rows=None, max_ready=MAX_READY_PER_RUN, pool_by_mint=None):
    """Pure. Returns a list of candidate dicts, newest first, capped ready-to-post."""
    now_dt = now_pt(now)
    now_u = now_dt.timestamp()
    asleep = in_sleep_window(now_dt)
    hold_until = next_morning_iso(now_dt) if asleep else None
    since = now_u - DEDUPE_H * 3600
    already = _posted_mints_since(posted_rows, since)
    # also dedupe against candidates already emitted in the last 24h (passed in posted_rows)
    ready_n = 0
    out = []
    # newest first
    warns = sorted(warnings, key=lambda d: d.get("t_warn_unix") or 0, reverse=True)
    seen_mint = set()
    for d in warns:
        mint = d.get("mint")
        if not mint or mint not in talked: continue
        if mint in seen_mint or mint in already: continue
        tw = d.get("t_warn_unix") or 0
        if tw < since: continue
        # Dec 1 rule G: skip snapshots older than 120 min, and non-drops.
        verdict = warning_is_actionable(d, now=now_dt)
        if not verdict["ok"]:
            continue
        seen_mint.add(mint)
        x_text = wording(d, channel="x")
        tg_text = wording(d, channel="telegram")
        cand = {
            "kind": "dumpwarn_heads_up",
            "mint": mint,
            "short_ca": short_ca(mint),
            "symbol": d.get("symbol") or d.get("name"),
            "signal": d.get("signal"),
            "t_warn": d.get("t_warn") or now_pt(tw).isoformat(),
            "t_warn_unix": tw,
            "facts": d.get("facts") or {},
            "talked_about": True,
            "x_text": x_text,
            "telegram_text": tg_text,
            "x_chars": x_char_len(x_text),
            "passes_280": passes_280(x_text),
            "priority": "after_red_flags",
            "paper_only_source": True,
            "no_handles": True,
            "nfa": True,
        }
        if not cand["passes_280"]:
            cand["status"] = "blocked_over_280"
        elif asleep:
            cand["status"] = "hold_until_morning"
            cand["hold_until"] = hold_until
        elif ready_n >= max_ready:
            cand["status"] = "queued_over_cap"
        else:
            cand["status"] = "ready"
            ready_n += 1
        # Dec 1 rule M: auto-hold when liquidity is under $1,000 or there is no ticker.
        pool = (pool_by_mint or {}).get(mint) if pool_by_mint else None
        verdict = DAH.should_hold(warning=d, candidate=cand, pool=pool)
        if verdict["hold"]:
            if cand.get("status") == "ready":
                ready_n -= 1
            DAH.apply_to_candidate(cand, verdict)
        out.append(cand)
    return out

def write_candidates(cands, path=None):
    path = Path(path or CANDIDATES_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        for c in cands:
            f.write(json.dumps(c) + "\n")
    return path

def run(now=None, *, paths=None):
    now_dt = now_pt(now)
    since = now_dt.timestamp() - DEDUPE_H * 3600
    paths = paths or {}
    warnings = load_recent_warnings(paths.get("rugwarn"), since_unix=since)
    talked = talked_about_mints(paths=paths)
    posted = load_jsonl(paths.get("posted") or POSTED_PATH)
    # also treat already-public Red Flags in the last 24h as dedupe
    posted += load_jsonl(paths.get("x_redflag_posts") or WORK / "x_redflag_posts.jsonl")
    cands = build_candidates(
        warnings, talked, now=now_dt, posted_rows=posted,
        pool_by_mint=paths.get("pool_by_mint"),
    )
    path = write_candidates(cands, paths.get("out") or CANDIDATES_PATH)
    n_auto = DAH.log_holds(cands, path=paths.get("auto_hold_log"))
    return {"candidates": len(cands),
            "ready": sum(1 for c in cands if c["status"] == "ready"),
            "held": sum(1 for c in cands if c["status"] == "hold_until_morning"),
            "auto_hold": sum(1 for c in cands if c.get("status") == "auto_hold"),
            "auto_hold_logged": n_auto,
            "path": str(path),
            "sleep": in_sleep_window(now_dt)}

if __name__ == "__main__":
    info = run()
    print(json.dumps({k: v for k, v in info.items()}, indent=2))
