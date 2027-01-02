#!/usr/bin/env python3
"""Impossible-multiple fact line for Red Flags posts (Dec 1 rule L, Dec 5 update).

Mike approved Dec 5 2026 ("Ok do it"): flag a claimed Nx as impossible
only if it is larger than the best multiple anyone could have gotten
from the pre-claim low up to the claim time. That is

    max over t1 < t2 <= claim_time of high(t2) / low(t1)

computed on 1-minute candles after candle_spike.filter_ohlcv (so a
single-candle spike is ignored for both the high and the low). A
global high / global low is not enough, because the low may come
after the high (the TREV case: open ~$24K, dip ~$5K, peak ~$186K,
so 34x is plausible from the low, and measuring from the open was
the wrong answer).

If the caller stated their own entry ("called at $13K", "entry 20k")
in the same post or an earlier one, judge the claim against that
entry: claimed vs (value at claim time, or the high since that
entry) / stated entry. If the claim is more than ~1.5x that actual
multiple, return verdict stated_entry_mismatch and a strong fact
line. If the claim is possible from the pre-claim low but not from
the stated entry (within the 1.5x slack), or is only possible-but-
unlikely, return verdict unproven. Unproven is private / worded as
unproven, never published as false, and never makes an account
eligible for tagging on its own.

Verdicts: impossible / stated_entry_mismatch / unproven / plausible.
Fires (public fact line) only for impossible and stated_entry_mismatch.
Factual wording only: round numbers, "market cap" not "pool", never
"liar". Times are Pacific / Vancouver (America/Dawson_Creek).

Pure functions: no network, no Telegram, no file writes.

Wired into promo_pattern_flags.apply_auto_checks and
research_publish.format_entry (decision key impossible_multiple_check).
Function names check / check_posts / fact_line / max_possible_multiple
are kept so existing callers still import and run.
"""
from __future__ import annotations

import re
from datetime import datetime
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Dawson_Creek")
KEY = "impossible_multiple"
# Claimed gain multiples: 2x, 6.5X, 37.93X. v must be > 1.
_MULT_RE = re.compile(r"(?i)(\d+(?:\.\d+)?)\s*[xX×]\b")
# Hashtags, cashtags, @handles, and URLs often contain "1000x" / "100xgem"
# style tokens that are not a claimed multiple.
_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.I)
_TAG_RE = re.compile(r"[@#$][\w]+", re.UNICODE)
_BANNED = ("liar", "liars", "lying", "lied", "lie")
# Slack so 5.0x vs 4.97x rounding does not fire as impossible.
EPS = 0.05
# Stated-entry mismatch if claimed > factor * actual from that entry.
STATED_ENTRY_FACTOR = 1.5
# Official verdicts. "incomplete" is used only when the path is missing
# so a decision cannot be made; it never fires and is not public.
VERDICTS = ("impossible", "stated_entry_mismatch", "unproven", "plausible")

_NUM = r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)"
_UNIT = r"([kKmMbB])"
# "called at $13K", "called $TREV at 13K", "entry 20k", "entry at 20k",
# "bought at $13K", "got in at 13k".
_ENTRY_RE = re.compile(
    r"(?i)(?:called(?:\s+\$?\w+)?\s+at|called\s+at|"
    r"entry(?:\s+(?:at|of))?|bought(?:\s+in)?\s+at|got\s+in\s+at)\s+"
    r"\$?\s*" + _NUM + r"\s*" + _UNIT + r"?"
)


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


def _unix(ts):
    """Unix seconds from a datetime, ISO string, or unix s/ms number."""
    if ts is None:
        return None
    if isinstance(ts, datetime):
        d = ts if ts.tzinfo else ts.replace(tzinfo=PT)
        return d.timestamp()
    if isinstance(ts, str):
        try:
            return now_pt(ts).timestamp()
        except (TypeError, ValueError, OSError):
            return None
    try:
        n = float(ts)
    except (TypeError, ValueError):
        return None
    if n != n:
        return None
    if n > 10_000_000_000:  # milliseconds
        n = n / 1000.0
    return n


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


def parse_usd_amount(number, unit=None):
    n = _num(number)
    if n is None:
        return None
    mult = {None: 1, "": 1, "k": 1e3, "m": 1e6, "b": 1e9}
    key = (unit or "").lower() or None
    if key not in mult:
        return None
    return n * mult[key]


