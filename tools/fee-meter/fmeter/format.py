"""Formatting ported from the approved Fee Meter web v2 src/lib/format.ts."""
import math

from .jsnum import js_string, to_fixed, to_locale_en_us


def _finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def format_usd(value, digits=2):
    if not _finite(value):
        return "$0.00"
    a = abs(value)
    if a >= 1_000_000:
        return "$" + to_fixed(value / 1_000_000, 2) + "M"
    if a >= 10_000:
        return "$" + to_locale_en_us(value, 0, 0)
    return "$" + to_locale_en_us(value, digits, digits)


def format_pct(rate, digits=2):
    if not _finite(rate):
        return "0%"
    return to_fixed(rate * 100, digits) + "%"


def format_break_even_label(round_trip_rate, break_even_gain_rate):
    """v2 must-fix: unrecoverable round trips (roundTripRate >= 1) say 'Fees >= trade', never 0.0%."""
    if _finite(round_trip_rate) and round_trip_rate >= 1:
        return "Fees >= trade"
    return format_pct(break_even_gain_rate, 1)


def format_input_draft(value):
    if not _finite(value):
        return "0"
    return js_string(value)


def format_pct_points(pct, digits=2):
    if not _finite(pct):
        return "0%"
    return to_fixed(pct, digits) + "%"


def format_sol(value):
    if not _finite(value):
        return "0 SOL"
    return to_fixed(value, 3 if value >= 0.01 else 6) + " SOL"


def parse_input_number(raw):
    s = str(raw)
    if s.strip() == "":
        return 0
    try:
        v = float(s.strip())
    except ValueError:
        return 0
    return v if math.isfinite(v) else 0
