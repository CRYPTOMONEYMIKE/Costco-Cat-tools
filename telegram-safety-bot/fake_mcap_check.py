#!/usr/bin/env python3
"""Fake market-cap Red Flag check (added Nov 11, 2026).

A promotional post trips this standard Red Flag when it claims a market cap more
than 3x the pool's observed all-time high — the highest FDV/market-cap figure
seen in the pool / DexScreener / GeckoTerminal data supplied at check time.

Pure functions: no network, no Telegram, no file writes. Frozen Possible Mooners
and Worth a Second Look thresholds are not touched.

The check records the claimed value, the pool high, the ratio, the source of
each figure, and the check time (Pacific / Vancouver time, never UTC). Wording
is facts-only and names the source that provided the lower figure.

From Nov 17, 2026 3:21 PM Pacific (Mike approved "Do suggestions"): ignore
retweets, ignore prediction-style posts ("I think it hits $X", "could hit",
"going to", and close variants), and only use a post that names a single
token (or names no other token besides the one being checked).

From Nov 18, 2026 8:39 AM Pacific (Mike approved "Do suggestions"): ignore
dollar figures that are volume ("Vol" / "1h Vol" / "5m vol"), and only
compare a claimed market cap against the pool's historical high — never
against a current / today's price snapshot. Missing historical high is
incomplete and does not fire.
"""
from __future__ import annotations

import math
import re
from datetime import datetime
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Dawson_Creek")
RATIO_LIMIT = 3.0
KEY = "claimed_mcap_exceeds_pool_high"
TZ_LABEL = "Vancouver time"

# "$363K MC", "$12.1M market cap", "$7.1K to $12.1M MC", "MC: $72.4K"
_UNIT = r"([kKmMbB])"
_NUM = r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)"
_CLAIM = re.compile(
    r"\$\s*" + _NUM + r"\s*" + _UNIT + r"?(?=\s|,|$|[xX×]|MC|mc|Mc)"
    r"|(?<![A-Z])(?:MC(?:AP)?|market\s*cap|FDV|fdv)\s*[:\-]?\s*\$?\s*" + _NUM + r"\s*" + _UNIT + r"?",
    re.I,
)
_TO_RANGE = re.compile(
    r"\$\s*" + _NUM + r"\s*" + _UNIT + r"?\s+(?:to|→|->)\s+\$\s*" + _NUM + r"\s*" + _UNIT + r"?",
    re.I,
)
_BANNED = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")
_RT_PREFIX = re.compile(r"(?i)^\s*RT\s+@")
# Prediction-style language. Frozen Nov 17, 2026 3:21 PM Pacific.
_PREDICTION = re.compile(
    r"(?i)(?:"
    r"\bi\s+think\b|"
    r"\bi\s+bet\b|"
    r"\b(?:prediction|forecast)\b|"
    r"\b(?:could|might|may|should)\s+(?:hit|reach|get|see|go)\b|"
    r"\b(?:will|gonna)\s+(?:hit|reach|get|see|go)\b|"
    r"\bgoing\s+to\s+(?:hit|reach|get|see|go|\$)|"
    r"\b(?:aiming|headed)\s+for\b|"
    r"\bnext\s+stop\b"
    r")"
)
_TICKER_RE = re.compile(r"\$([A-Za-z][A-Za-z0-9]{1,14})\b")
_MINT_RE = re.compile(r"(?<![A-Za-z0-9/._-])([1-9A-HJ-NP-Za-km-z]{32,44})(?![A-Za-z0-9])")
# Volume context: "1h Vol: $712.4K", "5m vol at call: $29,566". Frozen Nov 18, 2026 8:39 AM Pacific.
_VOL_NEAR = re.compile(r"(?i)\bvol(?:ume)?\b")
# Current / today's price snapshots must not be used as the pool high.
_CURRENT_SOURCE = re.compile(r"(?i)\b(current|now|today'?s|spot|live\s+snapshot)\b")
_CURRENT_KINDS = frozenset({"current", "snapshot", "spot", "now", "today"})
_HISTORICAL_KINDS = frozenset({"historical_high", "pool_high", "ath", "high", "historical"})


def now_pt(now=None) -> datetime:
    if now is None:
        return datetime.now(PT)
    if isinstance(now, (int, float)):
        return datetime.fromtimestamp(now, PT)
    if now.tzinfo is None:
        return now.replace(tzinfo=PT)
    return now.astimezone(PT)


def iso_pt(now=None) -> str:
    return now_pt(now).isoformat(timespec="seconds")