def mask_non_claim_tokens(text) -> str:
    """Blank out URLs, @handles, #hashtags, and $cashtags.

    Used so tokens like #memecoin1000x, #100xgem, #1000xCalls, $1000x,
    or a path like https://example.com/token/1000x are not parsed as a
    claimed multiple. Real claims in the remaining text are kept.
    """
    t = _URL_RE.sub(" ", text or "")
    t = _TAG_RE.sub(" ", t)
    return t


# round 4: same sentence only, up to 3 filler words (be/do/hit/go/a/an/the/easily/or/Nx), no bare "to"/"easy"/"may"
_PREDICT_BEFORE_RE = re.compile(
    r"(?i)\b(next|will|would|could|can|gonna|going\s+to|about\s+to|potential(ly)?|aim(ing)?\s+for|target(ing)?|"
    r"until|till|expect(ing)?|should|might)(?:[ \t,]+(?:be|do|hit|go|reach|easily|a|an|the|or|\d+(?:\.\d+)?\s*[xX\u00d7])){0,3}[ \t,]*$")
_NOT_GAIN_AFTER_RE = re.compile(r"(?i)^[ \t]*(lev(erage)?|long|short|margin|potential|soon|incoming|loading)\b")


def parse_claimed_multiples(text) -> list:
    """Extract claimed Nx figures (values > 1) from post text.

    Ignores multiples inside hashtags, cashtags, @handles, and URLs.
    Only real claims in the remaining text count (e.g. '11x on my call',
    'did 20x', '7x from entry').
    """
    vals = []
    t = mask_non_claim_tokens(text)
    for m in _MULT_RE.finditer(t):
        try:
            v = float(m.group(1))
        except (TypeError, ValueError):
            continue
        # full code audit (Jan 1 2027): skip predictions and leverage - only past gains are claims
        before = re.split(r"[.!?\n]", t[max(0, m.start() - 40):m.start()])[-1]
        after = t[m.end():m.end() + 18]
        if _PREDICT_BEFORE_RE.search(before) or _NOT_GAIN_AFTER_RE.match(after):
            continue
        if v > 1:
            vals.append(v)
    return vals


def parse_stated_entries(text) -> list:
    """Extract stated entry market caps from post text.

    Examples: 'called at $13K', 'called $TREV at 13K', 'entry 20k'.
    Figures with no K/M/B unit must be at least $100 so a bare '13'
    is not treated as an entry.
    """
    found = []
    seen = set()
    for m in _ENTRY_RE.finditer(text or ""):
        unit = m.group(2)
        val = parse_usd_amount(m.group(1), unit)
        if val is None or val <= 0:
            continue
        if not unit and val < 100:
            continue
        key = round(val, 2)
        if key in seen:
            continue
        seen.add(key)
        found.append({"entry_usd": val, "span": m.group(0).strip()})
    return found


def fmt_multiple(v) -> str:
    n = float(v)
    if abs(n - round(n)) < 1e-9:
        return f"{int(round(n))}x"
    return f"{n:.1f}x".replace(".0x", "x")


def fmt_mcap(x) -> str:
    """Compact rounded market-cap figure for fact lines ($5K, $13K, $1.2M)."""
    n = _num(x)
    if n is None:
        return "unknown"
    abs_n = abs(n)
    if abs_n >= 1e9:
        v = n / 1e9
        if v < 10 and abs(v - round(v)) >= 0.05:
            return f"${v:.1f}B"
        return f"${int(round(v))}B"
    if abs_n >= 1e6:
        v = n / 1e6
        if v < 10 and abs(v - round(v)) >= 0.05:
            return f"${v:.1f}M"
        return f"${int(round(v))}M"
    if abs_n >= 950:
        v = n / 1e3
        if abs_n >= 10_000 or abs(v - round(v)) < 0.15:
            return f"${int(round(v))}K"
        return f"${v:.1f}K"
    return f"${n:,.0f}"


def fmt_pt(ts) -> str | None:
    if ts is None:
        return None
    try:
        d = now_pt(ts)
    except (TypeError, ValueError, OSError):
        return None
    try:
        s = d.strftime("%-I:%M %p")
    except ValueError:
        s = d.strftime("%I:%M %p").lstrip("0")
    return f"{s} PT"


