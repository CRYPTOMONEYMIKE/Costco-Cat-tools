#!/usr/bin/env python3
"""Suggestion 5 (v13): early-caller scoring. PRIVATE, PAPER-ONLY. Keeps scoring every caller with the existing caller_timing classifier (unchanged, frozen `caller.early_min_pct`).
A caller is marked POSITIVE only after >= 10 EARLY calls (a post that came before a further >= +25% move). Below that they are `unproven` - never a positive signal.
Measurement of post timing vs price only; says nothing about motive, payment or honesty of anyone. Daily snapshot rows go to the append-only ledger `caller_early`."""
import sys
from common import *
from v13util import *
import caller_timing

LED = lambda: Ledger("caller_early")

def report(posts=None):
    need = v13cfg()["early_callers"]["min_early_calls_positive"]
    sc = caller_timing.score(posts if posts is not None else caller_timing.load_posts())
    rows = []
    for c in sc:
        pos = c["n_early"] >= need
        rows.append({"handle": c["handle"], "posts_scored": c["n"], "early_calls": c["n_early"], "late_calls": c["n_late"], "other": c["n"] - c["n_early"] - c["n_late"],
                     "median_pct_since_post": c["median_pct_since_post"], "status": "positive_early_caller" if pos else "unproven", "early_calls_still_needed": max(0, need - c["n_early"])})
    rows.sort(key=lambda r: (-r["early_calls"], -r["posts_scored"], r["handle"]))
    tot_posts = sum(r["posts_scored"] for r in rows); tot_early = sum(r["early_calls"] for r in rows)
    return {"min_early_calls_for_positive": need, "callers_scored": len(rows), "posts_scored": tot_posts, "early_calls_total": tot_early, "late_calls_total": sum(r["late_calls"] for r in rows),
            "callers_positive": sum(1 for r in rows if r["status"] == "positive_early_caller"), "callers_with_1plus_early": sum(1 for r in rows if r["early_calls"] >= 1),
            "max_early_calls_by_one_caller": max((r["early_calls"] for r in rows), default=0), "callers": rows}

def snapshot():
    r = report(); stamp = datetime.datetime.now(TZ).strftime("%Y-%m-%d")
    row = LED().append("snapshot", stamp, {k: v for k, v in r.items() if k != "callers"} | {"per_caller": [{k: c[k] for k in ("handle", "posts_scored", "early_calls", "late_calls", "status")} for c in r["callers"]]})
    return r

def md_section():
    r = report(); import scorecard as S
    rows = [[c["handle"], c["posts_scored"], c["early_calls"], c["late_calls"], c["status"], c["early_calls_still_needed"]] for c in r["callers"][:12]]
    return ("## 16. Early-caller scoring (v13)\n"
            f"Positive only after >= {r['min_early_calls_for_positive']} early calls. Callers scored {r['callers_scored']}, posts {r['posts_scored']}, early calls {r['early_calls_total']}, late calls {r['late_calls_total']}, callers marked positive {r['callers_positive']}. "
            "Timing vs price only; says nothing about anyone's motive.\n\n" + S.table(rows, ["Caller", "Posts", "Early", "Late", "Status", "Early calls still needed"]) + "\n")

if __name__ == "__main__":
    r = report(); print(json.dumps({k: v for k, v in r.items() if k != "callers"}, indent=1)); 
    for c in r["callers"][:10]: print(c)
    if len(sys.argv) > 1 and sys.argv[1] == "snapshot": snapshot(); print("snapshot appended")
