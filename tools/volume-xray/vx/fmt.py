"""Number formatting (port of volume-xray web v2 src/lib/format.ts) and label-safe text cleaning."""
import math
import re
import unicodedata


def safe_number(value, fallback=0):
    if isinstance(value, bool):
        return fallback
    if isinstance(value, (int, float)):
        return value if math.isfinite(value) else fallback
    if isinstance(value, str) and value.strip() != "":
        try:
            n = float(value)
        except ValueError:
            return fallback
        return n if math.isfinite(n) else fallback
    return fallback


def format_usd(value, digits=2):
    if value is None or isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return "\u2014"
    a = abs(value)
    if a >= 1_000_000_000:
        return "$%.2fB" % (value / 1_000_000_000)
    if a >= 1_000_000:
        return "$%.2fM" % (value / 1_000_000)
    if a >= 10_000:
        return "$%.1fK" % (value / 1_000)
    if a >= 1000:
        return "$%s" % format(int(math.floor(value + 0.5)) if value >= 0 else -int(math.floor(-value + 0.5)), ",")
    return "$%s" % format(value, ",.%df" % digits)


def format_pct(value, digits=0):
    if value is None or not isinstance(value, (int, float)) or not math.isfinite(value):
        return "\u2014"
    return "%.*f%%" % (digits, value * 100)


def format_ratio(value):
    if value is None or not isinstance(value, (int, float)) or not math.isfinite(value):
        return "\u2014"
    if value >= 100:
        return "%.0f\u00d7" % value
    if value >= 10:
        return "%.1f\u00d7" % value
    return "%.2f\u00d7" % value


def js_round(value):
    return int(math.floor(value + 0.5))


def short_address(value, left=4, right=4):
    if not value:
        return "\u2014"
    if len(value) <= left + right + 1:
        return value
    return "%s\u2026%s" % (value[:left], value[-right:])


_CTRL = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2060-\u2069]")


def safe_text(s, limit=32):
    """Clean token names/symbols from public APIs: strip control / bidi chars, neutralise @mentions, cap length."""
    s = unicodedata.normalize("NFKC", str(s or ""))
    s = _CTRL.sub("", s).replace("@", "").replace("http", "hxxp")
    s = " ".join(s.split())
    if len(s) > limit:
        s = s[:limit - 1] + "\u2026"
    return s
