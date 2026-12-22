#!/usr/bin/env python3
"""Automatic Red Flags pattern checks (added Nov 16, 2026, 9:00 PM Pacific).

Mike approved "Do all suggestions" the same evening. Two checks, both facts-only,
no network, no Telegram, no file writes:

1. Post-crash call/claim flag: a call or claim post trips a standard Red Flag
   when, at the post's time, the pool FDV is down >= 80% from the pool high
   observed *before* that post time.
2. Promo-burst fake market-cap: when a mint has a fast-climbing burst of
   promo posts, run fake_mcap_check on every post in the burst (not just the
   highest MC claim). A fire on any post is a standard Red Flag.

Thresholds are frozen here and are not tuned on results. Dev sells stay
neutral and are not part of these checks. Times are Pacific / Vancouver
(America/Dawson_Creek).

From Nov 18, 2026 8:39 AM Pacific (Mike approved "Do suggestions"):
- check_posts_after_crash / apply_auto_checks accept fallback_series when
  the primary pool OHLCV is empty (TTWO-quoted pools; see pool_price_history).
- Copied / near-duplicate promo text (including "TG eating massively" /
  "DM for entry") is recorded as supporting evidence of a shared caller
  network. It is not a standalone Red Flag and never goes public on its own.

From Nov 18, 2026 8:58 PM Pacific (Mike approved "Do all suggestions"):
- The official public bar for a post-crash flag is counted on 1-minute
  candles, not 5-minute. A post that lands mid-bar (still only ~75% down)
  is never treated as post-crash. 5-minute results may be kept as a
  diagnostic. See check_posts_after_crash_public_bar.

From Nov 22, 2026 1:57 PM Pacific (Mike approved "Yes do suggestions"):
- Fast alert: when the pool FDV is down >= 80% within 15 minutes and
  3 or more accounts posted call/profit claims after that drop, the
  token is a fast-tracked Red Flag candidate (check_fast_crash_alert).
  Numbers still need a two-source re-check before posting. Same
  public posting rules otherwise.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import fake_mcap_check as FMC
import x_scan as XS

PT = ZoneInfo("America/Dawson_Creek")
TZ_LABEL = "Vancouver time"

# Frozen Nov 16, 2026 9:00 PM Pacific. Do not retune on later runs.
CRASH_DROP_PCT = 80.0
CRASH_KEY = "call_after_pool_crash"
BURST_MIN_POSTS = 8
BURST_MIN_ACCOUNTS = 5
BURST_WINDOW_MIN = 30
BURST_KEY = "promo_burst_fake_mcap"

# Frozen Nov 17, 2026 3:21 PM Pacific. Mike approved "Do suggestions".
# A post-crash flag still fires (private Red Flag) with a single post/account,
# but it only goes public (Telegram Red Flags topic / X) at this bar.
CRASH_PUBLIC_MIN_ACCOUNTS = 2
CRASH_PUBLIC_MIN_POSTS = 3

# Frozen Nov 18, 2026 8:58 PM Pacific. Mike approved "Do all suggestions".
# Official public-bar counts use 1-minute candles so a pre-drop (or mid-drop)
# post is never counted off a 5-minute bar's later close.
PUBLIC_BAR_CANDLE_AGGREGATE = 1

# Frozen Nov 22, 2026 1:57 PM Pacific. Mike approved "Yes do suggestions".
FAST_ALERT_KEY = "fast_crash_alert"
FAST_ALERT_WINDOW_MIN = 15
FAST_ALERT_DROP_PCT = CRASH_DROP_PCT  # 80.0
FAST_ALERT_MIN_ACCOUNTS = 3

# Frozen Nov 18, 2026 8:39 AM Pacific. Supporting evidence only.
COPIED_PROMO_KEY = "copied_promo_text"
COPIED_PROMO_MIN_ACCOUNTS = 2
COPIED_PROMO_MIN_NORM_LEN = 20
COPIED_PROMO_TEMPLATES = (
    "tg eating massively",
    "dm for entry",
)

_BANNED = FMC._BANNED


def now_pt(now=None) -> datetime:
    return FMC.now_pt(now)


def parse_time(s):
    if s is None or s == "":
        return None
    if isinstance(s, (int, float)):
        return now_pt(s)
    if isinstance(s, datetime):
        return now_pt(s)
    return now_pt(XS.parse_time(s))


def _num(v):
    return FMC._num(v)


def is_call_or_claim_post(post) -> bool:
    """True when the post is a call or a numeric 'Nx' claim (or both)."""
    if not isinstance(post, dict):
        return False
    if post.get("call_phrase") is True:
        return True
    if post.get("claim_multiples"):
        return True
    text = post.get("text") or ""
    if XS.claim_multiples(text) or XS.CALL_PHRASE_RE.search(text):
        return True
    return False


def post_time(post):
    if not isinstance(post, dict):
        return None
    return parse_time(post.get("created_at_utc") or post.get("created_at") or post.get("created_at_pt"))


def post_mints(post):
    if not isinstance(post, dict):
        return []
    out = []
    for key in ("mints", "mints_via_referenced"):
        for m in post.get(key) or []:
            if m and m not in out:
                out.append(m)
    return out


def posts_for_mint(posts, mint):
    return [p for p in (posts or []) if mint in post_mints(p)]


def fdv_series_from_ohlcv(ohlcv_list, supply, source="GeckoTerminal OHLCV",
                          quote_symbol=None, converted=False, spike_ratio=None):
    """Turn [ts, open, high, low, close, volume] candles into FDV points.

    Dec 1 rule O: STONK / non-SOL-USD quote highs ignore a single-candle
    spike (>5x both neighbours) before the high is recorded.
    """
    supply = _num(supply)
    if not supply or not ohlcv_list:
        return []
    try:
        import candle_spike as CSP
        ohlcv_list, _note, _filt = CSP.apply_to_ohlcv(
            ohlcv_list, quote_symbol, converted=converted,
            spike_ratio=spike_ratio or CSP.SPIKE_RATIO,
        )
    except Exception:
        pass
    rows = []
    for row in ohlcv_list:
        if not isinstance(row, (list, tuple)) or len(row) < 5:
            continue
        ts = row[0]
        try:
            t = now_pt(float(ts))
        except (TypeError, ValueError, OSError):
            continue
        open_px = _num(row[1]) if len(row) > 1 else None
        high = _num(row[2])
        low = _num(row[3]) if len(row) > 3 else None
        close = _num(row[4])
        if high is None and close is None:
            continue
        item = {
            "ts": t,
            "fdv_open_usd": (open_px * supply) if open_px is not None else None,
            "fdv_high_usd": (high * supply) if high is not None else None,
            "fdv_low_usd": (low * supply) if low is not None else None,
            "fdv_close_usd": (close * supply) if close is not None else None,
            "source": source,
        }
        rows.append(item)
    rows.sort(key=lambda r: r["ts"])
    return rows


def normalize_series(series, supply=None, source="pool series",
                     quote_symbol=None, converted=False):
    """Accept OHLCV+supply wrappers, {ts, fdv_usd} points, or already-normalized rows."""
    out = []
    for item in series or []:
        if not isinstance(item, dict):
            continue
        if item.get("ohlcv_list") is not None:
            out.extend(fdv_series_from_ohlcv(
                item["ohlcv_list"], item.get("supply", supply),
                item.get("source") or source,
                quote_symbol=item.get("quote_symbol", quote_symbol),
                converted=item.get("converted", converted),
            ))
            continue
        t = parse_time(item.get("ts") or item.get("observed_at") or item.get("t"))
        if t is None:
            continue
        high = _num(item.get("fdv_high_usd") or item.get("pool_high_usd") or item.get("fdv_usd") or item.get("value"))
        close = _num(item.get("fdv_close_usd") or item.get("fdv_usd") or item.get("value") or item.get("pool_high_usd"))
        open_ = _num(item.get("fdv_open_usd") or item.get("pool_open_usd") or item.get("open"))
        low = _num(item.get("fdv_low_usd") or item.get("pool_low_usd") or item.get("low"))
        if high is None and close is None:
            continue
        out.append({
            "ts": t,
            "fdv_open_usd": open_,
            "fdv_high_usd": high if high is not None else close,
            "fdv_low_usd": low,
            "fdv_close_usd": close if close is not None else high,
            "source": item.get("source") or source,
        })
    out.sort(key=lambda r: r["ts"])
    return out


def series_or_fallback(primary, fallback=None):
    """Use fallback series only when the primary pool series is empty."""
    prim = normalize_series(primary)
    if prim:
        return prim, "primary"
    fb = normalize_series(fallback)
    if fb:
        return fb, "fallback"
    return [], "missing"


def high_before(series, t):
    """Max FDV high among points strictly before t. Returns (usd, ts, source) or (None, None, None)."""
    t = now_pt(t)
    best = None
    for row in series or []:
        if row["ts"] >= t:
            continue
        val = _num(row.get("fdv_high_usd") or row.get("fdv_close_usd"))
        if val is None:
            continue
        if best is None or val > best[0]:
            best = (val, row["ts"], row.get("source") or "pool series")
    if best is None:
        return None, None, None
    return best


def high_in_window(series, t, window_min=FAST_ALERT_WINDOW_MIN):
    """Max FDV high among points in [t - window_min minutes, t).

    Returns (usd, ts, source) or (None, None, None). Used to decide whether
    an 80% drop happened inside the fast-alert window, not just vs the ATH.
    """
    t = now_pt(t)
    start = t - timedelta(minutes=window_min)
    best = None
    for row in series or []:
        if row["ts"] < start or row["ts"] >= t:
            continue
        val = _num(row.get("fdv_high_usd") or row.get("fdv_close_usd"))
        if val is None:
            continue
        if best is None or val > best[0]:
            best = (val, row["ts"], row.get("source") or "pool series")
    if best is None:
        return None, None, None
    return best


def fdv_at_or_before(series, t):
    """Last close (else high) at or before t. Returns (usd, ts, source) or (None, None, None)."""
    t = now_pt(t)
    last = None
    for row in series or []:
        if row["ts"] > t:
            break
        val = _num(row.get("fdv_close_usd") or row.get("fdv_high_usd"))
        if val is None:
            continue
        last = (val, row["ts"], row.get("source") or "pool series")
    if last is None:
        return None, None, None
    return last


def post_minute_start(t):
    """Start of the post's minute in Pacific time. Used by the closed-candle check."""
    t = now_pt(t)
    return t.replace(second=0, microsecond=0)


