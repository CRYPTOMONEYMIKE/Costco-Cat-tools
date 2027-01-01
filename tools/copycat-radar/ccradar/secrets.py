"""Exact port of the web app src/lib/secrets.ts (looksLikeSecretPaste)."""
import re

from .jsutil import JS_WS, js_trim

_SECRET_WORD = re.compile(r"^[a-z]+$", re.I | re.ASCII)
_BASE58 = re.compile(r"^[1-9A-HJ-NP-Za-km-z]+$")
_HEX_KEY = re.compile(r"^(?:0x)?[0-9a-fA-F]{64}(?:[0-9a-fA-F]{64})?$")
_KEY_PHRASE = re.compile(r"\b(?:seed phrase|recovery phrase|mnemonic|private key|secret key|secretkey)\b", re.I | re.ASCII)
_JS_SPLIT = re.compile("[" + re.escape(JS_WS) + "]+")
_DIGITS = re.compile(r"^[0-9]{1,3}$")

STOP_MESSAGE = ("STOP. This radar never accepts a seed phrase or private key. Nothing was searched or sent. "
                       "Clear the box and paste only a public mint or ticker.")


def _split_ws(s):
    return [w for w in _JS_SPLIT.split(s) if w]


def looks_like_secret_paste(inp):
    trimmed = js_trim(inp)
    if not trimmed:
        return False
    if _KEY_PHRASE.search(trimmed):
        return True
    words = _split_ws(trimmed)
    if len(words) in (12, 15, 18, 21, 24) and all(_SECRET_WORD.match(w) for w in words):
        return True
    compact = _JS_SPLIT.sub("", trimmed)
    # JS \s also removes whitespace inside; sub over the JS whitespace set covers it.
    compact = "".join(ch for ch in trimmed if ch not in JS_WS)
    if _HEX_KEY.match(compact):
        return True
    if _BASE58.match(compact) and ((64 <= len(compact) <= 90) or len(compact) in (51, 52)):
        return True
    if trimmed.startswith("[") and trimmed.endswith("]"):
        parts = [js_trim(p) for p in trimmed[1:-1].split(",")]
        parts = [p for p in parts if p]
        if len(parts) >= 32 and all(_DIGITS.match(p) for p in parts):
            return True
    return False