def _fmt_actual_multiple(actual) -> str:
    """'under 2x' when just below a whole number, else 'about 1.7x'."""
    n = float(actual)
    ceil = int(n) + 1 if n > int(n) + 1e-9 else int(round(n))
    if ceil >= 2 and n < ceil and (ceil - n) >= 0.05:
        return f"under {ceil}x"
    return f"about {fmt_multiple(n)}"


def max_possible_multiple(pool_high, pool_open) -> float | None:
    """Backward-compatible high/open ratio. Not used to flag impossible.

    The Dec 5 rule uses max_achievable_from_low (the best t1<t2 path).
    This helper is kept so older imports and two-scalar calls still work.
    """
    high, open_ = _num(pool_high), _num(pool_open)
    if high is None or open_ is None or open_ <= 0:
        return None
    return high / open_


def opening_from_ohlcv(ohlcv_list, supply) -> dict | None:
    """Opening FDV = first-in-time candle open * supply."""
    supply = _num(supply)
    if not supply or not ohlcv_list:
        return None
    best = None
    for row in ohlcv_list:
        if not isinstance(row, (list, tuple)) or len(row) < 2:
            continue
        ts = _unix(row[0])
        if ts is None:
            continue
        open_px = _num(row[1])
        if open_px is None:
            continue
        if best is None or ts < best[0]:
            best = (ts, open_px * supply)
    if best is None:
        return None
    return {
        "pool_open_usd": best[1],
        "open_ts": best[0],
        "open_pt": now_pt(best[0]).isoformat(timespec="seconds"),
    }


def ath_from_ohlcv(ohlcv_list, supply) -> dict | None:
    """All-time high FDV = max candle high * supply (caller should pre-filter spikes)."""
    supply = _num(supply)
    if not supply or not ohlcv_list:
        return None
    best = None
    for row in ohlcv_list:
        if not isinstance(row, (list, tuple)) or len(row) < 3:
            continue
        ts = _unix(row[0])
        if ts is None:
            continue
        high_px = _num(row[2])
        if high_px is None:
            continue
        fdv = high_px * supply
        if best is None or fdv > best[0]:
            best = (fdv, ts)
    if best is None:
        return None
    return {
        "pool_high_usd": best[0],
        "high_ts": best[1],
        "high_pt": now_pt(best[1]).isoformat(timespec="seconds"),
    }


def apply_spike_filter(ohlcv_list, quote_symbol=None, *, converted=False, apply=True):
    """Run candle_spike.filter_ohlcv. Default apply=True so spikes are
    ignored for both highs and lows on this check, including SOL/USD."""
    try:
        import candle_spike as CSP
    except Exception:
        return list(ohlcv_list or []), None
    filt = CSP.filter_ohlcv(
        ohlcv_list, quote_symbol, converted=converted, apply=apply,
    )
    return filt.get("ohlcv_list") or [], filt.get("note")


def candles_from_ohlcv(ohlcv_list, supply, *, quote_symbol=None,
                       converted=False, apply_filter=True):
    """Convert [ts, open, high, low, close, volume] rows to FDV candles.

    Applies the spike filter first when apply_filter is True.
    """
    supply = _num(supply)
    if not supply or not ohlcv_list:
        return [], None
    rows, note = list(ohlcv_list), None
    if apply_filter:
        rows, note = apply_spike_filter(
            rows, quote_symbol, converted=converted, apply=True,
        )
    candles = []
    for row in rows:
        if not isinstance(row, (list, tuple)) or len(row) < 3:
            continue
        ts = _unix(row[0])
        if ts is None:
            continue
        open_px = _num(row[1]) if len(row) > 1 else None
        high_px = _num(row[2]) if len(row) > 2 else None
        low_px = _num(row[3]) if len(row) > 3 else None
        close_px = _num(row[4]) if len(row) > 4 else None
        low_used = low_px
        if low_used is None:
            nums = [p for p in (open_px, close_px) if p is not None and p > 0]
            low_used = min(nums) if nums else None
        if high_px is None and close_px is not None:
            high_px = close_px
        if high_px is None and low_used is None:
            continue
        candles.append({
            "ts": ts,
            "fdv_open_usd": (open_px * supply) if open_px is not None else None,
            "fdv_high_usd": (high_px * supply) if high_px is not None else None,
            "fdv_low_usd": (low_used * supply) if low_used is not None else None,
            "fdv_close_usd": (close_px * supply) if close_px is not None else None,
        })
    candles.sort(key=lambda c: c["ts"])
    return candles, note