def fdv_at_closed_candle_before(series, t):
    """Last fully closed candle before the post's minute.

    A 1-minute bar timestamped at the open is used only after it has closed
    (open_ts < post_minute_start). This is the same strict post check used
    for public counts: it avoids a bar close that happens after the post.
    Returns (usd, ts, source) or (None, None, None).
    """
    if t is None:
        return None, None, None
    pm = post_minute_start(t)
    last = None
    for row in series or []:
        if row["ts"] >= pm:
            break
        val = _num(row.get("fdv_close_usd") or row.get("fdv_high_usd"))
        if val is None:
            continue
        last = (val, row["ts"], row.get("source") or "pool series")
    if last is None:
        return None, None, None
    return last


def high_closed_before(series, t):
    """Max FDV high among fully closed candles before the post's minute."""
    if t is None:
        return None, None, None
    pm = post_minute_start(t)
    best = None
    for row in series or []:
        if row["ts"] >= pm:
            continue
        val = _num(row.get("fdv_high_usd") or row.get("fdv_close_usd"))
        if val is None:
            continue
        if best is None or val > best[0]:
            best = (val, row["ts"], row.get("source") or "pool series")
    if best is None:
        return None, None, None
    return best


def high_in_window_closed(series, t, window_min=FAST_ALERT_WINDOW_MIN):
    """Max FDV high in [t - window_min, post_minute_start) among closed candles."""
    if t is None:
        return None, None, None
    t = now_pt(t)
    start = t - timedelta(minutes=window_min)
    pm = post_minute_start(t)
    best = None
    for row in series or []:
        if row["ts"] < start or row["ts"] >= pm:
            continue
        val = _num(row.get("fdv_high_usd") or row.get("fdv_close_usd"))
        if val is None:
            continue
        if best is None or val > best[0]:
            best = (val, row["ts"], row.get("source") or "pool series")
    if best is None:
        return None, None, None
    return best


