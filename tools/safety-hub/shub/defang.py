"""Port of src/lib/defang.ts (Safety Hub web app)."""
import re

from .jsutil import js_trim

_RULES = [
    (re.compile(r"\bhttps://", re.I | re.A), "hxxps://"),
    (re.compile(r"\bhttp://", re.I | re.A), "hxxp://"),
    (re.compile(r"\bftp://", re.I | re.A), "fxp://"),
    (re.compile(r"\bjavascript:", re.I | re.A), "javascript[:]"),
    (re.compile(r"\bdata:", re.I | re.A), "data[:]"),
    (re.compile(r"\bvbscript:", re.I | re.A), "vbscript[:]"),
    (re.compile(r"(^|[\s\"'<(])//"), "\\1hxxp://"),
]
_DEFANGED_SCHEME = re.compile(r"^(hxxps?|fxp)://", re.I | re.A)
_DEFANGED_COLON = re.compile(r"^(javascript|data|vbscript)\[:\]", re.I | re.A)
_BARE_DOMAIN = re.compile(r"^[a-z0-9.-]+\.[a-z]{2,}([/:?#].*)?\Z", re.I | re.A | re.S)


def defang_url(text):
    out = text
    for rx, rep in _RULES:
        out = rx.sub(rep, out)
    return out


def defang_for_display(text):
    trimmed = js_trim(text)
    defanged = defang_url(trimmed)
    if _DEFANGED_SCHEME.match(defanged):
        return defanged
    if _DEFANGED_COLON.match(defanged):
        return defanged
    if re.match(r"^hxxp://", defanged, re.I | re.A):
        return defanged
    if _BARE_DOMAIN.match(trimmed):
        return "hxxps://" + defanged
    return defanged
