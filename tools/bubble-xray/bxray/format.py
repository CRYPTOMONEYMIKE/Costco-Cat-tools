"""Faithful port of the bubble-xray web app src/lib/format.ts."""
import datetime
import math
import re

from decimal import ROUND_HALF_UP, Decimal

from .jsutil import js_number_to_string, js_round


def to_fixed(x, digits):
    """Number.prototype.toFixed on the exact binary value (ties pick the larger n), keeping the sign of -0."""
    x = float(x)
    if math.isnan(x):
        return "NaN"
    if math.isinf(x):
        return "Infinity" if x > 0 else "-Infinity"
    if abs(x) >= 1e21:
        return js_number_to_string(x)
    q = Decimal(1).scaleb(-digits)
    v = Decimal(x).quantize(q, rounding=ROUND_HALF_UP)
    s = format(v, "f")
    if math.copysign(1.0, x) < 0 and not s.startswith("-"):
        s = "-" + s
    return s


def shorten_address(address, size=4):
    if len(address) <= size * 2 + 1:
        return address
    return address[:size] + "\u2026" + address[len(address) - size:]


def format_pct(value, digits=1):
    if not (isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)):
        return "\u2014"
    return to_fixed(value, digits) + "%"


def format_usd(value, digits=2):
    if value is None or not (isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)):
        return "\u2014"
    a = abs(value)
    if a >= 1_000_000_000:
        return "$" + to_fixed(value / 1_000_000_000, 2) + "B"
    if a >= 1_000_000:
        return "$" + to_fixed(value / 1_000_000, 2) + "M"
    if a >= 1_000:
        return "$" + to_fixed(value / 1_000, 2) + "K"
    if a >= 1:
        return "$" + to_fixed(value, digits)
    if a == 0:
        return "$0"
    decimals = max(digits, 2)
    while decimals < 12 and float(to_fixed(a, decimals)) == 0:
        decimals += 1
    significant = min(12, max(decimals, math.ceil(-math.log10(a)) + 2))
    fixed = to_fixed(value, significant)
    fixed = re.sub(r"(\.\d*?[1-9])0+$", r"\1", fixed)
    fixed = re.sub(r"\.0+$", "", fixed)
    return "$" + fixed


def _group(int_part):
    neg = int_part.startswith("-")
    if neg:
        int_part = int_part[1:]
    out = []
    while len(int_part) > 3:
        out.insert(0, int_part[-3:])
        int_part = int_part[:-3]
    out.insert(0, int_part)
    return ("-" if neg else "") + ",".join(out)


def format_number(value):
    """Intl.NumberFormat('en-US', { maximumFractionDigits: 2 })."""
    if value is None or not (isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)):
        return "\u2014"
    # Intl rounds the shortest decimal representation half away from zero (differs from toFixed).
    d = Decimal(repr(abs(float(value)))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    s = format(d, "f")
    if value < 0:
        s = "-" + s
    s = re.sub(r"(\.\d*?)0+$", r"\1", s)
    s = re.sub(r"\.$", "", s)
    if "." in s:
        i, f = s.split(".")
        return _group(i) + "." + f
    return _group(s)


def utc_stamp(date=None):
    if date is None:
        date = datetime.datetime.now(datetime.timezone.utc)
    if isinstance(date, (int, float)):
        date = datetime.datetime.fromtimestamp(date / 1000.0, datetime.timezone.utc)
    d = date.astimezone(datetime.timezone.utc)
    return "%04d-%02d-%02d %02d:%02d UTC" % (d.year, d.month, d.day, d.hour, d.minute)


_URI_SAFE = "-_.!~*'()"


def encode_uri_component(s):
    import urllib.parse
    return urllib.parse.quote(str(s), safe=_URI_SAFE, encoding="utf-8", errors="strict")


def solscan_account_url(address):
    return "https://solscan.io/account/" + encode_uri_component(address)


def solscan_token_url(mint):
    return "https://solscan.io/token/" + encode_uri_component(mint)


__all__ = ["shorten_address", "format_pct", "format_usd", "format_number", "utc_stamp", "js_number_to_string",
           "js_round"]
