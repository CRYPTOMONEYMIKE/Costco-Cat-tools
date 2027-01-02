"""Faithful port of the Copy-Trader Wallet Audit web app src/lib/stopGuard.ts (the web STOP guard)."""
import json
import re

from .base58 import is_base58
from .bip39_english import BIP39_ENGLISH as BIP39_ENGLISH_SET
from .jsutil import js_trim

HEX_RE = re.compile(r"^(?:0x)?[0-9a-fA-F]+$", re.ASCII)
BASE58_SECRET_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{87,88}$", re.ASCII)
_BYTE_RE = re.compile(r"^(?:25[0-5]|2[0-4]\d|1?\d?\d)$", re.ASCII)
_JS_WS_RE = re.compile("[\t\n\v\f\r \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]+")

MESSAGES = {  # noqa: S105  # nosec B105 - user-facing STOP messages, not passwords
    "xprv": "STOP: that looks like an extended private key. This audit only needs a public wallet address.",
    "json_keypair": "STOP: that looks like a Solana JSON keypair. Never paste secret keys here.",
    "hex_key": "STOP: that looks like a 64- or 128-character hex private key. Paste a public address only.",
    "base58_secret": "STOP: that looks like a Solana private key. This page never asks for secret keys.",
    "seed": "STOP: that looks like a 12- or 24-word seed phrase. Clear it and paste a public address instead.",
}


def words_of(text):
    return [w for w in re.split(r"[^a-z]+", js_trim(text).lower()) if w]


def _all_bip39(words):
    return all(w in BIP39_ENGLISH_SET for w in words)


def looks_like_seed(text):
    words = words_of(text)
    n = len(words)
    if n in (12, 24):
        return _all_bip39(words)
    if n < 12:
        return False
    for i in range(0, n - 12 + 1):
        if _all_bip39(words[i:i + 12]):
            if n >= i + 24 and _all_bip39(words[i:i + 24]):
                return True
            if n == 12 or n - i == 12:
                return True
    for i in range(0, n - 24 + 1):
        if _all_bip39(words[i:i + 24]):
            return True
    return False


def _is_int(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and float(v).is_integer()


def looks_like_json_keypair(text):
    trimmed = js_trim(text)
    start = trimmed.find("[")
    end = trimmed.rfind("]")
    if start == -1 or end <= start:
        return False
    sl = trimmed[start:end + 1]
    try:
        parsed = json.loads(sl)
        if not isinstance(parsed, list) or len(parsed) != 64:
            return False
        return all(_is_int(n) and 0 <= n <= 255 for n in parsed)
    except ValueError:
        parts = [p.strip() for p in sl[1:-1].split(",")]
        parts = [p for p in parts if p]
        if len(parts) != 64:
            return False
        return all(_BYTE_RE.match(p) for p in parts)


def looks_like_hex_key(text):
    compact = _JS_WS_RE.sub("", js_trim(text))
    if not HEX_RE.match(compact):
        tokens = [t for t in re.split(r"[^0-9a-fA-Fx]+", text) if t]
        for token in tokens:
            hexpart = token[2:] if token[:2] in ("0x", "0X") else token
            if len(hexpart) in (64, 128) and re.match(r"^[0-9a-fA-F]+$", hexpart, re.ASCII):
                return True
        return False
    hexpart = compact[2:] if compact[:2] in ("0x", "0X") else compact
    return len(hexpart) in (64, 128)


def looks_like_base58_secret(text):
    tokens = [t for t in _JS_WS_RE.split(js_trim(text))]
    return any(BASE58_SECRET_RE.match(t) and is_base58(t) for t in tokens)


def detect_secret_material(raw):
    """Return {"kind", "message"} or None."""
    text = raw if raw is not None else ""
    if not js_trim(text):
        return None
    if re.search(r"xprv", text, re.IGNORECASE):
        return {"kind": "xprv", "message": MESSAGES["xprv"]}
    if looks_like_json_keypair(text):
        return {"kind": "json_keypair", "message": MESSAGES["json_keypair"]}
    if looks_like_hex_key(text):
        return {"kind": "hex_key", "message": MESSAGES["hex_key"]}
    if looks_like_base58_secret(text):
        return {"kind": "base58_secret", "message": MESSAGES["base58_secret"]}
    if looks_like_seed(text):
        return {"kind": "seed", "message": MESSAGES["seed"]}
    return None


def sanitize_public_input(raw):
    blocked = detect_secret_material(raw)
    if blocked:
        return {"value": "", "blocked": blocked}
    return {"value": raw, "blocked": None}


def is_web_secret(raw):
    return detect_secret_material(raw) is not None