def is_countable_claim_post(post) -> bool:
    """Same stricter claim filter for post-crash and fast-alert counts.

    Counts only original posts and quote-posts with their own call/profit
    claim text. Retweets/reposts are excluded.
    """
    if not isinstance(post, dict):
        return False
    if FMC.is_retweet(post) or str(post.get("kind") or "").lower() == "retweet":
        return False
    return is_call_or_claim_post(post)


def _fmt_when(t):
    t = now_pt(t)
    try:
        return t.strftime("%-I:%M %p")
    except ValueError:
        return t.strftime("%I:%M %p").lstrip("0")


def crash_wording(drop_pct, high_usd, high_at, fdv_usd, fdv_at, source, n_posts, n_accounts, checked_at, symbol=None):
    who = f"{n_posts} call/claim post" + ("s" if n_posts != 1 else "")
    accts = f"{n_accounts} account" + ("s" if n_accounts != 1 else "")
    label = (symbol + " pool") if symbol else "Pool"
    text = (
        f"{label} FDV fell {drop_pct:.1f}% from a high of {FMC.fmt_usd(high_usd)} "
        f"at {_fmt_when(high_at)} {TZ_LABEL} to {FMC.fmt_usd(fdv_usd)} "
        f"by {_fmt_when(fdv_at)} {TZ_LABEL} ({source}). "
        f"{who} by {accts} appeared after that drop. "
        f"Checked {_fmt_when(checked_at)} {TZ_LABEL}."
    )
    if _BANNED.search(text):
        raise ValueError("banned wording in post-crash note")
    return text


def assess_post_after_crash(post, series, *, drop_pct=CRASH_DROP_PCT, mint=None, symbol=None, checked_at=None):
    """Check one post. Fires only for call/claim posts after a >= drop_pct FDV fall."""
    checked_at = now_pt(checked_at)
    result = {
        "key": CRASH_KEY,
        "fires": False,
        "status": "incomplete",
        "drop_pct": None,
        "drop_threshold_pct": drop_pct,
        "high_usd": None,
        "high_at": None,
        "fdv_at_post_usd": None,
        "fdv_at_post_ts": None,
        "pool_source": None,
        "is_call_or_claim": is_call_or_claim_post(post),
        "post_id": (post or {}).get("id") if isinstance(post, dict) else None,
        "post_time": None,
        "mint": mint,
        "symbol": symbol,
        "checked_at": checked_at.isoformat(timespec="seconds"),
        "timezone": "America/Dawson_Creek",
        "timezone_label": TZ_LABEL,
        "note": None,
    }
    t = post_time(post)
    if t is not None:
        result["post_time"] = t.isoformat(timespec="seconds")
    series = normalize_series(series)
    if t is None or not series:
        result["note"] = "Post time or pool series missing; check not applied."
        return result
    if not is_countable_claim_post(post):
        if FMC.is_retweet(post) or str((post or {}).get("kind") or "").lower() == "retweet":
            result["status"] = "ignored_retweet"
            result["is_call_or_claim"] = False
            result["note"] = "Retweet excluded from post-crash counts."
            return result
        result["status"] = "not_call_or_claim"
        result["note"] = "Post is not a call or claim; crash check not applied."
        return result
    high_usd, high_at, high_src = high_closed_before(series, t)
    fdv_usd, fdv_at, fdv_src = fdv_at_closed_candle_before(series, t)
    result["high_usd"] = high_usd
    result["high_at"] = high_at.isoformat(timespec="seconds") if high_at else None
    result["fdv_at_post_usd"] = fdv_usd
    result["fdv_at_post_ts"] = fdv_at.isoformat(timespec="seconds") if fdv_at else None
    result["pool_source"] = fdv_src or high_src
    if high_usd is None or fdv_usd is None or high_usd <= 0:
        result["note"] = "Pool high or FDV at post time missing; check not applied."
        return result
    drop = (high_usd - fdv_usd) / high_usd * 100.0
    result["drop_pct"] = drop
    result["status"] = "compared"
    result["fires"] = drop >= drop_pct
    result["note"] = crash_wording(
        drop, high_usd, high_at, fdv_usd, fdv_at, result["pool_source"],
        1, 1, checked_at, symbol=symbol,
    )
    return result


def check_posts_after_crash(posts, series, *, mint=None, symbol=None,
                            drop_pct=CRASH_DROP_PCT, checked_at=None,
                            fallback_series=None):
    """Flag call/claim posts that appear after a >= drop_pct pool FDV crash.

    fallback_series is used only when `series` is empty (the TTWO / missing
    GeckoTerminal-candle case). It should already be USD FDV points or
    OHLCV+supply wrappers from pool_price_history.build_fdv_series.
    """
    checked_at = now_pt(checked_at)
    series_n, series_origin = series_or_fallback(series, fallback_series)
    scoped = posts_for_mint(posts, mint) if mint else list(posts or [])
    rows = [assess_post_after_crash(p, series_n, drop_pct=drop_pct, mint=mint,
                                    symbol=symbol, checked_at=checked_at) for p in scoped]
    firing = [r for r in rows if r.get("fires")]
    n_accounts = len({(p.get("author_id") or p.get("username"))
                      for p, r in zip(scoped, rows) if r.get("fires")})
    result = {
        "key": CRASH_KEY,
        "fires": bool(firing),
        "status": "compared" if any(r.get("status") == "compared" for r in rows) else "incomplete",
        "drop_threshold_pct": drop_pct,
        "n_call_claim_after_crash": len(firing),
        "n_accounts_after_crash": n_accounts,
        "mint": mint,
        "symbol": symbol,
        "checked_at": checked_at.isoformat(timespec="seconds"),
        "timezone": "America/Dawson_Creek",
        "timezone_label": TZ_LABEL,
        "posts": rows,
        "note": None,
        "public": False,
        "public_min_accounts": CRASH_PUBLIC_MIN_ACCOUNTS,
        "public_min_posts": CRASH_PUBLIC_MIN_POSTS,
        "public_reason": None,
        "series_origin": series_origin,
    }
    if firing:
        # Use the earliest firing post's drop figures for the summary note
        first = min(firing, key=lambda r: r.get("post_time") or "")
        result["drop_pct"] = first["drop_pct"]
        result["high_usd"] = first["high_usd"]
        result["high_at"] = first["high_at"]
        result["fdv_at_post_usd"] = first["fdv_at_post_usd"]
        result["fdv_at_post_ts"] = first["fdv_at_post_ts"]
        result["pool_source"] = first["pool_source"]
        result["note"] = crash_wording(
            first["drop_pct"], first["high_usd"], parse_time(first["high_at"]),
            first["fdv_at_post_usd"], parse_time(first["fdv_at_post_ts"]),
            first["pool_source"], len(firing), n_accounts, checked_at, symbol=symbol,
        )
        result["public"] = meets_public_post_crash_bar(result)
        if not result["public"]:
            result["public_reason"] = (
                f"Below public bar: {len(firing)} post"
                f"{'' if len(firing) == 1 else 's'}, {n_accounts} account"
                f"{'' if n_accounts == 1 else 's'} "
                f"(need {CRASH_PUBLIC_MIN_ACCOUNTS} accounts or {CRASH_PUBLIC_MIN_POSTS} posts). "
                f"Kept private."
            )
    elif not series_n:
        result["note"] = "Pool series missing; check not applied."
    else:
        result["note"] = "No call/claim posts after a qualifying pool FDV drop."
    return result



