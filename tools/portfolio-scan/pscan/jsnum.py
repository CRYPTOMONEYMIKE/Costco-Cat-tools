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


def js_round(x):
    """Mimic Math.round (half toward +infinity)."""
    return math.floor(float(x) + 0.5)


def _group(n):
    return "{:,}".format(int(n))


def to_locale_en_us(x, max_frac):
    """Mimic Number.prototype.toLocaleString("en-US", {maximumFractionDigits}) (halfExpand rounding)."""
    v = float(x)
    s = to_fixed(abs(v), max_frac)
    if "." in s:
        whole, frac = s.split(".")
        frac = frac.rstrip("0")
    else:
        whole, frac = s, ""
    out = _group(whole) + ("." + frac if frac else "")
    neg = v < 0 and float(s) != 0
    return ("-" if neg else "") + out


def format_usd_portfolio(value):
    """Port of score.ts formatUsd."""
    if value is None or not _finite(value):
        return "\u2014"
    v = float(value)
    a = abs(v)
    # Intl currency style: minimumFractionDigits is 2 unless maximumFractionDigits is lower.
    digits = 0 if a >= 1000 else (2 if a >= 1 else 4)
    minimum = min(2, digits)
    s = to_fixed(a, digits)
    whole, _, frac = s.partition(".")
    frac = frac.rstrip("0")
    if len(frac) < minimum:
        frac = frac + "0" * (minimum - len(frac))
    body = "$" + _group(whole) + ("." + frac if frac else "")
    return ("-" if v < 0 and float(s) != 0 else "") + body


def format_pct(value):
    return to_fixed(value, 1) + "%"


def locale_compare(a, b):
    """Approximate String.prototype.localeCompare for the ASCII flag labels used here (ICU root: case-insensitive
    primary order, then lowercase before uppercase)."""
    ka = [(c.lower(), 0 if c.islower() else 1) for c in a]
    kb = [(c.lower(), 0 if c.islower() else 1) for c in b]
    pa = [k[0] for k in ka]
    pb = [k[0] for k in kb]
    if pa != pb:
        return -1 if pa < pb else 1
    if ka != kb:
        return -1 if ka < kb else 1
    return 0
