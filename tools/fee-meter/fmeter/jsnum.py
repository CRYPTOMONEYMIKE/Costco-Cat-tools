"""JavaScript number semantics used by the approved Fee Meter web v2 (toFixed, toLocaleString, String)."""
import math
from decimal import Decimal, ROUND_HALF_UP


def is_finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def finite_non_negative(value):
    """fees.ts finiteNonNegative: non-finite or negative -> 0."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(v) or v < 0:
        return 0.0
    return v


def to_fixed(x, digits):
    """Number.prototype.toFixed: exact binary value, ties round away from zero."""
    if not math.isfinite(x):
        if math.isnan(x):
            return "NaN"
        return "Infinity" if x > 0 else "-Infinity"
    if abs(x) >= 1e21:
        return js_string(x)
    q = Decimal(1).scaleb(-digits)
    d = Decimal(x).quantize(q, rounding=ROUND_HALF_UP)
    s = format(d, "f")
    if s.startswith("-") and float(s) == 0:
        s = s[1:]
    return s


def to_locale_en_us(x, min_frac, max_frac):
    """Number.prototype.toLocaleString('en-US', {minimumFractionDigits, maximumFractionDigits})."""
    if not math.isfinite(x):
        return js_string(x)
    # Intl rounds the shortest round-trip decimal representation (not the exact binary value, unlike toFixed).
    d = Decimal(repr(float(x)))
    # Round to max_frac digits, half away from zero (Intl default roundingMode "halfExpand").
    q = Decimal(1).scaleb(-max_frac)
    r = d.quantize(q, rounding=ROUND_HALF_UP)
    s = format(abs(r), ",.%df" % max_frac)
    if "." in s and max_frac > min_frac:
        whole, frac = s.split(".")
        frac = frac.rstrip("0")
        while len(frac) < min_frac:
            frac += "0"
        s = whole + ("." + frac if frac else "")
    neg = r < 0
    return ("-" if neg else "") + s


def js_string(x):
    """String(number) like JavaScript (shortest round-trip, integers without '.0')."""
    if isinstance(x, bool):
        return "true" if x else "false"
    x = float(x)
    if math.isnan(x):
        return "NaN"
    if math.isinf(x):
        return "Infinity" if x > 0 else "-Infinity"
    if x == 0:
        return "0"
    r = repr(x)
    if "e" in r:
        mant, exp = r.split("e")
        e = int(exp)
        neg = mant.startswith("-")
        mant = mant.lstrip("-")
        digits = mant.replace(".", "")
        if -7 < e < 21:
            if e >= 0:
                intpart = digits[:e + 1].ljust(e + 1, "0")
                frac = digits[e + 1:]
                r = intpart + ("." + frac if frac else "")
            else:
                r = "0." + "0" * (-e - 1) + digits
        else:
            m = digits[0] + ("." + digits[1:] if len(digits) > 1 else "")
            r = m + "e" + ("+" if e >= 0 else "-") + str(abs(e))
        return ("-" if neg else "") + r
    if r.endswith(".0"):
        r = r[:-2]
    return r
