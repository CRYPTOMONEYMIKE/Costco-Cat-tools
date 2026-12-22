#!/usr/bin/env python3
"""Private 'promoted, then crashed' early-lead counter (Dec 1 rule K).

Mike approved Dec 1 2026, 11:18 AM Pacific ("Do all suggestions"):
test whether heavy promotion (10+ distinct accounts) 30-60 minutes ahead
predicts 70%+ drops, with a 6-hour follow-up, against same-scan tokens
that were not heavily promoted.

PRIVATE only. Never posts to Telegram or X. Append-only log:
research_work/promoted_then_crashed.jsonl.

Follow-up cadence mirrors creator_history_recheck.py:

  python3 promo_crash_counter.py sync --run-dir <dir>
  python3 promo_crash_counter.py due
  python3 promo_crash_counter.py run-due [--dry-run]
  python3 promo_crash_counter.py summary

`summary` prints promoted crashed/total vs comparison crashed/total and
notes that the test is inconclusive until 20 promoted cases have a 6h
observation.
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import crash_recheck as CR

PT = ZoneInfo("America/Dawson_Creek")
HERE = Path(__file__).resolve().parent
WORK = HERE / "research_work"
DEFAULT_LOG = WORK / "promoted_then_crashed.jsonl"
HEAVY_MIN_ACCOUNTS = CR.HEAVY_MIN_ACCOUNTS
CRASH_PCT = CR.CRASH_PCT
MIN_PROMOTED_CASES = 20
HORIZON_30_60 = "30_60"
HORIZON_6H = "6h"
EVENT_SCHEDULED = "scheduled"
EVENT_OBSERVATION = "observation"
# 30-60 min after burst start: due at +30 min, observe until +60 min is still ok.
DUE_30M = timedelta(minutes=30)
DUE_6H = timedelta(hours=6)


def now_pt(ts=None) -> datetime:
    return CR.now_pt(ts)


def iso_pt(ts=None) -> str:
    return CR.iso_pt(ts)


def format_pt(ts=None) -> str:
    return CR.format_pt(ts)


def load_events(path) -> list:
    return CR.load_jsonl(path)


def append_event(path, record):
    return CR.append_row(path, record)


def burst_times(token, year=None):
    """burst start/end from shortlist first_pt / last_pt (Pacific labels or ISO)."""
    start = token.get("first_pt") or token.get("burst_start_pt") or token.get("window_start")
    end = token.get("last_pt") or token.get("burst_end_pt") or token.get("window_end") or start
    def parse(v, year=None):
        if v is None:
            return None
        if isinstance(v, datetime):
            return now_pt(v)
        s = str(v).strip()
        # "Dec 1 2:27 AM PT" / "Dec 1 2:27 AM"
        s = s.replace(" Pacific", "").replace(" PT", "").strip()
        year = year or now_pt().year
        # Prepend the year so strptime is not year-ambiguous.
        for fmt in ("%Y %b %d %I:%M %p", "%Y %B %d %I:%M %p"):
            try:
                return datetime.strptime(f"{year} {s}", fmt).replace(tzinfo=PT)
            except ValueError:
                continue
        try:
            return now_pt(s)
        except (TypeError, ValueError):
            return None
    return parse(start), parse(end)


def schedule_id(mint, horizon, burst_start) -> str:
    return f"{mint}|promo_crash|{horizon}|{iso_pt(burst_start)}"


def scheduled_keys(events) -> set:
    return {
        (e.get("mint"), e.get("horizon"), e.get("burst_start_at"))
        for e in events
        if e.get("event") == EVENT_SCHEDULED and e.get("mint") and e.get("horizon")
    }


def observed_ids(events) -> set:
    return {e["schedule_id"] for e in events if e.get("event") == EVENT_OBSERVATION and e.get("schedule_id")}


def build_schedules(token, *, cohort, run_dir=None, now=None, burst_start=None, burst_end=None):
    """Two schedule rows (30-60 min and 6h) for one token. Returns a list."""
    now = now_pt(now)
    year = None
    if run_dir:
        day = Path(run_dir).parent.name
        if len(day) >= 4 and day[:4].isdigit():
            year = int(day[:4])
    start, end = burst_times(token, year=year)
    start = burst_start or start or now
    end = burst_end or end or start
    rows = []
    for horizon, delta in ((HORIZON_30_60, DUE_30M), (HORIZON_6H, DUE_6H)):
        due = start + delta
        rows.append({
            "event": EVENT_SCHEDULED,
            "schedule_id": schedule_id(token["mint"], horizon, start),
            "chain": "solana",
            "mint": token["mint"],
            "ticker": token.get("ticker"),
            "cohort": cohort,  # "promoted" or "comparison"
            "promoter_count": token.get("promoter_count") or 0,
            "horizon": horizon,
            "burst_start_at": iso_pt(start),
            "burst_end_at": iso_pt(end),
            "burst_start_pt": format_pt(start),
            "burst_end_pt": format_pt(end),
            "due_at": iso_pt(due),
            "timezone": "America/Dawson_Creek",
            "run_dir": str(run_dir) if run_dir else None,
            "logged_at": iso_pt(now),
            "posts_to_telegram": False,
            "private": True,
            "note": "PRIVATE promoted-then-crashed counter (Dec 1 rule K). Research log only.",
        })
    return rows


def sync_from_run(run_dir, log_path=None, *, now=None, early_leads=None,
                  min_accounts=HEAVY_MIN_ACCOUNTS, comparison_limit=10):
    """Schedule new promoted + same-scan comparison tokens from a run dir. Idempotent."""
    run_dir = Path(run_dir)
    log_path = Path(log_path or DEFAULT_LOG)
    now = now_pt(now)
    rows = CR.shortlist_from_run(run_dir)
    early_rows = CR.early_lead_latest(early_leads)
    early = CR.early_lead_promo(early_leads)
    promoted = CR.heavily_promoted(rows, early, min_accounts=min_accounts, early_rows=early_rows)
    promo_mints = {t["mint"] for t in promoted}
    comparison = [r for r in rows if r.get("mint") and r["mint"] not in promo_mints]
    # Prefer lower promoter counts as the non-promoted comparison set.
    comparison.sort(key=lambda r: (int(r.get("promoter_count") or 0), r["mint"]))
    if comparison_limit is not None:
        comparison = comparison[: int(comparison_limit)]
    events = load_events(log_path)
    existing = scheduled_keys(events)
    added = []
    for cohort, tokens in (("promoted", promoted), ("comparison", comparison)):
        for tok in tokens:
            for rec in build_schedules(tok, cohort=cohort, run_dir=run_dir, now=now):
                key = (rec["mint"], rec["horizon"], rec["burst_start_at"])
                if key in existing:
                    continue
                append_event(log_path, rec)
                existing.add(key)
                added.append(rec)
    return added


def due(path=None, now=None) -> list:
    now = now_pt(now)
    events = load_events(path or DEFAULT_LOG)
    done = observed_ids(events)
    out, seen = [], set()
    for e in events:
        if e.get("event") != EVENT_SCHEDULED:
            continue
        sid = e.get("schedule_id")
        if not sid or sid in done or sid in seen:
            continue
        due_at = e.get("due_at")
        if not due_at or now_pt(due_at) > now:
            continue
        seen.add(sid)
        out.append(dict(e, due=True, as_of=iso_pt(now)))
    return out


def build_observation(schedule, row, *, now=None, fetch_status=None):
    now = now_pt(now)
    due_at = now_pt(schedule["due_at"])
    latency_s = (now - due_at).total_seconds()
    crashed = bool(row.get("crashed_70")) if row else False
    return {
        "event": EVENT_OBSERVATION,
        "schedule_id": schedule["schedule_id"],
        "chain": schedule.get("chain") or "solana",
        "mint": schedule["mint"],
        "ticker": schedule.get("ticker") or (row or {}).get("ticker"),
        "cohort": schedule.get("cohort"),
        "promoter_count": schedule.get("promoter_count"),
        "horizon": schedule.get("horizon"),
        "burst_start_at": schedule.get("burst_start_at"),
        "burst_end_at": schedule.get("burst_end_at"),
        "burst_start_pt": schedule.get("burst_start_pt"),
        "burst_end_pt": schedule.get("burst_end_pt"),
        "due_at": schedule.get("due_at"),
        "observed_at": iso_pt(now),
        "logged_at": iso_pt(now),
        "timezone": "America/Dawson_Creek",
        "observation_latency_seconds": latency_s,
        "prev_high_usd": (row or {}).get("prev_high_usd"),
        "current_usd": (row or {}).get("current_usd"),
        "low_usd": (row or {}).get("low_usd"),
        "drop_pct": (row or {}).get("drop_pct"),
        "crashed_70": crashed,
        "sources": (row or {}).get("sources"),
        "pool": (row or {}).get("pool"),
        "fetch_status": fetch_status or (row or {}).get("fetch_status"),
        "posts_to_telegram": False,
        "private": True,
        "note": "PRIVATE promoted-then-crashed observation (Dec 1 rule K). Not a post.",
    }


def record_observation(path, schedule, row, **kwargs):
    events = load_events(path)
    if schedule["schedule_id"] in observed_ids(events):
        return None, False
    rec = build_observation(schedule, row, **kwargs)
    append_event(path, rec)
    return rec, True


def run_due(path=None, *, now=None, fetch=None, dry_run=False, sleep=None, highs=None):
    """Fetch DexScreener + GeckoTerminal for each due item and append observations."""
    path = Path(path or DEFAULT_LOG)
    now = now_pt(now)
    due_rows = due(path, now=now)
    results = []
    for i, sched in enumerate(due_rows):
        dx, gt, st, detail = CR.fetch_pair_and_candles(
            sched["mint"], highs=highs or {}, fetch=fetch, sleep=sleep,
        )
        token = {"mint": sched["mint"], "ticker": sched.get("ticker"),
                 "promoter_count": sched.get("promoter_count")}
        row = CR.build_row(token, dx, gt, highs=highs or {}, now=now,
                           prev_run_dir=sched.get("run_dir"),
                           fetch_status=detail if st != "ok" else "ok")
        # Prefer the scheduled burst window's price path already in row; crashed_70 is from high->current.
        if dry_run:
            rec = build_observation(sched, row, now=now, fetch_status=row.get("fetch_status"))
            rec = dict(rec, written=False, note="dry_run; not written")
            results.append((rec, False))
        else:
            rec, written = record_observation(path, sched, row, now=now,
                                              fetch_status=row.get("fetch_status"))
            results.append((rec, written))
        if sleep and i < len(due_rows) - 1:
            sleep(1.0)
    return results


def _completed_cases(events, horizon):
    """Unique (mint, burst_start_at, cohort) that have an observation on this horizon."""
    out = []
    for e in events:
        if e.get("event") != EVENT_OBSERVATION or e.get("horizon") != horizon:
            continue
        out.append(e)
    return out


def summary(path=None, *, horizon=HORIZON_6H) -> dict:
    """Promoted crashed/total vs comparison crashed/total. Inconclusive until 20 promoted cases."""
    events = load_events(path or DEFAULT_LOG)
    rows = _completed_cases(events, horizon)
    def stats(cohort):
        xs = [r for r in rows if r.get("cohort") == cohort]
        # One row per mint+burst
        seen, uniq = set(), []
        for r in xs:
            k = (r.get("mint"), r.get("burst_start_at"))
            if k in seen:
                continue
            seen.add(k)
            uniq.append(r)
        n = len(uniq)
        c = sum(1 for r in uniq if r.get("crashed_70"))
        return {"crashed": c, "total": n, "rate": (c / n if n else None)}

    promo = stats("promoted")
    cmp_ = stats("comparison")
    n_promo = promo["total"]
    inconclusive = n_promo < MIN_PROMOTED_CASES
    note = (
        f"inconclusive until {MIN_PROMOTED_CASES} promoted cases"
        if inconclusive else
        f"{n_promo} promoted cases observed at {horizon}"
    )
    return {
        "horizon": horizon,
        "promoted": promo,
        "comparison": cmp_,
        "promoted_crashed_over_total": f"{promo['crashed']}/{promo['total']}",
        "comparison_crashed_over_total": f"{cmp_['crashed']}/{cmp_['total']}",
        "inconclusive": inconclusive,
        "min_promoted_cases": MIN_PROMOTED_CASES,
        "note": note,
        "private": True,
    }


def format_summary(s) -> str:
    return (
        f"promoted {s['promoted_crashed_over_total']} crashed 70%+ at {s['horizon']} "
        f"vs comparison {s['comparison_crashed_over_total']}. {s['note']}."
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--log", default=str(DEFAULT_LOG))
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sync", help="Schedule new promoted + comparison tokens from a run dir")
    s.add_argument("--run-dir", required=True)
    s.add_argument("--early-leads", default=str(CR.EARLY_LEADS))
    sub.add_parser("due", help="List due follow-ups; no network or writes")
    r = sub.add_parser("run-due", help="Fetch public APIs and append due observations (GET only)")
    r.add_argument("--dry-run", action="store_true")
    u = sub.add_parser("summary", help="Print promoted vs comparison crash rates (private)")
    u.add_argument("--horizon", default=HORIZON_6H, choices=[HORIZON_30_60, HORIZON_6H])
    args = ap.parse_args()
    if args.cmd == "sync":
        added = sync_from_run(args.run_dir, args.log, early_leads=args.early_leads)
        print(json.dumps({
            "added": len(added),
            "promoted": sum(1 for r in added if r["cohort"] == "promoted"),
            "comparison": sum(1 for r in added if r["cohort"] == "comparison"),
            "schedule_ids": [r["schedule_id"] for r in added],
        }, indent=2))
        return
    if args.cmd == "due":
        print(json.dumps(due(args.log), indent=2, default=str))
        return
    if args.cmd == "run-due":
        rows = run_due(args.log, dry_run=args.dry_run, sleep=time.sleep)
        print(json.dumps([{"written": w, "record": r} for r, w in rows], indent=2, default=str))
        return
    s = summary(args.log, horizon=args.horizon)
    print(format_summary(s))
    print(json.dumps(s, indent=2))


if __name__ == "__main__":
    main()
