"""Input sanitizing ported from the Red-Flag Wall web app src/lib/sanitize.ts."""
import re
import unicodedata
from urllib.parse import urlsplit

from .jsutil import JS_WS_CHARS, js_lower, js_slice

MAX_QUERY_LENGTH = 80
MAX_DISPLAY_LENGTH = 2000

_CONTROL_CHARS = re.compile("[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]")
_ANGLE_AND_QUOTES = re.compile("[<>\"'\x60]")
_JS_S = "[" + re.escape(JS_WS_CHARS) + "]"
_DANGEROUS_SCHEMES = re.compile("(?:javascript|data|vbscript|file|blob)" + _JS_S + "*:", re.IGNORECASE | re.ASCII)
_WS_RUN = re.compile(_JS_S + "+")
_NOT_SLUG = re.compile("[^a-z0-9-]")


def _strip_unsafe_search_chars(raw):
    value = unicodedata.normalize("NFKC", raw)
    value = _CONTROL_CHARS.sub("", value)
    value = _ANGLE_AND_QUOTES.sub("", value)
    value = _DANGEROUS_SCHEMES.sub("", value)
    value = _WS_RUN.sub(" ", value)
    return js_slice(value, 0, MAX_QUERY_LENGTH)


def sanitize_search_input(raw):
    if not isinstance(raw, str):
        return ""
    return _strip_unsafe_search_chars(raw)


def sanitize_search_query(raw):
    if not isinstance(raw, str):
        return ""
    return _strip_unsafe_search_chars(raw).strip(JS_WS_CHARS)


def sanitize_display_text(raw, max_length=MAX_DISPLAY_LENGTH):
    if not isinstance(raw, str):
        return ""
    ok = isinstance(max_length, (int, float)) and not isinstance(max_length, bool) and max_length == max_length \
        and max_length not in (float("inf"), float("-inf"))
    limit = min(max_length, MAX_DISPLAY_LENGTH) if ok and max_length > 0 else MAX_DISPLAY_LENGTH
    value = unicodedata.normalize("NFKC", raw)
    value = _CONTROL_CHARS.sub("", value)
    value = re.sub("[<>]", "", value)
    value = _DANGEROUS_SCHEMES.sub("", value)
    return js_slice(value, 0, int(limit)) if limit == int(limit) else _slice_frac(value, limit)


def _slice_frac(value, limit):
    import math
    return js_slice(value, 0, math.floor(limit))


def sanitize_id(raw):
    if not isinstance(raw, str):
        return ""
    value = js_lower(unicodedata.normalize("NFKC", raw))
    return js_slice(_NOT_SLUG.sub("", value), 0, 64)


_SCHEME = re.compile(r"^([A-Za-z][A-Za-z0-9+.\\-]*):")
_BAD_HOST = set(" <>\"'{}|^\x60")


def is_safe_http_url(raw):
    """Mirror of `new URL(raw)` (no base) followed by a protocol check of http: or https:."""
    if not isinstance(raw, str):
        return False
    s = re.sub("^[\x00-\x20]+|[\x00-\x20]+$", "", raw)
    s = s.replace("\t", "").replace("\n", "").replace("\r", "")
    m = _SCHEME.match(s)
    if not m or m.group(1).lower() not in ("http", "https"):
        return False
    host = re.sub(r"^[/\\]+", "", s[m.end():])
    host = re.split(r"[/?#\\\\]", host, maxsplit=1)[0]
    if not host or any(c in _BAD_HOST for c in host):
        return False
    try:
        urlsplit("http://" + host)
    except ValueError:
        return False
    return True
