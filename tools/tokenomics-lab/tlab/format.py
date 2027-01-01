"""Faithful port of the Tokenomics Lab web app src/lib/format.ts."""
import datetime as _dt
import math
import re

from .jsnum import JS_WS, js_number_from_string, to_exponential, to_fixed, to_locale_en_us

DASH = "\u2014"
_STRIP_RE = re.compile("[$,%" + JS_WS + ",]")


def _finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def format_usd(value, digits=2):
    if not _finite(value):
        return DASH
    a = abs(value)
    if a >= 1_000_000_000:
        return "$" + to_fixed(value / 1_000_000_000, 2) + "B"
    if a >= 1_000_000:
        return "$" + to_fixed(value / 1_000_000, 2) + "M"
    if a >= 10_000:
        return "$" + to_fixed(value / 1_000, 1) + "K"
    return "$" + to_locale_en_us(value, digits, digits)


def format_usd_exact(value):
    if not _finite(value):
        return DASH
    if abs(value) >= 1:
        return "$" + to_locale_en_us(value, 2, 2)
    return "$" + to_locale_en_us(value, 2, 6)


def format_price(value):
    if not _finite(value) or value == 0:
        return "$0"
    a = abs(value)
    if a >= 1:
        return "$" + to_locale_en_us(value, 0, 4)
    if a >= 0.0001:
        return "$" + re.sub(r"\.$", "", re.sub(r"0+$", "", to_fixed(value, 6)))
    return "$" + to_exponential(value, 3)


def format_tokens(value):
    if not _finite(value):
        return DASH
    a = abs(value)
    if a >= 1_000_000_000:
        return to_fixed(value / 1_000_000_000, 2) + "B"
    if a >= 1_000_000:
        return to_fixed(value / 1_000_000, 2) + "M"
    if a >= 1_000:
        return to_fixed(value / 1_000, 2) + "K"
    return to_locale_en_us(value, 0, 2)


def format_pct(value, digits=1):
    if not _finite(value):
        return DASH
    return to_fixed(value, digits) + "%"


def format_ratio(value, digits=2):
    if not _finite(value):
        return "\u221e"
    return to_fixed(value, digits) + "\u00d7"


def _utc(date):
    if date is None:
        return _dt.datetime.now(_dt.timezone.utc)
    return date


def utc_date_stamp(date=None):
    d = _utc(date)
    return "%04d-%02d-%02d" % (d.year, d.month, d.day)


def utc_stamp(date=None):
    d = _utc(date)
    return "Simulated %s %02d:%02d UTC" % (utc_date_stamp(d), d.hour, d.minute)


def parse_number(raw):
    cleaned = _STRIP_RE.sub("", str(raw))
    if cleaned in ("", "-", "."):
        return 0
    value = js_number_from_string(cleaned)
    return value if math.isfinite(value) else 0
