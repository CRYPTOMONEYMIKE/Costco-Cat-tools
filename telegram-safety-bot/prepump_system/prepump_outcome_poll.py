#!/usr/bin/env python3
"""PAPER-ONLY plumbing (Dec 20 2026, Mike approved "Apply all" on the weekly paper scorecard suggestions).

Why: prepump_watch 6h/24h outcomes need dense price samples (coverage_ok: >= 8 points within 6h, >= 29 within 24h,
last point near the window end). The general price poller (collector.poll_watch) only runs inside the main collector
tick, which is blocked 20-40 min at a time by dumpwatch, and shares its queue with ~1,900 active late_party coins.
Result: median gap between samples for prepump flags/controls ~59 min, so in the week Dec 14-20 every flag outcome
failed coverage_ok. Outcome rows are written once (append-only) and never rescored.

What: every watchdog pass (~5 min) price-check the prepump_watch flags and their matched controls (sources
'prepump_watch' and 'research_universe') whose paper entry (t0 = added_ts) is within the last 25 h and whose newest
price row is older than MIN_GAP_MIN. Writes ordinary rows to the prices table through collector.poll_watch (same
DexScreener read, same schema). Does not change next_poll, the watch list, any rule, threshold or config, and never
posts or trades. Own flock, so overlapping runs are skipped.

Usage: prepump_outcome_poll.py tick | list
"""
import sys, fcntl, json
from common import *
import collector

WINDOW_H = 25          # covers the 24h horizon plus the 15-min scoring delay
MIN_GAP_MIN = 8        # skip coins already sampled in the last 8 min (by the collector poller or a previous run)
SOURCES = ("prepump_watch", "research_universe")


def due_mints(t=None):
    """Mints due for a price sample, stalest first (never-sampled first), so the 40-coin cap / 90 s timeout
    always serves the coins that have waited longest. Dec 20 2026 (Kepler #2 review, low note): one GROUP BY
    query instead of one prices lookup per watch row."""
    t = t or now()
    rows = db().execute(
        "SELECT w.mint AS mint, MAX(p.ts) AS last_ts FROM watch w LEFT JOIN prices p ON p.mint = w.mint "
        "WHERE w.source IN (?,?) AND w.added_ts >= ? GROUP BY w.mint",
        (*SOURCES, t - WINDOW_H * 3600)).fetchall()
    due = [(r["last_ts"], r["mint"]) for r in rows
           if r["last_ts"] is None or t - r["last_ts"] >= MIN_GAP_MIN * 60]
    due.sort(key=lambda x: (x[0] is not None, x[0] if x[0] is not None else 0, x[1]))
    return list(dict.fromkeys(m for _l, m in due))


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "tick"
    if cmd == "list":
        m = due_mints(); print(json.dumps({"due": len(m), "mints": m})); return 0
    lk = open(P.data / ".prepump_outcome_poll.lock", "a")
    try:
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("another prepump_outcome_poll is running"); return 0
    try:
        mints = due_mints()
        n = collector.poll_watch(collector.CFG, 40, only_mints=mints) if mints else 0
        meta_set("prepump_outcome_poll_last_run", now())
        meta_set("prepump_outcome_poll_last_result", json.dumps({"due": len(mints), "polled": n}))
        print(f"{iso()} prepump_outcome_poll due={len(mints)} polled={n}")
    finally:
        fcntl.flock(lk, fcntl.LOCK_UN); lk.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
