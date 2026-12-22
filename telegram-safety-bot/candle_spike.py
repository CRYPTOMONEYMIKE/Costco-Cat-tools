#!/usr/bin/env python3
"""Single-candle spike filter for non-SOL/USD quote highs (Dec 1 rule O).

Mike approved Dec 1 2026, 2:57 PM Pacific ("Add all suggestions"):
for pools quoted in STONK (or any non-SOL/USD quote), ignore
single-candle spikes when computing highs. Drop a candle whose high
is >5x both neighbouring candles' highs (ratio configurable) and
note "single-candle spike ignored".

Pure functions: no network, no Telegram, no file writes.
Wired into fake_mcap_check.fdv_high_from_ohlcv,
promo_pattern_flags.fdv_series_from_ohlcv / normalize_series,
pool_price_history.build_fdv_series, and crash_recheck.fdv_stats.
"""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Dawson_Creek")
SPIKE_RATIO = 5.0
NOTE = "single-candle spike ignored"

# Quotes GeckoTerminal typically already prices in USD. Same set as
# pool_price_history.USD_LIKE_QUOTES (kept here to avoid import cycles).
USD_LIKE_QUOTES = frozenset({
    "SOL", "WSOL", "USDC", "USDT", "USD", "DAI", "PYUSD", "USD1",
})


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


def _num(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    if n != n or n <= 0:  # NaN or non-positive
        return None
    return n


def quote_symbol_from_name(name):
    if not name:
        return None
    s = str(name).strip().upper()
    if " / " in s:
        s = s.rsplit(" / ", 1)[-1].strip().upper() or None
    return s or None


def is_usd_like_quote(symbol_or_name) -> bool:
    if not symbol_or_name:
        return False
    sym = quote_symbol_from_name(symbol_or_name) or str(symbol_or_name).strip().upper()
    return sym in USD_LIKE_QUOTES


def is_non_usd_quote(symbol_or_name) -> bool:
    """True for STONK, TTWO, and other non-SOL/USD quotes.

    Unknown / missing quote is False: do not change SOL/USD high
    calculations unless the caller forces the filter on.
    """
    if not symbol_or_name:
        return False
    sym = quote_symbol_from_name(symbol_or_name) or str(symbol_or_name).strip().upper()
    if not sym:
        return False
    return sym not in USD_LIKE_QUOTES


def should_filter_spikes(quote_symbol=None, *, converted=False, apply=None) -> bool:
    """Whether rule O applies.

    apply=True forces the filter; apply=False disables it.
    Otherwise filter when the quote is a known non-USD-like symbol,
    or when candles were converted from a quote-token price
    (token x quote USD), which is the STONK/TTWO path.
    """
    if apply is True:
        return True
    if apply is False:
        return False
    if is_non_usd_quote(quote_symbol):
        return True
    if converted and not is_usd_like_quote(quote_symbol):
        return True
    return False


def _row_ts(row):
    if isinstance(row, dict):
        v = row.get("ts") or row.get("t") or row.get("timestamp") or row.get("observed_at")
    elif isinstance(row, (list, tuple)) and row:
        v = row[0]
    else:
        return None
    try:
        if isinstance(v, datetime):
            return v.timestamp()
        if isinstance(v, str):
            return now_pt(v).timestamp()
        return float(v)
    except (TypeError, ValueError, OSError):
        return None


def _row_high(row):
    if isinstance(row, dict):
        return _num(
            row.get("high")
            or row.get("fdv_high_usd")
            or row.get("pool_high_usd")
            or row.get("fdv_usd")
        )
    if isinstance(row, (list, tuple)) and len(row) >= 3:
        return _num(row[2])
    return None




def spike_indices(rows, *, spike_ratio=SPIKE_RATIO):
    """Indices (in the time-sorted list) whose high is >ratio x both neighbours.

    First and last candles have only one neighbour, so they are never dropped.
    rows should already be in time order.
    """
    ratio = float(spike_ratio) if spike_ratio else SPIKE_RATIO
    if ratio <= 0:
        ratio = SPIKE_RATIO
    out = []
    n = len(rows or [])
    if n < 3:
        return out
    highs = [_row_high(r) for r in rows]
    for i in range(1, n - 1):
        h, left, right = highs[i], highs[i - 1], highs[i + 1]
        if h is None or left is None or right is None:
            continue
        if h > ratio * left and h > ratio * right:
            out.append(i)
    return out


def filter_ohlcv(ohlcv_list, quote_symbol=None, *, spike_ratio=SPIKE_RATIO,
                 converted=False, apply=None):
    """Return a sanitized OHLCV list plus spike diagnostics.

    Input rows are [ts, open, high, low, close, volume] (GeckoTerminal shape)
    or dict candles. Output ohlcv_list stays in the original input order.
    Spiked candles are dropped from the returned list (their high is
    not used for ATH). When the filter does not apply, the list is
    returned unchanged and note is None.
    """
    ratio = float(spike_ratio) if spike_ratio else SPIKE_RATIO
    rows = list(ohlcv_list or [])
    result = {
        "ohlcv_list": rows,
        "ignored": [],
        "n_ignored": 0,
        "applied": False,
        "note": None,
        "quote_symbol": quote_symbol_from_name(quote_symbol) or quote_symbol,
        "spike_ratio": ratio,
    }
    if not should_filter_spikes(quote_symbol, converted=converted, apply=apply):
        return result
    if len(rows) < 3:
        result["applied"] = True
        return result

    indexed = []
    for orig_i, row in enumerate(rows):
        ts = _row_ts(row)
        indexed.append((ts if ts is not None else float("inf"), orig_i, row))
    indexed.sort(key=lambda t: (t[0], t[1]))
    ordered = [t[2] for t in indexed]
    orig_of = [t[1] for t in indexed]
    hits = spike_indices(ordered, spike_ratio=ratio)
    if not hits:
        result["applied"] = True
        result["ohlcv_list"] = rows
        return result

    drop_orig = set()
    ignored = []
    for i in hits:
        row = ordered[i]
        orig_i = orig_of[i]
        left_h = _row_high(ordered[i - 1])
        right_h = _row_high(ordered[i + 1])
        h = _row_high(row)
        rec = {
            "index": orig_i,
            "ts": _row_ts(row),
            "high": h,
            "left_high": left_h,
            "right_high": right_h,
            "ratio_vs_neighbours": min(
                (h / left_h) if left_h else None,
                (h / right_h) if right_h else None,
            ),
        }
        ignored.append(rec)
        drop_orig.add(orig_i)
    sanitized = [row for i, row in enumerate(rows) if i not in drop_orig]
    result["ohlcv_list"] = sanitized
    result["ignored"] = ignored
    result["n_ignored"] = len(ignored)
    result["applied"] = True
    result["note"] = NOTE
    return result


def filter_series(series, quote_symbol=None, *, spike_ratio=SPIKE_RATIO,
                  converted=False, apply=None):
    """Same filter for already-normalized {ts, fdv_high_usd, fdv_close_usd} rows."""
    return filter_ohlcv(
        series, quote_symbol, spike_ratio=spike_ratio,
        converted=converted, apply=apply,
    )


def apply_to_ohlcv(ohlcv_list, quote_symbol=None, **kwargs):
    """Convenience: return (sanitized_list, note_or_None, filter_result)."""
    r = filter_ohlcv(ohlcv_list, quote_symbol, **kwargs)
    return r["ohlcv_list"], r["note"], r
