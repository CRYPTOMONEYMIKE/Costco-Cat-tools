#!/usr/bin/env python3
"""Stale current-value Red Flag check (added Nov 21, 2026, 3:29 PM Pacific).

Mike approved the 2:41 PM Red Flags suggestions ("Always do this") and said
Red Flags should be a time priority at scan time.

A promotional post trips this check when it states a *current* / "now"
market cap, price, or multiple (for example "Now 515K" or "sitting at
300k mc") and the pool FDV on the nearest 1-minute candle at the post's
time is more than 3x lower than the stated figure — even when that figure
is at or below the pool's all-time high.

This is distinct from fake_mcap_check, which only fires when a claim is
more than 3x the historical pool high.

Pure functions: no network, no Telegram, no file writes. Skip logic
matches fake_mcap_check (retweets, prediction-style posts, multi-token
posts). Missing post time or missing candle data does not fire; the
result is marked incomplete. Wording is facts-only (no scam/rug/fraud/liar).
Times are Pacific / Vancouver (America/Dawson_Creek).

A single firing post is recorded. A token only counts as public under the
same floor as post-crash flags: >=2 accounts or >=3 firing posts.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import fake_mcap_check as FMC
import promo_pattern_flags as PPF

PT = ZoneInfo("America/Dawson_Creek")
RATIO_LIMIT = 3.0
KEY = "stale_current_claim"
TZ_LABEL = "Vancouver time"
CANDLE_SECONDS = 60
PUBLIC_MIN_ACCOUNTS = PPF.CRASH_PUBLIC_MIN_ACCOUNTS  # 2
PUBLIC_MIN_POSTS = PPF.CRASH_PUBLIC_MIN_POSTS        # 3

_NUM = FMC._NUM
_UNIT = FMC._UNIT
_BANNED = re.compile(
    r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid\s*shill\w*|avoid\w*|liar\w*|lying|lies)\b"
)

# "Now 515K", "now at $300k mc", "sitting at 300k mc", "currently 200K",
# "just hit 515K", "is at 515K FDV"
_CURRENT_AMOUNT = re.compile(
    r"(?i)(?:\b(?:now|currently|right\s+now|atm)\b(?:\s*(?:at|is)\b)?\s*|\bsitting\s+at\s+|\bjust\s+(?:hit|reached)\s+|\bis\s+at\s+)"
    r"\$?\s*" + _NUM + r"\s*" + _UNIT + r"?(?:\s*(?:mc(?:ap)?|market\s*cap|fdv))?"
)

# "515K now", "$300k mc now", "300k market cap currently"
_AMOUNT_THEN_CURRENT = re.compile(
    r"(?i)\$?\s*" + _NUM + r"\s*" + _UNIT + r"?(?:\s*(?:mc(?:ap)?|market\s*cap|fdv))?"
    r"\s+(?:now|currently|right\s+now|atm)\b"
)

# "now 20x" / "sitting at 15x" — recorded, only used if a base figure can convert it
_CURRENT_MULTIPLE = re.compile(
    r"(?i)(?:\b(?:now|currently|right\s+now|atm)\b(?:\s*(?:at|is)\b)?\s*|\bsitting\s+at\s+|\bjust\s+(?:hit|reached)\s+)"
    r"(\d+(?:\.\d+)?)\s*[xX×]"
)

# Broader than fake_mcap: "going to 1M" has no $ / verb after "to".
_STALE_PREDICTION = re.compile(
    r"(?i)(?:\bgoing\s+to\s+\$?\d|\bheading\s+(?:to|for)\s+\$?\d)"
)

# A past call / entry basis: "called $UrAnus at 81K", "called at 81K", "entry 81K"
_BASE_AMOUNT = re.compile(
    r"(?i)(?:called(?:\s+\$?\w+)?\s+at|called\s+at|entry(?:\s+(?:at|of))?)\s+"
    r"\$?\s*" + _NUM + r"\s*" + _UNIT + r"?"
)

# "35K to 85K", "35k->85k", "from 35K to 85K", "35K—85K". End value is current.
_AMT = r"\$?\s*" + _NUM + r"\s*" + _UNIT + r"?"
_RANGE_AMOUNT = re.compile(
    r"(?i)(?:\bfrom\s+)?" + _AMT + r"\s*(?:to|->|→|—|–|-)\s*" + _AMT
    + r"(?:\s*(?:mc(?:ap)?|market\s*cap|fdv))?"
)


def is_prediction_post(text) -> bool:
    """Reuse fake_mcap prediction phrases, plus 'going to 1M' / 'heading to 500k'."""
    if FMC.is_prediction_post(text):
        return True
    return bool(text and _STALE_PREDICTION.search(text))


def now_pt(now=None) -> datetime:
    return FMC.now_pt(now)


def _num(v):
    return FMC._num(v)


def fmt_usd(x):
    return FMC.fmt_usd(x)


def _fmt_when(t):
    t = now_pt(t)
    try:
        return t.strftime("%-I:%M %p")
    except ValueError:
        return t.strftime("%I:%M %p").lstrip("0")


def parse_current_claims(text):
    """Extract current / 'now' USD market-cap figures (and convertible multiples).

    Past figures such as "called at 81K" are not current claims. Volume
    figures are ignored. Range-style claims such as "35K to 85K",
    "35k->85k", or "from 35K to 85K" use the end value (85K) as the
    claimed current figure, even without now/currently/just-hit language.
    """
    if not text or not isinstance(text, str):
        return []
    found = []
    used = set()

    def _add(val, span, start, end, kind):
        if not val or val < 100:
            return
        if FMC.is_volume_figure(text, start, end):
            return
        key = (round(val, 2), kind)
        if key in used:
            return
        used.add(key)
        found.append({"claimed_usd": val, "span": (span or "").strip(), "kind": kind})

    for cre in (_CURRENT_AMOUNT, _AMOUNT_THEN_CURRENT):
        for m in cre.finditer(text):
            # groups: both patterns have num then optional unit as first two groups
            # that actually participate — but lookbehind words are non-capturing,
            # so group(1) is the number and group(2) is the unit.
            val = FMC.parse_usd_amount(m.group(1), m.group(2))
            _add(val, m.group(0), m.start(), m.end(), "current_amount")

    for m in _RANGE_AMOUNT.finditer(text):
        # groups: start num/unit, then end num/unit
        end = FMC.parse_usd_amount(m.group(3), m.group(4))
        start = FMC.parse_usd_amount(m.group(1), m.group(2))
        if end:
            _add(end, m.group(0), m.start(), m.end(), "range_reached")

    bases = []
    for m in _BASE_AMOUNT.finditer(text):
        val = FMC.parse_usd_amount(m.group(1), m.group(2))
        if val:
            bases.append(val)
    base = max(bases) if bases else None

    for m in _CURRENT_MULTIPLE.finditer(text):
        try:
            mult = float(m.group(1))
        except (TypeError, ValueError):
            continue
        if not (1 < mult <= 100000):
            continue
        if base:
            _add(base * mult, m.group(0), m.start(), m.end(), "current_multiple")
        else:
            # No convertible USD figure; recorded so callers can see it, but
            # check() will not fire on a multiple with no dollar value.
            found.append({
                "claimed_usd": None,
                "multiple": mult,
                "span": m.group(0).strip(),
                "kind": "current_multiple",
            })

    # De-dup identical USD values, prefer an explicit current_amount span
    out, seen = [], set()
    found.sort(key=lambda r: (0 if r["kind"] in ("current_amount", "range_reached") else 1, -(r.get("claimed_usd") or 0)))
    for row in found:
        key = round(row["claimed_usd"], 2) if row.get("claimed_usd") else ("mult", row.get("multiple"))
        if key in seen:
            continue
        seen.add(key)
        out.append(row)
    return out


def _series_from_observations(pool_observations, supply=None):
    """Normalize pool_observations into a time series of FDV points."""
    obs = list(pool_observations or [])
    # A lone OHLCV wrapper dict (as stored in run files) is accepted.
    if len(obs) == 1 and isinstance(obs[0], dict) and obs[0].get("ohlcv_list") is not None:
        pass
    elif isinstance(pool_observations, dict) and pool_observations.get("ohlcv_list") is not None:
        obs = [pool_observations]
    return PPF.normalize_series(obs, supply=supply, source="GeckoTerminal 1-minute OHLCV")


def nearest_candle_fdv(pool_observations, post_time, *, supply=None):
    """FDV of the nearest 1-minute candle to post_time.

    Prefers the candle whose 60-second window contains the post time
    (GeckoTerminal 1-minute bars are timestamped at the open). Otherwise
    the closest bar by time. Returns (fdv_usd, candle_ts, source) or
    (None, None, None).
    """
    if post_time is None:
        return None, None, None
    t = now_pt(post_time)
    series = _series_from_observations(pool_observations, supply=supply)
    if not series:
        return None, None, None

    best = None
    best_key = None
    window = timedelta(seconds=CANDLE_SECONDS)
    for row in series:
        ts = row["ts"]
        val = _num(row.get("fdv_close_usd") or row.get("fdv_high_usd"))
        if val is None:
            continue
        src = row.get("source") or "GeckoTerminal 1-minute OHLCV"
        if ts <= t < ts + window:
            # Bar timestamped at the open (GeckoTerminal 1m). This is official.
            key = (0, abs((t - ts).total_seconds()))
        else:
            # Otherwise the closest bar by time (not treated as contained).
            end = ts + window
            if t < ts:
                dist = (ts - t).total_seconds()
            else:
                dist = (t - end).total_seconds()
            key = (1, dist)
        if best is None or key < best_key:
            best = (val, ts, src)
            best_key = key
    if best is None:
        return None, None, None
    return best


def wording(claimed_usd, pool_usd, ratio, claimed_span, claimed_source,
            pool_source, post_time, candle_time, checked_at):
    """Facts-only sentence. Names the claim, the pool value at claim time, the ratio, and Pacific times."""
    post_when = _fmt_when(post_time) if post_time is not None else _fmt_when(checked_at)
    candle_when = _fmt_when(candle_time) if candle_time is not None else post_when
    ratio_txt = f"{ratio:.1f}x" if ratio < 100 else f"{ratio:.0f}x"
    span = f" ({claimed_span})" if claimed_span else ""
    src = f" ({claimed_source})" if claimed_source and claimed_source not in ("promotional post",) else ""
    text = (
        f"A promotional post stated a current market cap of {fmt_usd(claimed_usd)}"
        f"{span}{src} at {post_when} {TZ_LABEL}. "
        f"{pool_source} showed a pool FDV of {fmt_usd(pool_usd)} on the nearest "
        f"1-minute candle ({candle_when} {TZ_LABEL}). "
        f"The stated figure is {ratio_txt} the pool value at claim time."
    )
    if _BANNED.search(text) or FMC._BANNED.search(text):
        raise ValueError("banned wording in stale-claim note")
    return text


def _empty_result(*, status, fires=False, ignore_reason=None, note=None,
                  checked_at=None, mint=None, symbol=None, post_time=None,
                  claimed_source="promotional post"):
    checked_at = now_pt(checked_at)
    rec = {
        "key": KEY,
        "fires": fires,
        "status": status,
        "ignore_reason": ignore_reason,
        "claimed_usd": None,
        "claimed_source": claimed_source,
        "claimed_span": None,
        "pool_usd": None,
        "pool_source": None,
        "pool_at": None,
        "ratio": None,
        "ratio_limit": RATIO_LIMIT,
        "post_time": now_pt(post_time).isoformat(timespec="seconds") if post_time is not None else None,
        "checked_at": checked_at.isoformat(timespec="seconds"),
        "timezone": "America/Dawson_Creek",
        "timezone_label": TZ_LABEL,
        "mint": mint,
        "symbol": symbol,
        "claims": [],
        "note": note,
        "n_posts": 0,
        "n_accounts": 0,
        "public": False,
        "standalone": True,
    }
    return rec


def check(post_text, pool_observations, post_time=None, mint=None, symbol=None,
          *, claimed_source="promotional post", checked_at=None, supply=None,
          post=None):
    """Compare a current/'now' claim in post_text to the pool FDV at post_time.

    pool_observations: 1-minute series (list of {ts, fdv_usd} or an
    {'ohlcv_list', 'supply', 'source'} wrapper). Current snapshots without
    a timestamp cannot be used.

    Optional post= is an x_scan post dict. Retweets, prediction-style
    posts, and posts naming more than one token are ignored
    (fires=False, status='ignored').
    """
    checked_at = now_pt(checked_at)
    if post and not post_text:
        post_text = post.get("text") or ""
    if post is not None and post_time is None:
        post_time = PPF.post_time(post)

    ok, ignore_reason = FMC.claim_post_eligible(
        post=post, text=post_text, mint=mint, symbol=symbol,
    )
    if ok and is_prediction_post(post_text):
        ok, ignore_reason = False, "prediction"
    if not ok:
        return _empty_result(
            status="ignored",
            ignore_reason=ignore_reason,
            note=f"Stale-claim check skipped: {ignore_reason.replace('_', ' ')}.",
            checked_at=checked_at, mint=mint, symbol=symbol, post_time=post_time,
            claimed_source=claimed_source,
        )

    claims = parse_current_claims(post_text or "")
    usd_claims = [c for c in claims if _num(c.get("claimed_usd"))]
    claimed = max((c["claimed_usd"] for c in usd_claims), default=None)
    claimed_span = None
    claimed_kind = None
    for c in usd_claims:
        if c["claimed_usd"] == claimed:
            claimed_span = c.get("span")
            claimed_kind = c.get("kind")
            break

    result = _empty_result(
        status="incomplete",
        checked_at=checked_at, mint=mint, symbol=symbol, post_time=post_time,
        claimed_source=claimed_source,
    )
    result["claims"] = claims
    result["claimed_usd"] = claimed
    result["claimed_span"] = claimed_span
    if claimed_span:
        result["claimed_source"] = f"{claimed_source}: {claimed_span}"

    if claimed is None:
        if claims:
            result["status"] = "incomplete"
            result["note"] = "Current multiple has no convertible dollar figure; check not applied."
        else:
            result["status"] = "no_current_claim"
            result["note"] = "No current market-cap, price, or convertible multiple stated."
        return result

    if post_time is None:
        result["note"] = "Post time missing; check not applied."
        return result

    pool, candle_ts, pool_src = nearest_candle_fdv(
        pool_observations, post_time, supply=supply,
    )
    result["pool_usd"] = pool
    result["pool_source"] = pool_src
    result["pool_at"] = candle_ts.isoformat(timespec="seconds") if candle_ts is not None else None
    if pool is None or candle_ts is None:
        result["note"] = "Pool value at claim time missing; check not applied."
        return result

    ratio = claimed / pool
    result["ratio"] = ratio
    result["status"] = "compared"
    result["fires"] = ratio > RATIO_LIMIT
    result["note"] = wording(
        claimed, pool, ratio, claimed_span, claimed_source,
        pool_src or "pool data", post_time, candle_ts, checked_at,
    )
    if result["fires"]:
        result["n_posts"] = 1
        result["n_accounts"] = 1
        result["public"] = meets_public_bar(result)
    return result


def meets_public_bar(result) -> bool:
    """True when a fired stale-claim flag may go to the public Red Flags topic / X."""
    if not result or not result.get("fires"):
        return False
    n_posts = int(result.get("n_posts") or 0)
    n_accounts = int(result.get("n_accounts") or 0)
    return n_accounts >= PUBLIC_MIN_ACCOUNTS or n_posts >= PUBLIC_MIN_POSTS


def check_posts(posts, pool_observations, *, mint=None, symbol=None,
                checked_at=None, supply=None, claimed_source="promotional post"):
    """Run check() on each post and aggregate firing current-value claims.

    Public bar: >=2 accounts or >=3 firing posts (same floor as post-crash).
    """
    checked_at = now_pt(checked_at)
    scoped = PPF.posts_for_mint(posts, mint) if mint else list(posts or [])
    per_post = []
    firing = []
    for p in scoped:
        if not isinstance(p, dict):
            continue
        r = check(
            p.get("text") or "", pool_observations,
            post_time=PPF.post_time(p), mint=mint, symbol=symbol,
            claimed_source=claimed_source, checked_at=checked_at,
            supply=supply, post=p,
        )
        r["post_id"] = p.get("id")
        r["username"] = p.get("username")
        r["url"] = p.get("url")
        per_post.append(r)
        if r.get("fires"):
            firing.append((p, r))

    accounts = []
    for p, r in firing:
        a = p.get("author_id") or p.get("username")
        if a and a not in accounts:
            accounts.append(a)

    result = {
        "key": KEY,
        "fires": bool(firing),
        "status": "compared" if scoped else "incomplete",
        "standalone": True,
        "public": False,
        "public_reason": None,
        "n_posts": len(firing),
        "n_accounts": len(accounts),
        "ratio_limit": RATIO_LIMIT,
        "checked_at": checked_at.isoformat(timespec="seconds"),
        "timezone": "America/Dawson_Creek",
        "timezone_label": TZ_LABEL,
        "mint": mint,
        "symbol": symbol,
        "claims": [r for _, r in firing],
        "n_posts_checked": len(per_post),
        "note": None,
        "claimed_usd": None,
        "pool_usd": None,
        "ratio": None,
        "pool_source": None,
    }
    if firing:
        best = max(firing, key=lambda item: (item[1].get("ratio") or 0, item[1].get("claimed_usd") or 0))[1]
        result["claimed_usd"] = best.get("claimed_usd")
        result["pool_usd"] = best.get("pool_usd")
        result["ratio"] = best.get("ratio")
        result["pool_source"] = best.get("pool_source")
        result["public"] = meets_public_bar(result)
        head = best.get("note") or "A promotional post stated a current market cap more than 3x the pool value at claim time."
        if len(firing) > 1:
            head = (
                f"{len(firing)} post{'s' if len(firing) != 1 else ''} by "
                f"{len(accounts)} account{'s' if len(accounts) != 1 else ''} "
                f"stated a current market cap more than 3x the pool value at the time of the post. "
                + head
            )
        result["note"] = head
        if not result["public"]:
            result["public_reason"] = (
                f"Below public bar: {len(firing)} post"
                f"{'' if len(firing) == 1 else 's'}, {len(accounts)} account"
                f"{'' if len(accounts) == 1 else 's'} "
                f"(need {PUBLIC_MIN_ACCOUNTS} accounts or {PUBLIC_MIN_POSTS} posts). "
                f"Kept private."
            )
        if _BANNED.search(result["note"] or "") or FMC._BANNED.search(result["note"] or ""):
            raise ValueError("banned wording in stale-claim note")
    elif not _series_from_observations(pool_observations, supply=supply):
        result["status"] = "incomplete"
        result["note"] = "Pool series missing; check not applied."
    else:
        result["note"] = "No current market-cap claims more than 3x the pool value at post time."
    return result


def review_update(result):
    """Map a fired check onto research.classify() review flags. No-op if it did not fire."""
    if not result or not result.get("fires"):
        return {}
    return {
        "serious_unresolved": True,
        "stale_claim_check": result,
        "review_notes_append": result.get("note"),
    }


if __name__ == "__main__":
    import argparse, json, sys
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--text", required=True)
    ap.add_argument("--post-time", help="ISO time or unix timestamp of the post")
    ap.add_argument("--pool-usd", type=float, help="Pool FDV at post time (skips series)")
    ap.add_argument("--symbol")
    ap.add_argument("--mint")
    args = ap.parse_args()
    post_time = args.post_time
    if post_time and re.fullmatch(r"\d+(?:\.\d+)?", post_time):
        post_time = float(post_time)
    if args.pool_usd is not None:
        if post_time is None:
            sys.exit("Need --post-time with --pool-usd")
        t = now_pt(PPF.parse_time(post_time) if not isinstance(post_time, (int, float)) else post_time)
        obs = [{"ts": t, "fdv_usd": args.pool_usd, "source": "pool data"}]
        r = check(args.text, obs, post_time=t, mint=args.mint, symbol=args.symbol)
    else:
        sys.exit("Need --text and --pool-usd (plus --post-time)")
    print(json.dumps(r, indent=2, default=str))
