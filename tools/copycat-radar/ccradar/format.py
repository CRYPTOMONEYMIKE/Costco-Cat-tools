"""Port of src/lib/format.ts."""
import datetime as _dt
from urllib.parse import urlsplit, urlunsplit

from .jsutil import is_finite_number, js_number_to_string, js_round, to_fixed

_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sept", "Oct", "Nov", "Dec"]


def format_usd(value):
    if value is None or not is_finite_number(value):
        return "unknown"
    a = abs(value)
    if a >= 1_000_000_000:
        return "$" + to_fixed(value / 1_000_000_000, 2) + "B"
    if a >= 1_000_000:
        return "$" + to_fixed(value / 1_000_000, 2) + "M"
    if a >= 1_000:
        return "$" + to_fixed(value / 1_000, 1) + "K"
    if a >= 1:
        return "$" + to_fixed(value, 2)
    return "$" + to_fixed(value, 4)


def format_age(created_at, now):
    if not created_at or not is_finite_number(created_at):
        return "unknown age"
    days = max(0, (now - created_at) / 86_400_000)
    if days < 1:
        return "%dh old" % max(1, js_round(days * 24))
    if days < 60:
        return "%dd old" % js_round(days)
    if days < 730:
        return "%dmo old" % js_round(days / 30)
    return to_fixed(days / 365, 1) + "y old"


def short_addr(value, size=4):
    if not value:
        return "unknown"
    n = len(value.encode("utf-16-le")) // 2
    if n <= size * 2 + 1:
        return value
    # JS slice works on UTF-16 units; addresses are ASCII base58.
    return value[:size] + "\u2026" + value[-size:]


def format_timestamp(ms):
    if not is_finite_number(ms):
        return "unknown time"
    try:
        d = _dt.datetime.fromtimestamp(ms / 1000.0, tz=_dt.timezone.utc)
    except (OverflowError, OSError, ValueError):
        return "unknown time"
    return "%02d %s %d, %02d:%02d UTC" % (d.day, _MONTHS[d.month - 1], d.year, d.hour, d.minute)


def format_risk_score(score):
    if score is None or not is_finite_number(score):
        return "n/a"
    return js_number_to_string(score) + "/100 (lower = safer)"


def escape_html(value):
    return (value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&#39;"))


def safe_https_url(value):
    if not value:
        return None
    try:
        p = urlsplit(value)
        if not p.scheme:
            return None
        if p.scheme.lower() != "https":
            return None
        if not p.netloc:
            return None
        # The WHATWG URL serializer lowercases scheme + host and adds "/" for an empty path.
        netloc = p.netloc
        if "@" in netloc:
            userinfo, _, host = netloc.rpartition("@")
            netloc = userinfo + "@" + host.lower()
        else:
            netloc = netloc.lower()
        return urlunsplit(("https", netloc, p.path or "/", p.query, p.fragment))
    except Exception:
        return None
