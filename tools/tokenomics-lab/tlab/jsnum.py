"""JavaScript number semantics used by the Tokenomics Lab web app (Number, toFixed, toExponential, toLocaleString)."""
import math
import re
from decimal import Decimal, ROUND_HALF_UP, localcontext

JS_WS = "\t\n\x0b\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
_DEC_RE = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$")


def js_trim(s):
    return str(s).strip(JS_WS)


def js_number_from_string(s):
    """Number(string)."""
    s = js_trim(s)
    if s == "":
        return 0.0
    if s in ("Infinity", "+Infinity"):
        return math.inf
    if s == "-Infinity":
        return -math.inf
    m = re.match(r"^([+-]?)0([xXoObB])([0-9a-fA-F]+)$", s)
    if m:
        base = {"x": 16, "o": 8, "b": 2}[m.group(2).lower()]
        try:
            v = int(m.group(3), base)
        except ValueError:
            return math.nan
        if m.group(2).lower() == "x" or all(c in "01" for c in m.group(3)) or \
                (m.group(2).lower() == "o" and all(c in "01234567" for c in m.group(3))):
            if m.group(1):
                return math.nan  # sign not allowed before radix prefixes
            return float(v)
        return math.nan
    if not s.isascii() or not _DEC_RE.match(s):
        return math.nan  # JS Number() rejects non-ASCII digits (e.g. fullwidth)
    try:
        return float(s)
    except ValueError:
        return math.nan
    except OverflowError:
        return math.inf


def to_fixed(x, digits):
    """Number.prototype.toFixed: exact binary value, ties away from zero; >= 1e21 falls back to String."""
    x = float(x)
    if not math.isfinite(x):
        return js_number_to_string(x)
    if abs(x) >= 1e21:
        return js_number_to_string(x)
    q = Decimal(1).scaleb(-digits)
    with localcontext() as ctx:
        ctx.prec = 400
        d = Decimal(x).quantize(q, rounding=ROUND_HALF_UP)
    s = format(d, "f")
    if float(s) == 0 and math.copysign(1, x) < 0:
        s = "-" + s.lstrip("-")
    return s


def to_exponential(x, digits):
    """Number.prototype.toExponential(digits): exact binary value, ties away from zero."""
    x = float(x)
    if not math.isfinite(x):
        return js_number_to_string(x)
    if x == 0:
        mant = "0" + ("." + "0" * digits if digits else "")
        return mant + "e+0"
    d = Decimal(x)
    sign = "-" if d < 0 else ""
    d = abs(d)
    # exponent of the normalized form
    e = d.adjusted()
    q = Decimal(1).scaleb(e - digits)
    r = d.quantize(q, rounding=ROUND_HALF_UP)
    if r.adjusted() != e:
        e = r.adjusted()
    mant_digits = format(r.scaleb(-e), "f").replace(".", "")
    mant_digits = mant_digits[:digits + 1].ljust(digits + 1, "0")
    mant = mant_digits[0] + ("." + mant_digits[1:] if digits else "")
    return sign + mant + "e" + ("+" if e >= 0 else "-") + str(abs(e))


def to_locale_en_us(x, min_frac, max_frac):
    """Number.prototype.toLocaleString('en-US', {minimumFractionDigits, maximumFractionDigits}).
    Intl rounds the shortest round-trip decimal representation, half away from zero."""
    x = float(x)
    if not math.isfinite(x):
        return js_number_to_string(x)
    d = Decimal(repr(x))
    q = Decimal(1).scaleb(-max_frac)
    with localcontext() as ctx:
        ctx.prec = 400
        r = d.quantize(q, rounding=ROUND_HALF_UP)
    s = format(abs(r), ",.%df" % max_frac)
    if "." in s and max_frac > min_frac:
        whole, frac = s.split(".")
        frac = frac.rstrip("0")
        while len(frac) < min_frac:
            frac += "0"
        s = whole + ("." + frac if frac else "")
    neg = math.copysign(1, x) < 0
    return ("-" if neg else "") + s


def js_number_to_string(x):
    """String(number)."""
    if isinstance(x, int) and not isinstance(x, bool):
        if abs(x) < 1e21:
            return str(x)
        x = float(x)
    x = float(x)
    if math.isnan(x):
        return "NaN"
    if math.isinf(x):
        return "Infinity" if x > 0 else "-Infinity"
    if x == 0:
        return "0"
    r = repr(x)
    neg = r.startswith("-")
    if neg:
        r = r[1:]
    if "e" in r:
        mant, exp = r.split("e")
        exp = int(exp)
    else:
        mant, exp = r, 0
    if "." in mant:
        ip, fp = mant.split(".")
    else:
        ip, fp = mant, ""
    digits = (ip + fp).lstrip("0")
    n = len(ip) - (len(ip + fp) - len(digits)) + exp
    digits = digits.rstrip("0") or "0"
    k = len(digits)
    if k <= n <= 21:
        s = digits + "0" * (n - k)
    elif 0 < n <= 21:
        s = digits[:n] + "." + digits[n:]
    elif -6 < n <= 0:
        s = "0." + "0" * (-n) + digits
    else:
        e = n - 1
        m = digits[0] + ("." + digits[1:] if k > 1 else "")
        s = m + "e" + ("+" if e >= 0 else "-") + str(abs(e))
    return ("-" if neg else "") + s
