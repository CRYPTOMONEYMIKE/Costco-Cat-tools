#!/usr/bin/env python3
"""LABEL-SAFE handle policy for X Red Flags text (Mike approved Dec 8 2026, 8:30 PM PT).

Rules (override the Nov 21 tagging rule until Mike says otherwise):
  1. Callers' handles go out WITHOUT the "@" (e.g. "kraven_calls") so nobody is notified.
  2. A real "@" is kept ONLY for a repeat offender:
       - after_crash_claim_counts.json count >= 3, or
       - repeat_callers.json entry with >= 2 prior flagged claims.
  3. DEC 10 2026 (Mike "Yes to all", after the CPC suspension): at most 1 real @tag in any one post/text
     (was 2). A root and its self-reply count as ONE post: use apply_thread_policy(), which lets only the
     first qualifying handle through for the whole thread.
  4. At most 1 tagged post per Pacific day (state: /workspace/x/label_safe_state.json).
     The state is only written by record_tagged_post(), which the routine calls AFTER a
     tagged post is actually on X (or reserves a Mike-approved scheduled one). Until then every text
     built that day may keep its (max 1) tag; once one is recorded, all later texts that day get none.
  5. DEC 10 2026: no handle is tagged twice within 7 days (state tagged_posts + the early_guard ledger).
  6. DEC 10 2026: at most 1 Red Flags-branded X post a day. x_red_flags_allowed() says no once one has gone out
     (or is queued) today; the routine then skips X for that run (Telegram is unaffected).

  python3 label_safe.py check "text with @handle"
  python3 label_safe.py offenders
  python3 label_safe.py record --note "POPPY post" --handles a,b
  python3 label_safe.py rf-check                 exit 0 = a Red Flags X post is allowed today, 2 = skip X
  python3 label_safe.py rf-record --note "..."   call right after a Red Flags post is on X
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Dawson_Creek")
HERE = Path(__file__).resolve().parent
COUNTS_PATH = HERE / "research_work" / "after_crash_claim_counts.json"
REPEAT_PATH = HERE / "research_work" / "repeat_callers.json"
STATE_PATH = Path("/workspace/x/label_safe_state.json")
MAX_TAGS_PER_POST = 1          # Dec 10 2026: was 2
TAG_REPEAT_DAYS = 7            # Dec 10 2026: same handle at most once per 7 days
MAX_RED_FLAGS_X_PER_DAY = 1    # Dec 10 2026
GUARD_LEDGER = Path("/workspace/x/early_guard_ledger.json")
MAX_TAGGED_POSTS_PER_DAY = 1
MIN_AFTER_CRASH_COUNT = 3
MIN_REPEAT_CLAIMS = 2

_MENTION = re.compile(r"(?<![\w@])@([A-Za-z0-9_]{1,15})\b")


def pt_day(now=None) -> str:
    return (now or datetime.now(PT)).astimezone(PT).strftime("%Y-%m-%d")


def _load(path):
    try:
        return json.loads(Path(path).read_text())
    except Exception:
        return {}


def offender_counts(counts_path=None, repeat_path=None) -> dict:
    """lowercase handle -> after-crash count, for handles that qualify as repeat offenders."""
    out = {}
    acc = (_load(counts_path or COUNTS_PATH).get("accounts") or {})
    for h, rec in acc.items():
        n = int((rec or {}).get("count") or 0)
        if n >= MIN_AFTER_CRASH_COUNT:
            out[h.lower().lstrip("@")] = n
    rep = _load(repeat_path or REPEAT_PATH)
    if isinstance(rep, dict):
        for h, claims in rep.items():
            n = len(claims) if isinstance(claims, (list, tuple)) else int(claims or 0)
            if n >= MIN_REPEAT_CLAIMS:
                out.setdefault(h.lower().lstrip("@"), 0)
    return out


def _rank_key(handle, counts_path=None, repeat_path=None):
    acc = (_load(counts_path or COUNTS_PATH).get("accounts") or {})
    low = {k.lower(): v for k, v in acc.items()}
    return -int(((low.get(handle.lower()) or {}).get("count")) or 0)


def tagged_posts_today(state_path=None, now=None) -> int:
    st = _load(state_path or STATE_PATH)
    return len((st.get("tagged_posts") or {}).get(pt_day(now), []))


def tag_budget_available(state_path=None, now=None) -> bool:
    return tagged_posts_today(state_path, now) < MAX_TAGGED_POSTS_PER_DAY


def record_tagged_post(note="", handles=(), state_path=None, now=None) -> dict:
    """Call after a post containing real @tags is actually on X."""
    path = Path(state_path or STATE_PATH)
    st = _load(path) or {}
    st.setdefault("rule", "label-safe: max 1 tagged post per PT day, max 1 tag per post/thread, no repeat tag in 7 days (Mike OK Dec 8 + Dec 10 2026)")
    day = pt_day(now)
    st.setdefault("tagged_posts", {}).setdefault(day, []).append({
        "ts": (now or datetime.now(PT)).astimezone(PT).isoformat(timespec="seconds"),
        "note": note, "handles": list(handles),
    })
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy2(path, path.with_name(path.name + ".bak"))
    path.write_text(json.dumps(st, indent=2) + "\n")
    return st


def recently_tagged(state_path=None, now=None, days=None, ledger_path=None) -> dict:
    """lowercase handle -> ISO time of the latest real tag within `days` (default 7): state file + guard ledger."""
    now = (now or datetime.now(PT)).astimezone(PT)
    days = TAG_REPEAT_DAYS if days is None else days
    out = {}
    st = _load(state_path or STATE_PATH)
    for day, items in (st.get("tagged_posts") or {}).items():
        for it in items:
            try:
                ts = datetime.fromisoformat(it.get("ts")).astimezone(PT)
            except Exception:
                ts = datetime.fromisoformat(day + "T12:00:00").replace(tzinfo=PT)
            if abs((now - ts).total_seconds()) < days * 86400:
                for h in it.get("handles", []):
                    h = h.lower().lstrip("@")
                    if h not in out or ts.isoformat() > out[h]:
                        out[h] = ts.isoformat(timespec="seconds")
    led = _load(ledger_path or GUARD_LEDGER)
    for e in led.get("entries", []):
        if e.get("kind") == "reply":
            continue
        try:
            ts = datetime.fromisoformat(e["at"].replace("Z", "+00:00")).astimezone(PT)
        except Exception:
            continue
        if abs((now - ts).total_seconds()) < days * 86400:
            for h in e.get("tags", []):
                if h not in out or ts.isoformat() > out[h]:
                    out[h] = ts.isoformat(timespec="seconds")
    return out


def apply_handle_policy(text: str, *, allow_tags=True, counts_path=None, repeat_path=None,
                        state_path=None, now=None) -> str:
    """Strip '@' from every mention except up to MAX_TAGS_PER_POST (1) repeat offender not tagged in the last 7 days
    (when the day's tag budget allows). For a root + reply thread use apply_thread_policy()."""
    if not text or "@" not in text:
        return text
    keep = set()
    if allow_tags and tag_budget_available(state_path, now):
        offenders = offender_counts(counts_path, repeat_path)
        recent = recently_tagged(state_path, now)
        seen = []
        for m in _MENTION.finditer(text):
            h = m.group(1).lower()
            if h in offenders and h not in seen and h not in recent:
                seen.append(h)
        seen.sort(key=lambda h: _rank_key(h, counts_path, repeat_path))
        keep = set(seen[:MAX_TAGS_PER_POST])
    return _MENTION.sub(lambda m: ("@" + m.group(1)) if m.group(1).lower() in keep else m.group(1), text)


def apply_thread_policy(texts, **kw) -> list:
    """Root + self-reply(ies) count as ONE tagged post: at most 1 real tag across the whole thread.
    The first text containing a qualifying handle keeps exactly that one; every other text loses all '@'."""
    out, used = [], False
    for t in texts:
        if used:
            out.append(apply_handle_policy(t, allow_tags=False, **kw))
            continue
        r = apply_handle_policy(t, **kw)
        used = bool(tags_in(r))
        out.append(r)
    return out


def red_flags_posts_today(state_path=None, now=None, ledger_path=None) -> list:
    """Red Flags X posts today (box day or Pacific day): recorded in state + queued/posted per the guard ledger."""
    now = (now or datetime.now(PT)).astimezone(PT)
    keys = {now.strftime("%Y-%m-%d"), now.astimezone(timezone(timedelta(hours=-8))).strftime("%Y-%m-%d")}
    out = []
    st = _load(state_path or STATE_PATH)
    for day, items in (st.get("red_flags_posts") or {}).items():
        for it in items:
            try:
                ts = datetime.fromisoformat(it["ts"]).astimezone(PT)
                days = {ts.strftime("%Y-%m-%d"), ts.astimezone(timezone(timedelta(hours=-8))).strftime("%Y-%m-%d")}
            except Exception:
                days = {day}
            if keys & days:
                out.append({"src": "state", **it})
    led = _load(ledger_path or GUARD_LEDGER)
    for e in led.get("entries", []):
        if e.get("red_flags") and e.get("kind") in ("root", "quote"):
            try:
                ts = datetime.fromisoformat(e["at"].replace("Z", "+00:00")).astimezone(PT)
            except Exception:
                continue
            days = {ts.strftime("%Y-%m-%d"), ts.astimezone(timezone(timedelta(hours=-8))).strftime("%Y-%m-%d")}
            if keys & days:
                out.append({"src": "ledger", "ts": ts.isoformat(timespec="seconds"), "note": e.get("id")})
    return out


def x_red_flags_allowed(state_path=None, now=None, ledger_path=None):
    """(ok, reason). False when a Red Flags-branded X post already went out (or is queued) today."""
    rf = red_flags_posts_today(state_path, now, ledger_path)
    # the state file and the guard ledger can describe the same post: count each source separately, take the larger
    n = max([sum(1 for r in rf if r["src"] == k) for k in ("state", "ledger")] or [0])
    if n >= MAX_RED_FLAGS_X_PER_DAY:
        return False, f"red_flags_already_today ({n}/{MAX_RED_FLAGS_X_PER_DAY}: {rf[0].get('note')}) - skip X this run"
    return True, "ok"


def record_red_flags_post(note="", state_path=None, now=None) -> dict:
    path = Path(state_path or STATE_PATH)
    st = _load(path) or {}
    day = pt_day(now)
    st.setdefault("red_flags_posts", {}).setdefault(day, []).append(
        {"ts": (now or datetime.now(PT)).astimezone(PT).isoformat(timespec="seconds"), "note": note})
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy2(path, path.with_name(path.name + ".bak"))
    path.write_text(json.dumps(st, indent=2) + "\n")
    return st


def tags_in(text: str) -> list:
    return [m.group(1) for m in _MENTION.finditer(text or "")]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("text")
    sub.add_parser("offenders")
    r = sub.add_parser("record"); r.add_argument("--note", default=""); r.add_argument("--handles", default="")
    sub.add_parser("rf-check")
    rr = sub.add_parser("rf-record"); rr.add_argument("--note", default="")
    a = ap.parse_args()
    if a.cmd == "check":
        out = apply_handle_policy(a.text)
        print(out, "\nreal tags kept:", tags_in(out), "| tag budget available today:", tag_budget_available())
    elif a.cmd == "offenders":
        o = offender_counts()
        print(len(o), "repeat offenders; top by after-crash count:",
              sorted(o, key=lambda h: _rank_key(h))[:15])
    elif a.cmd == "rf-check":
        ok, why = x_red_flags_allowed()
        print(("OK " if ok else "SKIP_X ") + why)
        raise SystemExit(0 if ok else 2)
    elif a.cmd == "rf-record":
        record_red_flags_post(a.note)
        print("recorded; Red Flags X posts today:", len(red_flags_posts_today()))
    else:
        record_tagged_post(a.note, [h for h in a.handles.split(",") if h])
        print("recorded; tagged posts today:", tagged_posts_today())


if __name__ == "__main__":
    main()
