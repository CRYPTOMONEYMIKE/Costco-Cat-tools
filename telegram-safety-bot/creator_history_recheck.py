#!/usr/bin/env python3
"""6-hour re-check for Red Flags that rest only on a creator-history label.

Added Nov 11, 2026, after WOOHAO was held as a private Red Flag on the
RugCheck creator-history label around 8:15 AM Pacific and later showed an
unverified ~$13M FDV on DexScreener.

Runs inside the existing research / follow-up flow. No new routine. Never
posts to Telegram, never connects a wallet, never overwrites history.

Schedule: 6 hours after the flag. Due items are listed and (when fetched)
appended to an append-only JSONL log: price, market cap, liquidity, volume.
All timestamps are Pacific / Vancouver time (America/Dawson_Creek), never UTC.
"""
from __future__ import annotations

import argparse
import json
import re
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Dawson_Creek")
HERE = Path(__file__).resolve().parent
DEFAULT_LOG = HERE / "observations" / "creator_history_rechecks.jsonl"
DEFAULT_CLASSIFICATIONS = HERE / "observations" / "classifications.jsonl"
RECHECK_HOURS = 6
EVENT_SCHEDULED = "scheduled"
EVENT_OBSERVATION = "observation"

# RugCheck / our notes wording for this label
_CREATOR_HISTORY = re.compile(
    r"(?i)creator history of rugged tokens"
    r"|creator has a history of rugging"
    r"|creator-history"
    r"|creator history"
)
_BOILERPLATE = re.compile(r"(?i)^(reviewer:|private triage)")
# Other independent reasons that mean the flag does not rest only on the label
_OTHER_REASON = re.compile(
    r"(?i)low liquidity|liquidity_display_mismatch|liquidity_unverified"
    r"|mint authority|freeze authority|lp unlocked|single holder|top 10"
    r"|insider|identical holdings|trade imbalance|claimed market cap"
    r"|claimed_mcap|hard_block|honeypot|cannot sell"
)
# review_notes that add a second, independent basis for the flag
_OTHER_NOTES = re.compile(
    r"(?i)on my call|coordinat|claimed \$|claimed market"
    r"|price down|down ~?\d|dump|mismatch|mint authority|freeze authority"
    r"|low-liquidity|low liquidity|fake market"
)
_LABEL_ONLY_NOTE = re.compile(
    r"(?i)weak evidence beyond the label"
    r"|creator-history label only"
    r"|only (?:a |the )?(?:rugcheck )?creator-history"
    r"|private red flag only \(creator-history"
)


def now_pt(now=None) -> datetime:
    if now is None:
        return datetime.now(PT)
    if isinstance(now, (int, float)):
        return datetime.fromtimestamp(now, PT)
    if isinstance(now, str):
        d = datetime.fromisoformat(now.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=PT)
        return d.astimezone(PT)
    if now.tzinfo is None:
        return now.replace(tzinfo=PT)
    return now.astimezone(PT)


def iso_pt(now=None) -> str:
    return now_pt(now).isoformat(timespec="seconds")


def _reasons(decision):
    out = []
    for r in decision.get("reasons") or []:
        s = str(r).strip()
        if not s or _BOILERPLATE.search(s):
            continue
        out.append(s)
    return out


def is_creator_history_only(decision) -> bool:
    """True when a red_flags row rests only on a creator-history label."""
    if not isinstance(decision, dict):
        return False
    if decision.get("section") != "red_flags":
        return False
    reasons = _reasons(decision)
    if not reasons:
        return False
    if not all(_CREATOR_HISTORY.search(r) for r in reasons):
        return False
    if any(_OTHER_REASON.search(r) for r in reasons):
        return False
    notes = " ".join(
        x for x in (
            decision.get("review_notes") or "",
            decision.get("private_note") or "",
        ) if x
    ).strip()
    if not notes:
        return True
    if _LABEL_ONLY_NOTE.search(notes):
        return True
    if _OTHER_NOTES.search(notes):
        return False
    return True


def schedule_id(mint, flagged_at) -> str:
    return f"{mint}|creator_history|{iso_pt(flagged_at)}"