def meets_public_post_crash_bar(crash) -> bool:
    """True when a fired post-crash flag may go to the public Red Flags topic / X."""
    if not crash or not crash.get("fires"):
        return False
    n_posts = int(crash.get("n_call_claim_after_crash") or 0)
    n_accounts = int(crash.get("n_accounts_after_crash") or 0)
    return n_accounts >= CRASH_PUBLIC_MIN_ACCOUNTS or n_posts >= CRASH_PUBLIC_MIN_POSTS


def post_crash_from_decision(decision):
    """The post-crash result on a classification row (flat, or nested 1min/5min).

    When both resolutions are present, the 1-minute result is official
    (public bar), even if a 5-minute view would have counted more posts.
    """
    pc = (decision or {}).get("post_crash_check") or {}
    if not isinstance(pc, dict):
        return {}
    inner = pc.get("1min")
    if isinstance(inner, dict) and ("fires" in inner or inner.get("n_call_claim_after_crash") is not None):
        return inner
    if "fires" in pc or pc.get("n_call_claim_after_crash") is not None:
        return pc
    inner5 = pc.get("5min")
    if isinstance(inner5, dict) and ("fires" in inner5 or inner5.get("n_call_claim_after_crash") is not None):
        return inner5
    return pc


def nest_post_crash_checks(crash_1min, crash_5min=None):
    """Official fires/public come from 1-minute candles; 5-minute is diagnostic."""
    official = dict(crash_1min or {})
    official["aggregate_min"] = 1
    official["public_bar_aggregate_min"] = PUBLIC_BAR_CANDLE_AGGREGATE
    out = dict(official)
    out["1min"] = dict(crash_1min or {}, aggregate_min=1)
    if crash_5min is not None:
        out["5min"] = dict(crash_5min, aggregate_min=5)
        if official.get("fires") and not official.get("public") and crash_5min.get("public"):
            extra = (
                "1-minute candles are the official public-bar decision "
                "(a 5-minute view would have met the bar)."
            )
            reason = official.get("public_reason") or ""
            out["public_reason"] = (reason + " " + extra).strip()
    return out


def check_posts_after_crash_public_bar(posts, series_1min, *, series_5min=None,
                                       mint=None, symbol=None, drop_pct=CRASH_DROP_PCT,
                                       checked_at=None, fallback_series=None,
                                       fallback_series_5min=None):
    """Post-crash check whose public bar is decided on 1-minute candles."""
    crash_1 = check_posts_after_crash(
        posts, series_1min, mint=mint, symbol=symbol, drop_pct=drop_pct,
        checked_at=checked_at, fallback_series=fallback_series,
    )
    crash_5 = None
    if series_5min is not None or fallback_series_5min is not None:
        crash_5 = check_posts_after_crash(
            posts, series_5min or [], mint=mint, symbol=symbol, drop_pct=drop_pct,
            checked_at=checked_at, fallback_series=fallback_series_5min,
        )
    return nest_post_crash_checks(crash_1, crash_5)


def _unused_override(result) -> bool:
    ov = str((result or {}).get("override") or "").lower()
    return ov.startswith("not_used")


def has_other_public_auto_flag(decision) -> bool:
    """True when a non-overridden fake-mcap, burst fake-mcap, or fast-alert check fired."""
    fm = (decision or {}).get("fake_mcap_check") or {}
    burst = (decision or {}).get("burst_fake_mcap_check") or {}
    fast = (decision or {}).get("fast_alert_check") or {}
    if fm.get("fires") and not _unused_override(fm):
        return True
    if burst.get("fires") and not _unused_override(burst):
        return True
    if fast.get("fires") and not _unused_override(fast):
        return True
    return False


def blocks_public_post_crash(decision) -> bool:
    """Thin post-crash evidence (below the public bar) with no other public auto flag."""
    crash = post_crash_from_decision(decision)
    if not crash.get("fires"):
        return False
    if meets_public_post_crash_bar(crash):
        return False
    if has_other_public_auto_flag(decision):
        return False
    return True


def fast_alert_wording(drop_pct, high_usd, high_at, fdv_usd, fdv_at, source,
                       n_posts, n_accounts, checked_at, *, minutes=None,
                       symbol=None, window_min=FAST_ALERT_WINDOW_MIN):
    who = f"{n_posts} call/claim post" + ("s" if n_posts != 1 else "")
    accts = f"{n_accounts} account" + ("s" if n_accounts != 1 else "")
    label = (symbol + " pool") if symbol else "Pool"
    span = f"in {window_min} minutes or less"
    if minutes is not None:
        try:
            m = float(minutes)
            if 0 <= m <= window_min:
                span = f"in {m:.0f} minutes" if m >= 1 else "in under a minute"
        except (TypeError, ValueError):
            pass
    text = (
        f"{label} FDV fell {drop_pct:.1f}% {span}, from a high of {FMC.fmt_usd(high_usd)} "
        f"at {_fmt_when(high_at)} {TZ_LABEL} to {FMC.fmt_usd(fdv_usd)} "
        f"by {_fmt_when(fdv_at)} {TZ_LABEL} ({source}). "
        f"{who} by {accts} appeared after that drop. "
        f"Fast-track Red Flag candidate; numbers still need a two-source re-check before posting. "
        f"Checked {_fmt_when(checked_at)} {TZ_LABEL}."
    )
    if _BANNED.search(text):
        raise ValueError("banned wording in fast-alert note")
    return text


