"""Number and date formatting (port of web v2 src/lib/format.ts, en-US locale like the reviewed build)."""
import math
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal


def _is_finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _locale(amount, digits):
    """toLocaleString(undefined, {maximumFractionDigits: digits}) in en-US: grouped, trailing zeros dropped."""
    q = Decimal(repr(float(amount))).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
    text = format(q, ",f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in ("-0", ""):
        text = "0"
    return text


def format_token_amount(amount, digits=2):
    if not _is_finite(amount):
        return "unknown"
    a = abs(amount)
    if a >= 1_000_000_000:
        return _locale(amount / 1_000_000_000, digits) + " billion"
    if a >= 1_000_000:
        return _locale(amount / 1_000_000, digits) + " million"
    return _locale(amount, digits)


def format_exact_amount(amount):
    if not _is_finite(amount):
        return "unknown"
    return _locale(amount, 4)


def format_percent(part, whole):
    if not _is_finite(part) or not _is_finite(whole) or whole <= 0:
        return "unknown"
    pct = (part / whole) * 100
    if pct > 0 and pct < 0.01:
        return "<0.01%"
    return _locale(pct, 2) + "%"


def raw_to_ui(raw, decimals):
    return float(raw) / float(10 ** decimals)


def format_utc(timestamp):
    if not _is_finite(timestamp) or timestamp <= 0:
        return "unknown date"
    try:
        dt = datetime.fromtimestamp(timestamp, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return "unknown date"
    hour = dt.hour % 12 or 12
    ampm = "AM" if dt.hour < 12 else "PM"
    return "%s %d, %d, %d:%02d %s UTC" % (dt.strftime("%b"), dt.day, dt.year, hour, dt.minute, ampm)


def shorten_address(address):
    if len(address) <= 12:
        return address
    return address[:4] + "..." + address[-4:]