def candles_from_series(series):
    """Normalize {ts, fdv_high_usd, fdv_low_usd, ...} rows into candles.

    Rows with no low are kept for value-at-time lookups, but
    max_achievable_from_low only uses candles that have a real low.
    """
    out = []
    for row in series or []:
        if not isinstance(row, dict):
            continue
        ts = _unix(row.get("ts") or row.get("t") or row.get("timestamp") or row.get("observed_at"))
        if ts is None:
            continue
        high = _num(
            row.get("fdv_high_usd") or row.get("pool_high_usd") or row.get("high")
        )
        low = _num(
            row.get("fdv_low_usd") or row.get("pool_low_usd") or row.get("low")
        )
        open_ = _num(
            row.get("fdv_open_usd") or row.get("pool_open_usd") or row.get("open")
        )
        close = _num(
            row.get("fdv_close_usd") or row.get("fdv_usd") or row.get("close")
        )
        if high is None and close is not None:
            high = close
        if high is None and open_ is not None:
            high = open_
        out.append({
            "ts": ts,
            "fdv_open_usd": open_,
            "fdv_high_usd": high,
            "fdv_low_usd": low,
            "fdv_close_usd": close,
        })
    out.sort(key=lambda c: c["ts"])
    return out


def max_achievable_from_low(candles, claim_time=None):
    """Best multiple anyone could have gotten before claim_time.

    max over t1 < t2 <= claim_time of high(t2) / low(t1). Same-candle
    high/open always counts (the open is at the start of the bar).
    Same-candle high/low counts only on a pump bar (close >= open),
    where the low typically prints before the high. A dump bar must
    not pair its later low with its earlier high.

    Returns a dict with max_multiple, low_usd, low_ts, high_usd, high_ts,
    or None when there is not enough path data.
    """
    claim_u = _unix(claim_time) if claim_time is not None else None
    rows = []
    for c in candles or []:
        ts = _unix(c.get("ts")) if isinstance(c, dict) else None
        if ts is None:
            continue
        if claim_u is not None and ts > claim_u:
            continue
        rows.append(c)
    rows.sort(key=lambda c: _unix(c["ts"]))
    def _consider(best, ratio, low_usd, low_ts, high_usd, high_ts):
        if low_usd is None or high_usd is None or low_usd <= 0:
            return best
        if best is None or ratio > best["max_multiple"]:
            return {
                "max_multiple": ratio,
                "low_usd": low_usd,
                "low_ts": low_ts,
                "low_pt": now_pt(low_ts).isoformat(timespec="seconds") if low_ts is not None else None,
                "low_pt_label": fmt_pt(low_ts) if low_ts is not None else None,
                "high_usd": high_usd,
                "high_ts": high_ts,
                "high_pt": now_pt(high_ts).isoformat(timespec="seconds") if high_ts is not None else None,
                "high_pt_label": fmt_pt(high_ts) if high_ts is not None else None,
            }
        return best

    best = None
    run_low = None
    run_low_ts = None
    for c in rows:
        ts = _unix(c["ts"])
        high = _num(c.get("fdv_high_usd"))
        low = _num(c.get("fdv_low_usd"))
        open_ = _num(c.get("fdv_open_usd"))
        close = _num(c.get("fdv_close_usd"))
        # Strict t1 < t2: running low from earlier candles vs this high.
        if run_low is not None and run_low > 0 and high is not None:
            best = _consider(best, high / run_low, run_low, run_low_ts, high, ts)
        # Open is at the start of the bar, so high/open is a valid t1 < t2.
        if open_ is not None and open_ > 0 and high is not None:
            best = _consider(best, high / open_, open_, ts, high, ts)
        # Same-candle high/low only on a pump bar (close >= open), where
        # the low typically prints before the high. A dump bar (close <
        # open) must not pair its later low with its earlier high.
        pump = (
            low is not None and low > 0 and high is not None
            and (
                (close is not None and open_ is not None and close >= open_)
                or (close is None and open_ is None)
            )
        )
        if pump:
            best = _consider(best, high / low, low, ts, high, ts)
        if low is not None and low > 0 and (run_low is None or low < run_low):
            run_low = low
            run_low_ts = ts
        elif run_low is None and open_ is not None and open_ > 0:
            run_low = open_
            run_low_ts = ts
    return best