def meets_fast_alert_bar(result) -> bool:
    """True when a fired fast alert may go out as a public Red Flag candidate."""
    if not result or not result.get("fires"):
        return False
    n_accounts = int(result.get("n_accounts") or 0)
    return n_accounts >= FAST_ALERT_MIN_ACCOUNTS


def check_fast_crash_alert(posts, series, *, mint=None, symbol=None,
                           drop_pct=FAST_ALERT_DROP_PCT,
                           window_min=FAST_ALERT_WINDOW_MIN,
                           min_accounts=FAST_ALERT_MIN_ACCOUNTS,
                           checked_at=None, fallback_series=None):
    """Fast-track when FDV is down >= drop_pct within window_min minutes and
    at least min_accounts distinct accounts posted a call/profit claim after
    that drop. Missing series is incomplete and does not fire. Uses the same
    stricter claim filter as the post-crash check: retweets are not counted,
    and FDV is taken from the last fully closed candle before the post's
    minute. This does not skip the two-source re-check before posting.
    """
    checked_at = now_pt(checked_at)
    series_n, series_origin = series_or_fallback(series, fallback_series)
    scoped = posts_for_mint(posts, mint) if mint else list(posts or [])
    firing, accounts, rows = [], [], []
    for p in scoped:
        if not isinstance(p, dict):
            continue
        if not is_countable_claim_post(p):
            # Retweets and non-claim posts are excluded so counts match the post check.
            continue
        t = post_time(p)
        rec = {
            "fires": False,
            "status": "incomplete",
            "is_call_or_claim": True,
            "post_id": p.get("id"),
            "username": p.get("username"),
            "post_time": t.isoformat(timespec="seconds") if t is not None else None,
            "drop_pct": None,
            "high_usd": None,
            "high_at": None,
            "fdv_at_post_usd": None,
            "fdv_at_post_ts": None,
            "minutes": None,
        }
        if t is None or not series_n:
            rec["note"] = "Post time or pool series missing; check not applied."
            rows.append(rec)
            continue
        if not rec["is_call_or_claim"]:
            rec["status"] = "not_call_or_claim"
            rows.append(rec)
            continue
        high_usd, high_at, high_src = high_in_window_closed(series_n, t, window_min=window_min)
        fdv_usd, fdv_at, fdv_src = fdv_at_closed_candle_before(series_n, t)
        rec["high_usd"] = high_usd
        rec["high_at"] = high_at.isoformat(timespec="seconds") if high_at else None
        rec["fdv_at_post_usd"] = fdv_usd
        rec["fdv_at_post_ts"] = fdv_at.isoformat(timespec="seconds") if fdv_at else None
        rec["pool_source"] = fdv_src or high_src
        if high_usd is None or fdv_usd is None or high_usd <= 0:
            rec["note"] = "No pool high inside the 15-minute window, or FDV at post time missing."
            rows.append(rec)
            continue
        drop = (high_usd - fdv_usd) / high_usd * 100.0
        rec["drop_pct"] = drop
        rec["minutes"] = max(0.0, (fdv_at - high_at).total_seconds() / 60.0) if (fdv_at and high_at) else None
        rec["status"] = "compared"
        rec["fires"] = drop >= drop_pct
        rows.append(rec)
        if rec["fires"]:
            firing.append(rec)
            a = p.get("author_id") or p.get("username")
            if a and a not in accounts:
                accounts.append(a)

    result = {
        "key": FAST_ALERT_KEY,
        "fires": False,
        "status": "compared" if any(r.get("status") == "compared" for r in rows) else "incomplete",
        "standalone": True,
        "public": False,
        "fast_track": False,
        "needs_two_source_reverify": True,
        "drop_threshold_pct": drop_pct,
        "window_min": window_min,
        "min_accounts": min_accounts,
        "n_posts": 0,
        "n_accounts": 0,
        "minutes": None,
        "drop_pct": None,
        "high_usd": None,
        "high_at": None,
        "fdv_at_post_usd": None,
        "fdv_at_post_ts": None,
        "pool_source": None,
        "mint": mint,
        "symbol": symbol,
        "checked_at": checked_at.isoformat(timespec="seconds"),
        "timezone": "America/Dawson_Creek",
        "timezone_label": TZ_LABEL,
        "series_origin": series_origin,
        "posts": rows,
        "note": None,
        "public_reason": None,
    }
    if not series_n:
        result["note"] = "Pool series missing; 15-minute drop could not be measured."
        return result
    if len(accounts) >= min_accounts and firing:
        first = min(firing, key=lambda r: r.get("post_time") or "")
        result["fires"] = True
        result["public"] = True
        result["fast_track"] = True
        result["n_posts"] = len(firing)
        result["n_accounts"] = len(accounts)
        result["drop_pct"] = first["drop_pct"]
        result["high_usd"] = first["high_usd"]
        result["high_at"] = first["high_at"]
        result["fdv_at_post_usd"] = first["fdv_at_post_usd"]
        result["fdv_at_post_ts"] = first["fdv_at_post_ts"]
        result["pool_source"] = first.get("pool_source")
        result["minutes"] = first.get("minutes")
        result["note"] = fast_alert_wording(
            first["drop_pct"], first["high_usd"], parse_time(first["high_at"]),
            first["fdv_at_post_usd"], parse_time(first["fdv_at_post_ts"]),
            first.get("pool_source") or "pool series",
            len(firing), len(accounts), checked_at,
            minutes=first.get("minutes"), symbol=symbol, window_min=window_min,
        )
    elif firing:
        result["n_posts"] = len(firing)
        result["n_accounts"] = len(accounts)
        result["status"] = "compared"
        result["public_reason"] = (
            f"Fast drop observed, but only {len(accounts)} account"
            f"{'' if len(accounts) == 1 else 's'} posted a call/claim "
            f"(need {min_accounts}). Not a fast-track candidate."
        )
        result["note"] = result["public_reason"]
    else:
        result["note"] = (
            f"No call/claim posts after an {drop_pct:.0f}%+ pool FDV drop "
            f"within {window_min} minutes."
        )
    return result