def _num(v):
    if isinstance(v, bool) or v is None:
        return None
    if not isinstance(v, (int, float)):
        try:
            v = float(str(v).replace(",", "").replace("$", "").strip())
        except (TypeError, ValueError):
            return None
    return float(v) if math.isfinite(v) and v > 0 else None


def parse_usd_amount(number, unit=None):
    n = _num(number)
    if n is None:
        return None
    mult = {None: 1, "": 1, "k": 1e3, "m": 1e6, "b": 1e9}
    key = (unit or "").lower() or None
    if key not in mult:
        return None
    return n * mult[key]


def _amount_segment(text, start, end):
    """The line (or pipe-separated field) that contains this dollar amount.

    Keeps 'MC: $104.5K' on the next line from being tainted by '1h Vol: $712.4K'.
    """
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    if line_end < 0:
        line_end = len(text)
    line = text[line_start:line_end]
    rel_start = start - line_start
    rel_end = end - line_start
    last = 0
    fields = []
    for i, ch in enumerate(line):
        if ch == "|":
            fields.append((last, i))
            last = i + 1
    fields.append((last, len(line)))
    for a, b in fields:
        if a <= rel_start and rel_end <= b:
            return line[a:b]
    return line


def is_volume_figure(text, start, end, *, left=48, right=24) -> bool:
    """True when a dollar amount sits next to Vol / volume wording."""
    if not text:
        return False
    return bool(_VOL_NEAR.search(_amount_segment(text, start, end)))


def is_current_snapshot(obs) -> bool:
    """True for a current / today's price, which must not be the pool high."""
    if not isinstance(obs, dict):
        return False
    if obs.get("is_current") is True:
        return True
    if obs.get("is_historical") is True:
        return False
    kind = str(obs.get("kind") or obs.get("role") or "").lower().strip()
    if kind in _CURRENT_KINDS:
        return True
    if kind in _HISTORICAL_KINDS:
        return False
    src = str(obs.get("source") or "")
    if _CURRENT_SOURCE.search(src):
        return True
    return False


def is_historical_high_obs(obs) -> bool:
    """True when the observation is a pool historical high, not a live price.

    An explicit pool_high_usd counts unless the source/kind says it is
    current. A bare fdv_usd / market_cap_usd / value without a historical
    marker does not count — that was today's false-alarm path.
    """
    if not isinstance(obs, dict) or is_current_snapshot(obs):
        return False
    kind = str(obs.get("kind") or obs.get("role") or "").lower().strip()
    if kind in _HISTORICAL_KINDS or obs.get("is_historical") is True:
        return True
    if obs.get("pool_high_usd") is not None:
        return True
    return False


def fmt_usd(x):
    x = _num(x)
    if x is None:
        return "unknown"
    for div, s in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if x >= div:
            v = x / div
            return f"${v:.1f}{s}" if v < 10 or not float(v).is_integer() else f"${v:.0f}{s}"
    return f"${x:,.0f}"



def is_retweet(post=None, text=None) -> bool:
    """True for a retweet (kind, referenced_tweets type, or 'RT @' prefix)."""
    if isinstance(post, dict):
        kind = str(post.get("kind") or "").lower()
        if kind == "retweet":
            return True
        if post.get("is_retweet") is True:
            return True
        refs = post.get("referenced_tweets") or []
        for r in refs:
            typ = r.get("type") if isinstance(r, dict) else None
            if typ == "retweeted":
                return True
        if text is None:
            text = post.get("text") or ""
    return bool(_RT_PREFIX.match(text or ""))


def is_prediction_post(text) -> bool:
    """True when the text is a forecast, not a current/past market-cap claim."""
    return bool(text and _PREDICTION.search(text))


def _tickers_from(post, text):
    if isinstance(post, dict) and post.get("tickers"):
        return [str(t).upper().lstrip("$") for t in post.get("tickers") or [] if t]
    return [t.upper() for t in _TICKER_RE.findall(text or "")]


def _mints_from(post, text):
    out = []
    if isinstance(post, dict):
        for key in ("mints", "mints_via_referenced"):
            for m in post.get(key) or []:
                if m and m not in out:
                    out.append(m)
        if out:
            return out
    try:
        import x_scan as XS
        return list(XS.find_mints(text or ""))
    except Exception:
        for m in _MINT_RE.findall(text or ""):
            if m not in out:
                out.append(m)
        return out


