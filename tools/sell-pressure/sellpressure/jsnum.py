"""JavaScript number formatting helpers so the Python port prints exactly what the web app prints."""
import math
from decimal import ROUND_HALF_UP, Decimal


def _finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def js_number(x):
    """Mimic JavaScript Number(x) for JSON values (strings, numbers, None, bool)."""
    if x is None:
        return 0.0
    if isinstance(x, bool):
        return 1.0 if x else 0.0
    if isinstance(x, (int, float)):
        return float(x)
    if isinstance(x, str):
        s = x.strip()
        if s == "":
            return 0.0
        try:
            if s.lower().startswith("0x") or s.lower().startswith("-0x"):
                return float(int(s, 16))
            return float(s)
        except ValueError:
            return math.nan
    return math.nan


def to_fixed(x, digits):
    """Mimic Number.prototype.toFixed (round half away from zero on the exact binary value)."""
    x = float(x)
    if math.isnan(x):
        return "NaN"
    if math.isinf(x):
        return "Infinity" if x > 0 else "-Infinity"
    q = Decimal(1).scaleb(-digits)
    d = Decimal(repr(abs(x))).quantize(q, rounding=ROUND_HALF_UP)
    if x < 0 and d != 0:
        return "-" + format(d, "f")
    return format(d, "f")


def format_usd(value):
    """Mimic value.toLocaleString("en-US", {style: "currency", currency: "USD", 2 fraction digits})."""
    v = float(value)
    s = to_fixed(abs(v), 2)
    whole, frac = s.split(".")
    grouped = "{:,}".format(int(whole))
    sign = "-" if v < 0 else ""
    return "%s$%s.%s" % (sign, grouped, frac)