def detect_promo_bursts(posts, mint=None, *, min_posts=BURST_MIN_POSTS,
                        min_accounts=BURST_MIN_ACCOUNTS, window_min=BURST_WINDOW_MIN):
    """Return bursts: each is a set of promo posts in some window meeting the floor.

    Frozen rule: >= min_posts promo posts from >= min_accounts distinct accounts
    inside some window_min-minute span. A post is in a burst if any such window
    contains it.
    """
    scoped = posts_for_mint(posts, mint) if mint else list(posts or [])
    dated = []
    for p in scoped:
        t = post_time(p)
        if t is not None:
            dated.append((t, p))
    dated.sort(key=lambda x: (x[0], x[1].get("id") or ""))
    window = timedelta(minutes=window_min)
    burst_ids = set()
    windows = []
    n = len(dated)
    j = 0
    for i in range(n):
        start = dated[i][0]
        end = start + window
        while j < n and dated[j][0] <= end:
            j += 1
        chunk = dated[i:j]
        authors = {(p.get("author_id") or p.get("username")) for _, p in chunk}
        authors.discard(None)
        if len(chunk) >= min_posts and len(authors) >= min_accounts:
            ids = []
            for _, p in chunk:
                pid = p.get("id")
                if pid:
                    burst_ids.add(pid)
                    ids.append(pid)
            windows.append({
                "start": start.isoformat(timespec="seconds"),
                "end": end.isoformat(timespec="seconds"),
                "n_posts": len(chunk),
                "n_accounts": len(authors),
                "post_ids": ids,
            })
    # Dedup identical post-id sets (sliding window often repeats)
    seen, uniq = set(), []
    for w in windows:
        key = tuple(w["post_ids"])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(w)
    burst_posts = [p for t, p in dated if p.get("id") in burst_ids]
    return {
        "key": BURST_KEY,
        "in_burst": bool(burst_posts),
        "min_posts": min_posts,
        "min_accounts": min_accounts,
        "window_min": window_min,
        "n_posts": len(burst_posts),
        "n_accounts": len({(p.get("author_id") or p.get("username")) for p in burst_posts} - {None}),
        "windows": uniq,
        "posts": burst_posts,
        "mint": mint,
    }


def check_burst_fake_mcaps(posts, pool_observations, *, mint=None, symbol=None,
                           checked_at=None, claimed_source="promotional post",
                           min_posts=BURST_MIN_POSTS, min_accounts=BURST_MIN_ACCOUNTS,
                           window_min=BURST_WINDOW_MIN):
    """Run fake_mcap_check on every post in a qualifying promo burst."""
    checked_at = now_pt(checked_at)
    burst = detect_promo_bursts(
        posts, mint, min_posts=min_posts, min_accounts=min_accounts, window_min=window_min,
    )
    checks = []
    for p in burst["posts"]:
        src = claimed_source
        if p.get("id"):
            src = f"{claimed_source} (post {p.get('id')})"
        r = FMC.check(
            p.get("text") or "",
            pool_observations,
            claimed_source=src,
            checked_at=checked_at,
            mint=mint,
            symbol=symbol,
            post=p,
        )
        r["post_id"] = p.get("id")
        r["post_time"] = (post_time(p).isoformat(timespec="seconds") if post_time(p) else None)
        checks.append(r)
    firing = [c for c in checks if c.get("fires")]
    result = {
        "key": BURST_KEY,
        "fires": bool(firing),
        "status": "no_burst" if not burst["in_burst"] else ("compared" if checks else "incomplete"),
        "burst": {k: burst[k] for k in ("in_burst", "min_posts", "min_accounts", "window_min",
                                        "n_posts", "n_accounts", "windows", "mint")},
        "n_posts_checked": len(checks),
        "n_fired": len(firing),
        "checks": checks,
        "mint": mint,
        "symbol": symbol,
        "checked_at": checked_at.isoformat(timespec="seconds"),
        "timezone": "America/Dawson_Creek",
        "timezone_label": TZ_LABEL,
        "note": None,
        "fake_mcap_check": None,
    }
    if not burst["in_burst"]:
        result["note"] = (
            f"No fast-climbing promo burst "
            f"(need {min_posts}+ posts from {min_accounts}+ accounts in {window_min} min)."
        )
        return result
    if firing:
        best = max(firing, key=lambda c: (c.get("ratio") or 0, c.get("claimed_usd") or 0))
        result["fake_mcap_check"] = best
        result["note"] = (
            f"Promo burst: {burst['n_posts']} posts by {burst['n_accounts']} accounts "
            f"in a {window_min}-min window. "
            + (best.get("note") or "A post claimed a market cap more than 3x the pool high.")
        )
        if _BANNED.search(result["note"] or ""):
            raise ValueError("banned wording in burst fake-mcap note")
    else:
        result["note"] = (
            f"Promo burst: {burst['n_posts']} posts by {burst['n_accounts']} accounts "
            f"in a {window_min}-min window. Fake market-cap check ran on every post; none fired."
        )
    return result


def normalize_promo_text(text):
    """Same normalization x_scan uses for copied-text clusters."""
    return XS.normalize_text(text)


def promo_templates_in(norm_or_text):
    """Return the frozen template phrases present in already-normalized text."""
    if not norm_or_text:
        return []
    blob = norm_or_text if isinstance(norm_or_text, str) else ""
    # If it still looks raw, normalize once.
    if any(ch.isupper() for ch in blob) or "http" in blob.lower():
        blob = normalize_promo_text(blob)
    return [p for p in COPIED_PROMO_TEMPLATES if p in blob]