def fact_line(claimed, max_mult=None, *, below_open=False, verdict=None,
              low_usd=None, high_usd=None, stated_entry=None,
              value_at_claim=None, actual_from_entry=None, **_ignore):
    """Facts-only sentence. Never uses 'liar' or related wording.

    below_open is accepted for backward compatibility and is not used
    in the wording (being below the open is not a flag on its own).
    """
    del below_open  # kept in the signature only
    claimed_s = fmt_multiple(claimed)
    v = verdict
    if v == "stated_entry_mismatch":
        entry_s = fmt_mcap(stated_entry)
        text = f"Said they called at {entry_s}; claimed {claimed_s}"
        if value_at_claim is not None:
            text += f" when the coin was about {fmt_mcap(value_at_claim)}"
        if actual_from_entry is not None:
            text += f", {_fmt_actual_multiple(actual_from_entry)}"
        text += "."
    elif v == "unproven":
        if stated_entry is not None:
            text = (
                f"Unproven: the {claimed_s} claim is possible from the lowest "
                f"market cap before the post, but not from the {fmt_mcap(stated_entry)} "
                f"entry they stated"
            )
            if actual_from_entry is not None:
                text += f" (about {fmt_multiple(actual_from_entry)} from that entry)"
            text += "."
        else:
            text = (
                f"Unproven: the {claimed_s} claim is possible from the lowest "
                f"market cap before the post, but is not clearly supported."
            )
    else:
        # impossible (default when a max multiple is provided) or generic.
        if max_mult is None:
            text = f"Claimed {claimed_s}."
        elif low_usd is not None and high_usd is not None:
            text = (
                f"Claimed {claimed_s}; from the lowest market cap of about "
                f"{fmt_mcap(low_usd)}, the highest the coin reached before "
                f"the claim was about {fmt_mcap(high_usd)}, "
                f"about {fmt_multiple(max_mult)}."
            )
        else:
            text = (
                f"Claimed {claimed_s}; the most anyone could have made from "
                f"the lowest market cap before the claim was about "
                f"{fmt_multiple(max_mult)}."
            )
    low = text.lower()
    for w in _BANNED:
        if re.search(rf"\b{w}\b", low):
            raise ValueError(f"banned wording {w!r} in fact line: {text}")
    if "pool" in low:
        raise ValueError(f"fact line must say market cap, not pool: {text}")
    return text


def _public_verdict(verdict) -> bool:
    return verdict in ("impossible", "stated_entry_mismatch")