def named_token_ids(post=None, text=None, mint=None, symbol=None):
    """Set of token identities named by the post.

    The mint/symbol under check collapse to 'SELF'. Other mints or tickers
    stay distinct, so a leaderboard post that names GTAVI next to another
    mint is not a single-token post.
    """
    if isinstance(post, dict) and text is None:
        text = post.get("text") or ""
    text = text or ""
    sym = (symbol or "").upper().lstrip("$")
    ids = set()
    for m in _mints_from(post, text):
        ids.add("SELF" if mint and m == mint else f"mint:{m}")
    for t in _tickers_from(post, text):
        ids.add("SELF" if sym and t == sym else f"ticker:{t}")
    return ids


def names_single_token(post=None, text=None, mint=None, symbol=None) -> bool:
    """Allow posts that name only the checked token, or that name no token
    (operator already scoped the text to one mint). Reject 2+ tokens, or one
    named token that is not the mint/symbol under check.
    """
    ids = named_token_ids(post=post, text=text, mint=mint, symbol=symbol)
    if not ids:
        return True
    if mint or symbol:
        return ids == {"SELF"}
    return len(ids) == 1


def claim_post_eligible(post=None, text=None, mint=None, symbol=None):
    """(ok, reason). reason is a short machine tag when not eligible."""
    if isinstance(post, dict) and text is None:
        text = post.get("text") or ""
    text = text if text is not None else ""
    if is_retweet(post, text):
        return False, "retweet"
    if is_prediction_post(text):
        return False, "prediction"
    if not names_single_token(post=post, text=text, mint=mint, symbol=symbol):
        return False, "multi_token"
    return True, None


def parse_claimed_mcaps(text):
    """Extract claimed USD market-cap figures from promotional post text.

    For 'from $X to $Y MC' ranges, the reached/current figure (Y) is the claim
    compared against the pool. All parsed values are returned; assess() uses the
    highest claimed figure.
    """
    if not text or not isinstance(text, str):
        return []
    found = []
    used = set()
    for m in _TO_RANGE.finditer(text):
        if is_volume_figure(text, m.start(), m.end()):
            continue
        reached = parse_usd_amount(m.group(3), m.group(4))
        start = parse_usd_amount(m.group(1), m.group(2))
        if reached:
            found.append({
                "claimed_usd": reached,
                "span": m.group(0),
                "kind": "range_reached",
                "range_from_usd": start,
            })
            used.add(m.span())
    for m in _CLAIM.finditer(text):
        if any(m.start() >= a and m.end() <= b for a, b in used):
            continue
        if is_volume_figure(text, m.start(), m.end()):
            continue
        if m.group(1) is not None:
            val = parse_usd_amount(m.group(1), m.group(2))
            span = m.group(0)
        else:
            val = parse_usd_amount(m.group(3), m.group(4))
            span = m.group(0)
        if not val:
            continue
        # Skip tiny bare numbers that are clearly not market caps (e.g. "2x")
        if val < 100:
            continue
        found.append({"claimed_usd": val, "span": span.strip(), "kind": "absolute"})
    # de-dup identical values, keep first span
    out, seen = [], set()
    for row in found:
        key = round(row["claimed_usd"], 2)
        if key in seen:
            continue
        seen.add(key)
        out.append(row)
    return out


def fdv_high_from_ohlcv(ohlcv_list, supply, source, price_unit="usd",
                        quote_symbol=None, converted=False, spike_ratio=None):
    """Highest FDV implied by OHLCV highs. ohlcv rows: [ts, open, high, low, close, volume].

    price_unit='usd' means the candle prices are already in USD. supply is token
    units (e.g. ~1e9 for a typical pump.fun mint). Returns None if unusable.

    Dec 1 rule O: for STONK / non-SOL-USD quotes (or converted quote-token
    candles), single-candle spikes (>5x both neighbours, configurable)
    are ignored when picking the high.
    """
    supply = _num(supply)
    if not supply or not ohlcv_list:
        return None
    spike_note = None
    n_spikes = 0
    try:
        import candle_spike as CSP
        ohlcv_list, spike_note, filt = CSP.apply_to_ohlcv(
            ohlcv_list, quote_symbol, converted=converted,
            spike_ratio=spike_ratio or CSP.SPIKE_RATIO,
        )
        n_spikes = (filt or {}).get("n_ignored") or 0
    except Exception:
        spike_note = None
    highs = []
    peak_ts = None
    peak = None
    for row in ohlcv_list:
        if not isinstance(row, (list, tuple)) or len(row) < 5:
            continue
        high = _num(row[2])
        if high is None:
            continue
        fdv = high * supply
        highs.append(fdv)
        if peak is None or fdv > peak:
            peak, peak_ts = fdv, row[0]
    if peak is None:
        return None
    when = None
    if peak_ts is not None:
        try:
            when = now_pt(float(peak_ts)).isoformat(timespec="seconds")
        except (TypeError, ValueError, OSError):
            when = None
    out = {
        "pool_high_usd": peak,
        "source": source,
        "observed_at": when,
        "n_candles": len(highs),
        "price_unit": price_unit,
        "supply_used": supply,
    }
    if spike_note:
        out["spike_note"] = spike_note
        out["n_spikes_ignored"] = n_spikes
    return out