def _copied_promo_wording(n_posts, n_accounts, n_clusters, templates, checked_at):
    who = f"{n_posts} post" + ("s" if n_posts != 1 else "")
    accts = f"{n_accounts} account" + ("s" if n_accounts != 1 else "")
    bits = (
        f"{who} by {accts} used the same or near-duplicate promo wording "
        f"({n_clusters} cluster" + ("s" if n_clusters != 1 else "") + ")"
    )
    if templates:
        shown = " / ".join(f"'{t}'" for t in templates)
        bits += f", including {shown}"
    text = (
        f"{bits}. Supporting evidence of a shared caller network, "
        f"not a standalone Red Flag. "
        f"Checked {_fmt_when(checked_at)} {TZ_LABEL}."
    )
    if _BANNED.search(text):
        raise ValueError("banned wording in copied-promo note")
    return text


def check_copied_promo_text(posts, *, mint=None, min_accounts=COPIED_PROMO_MIN_ACCOUNTS,
                            checked_at=None):
    """Flag normalized near-duplicate promo text across accounts.

    Supporting evidence only: fires when at least min_accounts distinct
    accounts share a normalized text cluster, or share a frozen promo
    template ("tg eating massively", "dm for entry"). Never a standalone
    Red Flag and never public on its own. Retweets are excluded from
    clustering (same as x_scan). Account names are not put in the note.
    """
    checked_at = now_pt(checked_at)
    scoped = posts_for_mint(posts, mint) if mint else list(posts or [])
    clusters_map = {}  # norm -> {accounts, posts, templates, ids}
    template_posts = []
    for p in scoped:
        if not isinstance(p, dict):
            continue
        kind = str(p.get("kind") or "").lower()
        if kind == "retweet" or FMC.is_retweet(p):
            continue
        raw = p.get("text") or ""
        norm = p.get("norm_text") or normalize_promo_text(raw)
        author = p.get("author_id") or p.get("username")
        if not author or not norm or len(norm) < COPIED_PROMO_MIN_NORM_LEN:
            continue
        templates = promo_templates_in(norm)
        row = clusters_map.setdefault(norm, {
            "text": norm[:120],
            "accounts": set(),
            "post_ids": [],
            "templates": [],
        })
        row["accounts"].add(author)
        if p.get("id"):
            row["post_ids"].append(p.get("id"))
        for t in templates:
            if t not in row["templates"]:
                row["templates"].append(t)
        if templates:
            template_posts.append((author, p, templates))

    clusters = []
    for norm, row in clusters_map.items():
        n_acc = len(row["accounts"])
        if n_acc >= min_accounts:
            clusters.append({
                "text": row["text"],
                "n_accounts": n_acc,
                "n_posts": len(row["post_ids"]),
                "post_ids": row["post_ids"],
                "templates": row["templates"],
                "kind": "exact_norm",
            })
    # Template family: near-duplicates that share the frozen phrases even
    # when the surrounding wording is not an exact normalized match.
    tmpl_accounts = {}
    tmpl_ids = []
    tmpl_seen = []
    for author, p, tlist in template_posts:
        tmpl_accounts.setdefault(author, set()).update(tlist)
        if p.get("id"):
            tmpl_ids.append(p.get("id"))
        for t in tlist:
            if t not in tmpl_seen:
                tmpl_seen.append(t)
    if len(tmpl_accounts) >= min_accounts:
        # Only add if this family is not already fully represented by one exact cluster
        clusters.append({
            "text": " / ".join(tmpl_seen) or "promo template",
            "n_accounts": len(tmpl_accounts),
            "n_posts": len(tmpl_ids),
            "post_ids": tmpl_ids,
            "templates": tmpl_seen,
            "kind": "template_family",
        })
        # If an exact cluster already captured the same accounts, keep both
        # (exact + family) so the template is visible; reporting uses totals.

    clusters.sort(key=lambda c: (-c["n_accounts"], -c["n_posts"], c["kind"], c["text"]))
    # Unique accounts / posts across qualifying clusters
    accounts, post_ids = set(), []
    templates = []
    for c in clusters:
        # template_family accounts are only the template users; exact clusters
        # may include other copied promo. Count from cluster post ids + n_accounts
        # via re-walk is messy; use post_ids and re-derive accounts from scoped.
        for pid in c["post_ids"]:
            if pid not in post_ids:
                post_ids.append(pid)
        for t in c["templates"]:
            if t not in templates:
                templates.append(t)

    id_set = set(post_ids)
    for p in scoped:
        if p.get("id") in id_set:
            a = p.get("author_id") or p.get("username")
            if a:
                accounts.add(a)
    # If template family had accounts without ids, include them
    for author, p, tlist in template_posts:
        if len(tmpl_accounts) >= min_accounts:
            accounts.add(author)

    result = {
        "key": COPIED_PROMO_KEY,
        "fires": bool(clusters),
        "standalone": False,
        "public": False,
        "status": "compared" if scoped else "incomplete",
        "min_accounts": min_accounts,
        "n_posts": len(post_ids) or (len(template_posts) if clusters else 0),
        "n_accounts": len(accounts),
        "n_clusters": len(clusters),
        "templates": templates,
        "clusters": clusters,
        "mint": mint,
        "checked_at": checked_at.isoformat(timespec="seconds"),
        "timezone": "America/Dawson_Creek",
        "timezone_label": TZ_LABEL,
        "note": None,
    }
    if clusters:
        result["note"] = _copied_promo_wording(
            result["n_posts"], result["n_accounts"], result["n_clusters"],
            templates, checked_at,
        )
    else:
        result["note"] = "No copied or near-duplicate promo text across accounts."
    return result


