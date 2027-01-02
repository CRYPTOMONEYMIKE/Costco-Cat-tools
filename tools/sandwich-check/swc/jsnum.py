"""Small helpers that reproduce JavaScript number semantics used by the approved v2 TypeScript."""
import math
from decimal import Decimal, ROUND_HALF_UP


def js_round(x):
    """Math.round: nearest integer, halves go toward +infinity."""
    return math.floor(x + 0.5)


def js_sign(x):
    if x > 0:
        return 1
    if x < 0:
        return -1
    return 0


def to_fixed(x, digits):
    """Number.prototype.toFixed (exact decimal expansion, ties round away from zero / up on the magnitude)."""
    if not math.isfinite(x):
        return str(x)
    q = Decimal(1).scaleb(-digits)
    d = Decimal(x).quantize(q, rounding=ROUND_HALF_UP)
    s = format(d, "f")
    if s.startswith("-") and float(s) == 0:
        s = s[1:]
    return s


def js_number(value):
    """JavaScript Number(string) for the strings GeckoTerminal returns."""
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value)
    if value is None:
        return 0.0
    s = str(value).strip()
    if s == "":
        return 0.0
    try:
        if s.lower().startswith(("0x", "0o", "0b")) and len(s) > 2:
            return float(int(s, 0))
        return float(s)
    except ValueError:
        return math.nan
