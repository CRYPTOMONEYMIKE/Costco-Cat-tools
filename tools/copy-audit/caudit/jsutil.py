"""JavaScript semantics helpers so the Python port behaves exactly like the web app."""
import math
from decimal import ROUND_HALF_UP, Decimal

JS_WS = "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"


def js_trim(value):
    return str(value).strip(JS_WS)


def js_upper(s):
    """String.prototype.toUpperCase (differs from Python for a few characters)."""
    return str(s).replace("\u00df", "SS").replace("\u1e9e", "SS").upper()


def is_finite_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def to_fixed(x, digits):
    """Number.prototype.toFixed (round half away from zero on the exact binary value; >= 1e21 uses ToString)."""
    x = float(x)
    if math.isnan(x):
        return "NaN"
    if math.isinf(x):
        return "Infinity" if x > 0 else "-Infinity"
    if abs(x) >= 1e21:
        return js_number_to_string(x)
    q = Decimal(1).scaleb(-digits)
    d = Decimal.from_float(abs(x)).quantize(q, rounding=ROUND_HALF_UP)
    if x < 0:  # JS keeps the minus sign even when a negative value rounds to zero ("-0")
        return "-" + format(d, "f")
    return format(d, "f")


def js_number_to_string(x):
    x = float(x)
    if math.isnan(x):
        return "NaN"
    if math.isinf(x):
        return "Infinity" if x > 0 else "-Infinity"
    if x == int(x) and abs(x) < 1e21:
        return str(int(x))
    r = repr(x)
    if "e" in r:
        mant, exp = r.split("e")
        e = int(exp)
        sign = "+" if e >= 0 else "-"
        if abs(x) >= 1e21 or abs(x) < 1e-6:
            return "%se%s%d" % (mant, sign, abs(e))
        d = Decimal(r)
        return format(d, "f")
    return r


def js_round(x):
    """Math.round (half toward +infinity)."""
    return math.floor(float(x) + 0.5)


def log10(x):
    return math.log10(x)