def build_schedule(decision, *, flagged_at=None, now=None, note=None):
    if not is_creator_history_only(decision):
        return None
    flagged = now_pt(flagged_at or decision.get("decided_at") or now)
    due = flagged + timedelta(hours=RECHECK_HOURS)
    return {
        "event": EVENT_SCHEDULED,
        "schedule_id": schedule_id(decision.get("mint"), flagged),
        "chain": decision.get("chain") or "solana",
        "mint": decision["mint"],
        "symbol": decision.get("symbol"),
        "batch": decision.get("batch"),
        "flagged_at": iso_pt(flagged),
        "due_at": iso_pt(due),
        "recheck_hours": RECHECK_HOURS,
        "timezone": "America/Dawson_Creek",
        "timezone_label": "Vancouver time",
        "reasons": _reasons(decision),
        "section": "red_flags",
        "logged_at": iso_pt(now),
        "note": note or "6-hour re-check for a Red Flag that rests only on a creator-history label. Research log only; not a Telegram post.",
        "posts_to_telegram": False,
    }


def append_event(path, record):
    """Append one JSONL event. Never overwrites, never deletes."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    return record


def load_events(path):
    path = Path(path)
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def scheduled_ids(events):
    return {e["schedule_id"] for e in events if e.get("event") == EVENT_SCHEDULED and e.get("schedule_id")}


def already_scheduled_same_day(events, mint, flagged_at):
    """Same mint already scheduled on this Pacific calendar day (avoids a second 8:25 row after an 8:15 backfill)."""
    day = now_pt(flagged_at).date()
    for e in events:
        if e.get("event") != EVENT_SCHEDULED or e.get("mint") != mint or not e.get("flagged_at"):
            continue
        try:
            if now_pt(e["flagged_at"]).date() == day:
                return True
        except (TypeError, ValueError):
            continue
    return False


def observed_ids(events):
    return {e["schedule_id"] for e in events if e.get("event") == EVENT_OBSERVATION and e.get("schedule_id")}


def due(path, now=None):
    """Scheduled re-checks whose due time has arrived and that have no observation yet."""
    now = now_pt(now)
    events = load_events(path)
    done = observed_ids(events)
    out = []
    seen = set()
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


def sync_from_classifications(classifications_path, log_path, *, now=None):
    """Append a schedule row for any new creator-history-only red flag. Idempotent."""
    now = now_pt(now)
    path = Path(classifications_path)
    if not path.exists():
        return []
    events = load_events(log_path)
    existing = scheduled_ids(events)
    added = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        rec = build_schedule(d, now=now)
        if not rec or rec["schedule_id"] in existing:
            continue
        if already_scheduled_same_day(events, rec["mint"], rec["flagged_at"]):
            continue
        append_event(log_path, rec)
        existing.add(rec["schedule_id"])
        events.append(rec)
        added.append(rec)
    return added


def market_from_dex(mint, response):
    """Pull price, market cap, liquidity and volume from a DexScreener tokens/v1 payload.

    Accepts either an observe.get_json() response or a raw list of pairs.
    """
    if isinstance(response, dict) and "data" in response:
        pairs = response.get("data")
        retrieved = response.get("retrieved_at")
        source = response.get("url") or "https://api.dexscreener.com/tokens/v1/solana/" + mint
    else:
        pairs, retrieved, source = response, None, "dexscreener.com tokens/v1"
    if not isinstance(pairs, list):
        return {
            "state": "source_unavailable",
            "mint": mint,
            "price_usd": None,
            "market_cap_usd": None,
            "fdv_usd": None,
            "liquidity_usd": None,
            "volume": None,
            "source": source,
            "retrieved_at": iso_pt(retrieved) if retrieved else None,
        }
    valid = [
        p for p in pairs
        if isinstance(p, dict)
        and p.get("chainId") == "solana"
        and (p.get("baseToken") or {}).get("address") == mint
        and p.get("pairAddress")
    ]
    if not valid:
        return {
            "state": "no_matching_pair_observed",
            "mint": mint,
            "price_usd": None,
            "market_cap_usd": None,
            "fdv_usd": None,
            "liquidity_usd": None,
            "volume": None,
            "source": source,
            "retrieved_at": iso_pt(retrieved) if retrieved else None,
        }
    def liq(p):
        try:
            return float((p.get("liquidity") or {}).get("usd") or 0)
        except (TypeError, ValueError):
            return 0.0
    valid.sort(key=lambda p: (-liq(p), p["pairAddress"]))
    p = valid[0]
    def num(v):
        try:
            n = float(v)
            return n if n >= 0 and n == n else None
        except (TypeError, ValueError):
            return None
    return {
        "state": "observed",
        "mint": mint,
        "pool": p.get("pairAddress"),
        "price_usd": num(p.get("priceUsd")),
        "market_cap_usd": num(p.get("marketCap")),
        "fdv_usd": num(p.get("fdv")),
        "liquidity_usd": num((p.get("liquidity") or {}).get("usd")),
        "volume": p.get("volume"),
        "source": source,
        "retrieved_at": iso_pt(retrieved) if retrieved else None,
        "limitations": [
            "Pool liquidity is not executable exit depth",
            "Price is not realizable return",
            "Provider as-of timestamp unknown",
        ],
    }


def build_observation(schedule, market, *, observed_at=None, now=None, unverified=False,
                      note=None, extra=None, fetch_status=None):
    flagged = now_pt(schedule["flagged_at"])
    observed = now_pt(observed_at or now)
    due_at = now_pt(schedule["due_at"])
    latency_s = (observed - due_at).total_seconds()
    rec = {
        "event": EVENT_OBSERVATION,
        "schedule_id": schedule["schedule_id"],
        "chain": schedule.get("chain") or "solana",
        "mint": schedule["mint"],
        "symbol": schedule.get("symbol"),
        "batch": schedule.get("batch"),
        "flagged_at": schedule["flagged_at"],
        "due_at": schedule["due_at"],
        "observed_at": iso_pt(observed),
        "logged_at": iso_pt(now),
        "timezone": "America/Dawson_Creek",
        "timezone_label": "Vancouver time",
        "observation_latency_seconds": latency_s,
        "late_beyond_cadence": latency_s > RECHECK_HOURS * 3600,
        "unverified": bool(unverified),
        "price_usd": (market or {}).get("price_usd"),
        "market_cap_usd": (market or {}).get("market_cap_usd"),
        "fdv_usd": (market or {}).get("fdv_usd"),
        "liquidity_usd": (market or {}).get("liquidity_usd"),
        "volume": (market or {}).get("volume"),
        "market_state": (market or {}).get("state"),
        "source": (market or {}).get("source"),
        "pool": (market or {}).get("pool"),
        "fetch_status": fetch_status,
        "posts_to_telegram": False,
        "note": note or "6-hour re-check observation. Research log only; not a Telegram post, not a return claim.",
    }
    if extra:
        rec["extra"] = extra
    return rec


def record_observation(path, schedule, market, **kwargs):
    """Append an observation if this schedule_id does not already have one. Idempotent."""
    events = load_events(path)
    if schedule["schedule_id"] in observed_ids(events):
        return None, False
    rec = build_observation(schedule, market, **kwargs)
    append_event(path, rec)
    return rec, True


def run_due(path, *, now=None, fetch=None, dry_run=False):
    """Fetch DexScreener for each due re-check and append observations. GET only.

    fetch(url) should return an observe.get_json-style dict, or a raw pair list.
    Does not post, send, or open a wallet. dry_run returns planned writes only.
    """
    now = now_pt(now)
    due_rows = due(path, now=now)
    if not due_rows:
        return []
    if fetch is None:
        import observe
        fetch = observe.get_json
    results = []
    for sched in due_rows:
        mint = sched["mint"]
        url = "https://api.dexscreener.com/tokens/v1/solana/" + mint
        try:
            raw = fetch(url)
            status = "ok"
        except Exception as e:
            raw, status = None, type(e).__name__
        market = market_from_dex(mint, raw)
        if dry_run:
            rec = build_observation(sched, market, now=now, fetch_status=status,
                                    note="dry_run; not written")
            results.append((rec, False))
            continue
        rec, written = record_observation(path, sched, market, now=now, fetch_status=status)
        results.append((rec, written))
    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--log", default=str(DEFAULT_LOG))
    ap.add_argument("--classifications", default=str(DEFAULT_CLASSIFICATIONS))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sync", help="Schedule any new creator-history-only red flags from classifications.jsonl")
    sub.add_parser("due", help="List due 6-hour re-checks; no network or writes")
    a = sub.add_parser("run-due", help="Fetch DexScreener and append due observations (GET only; never posts)")
    a.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if args.cmd == "sync":
        added = sync_from_classifications(args.classifications, args.log)
        print(json.dumps({"added": len(added), "schedule_ids": [r["schedule_id"] for r in added]}, indent=2))
        return
    if args.cmd == "due":
        print(json.dumps(due(args.log), indent=2, default=str))
        return
    rows = run_due(args.log, dry_run=args.dry_run)
    print(json.dumps([{"written": w, "record": r} for r, w in rows], indent=2, default=str))


if __name__ == "__main__":
    main()