def pool_observed_high(observations):
    """Pick the all-time high among supplied *historical* pool observations.

    Only historical highs count (explicit pool_high_usd, kind=historical_high,
    or is_historical=True). Current / today's snapshots — including
    DexScreener (current) fdv_usd — are ignored. The official pool high is
    the maximum historical figure, so a claim has to clear 3x even the peak.
    """
    rows = []
    for obs in observations or []:
        if not isinstance(obs, dict) or not is_historical_high_obs(obs):
            continue
        val = _num(obs.get("pool_high_usd") or obs.get("fdv_usd") or obs.get("market_cap_usd") or obs.get("value"))
        if val is None:
            continue
        rows.append({
            "pool_high_usd": val,
            "source": obs.get("source") or "unspecified pool source",
            "observed_at": obs.get("observed_at"),
        })
    if not rows:
        return None, []
    best = max(rows, key=lambda r: r["pool_high_usd"])
    lowest = min(rows, key=lambda r: r["pool_high_usd"])
    return best, rows


def wording(claimed_usd, pool_high_usd, ratio, claimed_source, pool_source, checked_at, lower_source=None):
    """Facts-only sentence. Names the source that has the lower figure (the pool)."""
    lower = lower_source or pool_source
    when = now_pt(checked_at).strftime("%-I:%M %p").replace("AM", "AM").replace("PM", "PM")
    # %-I is POSIX; fall back if needed
    try:
        when = now_pt(checked_at).strftime("%-I:%M %p")
    except ValueError:
        when = now_pt(checked_at).strftime("%I:%M %p").lstrip("0")
    ratio_txt = f"{ratio:.1f}x" if ratio < 100 else f"{ratio:.0f}x"
    text = (
        f"A promotional post claimed a {fmt_usd(claimed_usd)} market cap"
        f"{(' (' + claimed_source + ')') if claimed_source else ''}. "
        f"{pool_source} showed a pool high of {fmt_usd(pool_high_usd)} "
        f"at check time ({when} {TZ_LABEL}). "
        f"The claimed figure is {ratio_txt} the {lower} figure."
    )
    if _BANNED.search(text):
        raise ValueError("banned wording in fake market-cap note")
    return text


def assess(claimed_usd, pool_high_usd, *, claimed_source, pool_source, checked_at=None,
           claims=None, pool_observations=None, mint=None, symbol=None, post_text=None):
    """Compare one claimed market cap to the pool's observed high.

    Fires only when claimed / pool_high > RATIO_LIMIT (more than 3x). Exactly
    3x does not fire. Incomplete inputs never fire.
    """
    checked_at = now_pt(checked_at)
    claimed = _num(claimed_usd)
    pool = _num(pool_high_usd)
    result = {
        "key": KEY,
        "fires": False,
        "status": "incomplete",
        "claimed_usd": claimed,
        "claimed_source": claimed_source,
        "pool_high_usd": pool,
        "pool_source": pool_source,
        "ratio": None,
        "ratio_limit": RATIO_LIMIT,
        "checked_at": checked_at.isoformat(timespec="seconds"),
        "timezone": "America/Dawson_Creek",
        "timezone_label": TZ_LABEL,
        "mint": mint,
        "symbol": symbol,
        "claims": claims or [],
        "pool_observations": pool_observations or [],
        "note": None,
        "lower_source": None,
        "lower_usd": None,
    }
    if claimed is None or pool is None:
        result["note"] = "Claimed market cap or pool high missing; check not applied."
        return result
    ratio = claimed / pool
    result["ratio"] = ratio
    result["status"] = "compared"
    # The lower figure is the pool high when a claim is inflated; name that source.
    if claimed < pool:
        result["lower_source"] = claimed_source
        result["lower_usd"] = claimed
    elif pool < claimed:
        result["lower_source"] = pool_source
        result["lower_usd"] = pool
    else:
        result["lower_source"] = pool_source
        result["lower_usd"] = pool
    result["fires"] = ratio > RATIO_LIMIT
    result["note"] = wording(
        claimed, pool, ratio, claimed_source, pool_source, checked_at,
        lower_source=result["lower_source"],
    )
    return result