def check(claimed_multiple, pool_high=None, pool_open=None, pool_at_claim=None,
          *, candles=None, series=None, ohlcv=None, supply=None,
          quote_symbol=None, claim_time=None, stated_entry=None,
          stated_entry_time=None, value_at_claim=None, **_ignore):
    """Return whether a claimed multiple is impossible given the price path.

    Dec 5 rule: fires publicly only when the claim exceeds the max
    achievable multiple from the pre-claim low (verdict=impossible), or
    when a stated entry is overstated by more than ~1.5x
    (verdict=stated_entry_mismatch). Being below the open at claim time
    does not fire on its own. Missing path data does not fire.

    Existing positional / keyword names (claimed_multiple, pool_high,
    pool_open, pool_at_claim) are unchanged.
    """
    claimed = _num(claimed_multiple)
    high = _num(pool_high)
    open_ = _num(pool_open)
    at = _num(value_at_claim if value_at_claim is not None else pool_at_claim)
    entry = _num(stated_entry)

    path = list(candles or [])
    spike_note = None
    if not path and ohlcv is not None and supply is not None:
        path, spike_note = candles_from_ohlcv(
            ohlcv, supply, quote_symbol=quote_symbol,
        )
    if not path and series is not None:
        path = candles_from_series(series)

    path_info = max_achievable_from_low(path, claim_time) if path else None
    max_mult = path_info["max_multiple"] if path_info else None
    low_usd = path_info["low_usd"] if path_info else None
    high_used = path_info["high_usd"] if path_info else None
    max_from_open = max_possible_multiple(high, open_)

    below = bool(at is not None and open_ is not None and open_ > 0 and at < open_)
    over = bool(
        claimed is not None and max_mult is not None and claimed > max_mult + EPS
    )

    actual_from_entry = None
    later = None
    entry_unresolved = False
    if entry is not None and entry > 0:
        # Prefer the high reached since the stated entry when we have a
        # path; otherwise the value at claim time (the $13K / $22K case).
        later = None
        se_u = _unix(stated_entry_time) if stated_entry_time is not None else None
        cl_u = _unix(claim_time) if claim_time is not None else None
        # Full audit Jan 1 2027: an entry stated in the claim post itself (or with no time) has an UNKNOWN entry
        # time. Judge it from the first time the path was at or near that entry, never from the claim instant.
        entry_time_unknown = se_u is None or (cl_u is not None and abs(se_u - cl_u) < 60)
        if entry_time_unknown:
            if path:
                later = _high_after_near_entry(path, entry, claim_time)
            if later is None:
                entry_unresolved = True
        else:
            if path:
                later = _high_between(path, stated_entry_time, claim_time)
            if later is None:
                later = at if at is not None else high_used
        if later is not None:
            actual_from_entry = later / entry

    exceeds_entry = bool(
        claimed is not None
        and actual_from_entry is not None
        and claimed > actual_from_entry * STATED_ENTRY_FACTOR
    )
    entry_short = bool(
        claimed is not None
        and actual_from_entry is not None
        and claimed > actual_from_entry + EPS
        and not exceeds_entry
    )

    verdict = None
    if claimed is not None and claimed > 1 and over:
        verdict = "impossible"
    elif claimed is not None and claimed > 1 and exceeds_entry:
        verdict = "stated_entry_mismatch"
    elif claimed is not None and claimed > 1 and entry_unresolved:
        verdict = "unproven"   # stated entry with unknown time that the path cannot place: never a public mismatch
    elif claimed is not None and claimed > 1 and entry_short and not over:
        # Possible from the low (or the low path is unknown) but not
        # from the stated entry, within the 1.5x slack.
        verdict = "unproven"
    elif claimed is not None and claimed > 1 and max_mult is not None and claimed <= max_mult + EPS:
        verdict = "plausible"
    elif claimed is not None and claimed > 1 and max_mult is None:
        verdict = None  # incomplete path; do not fire

    fires = bool(_public_verdict(verdict))
    note = None
    if verdict in ("impossible", "stated_entry_mismatch", "unproven"):
        note = fact_line(
            claimed,
            max_mult,
            verdict=verdict,
            low_usd=low_usd,
            high_usd=high_used,
            stated_entry=entry,
            value_at_claim=at if at is not None else later if entry is not None else None,
            actual_from_entry=actual_from_entry,
        )

    out = {
        "fires": fires,
        "key": KEY,
        "verdict": verdict,
        "claimed_multiple": claimed,
        "pool_high_usd": high,
        "pool_open_usd": open_,
        "pool_at_claim_usd": at,
        "max_possible_multiple": max_mult,
        "max_from_open_multiple": max_from_open,
        "pre_claim_low_usd": low_usd,
        "pre_claim_low_pt": (path_info or {}).get("low_pt") if path_info else None,
        "pre_claim_low_pt_label": (path_info or {}).get("low_pt_label") if path_info else None,
        "high_used_usd": high_used,
        "high_used_pt": (path_info or {}).get("high_pt") if path_info else None,
        "high_used_pt_label": (path_info or {}).get("high_pt_label") if path_info else None,
        "claim_pt": now_pt(claim_time).isoformat(timespec="seconds") if claim_time is not None else None,
        "claim_pt_label": fmt_pt(claim_time) if claim_time is not None else None,
        "stated_entry_usd": entry,
        "stated_entry_pt": (
            now_pt(stated_entry_time).isoformat(timespec="seconds")
            if stated_entry_time is not None else None
        ),
        "actual_from_entry_multiple": actual_from_entry,
        "claimed_exceeds_max": over,
        "below_open_at_claim": below,
        "tagging_eligible": fires,
        "public": fires,
        "private": verdict == "unproven",
        "incomplete": bool(claimed is not None and claimed > 1 and max_mult is None and entry is None),
        "spike_note": spike_note,
        "note": note if fires else None,
        "fact_line": note,
        "private_note": note if verdict == "unproven" else None,
    }
    if not fires:
        # Public publishers only print `note` when fires is True; keep
        # unproven wording in fact_line / private_note only.
        out["note"] = None
    return out