def apply_auto_checks(posts, pool_series, pool_observations, *, mint=None, symbol=None,
                      review=None, checked_at=None, fallback_series=None,
                      pool_series_5min=None, fallback_series_5min=None,
                      pool_open_usd=None, quote_symbol=None):
    """Run automatic checks and merge review flags (serious_unresolved, notes).

    Copied-promo text is attached as supporting evidence only: it never
    sets serious_unresolved by itself and is never public on its own.

    When pool_series_5min (or fallback_series_5min) is passed, pool_series
    is treated as the official 1-minute series and the public bar is
    decided on that 1-minute result. A lone pool_series stays backward
    compatible (callers should pass 1-minute candles for official runs).
    """
    checked_at = now_pt(checked_at)
    review = dict(review or {})
    if pool_series_5min is not None or fallback_series_5min is not None:
        crash = check_posts_after_crash_public_bar(
            posts, pool_series, series_5min=pool_series_5min, mint=mint,
            symbol=symbol, checked_at=checked_at, fallback_series=fallback_series,
            fallback_series_5min=fallback_series_5min,
        )
    else:
        crash = check_posts_after_crash(
            posts, pool_series, mint=mint, symbol=symbol, checked_at=checked_at,
            fallback_series=fallback_series,
        )
    # Fast-alert uses the same official series as the public post-crash bar
    # (1-minute when the caller passed pool_series as 1-min).
    if pool_series_5min is not None or fallback_series_5min is not None:
        fast_series, fast_fallback = pool_series, fallback_series
    else:
        fast_series, fast_fallback = pool_series, fallback_series
    fast = check_fast_crash_alert(
        posts, fast_series, mint=mint, symbol=symbol, checked_at=checked_at,
        fallback_series=fast_fallback,
    )
    burst = check_burst_fake_mcaps(
        posts, pool_observations, mint=mint, symbol=symbol, checked_at=checked_at,
    )
    copied = check_copied_promo_text(posts, mint=mint, checked_at=checked_at)
    notes = []
    if review.get("review_notes_append"):
        notes.append(review["review_notes_append"])
    if crash.get("fires"):
        review["serious_unresolved"] = True
        if crash.get("note"):
            notes.append(crash["note"])
    if fast.get("fires"):
        review["serious_unresolved"] = True
        if fast.get("note"):
            notes.append(fast["note"])
    if burst.get("fires"):
        review["serious_unresolved"] = True
        fm = burst.get("fake_mcap_check")
        if fm:
            review["fake_mcap_check"] = fm
            ru = FMC.review_update(fm)
            if ru.get("review_notes_append") and ru["review_notes_append"] not in notes:
                notes.append(ru["review_notes_append"])
        if burst.get("note") and burst["note"] not in notes:
            notes.append(burst["note"])
    if copied.get("note") and copied["note"] not in notes and copied.get("fires"):
        notes.append(copied["note"])
    review["post_crash_check"] = crash
    review["fast_alert_check"] = fast
    review["burst_fake_mcap_check"] = burst
    review["copied_promo_text"] = copied
    # Dec 1 PM rules L and N (impossible multiple; stepped claims).
    series_for_ln, _origin = series_or_fallback(pool_series, fallback_series)
    if quote_symbol:
        try:
            import candle_spike as CSP
            filt = CSP.filter_series(series_for_ln, quote_symbol)
            series_for_ln = filt["ohlcv_list"]
            if filt.get("note"):
                review["spike_note"] = filt["note"]
        except Exception:
            pass
    try:
        import stepped_claims as STC
        stepped = STC.find(posts, mint=mint, symbol=symbol)
        review["stepped_claims_check"] = stepped
        if stepped.get("fires") and stepped.get("note") and stepped["note"] not in notes:
            notes.append(stepped["note"])
    except Exception:
        pass
    open_usd = pool_open_usd
    if open_usd is None and series_for_ln:
        first = series_for_ln[0]
        open_usd = _num(first.get("fdv_open_usd"))
    high_usd = None
    if series_for_ln:
        highs = [_num(r.get("fdv_high_usd") or r.get("fdv_close_usd")) for r in series_for_ln]
        highs = [h for h in highs if h is not None]
        if highs:
            high_usd = max(highs)
    if open_usd is not None and high_usd is not None:
        try:
            import impossible_multiple as IM
            im = IM.check_posts(
                posts, pool_high=high_usd, pool_open=open_usd,
                series=series_for_ln, mint=mint, symbol=symbol,
            )
            review["impossible_multiple_check"] = im
            if im.get("fires") and im.get("note") and im["note"] not in notes:
                notes.append(im["note"])
        except Exception:
            pass
    try:
        import entry_then_quote_claim as EQC
        eqc = EQC.check_posts(posts, series=series_for_ln, mint=mint, symbol=symbol)
        review["entry_then_quote_claim_check"] = eqc
        if eqc.get("fires") and eqc.get("note") and eqc["note"] not in notes:
            notes.append(eqc["note"])
    except Exception:
        pass
    if notes:
        # unique, stable order
        seen, uniq = set(), []
        for n in notes:
            if n and n not in seen:
                seen.add(n)
                uniq.append(n)
        review["review_notes_append"] = " ".join(uniq)
    return review


def review_update(crash=None, burst=None, copied=None):
    """Map fired checks onto research.classify() review flags.

    Copied-promo evidence is attached but does not set serious_unresolved.
    """
    out = {}
    notes = []
    if crash and crash.get("fires"):
        out["serious_unresolved"] = True
        out["post_crash_check"] = crash
        if crash.get("note"):
            notes.append(crash["note"])
    if burst and burst.get("fires"):
        out["serious_unresolved"] = True
        out["burst_fake_mcap_check"] = burst
        if burst.get("fake_mcap_check"):
            out["fake_mcap_check"] = burst["fake_mcap_check"]
        if burst.get("note"):
            notes.append(burst["note"])
    if copied and copied.get("fires"):
        out["copied_promo_text"] = copied
        if copied.get("note"):
            notes.append(copied["note"])
    if notes:
        out["review_notes_append"] = " ".join(notes)
    return out


if __name__ == "__main__":
    import argparse, json, sys
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--help-thresholds", action="store_true")
    args = ap.parse_args()
    print(json.dumps({
        "CRASH_DROP_PCT": CRASH_DROP_PCT,
        "CRASH_PUBLIC_MIN_ACCOUNTS": CRASH_PUBLIC_MIN_ACCOUNTS,
        "CRASH_PUBLIC_MIN_POSTS": CRASH_PUBLIC_MIN_POSTS,
        "BURST_MIN_POSTS": BURST_MIN_POSTS,
        "BURST_MIN_ACCOUNTS": BURST_MIN_ACCOUNTS,
        "BURST_WINDOW_MIN": BURST_WINDOW_MIN,
        "PUBLIC_BAR_CANDLE_AGGREGATE": PUBLIC_BAR_CANDLE_AGGREGATE,
        "frozen_at": "2026-11-16T21:00:00-07:00",
        "public_bar_frozen_at": "2026-11-17T15:21:00-07:00",
        "public_bar_1min_at": "2026-11-18T20:58:00-07:00",
    }, indent=2))