def check(post_text, pool_observations, *, claimed_source="promotional post",
          checked_at=None, mint=None, symbol=None, supply=None, post=None):
    """Parse claims from post text and compare the highest claim to the pool ATH.

    pool_observations: list of historical-high dicts (pool_high_usd, source)
    and/or a special {'ohlcv_list': ..., 'source': ..., 'supply': ...} entry.
    Current-price snapshots are ignored. Volume figures in the post are not
    treated as market-cap claims.

    Optional post= is an x_scan post dict (kind, text, mints, tickers). Retweets,
    prediction-style posts, and posts naming more than one token are ignored
    (fires=False, status='ignored').
    """
    checked_at = now_pt(checked_at)
    if post and not post_text:
        post_text = post.get("text") or ""
    ok, ignore_reason = claim_post_eligible(post=post, text=post_text, mint=mint, symbol=symbol)
    if not ok:
        return {
            "key": KEY,
            "fires": False,
            "status": "ignored",
            "ignore_reason": ignore_reason,
            "claimed_usd": None,
            "claimed_source": claimed_source,
            "pool_high_usd": None,
            "pool_source": None,
            "ratio": None,
            "ratio_limit": RATIO_LIMIT,
            "checked_at": checked_at.isoformat(timespec="seconds"),
            "timezone": "America/Dawson_Creek",
            "timezone_label": TZ_LABEL,
            "mint": mint,
            "symbol": symbol,
            "claims": [],
            "pool_observations": [],
            "note": f"Fake market-cap check skipped: {ignore_reason.replace('_', ' ')}.",
            "lower_source": None,
            "lower_usd": None,
        }
    claims = parse_claimed_mcaps(post_text or "")
    obs = list(pool_observations or [])
    expanded = []
    for item in obs:
        if isinstance(item, dict) and item.get("ohlcv_list") is not None:
            derived = fdv_high_from_ohlcv(
                item["ohlcv_list"], item.get("supply", supply),
                item.get("source") or "GeckoTerminal OHLCV",
                item.get("price_unit", "usd"),
            )
            if derived:
                expanded.append(derived)
        else:
            expanded.append(item)
    best, rows = pool_observed_high(expanded)
    claimed = max((c["claimed_usd"] for c in claims), default=None)
    claimed_span = None
    for c in claims:
        if c["claimed_usd"] == claimed:
            claimed_span = c.get("span")
            break
    pool = best["pool_high_usd"] if best else None
    pool_src = best["source"] if best else None
    src = claimed_source
    if claimed_span:
        src = f"{claimed_source}: {claimed_span}"
    return assess(
        claimed, pool,
        claimed_source=src,
        pool_source=pool_src or "pool data",
        checked_at=checked_at,
        claims=claims,
        pool_observations=rows,
        mint=mint,
        symbol=symbol,
    )


def review_update(result):
    """Map a fired check onto research.classify() review flags. No-op if it did not fire."""
    if not result or not result.get("fires"):
        return {}
    return {
        "serious_unresolved": True,
        "fake_mcap_check": result,
        "review_notes_append": result.get("note"),
    }


if __name__ == "__main__":
    import argparse, json, sys
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--text", help="Promotional post text")
    ap.add_argument("--claimed", type=float, help="Claimed market cap USD (skips parsing)")
    ap.add_argument("--pool-high", type=float, help="Observed pool high USD")
    ap.add_argument("--claimed-source", default="promotional post")
    ap.add_argument("--pool-source", default="pool data")
    ap.add_argument("--symbol")
    ap.add_argument("--mint")
    args = ap.parse_args()
    if args.claimed is not None or args.pool_high is not None:
        r = assess(args.claimed, args.pool_high, claimed_source=args.claimed_source,
                   pool_source=args.pool_source, mint=args.mint, symbol=args.symbol)
    elif args.text and args.pool_high is not None:
        r = check(args.text, [{"pool_high_usd": args.pool_high, "source": args.pool_source}],
                  claimed_source=args.claimed_source, mint=args.mint, symbol=args.symbol)
    else:
        sys.exit("Need --claimed and --pool-high, or --text and --pool-high")
    print(json.dumps(r, indent=2, default=str))
