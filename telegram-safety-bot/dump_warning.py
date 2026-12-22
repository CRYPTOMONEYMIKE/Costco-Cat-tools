#!/usr/bin/env python3
"""Dump-warning snapshot age and wording helper (Dec 1 rule G).

Mike approved Dec 1 2026, 11:18 AM Pacific ("Do all suggestions"):
skip snapshots older than about 2 hours, and word the heads-up as
"one top wallet's balance fell X%" / "N top wallets' balances fell...",
never "top holders sold" or "dumped".

This is the single helper for that check and wording. There is no
second age-limit module: max age is 120 minutes (the earlier 60-min
stale idea is superseded by this rule).

dumpwarn_heads_up.wording / build_candidates route top-holder dump
warnings through check() and wording_balance_fell() so stale
snapshots are skipped and the old "sold" phrasing is not used.

Pure functions: no network, no Telegram, no file writes.
Times are Pacific / Vancouver (America/Dawson_Creek).
"""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Dawson_Creek")
MAX_SNAPSHOT_AGE_MIN = 120
SKIP_STALE = "snapshot older than 120 min"
SKIP_NON_DROP = "not a drop"
SKIP_MISSING = "missing snapshot or balance data"

# Words that must never appear in public dump-warning wording.
_BANNED_WORDS = ("sold", "dumped", "dump", "dumps")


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
    """'3:45 AM Pacific' — never UTC, never a Z suffix."""
    return now_pt(ts).strftime("%-I:%M %p") + " Pacific"


def age_minutes(snapshot_time, post_time) -> float | None:
    if snapshot_time is None or post_time is None:
        return None
    return (now_pt(post_time) - now_pt(snapshot_time)).total_seconds() / 60.0


def _num(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    if n != n:  # NaN
        return None
    return n


def drop_pct_from_balances(before_balance, after_balance) -> float | None:
    before, after = _num(before_balance), _num(after_balance)
    if before is None or after is None or before <= 0:
        return None
    return (before - after) / before * 100.0


def n_wallets_from_facts(facts) -> int:
    facts = facts or {}
    for k in ("n_wallets", "wallet_count", "n_top_wallets"):
        v = facts.get(k)
        if v is not None:
            try:
                n = int(v)
                if n >= 1:
                    return n
            except (TypeError, ValueError):
                pass
    sellers = facts.get("wallets_reducing") or facts.get("wallets") or []
    if isinstance(sellers, list) and sellers:
        return len(sellers)
    return 1


def check(snapshot_time, post_time, before_balance=None, after_balance=None,
          drop_pct=None, n_wallets=1, **_ignore):
    """Refuse stale snapshots and non-drops.

    Returns a dict with ok (bool), skip_reason (str or None), drop_pct,
    age_min, n_wallets, snapshot_pt, post_pt.
    A snapshot older than 120 minutes before post_time is skipped.
    A non-drop (after >= before, or drop_pct <= 0) is skipped.
    """
    age = age_minutes(snapshot_time, post_time)
    computed = drop_pct_from_balances(before_balance, after_balance)
    if drop_pct is not None:
        try:
            pct = float(drop_pct)
            # Incoming change_pct from rugwarn is often negative (a fall).
            if pct < 0:
                pct = abs(pct)
        except (TypeError, ValueError):
            pct = computed
    else:
        pct = computed

    out = {
        "ok": False,
        "skip_reason": None,
        "drop_pct": pct,
        "age_min": age,
        "n_wallets": int(n_wallets) if n_wallets else 1,
        "snapshot_pt": iso_pt(snapshot_time) if snapshot_time is not None else None,
        "post_pt": iso_pt(post_time) if post_time is not None else None,
        "max_age_min": MAX_SNAPSHOT_AGE_MIN,
    }
    if snapshot_time is None or post_time is None:
        out["skip_reason"] = SKIP_MISSING
        return out
    if age is None:
        out["skip_reason"] = SKIP_MISSING
        return out
    if age > MAX_SNAPSHOT_AGE_MIN:
        out["skip_reason"] = SKIP_STALE
        return out
    if pct is None:
        # Age is fine but we cannot confirm a drop from the figures given.
        if before_balance is None and after_balance is None and drop_pct is None:
            out["skip_reason"] = SKIP_MISSING
            return out
        out["skip_reason"] = SKIP_NON_DROP
        return out
    if pct <= 0:
        out["skip_reason"] = SKIP_NON_DROP
        return out
    out["ok"] = True
    return out


def wording_balance_fell(drop_pct, n_wallets=1, *, symbol=None, window=None,
                         snapshot_time=None):
    """Facts-only lead: 'one top wallet's balance fell X%' (never sold/dumped).

    Optional symbol ("on TEST"), window (" in the last 12 minutes"), and
    a Pacific snapshot time ("at 3:45 AM Pacific").
    """
    n = int(n_wallets) if n_wallets else 1
    if n < 1:
        n = 1
    if drop_pct is None:
        pct_s = "a large share"
    else:
        pct_s = f"{abs(float(drop_pct)):.0f}%"
    if n <= 1:
        lead = f"one top wallet's balance fell {pct_s}"
    else:
        lead = f"{n} top wallets' balances fell {pct_s}"
    if window:
        lead += window if str(window).startswith(" ") else f" {window}"
    if symbol:
        lead += f" on {symbol}"
    if snapshot_time is not None:
        lead += f" at {format_pt(snapshot_time)}"
    low = lead.lower()
    for w in _BANNED_WORDS:
        if w in low:
            raise ValueError(f"banned wording {w!r} in dump-warning text: {lead}")
    return lead


def snapshot_time_from_warning(warning, *, now=None):
    """Best-effort snapshot time from a rugwarn / heads-up warning dict."""
    d = warning or {}
    facts = d.get("facts") or {}
    for k in ("snapshot_unix", "snapshot_at", "snapshot_time", "ref_unix"):
        if facts.get(k) is not None:
            return now_pt(facts[k])
        if d.get(k) is not None:
            return now_pt(d[k])
    tw = d.get("t_warn_unix")
    if tw is None:
        return None
    t = now_pt(tw)
    gap = None
    for k in ("refresh_gap_min", "minutes_since_ref", "window_min"):
        if facts.get(k) is not None:
            try:
                gap = float(facts[k])
                break
            except (TypeError, ValueError):
                pass
    if gap and gap > 0:
        return t - timedelta(minutes=gap)
    return t