def _post_text(post) -> str:
    if isinstance(post, dict):
        return post.get("text") or post.get("full_text") or ""
    return str(post or "")


def _post_multiples(post) -> list:
    if isinstance(post, dict) and post.get("claim_multiples"):
        vals = []
        for v in post.get("claim_multiples") or []:
            n = _num(v)
            if n is not None and n > 1:
                vals.append(n)
        if vals:
            return vals
    return parse_claimed_multiples(_post_text(post))


def _post_time(post):
    if not isinstance(post, dict):
        return None
    for k in ("created_at_pt", "created_at_utc", "created_at", "ts"):
        if post.get(k) is not None:
            try:
                return now_pt(post[k])
            except (TypeError, ValueError, OSError):
                continue
    return None


def _post_handle(post) -> str:
    if not isinstance(post, dict):
        return ""
    return (post.get("username") or post.get("handle") or "").lstrip("@").lower()


def _fdv_at(series, t):
    """Last close (else high) at or before t. series rows: {ts, fdv_close_usd, fdv_high_usd}."""
    if t is None or not series:
        return None
    t = now_pt(t)
    last = None
    for row in series:
        if not isinstance(row, dict):
            continue
        ts = row.get("ts")
        if ts is None:
            continue
        try:
            ts = now_pt(ts)
        except (TypeError, ValueError, OSError):
            continue
        if ts > t:
            break
        val = _num(row.get("fdv_close_usd") or row.get("fdv_usd") or row.get("fdv_high_usd"))
        if val is not None:
            last = val
    return last


def _high_between(candles, start, end):
    """Max high on candles with start <= ts <= end (end open means through last)."""
    if not candles:
        return None
    start_u = _unix(start) if start is not None else None
    end_u = _unix(end) if end is not None else None
    best = None
    for c in candles:
        if not isinstance(c, dict):
            continue
        ts = _unix(c.get("ts"))
        if ts is None:
            continue
        if start_u is not None and ts < start_u:
            continue
        if end_u is not None and ts > end_u:
            continue
        val = _num(c.get("fdv_high_usd") or c.get("fdv_close_usd") or c.get("fdv_usd"))
        if val is not None and (best is None or val > best):
            best = val
    return best


def _high_after_near_entry(candles, entry, end, near=1.25):
    """Highest high from the first candle (at or before end) whose low/close was at or near the stated entry
    (<= entry * near), through end. None when the path never came near the entry before the claim."""
    if not candles or not entry or entry <= 0:
        return None
    end_u = _unix(end) if end is not None else None
    rows = []
    for c in candles:
        if not isinstance(c, dict):
            continue
        ts = _unix(c.get("ts"))
        if ts is None or (end_u is not None and ts > end_u):
            continue
        rows.append((ts, c))
    rows.sort(key=lambda r: r[0])
    started = False
    best = None
    for ts, c in rows:
        low = _num(c.get("fdv_low_usd") or c.get("fdv_close_usd") or c.get("fdv_usd"))
        if not started and low is not None and low <= entry * near:
            started = True
        if started:
            val = _num(c.get("fdv_high_usd") or c.get("fdv_close_usd") or c.get("fdv_usd"))
            if val is not None and (best is None or val > best):
                best = val
    return best


def _stated_entry_for_post(post, posts, claim_t):
    """Entry market cap from this post or an earlier post by the same account."""
    if isinstance(post, dict):
        explicit = _num(post.get("stated_entry") or post.get("entry_usd") or post.get("called_at_usd"))
        if explicit is not None and explicit > 0:
            t = _post_time(post)
            return explicit, t
    handle = _post_handle(post)
    best = None  # (entry_usd, time, prefer_same_post)
    for p in posts or []:
        if not isinstance(p, dict):
            continue
        if handle and _post_handle(p) != handle:
            continue
        t = _post_time(p)
        if claim_t is not None and t is not None and t > claim_t:
            continue
        entries = parse_stated_entries(_post_text(p))
        if not entries:
            continue
        # Most recently stated figure at or before the claim.
        entry = entries[-1]["entry_usd"]
        same = p is post
        rec = (entry, t, same)
        if best is None:
            best = rec
            continue
        # Prefer a figure in the claim post itself, else the latest earlier post.
        if same and not best[2]:
            best = rec
        elif same == best[2]:
            if t is not None and (best[1] is None or t >= best[1]):
                best = rec
    if best is None:
        return None, None
    return best[0], best[1]


