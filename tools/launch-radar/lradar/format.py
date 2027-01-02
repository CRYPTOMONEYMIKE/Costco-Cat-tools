"""Faithful port of the Launch Radar web app v2 src/lib/format.ts."""
import datetime
import math

from .jsutil import js_number_to_string, js_trim, to_fixed

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _missing(value):
    return value is None or (isinstance(value, float) and math.isnan(value))


def format_usd(value):
    if _missing(value):
        return "Unknown"
    a = abs(value)
    if a >= 1_000_000_000:
        return "$" + to_fixed(value / 1_000_000_000, 2) + "B"
    if a >= 1_000_000:
        return "$" + to_fixed(value / 1_000_000, 2) + "M"
    if a >= 1_000:
        return "$" + to_fixed(value / 1_000, 1) + "K"
    fixed = to_fixed(value, 0)
    if fixed == "0" and math.copysign(1.0, float(value)) < 0:
        fixed = "-0"  # JS (-0.4).toFixed(0) === "-0"
    return "$" + fixed


def format_pct(value, digits=1):
    if _missing(value):
        return "Unknown"
    sign = "+" if value > 0 else ""
    return sign + to_fixed(value, digits) + "%"


def format_ratio(value, digits=1):
    if _missing(value) or not math.isfinite(value):
        return "Unknown"
    return to_fixed(value, digits) + "x"


def format_age(created_at, now):
    if not created_at:
        return "Unknown"
    ms = max(0, now - created_at)
    minutes = math.floor(ms / 60_000)
    if minutes < 60:
        return "%d min" % minutes
    hours = math.floor(minutes / 60)
    if hours < 48:
        return "%d hr" % hours
    days = math.floor(hours / 24)
    if days < 60:
        return "%d days" % days
    months = math.floor(days / 30)
    if months < 24:
        return "%d mo" % months
    return "%d yr" % math.floor(days / 365)


def parse_iso_ms(iso):
    """Approximate JS Date.parse for the ISO strings this tool produces. Returns ms or None."""
    if not isinstance(iso, str):
        return None
    s = iso.strip()
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        d = datetime.datetime.fromisoformat(s)
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=datetime.timezone.utc)
    return d.timestamp() * 1000.0


def _utc(ms):
    return datetime.datetime.fromtimestamp(ms / 1000.0, datetime.timezone.utc)


def format_timestamp(iso):
    ms = parse_iso_ms(iso)
    if ms is None:
        return iso
    d = _utc(ms)
    hour = d.hour % 12 or 12
    ampm = "AM" if d.hour < 12 else "PM"
    return "%s %d, %d, %02d:%02d %s UTC" % (MONTHS[d.month - 1], d.day, d.year, hour, d.minute, ampm)


def format_receipt_timestamp(iso):
    ms = parse_iso_ms(iso)
    if ms is None:
        return "Scanned unknown UTC"
    d = _utc(ms)
    return "Scanned %04d-%02d-%02d %02d:%02d UTC" % (d.year, d.month, d.day, d.hour, d.minute)


def iso_from_ms(ms):
    """JS new Date(ms).toISOString()."""
    d = _utc(ms)
    return "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ" % (d.year, d.month, d.day, d.hour, d.minute, d.second,
                                                   d.microsecond // 1000)


def clamp(value, lo, hi):
    return min(hi, max(lo, value))


def _u16_slice(s, start, end=None):
    b = s.encode("utf-16-le", "surrogatepass")
    units = [b[i:i + 2] for i in range(0, len(b), 2)]
    sel = units[start:end] if end is not None else units[start:]
    return b"".join(sel).decode("utf-16-le", "surrogatepass")


def _u16_len(s):
    return len(s.encode("utf-16-le", "surrogatepass")) // 2


def shorten_ca(ca, size=4):
    if _u16_len(ca) <= size * 2 + 1:
        return ca
    return _u16_slice(ca, 0, size) + "\u2026" + _u16_slice(ca, -size)


def clip_text(value, max_len=48):
    trimmed = js_trim(value)
    if _u16_len(trimmed) <= max_len:
        return trimmed
    return _u16_slice(trimmed, 0, max(0, max_len - 1)) + "\u2026"


_ENC_KEEP = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.!~*'()")


def encode_uri_component(s):
    out = []
    for byte in str(s).encode("utf-8"):
        ch = chr(byte)
        if ch in _ENC_KEEP:
            out.append(ch)
        else:
            out.append("%%%02X" % byte)
    return "".join(out)


__all__ = ["format_usd", "format_pct", "format_ratio", "format_age", "format_timestamp", "format_receipt_timestamp",
           "clamp", "shorten_ca", "clip_text", "encode_uri_component", "iso_from_ms", "parse_iso_ms",
           "js_number_to_string"]
