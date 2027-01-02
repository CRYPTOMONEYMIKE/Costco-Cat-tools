"""Handle sanitizing ported from the Rug-Proof Simulator web app src/lib/sanitize.ts."""
import re
import unicodedata

from .data import DEFAULT_HANDLE, HANDLE_MAX_LENGTH
from .jsutil import JS_WS_CHARS, js_len, js_slice

_CONTROL_CHARS = re.compile("[\u0000-\u001F\u007F-\u009F\u200B-\u200F\u202A-\u202E\u2060-\u206F\uFEFF]")
_HTML_TAGS = re.compile("</?[^>]+>")
_HTML_ENTITIES = re.compile("&(#x?[0-9a-fA-F]+|[a-zA-Z]+);")
_MARKUP = re.compile("[<>&\"'`]")
_JS_WS_RUN = re.compile("[" + re.escape(JS_WS_CHARS) + "]+")
_LETTER_NUMBER = ("L", "N")
_KEEP = set(" @._+-")


def _disallowed(ch):
    if ch in _KEEP:
        return False
    return unicodedata.category(ch)[0] not in _LETTER_NUMBER


def _strip_disallowed(value):
    return "".join(ch for ch in value if not _disallowed(ch))


def sanitize_handle(raw):
    if not isinstance(raw, str):
        return DEFAULT_HANDLE
    value = unicodedata.normalize("NFKC", raw)
    value = _CONTROL_CHARS.sub("", value)
    value = _HTML_TAGS.sub("", value)
    value = _HTML_ENTITIES.sub("", value)
    value = _MARKUP.sub("", value)
    value = _strip_disallowed(value)
    value = _JS_WS_RUN.sub(" ", value).strip(JS_WS_CHARS)
    if js_len(value) > HANDLE_MAX_LENGTH:
        value = js_slice(value, 0, HANDLE_MAX_LENGTH).strip(JS_WS_CHARS)
    return value if js_len(value) > 0 else DEFAULT_HANDLE


def clamp_handle_input(raw):
    return js_slice(_CONTROL_CHARS.sub("", unicodedata.normalize("NFKC", raw)), 0, HANDLE_MAX_LENGTH * 2)