def check_posts(posts, *, pool_high=None, pool_open=None, series=None,
                mint=None, symbol=None, ohlcv=None, supply=None,
                quote_symbol=None, candles=None):
    """Assess posts for this mint. Fires if any claim is publicly flaggable.

    The public note uses the strongest public verdict (impossible first,
    then stated_entry_mismatch) and the largest claimed multiple in that
    class. Individual post results are in `claims`. Unproven claims are
    recorded but do not set fires, do not fill the public note, and do
    not make an account tagging-eligible on their own.

    Existing keyword names (posts, pool_high, pool_open, series, mint,
    symbol) are unchanged. Pass ohlcv+supply (1-minute candles) or a
    series that includes fdv_low_usd so the from-low path can be computed.
    """
    path = list(candles or [])
    spike_note = None
    if not path and ohlcv is not None and supply is not None:
        path, spike_note = candles_from_ohlcv(
            ohlcv, supply, quote_symbol=quote_symbol,
        )
    if not path and series is not None:
        path = candles_from_series(series)
    # Value-at-claim lookups still accept the original series order.
    series_for_at = series
    if series_for_at is None and path:
        series_for_at = path

    claims = []
    for post in posts or []:
        if not isinstance(post, dict):
            continue
        if mint:
            mints = list(post.get("mints") or []) + list(post.get("mints_via_referenced") or [])
            if mints and mint not in mints:
                continue
        multiples = _post_multiples(post)
        if not multiples:
            continue
        claimed = max(multiples)
        t = _post_time(post)
        at = _fdv_at(series_for_at, t) if series_for_at is not None else None
        if post.get("pool_at_claim") is not None:
            at = _num(post.get("pool_at_claim"))
        entry, entry_t = _stated_entry_for_post(post, posts, t)
        rec = check(
            claimed,
            pool_high=pool_high,
            pool_open=pool_open,
            pool_at_claim=at,
            candles=path,
            claim_time=t,
            stated_entry=entry,
            stated_entry_time=entry_t,
            value_at_claim=at,
        )
        rec["text"] = _post_text(post)
        rec["handle"] = (post.get("username") or post.get("handle") or "").lstrip("@")
        rec["url"] = post.get("url") or post.get("link")
        rec["t"] = t.isoformat(timespec="seconds") if t is not None else None
        claims.append(rec)

    public = [c for c in claims if c.get("fires")]
    unproven = [c for c in claims if c.get("verdict") == "unproven"]
    rank = {"impossible": 0, "stated_entry_mismatch": 1, "unproven": 2, "plausible": 3}
    best = None
    if public:
        best = min(
            public,
            key=lambda c: (
                rank.get(c.get("verdict"), 9),
                -(c.get("claimed_multiple") or 0),
            ),
        )
    top_verdict = None
    if best:
        top_verdict = best.get("verdict")
    elif unproven:
        top_verdict = "unproven"
    elif claims and all(c.get("verdict") == "plausible" for c in claims):
        top_verdict = "plausible"
    elif claims and any(c.get("verdict") == "plausible" for c in claims):
        top_verdict = "plausible"

    private_note = None
    if not public and unproven:
        private_note = max(unproven, key=lambda c: c.get("claimed_multiple") or 0).get("fact_line")

    return {
        "fires": bool(public),
        "key": KEY,
        "verdict": top_verdict,
        "n_claims": len(claims),
        "n_fired": len(public),
        "mint": mint,
        "symbol": symbol,
        "pool_high_usd": _num(pool_high),
        "pool_open_usd": _num(pool_open),
        "max_possible_multiple": (
            (best or (claims[0] if claims else {})).get("max_possible_multiple")
            if (best or claims) else max_possible_multiple(pool_high, pool_open)
        ),
        "max_from_open_multiple": max_possible_multiple(pool_high, pool_open),
        "note": best["note"] if best else None,
        "fact_line": (best or {}).get("fact_line") if best else private_note,
        "private_note": private_note,
        "tagging_eligible": bool(public),
        "public": bool(public),
        "spike_note": spike_note,
        "claims": claims,
    }
