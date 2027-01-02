"""Faithful port of the Rug-Check Scorecard web app src/lib/format.ts."""
import datetime
import math

from .jsutil import to_fixed

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _is_nan(value):
    return isinstance(value, float) and math.isnan(value)


def format_usd(value):
    if value is None or _is_nan(value):
        return "Unknown"
    if value >= 1_000_000_000:
        return "$" + to_fixed(value / 1_000_000_000, 2) + "B"
    if value >= 1_000_000:
        return "$" + to_fixed(value / 1_000_000, 2) + "M"
    if value >= 1_000:
        return "$" + to_fixed(value / 1_000, 1) + "K"
    fixed = to_fixed(value, 0)
    if fixed == "0" and math.copysign(1.0, float(value)) < 0:
        fixed = "-0"  # JS (-0.4).toFixed(0) === "-0"
    return "$" + fixed


def format_pct(value, digits=1):
    if value is None or _is_nan(value):
        return "Unknown"
    return to_fixed(value, digits) + "%"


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
    """Approximate JS Date.parse for ISO strings (returns ms or None when invalid)."""
    if not isinstance(iso, str):
        if isinstance(iso, (int, float)) and not isinstance(iso, bool):
            return float(iso)
        return None
    s = iso.strip()
    if not s:
        return None
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        d = datetime.datetime.fromisoformat(s)
    except ValueError:
        return None
    if d.tzinfo is None:
        # JS parses date-only ISO as UTC but date-time without zone as local time.
        if len(iso.strip()) <= 10:
            d = d.replace(tzinfo=datetime.timezone.utc)
        else:
            d = d.astimezone()
    return d.timestamp() * 1000.0


def format_timestamp(iso):
    ms = parse_iso_ms(iso)
    if ms is None or not math.isfinite(ms):
        return iso
    d = datetime.datetime.fromtimestamp(ms / 1000.0, datetime.timezone.utc)
    hour = d.hour % 12 or 12
    ampm = "AM" if d.hour < 12 else "PM"
    return "%s %d, %d, %02d:%02d %s UTC" % (MONTHS[d.month - 1], d.day, d.year, hour, d.minute, ampm)


def iso_from_ms(ms):
    """JS new Date(ms).toISOString()."""
    d = datetime.datetime.fromtimestamp(ms / 1000.0, datetime.timezone.utc)
    return "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ" % (d.year, d.month, d.day, d.hour, d.minute, d.second,
                                                   d.microsecond // 1000)


def clamp(value, lo, hi):
    return min(hi, max(lo, value))
