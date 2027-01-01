"""Faithful port of the bubble-xray web app src/lib/stopGuard.ts (the web STOP guard, used for parity)."""
import json
import math
import re

from .jsutil import JS_WS, js_trim

BASE58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]+$")
WORD_RE = re.compile(r"^[A-Za-z]+$")
SEED_LENGTHS = {12, 15, 18, 21, 24}
EXTENDED_KEY_RE = re.compile(r"(?:x|y|z|t|u|v)prv", re.I | re.ASCII)
_JS_SPLIT = re.compile("[" + re.escape(JS_WS) + "]+")
_NON_LETTER = re.compile(r"[^A-Za-z]", re.ASCII)
_NON_B58 = re.compile(r"[^1-9A-HJ-NP-Za-km-z]+")

STOP_MESSAGES = {
    "seed": "That looks like a seed phrase. It was blocked and cleared. Never paste recovery words into any website.",
    "xprv": "That looks like an extended private key. It was blocked and cleared.",
    "hex-key": "That looks like a hex private key. It was blocked and cleared.",
    "base58-secret": "That looks like a Solana private key. It was blocked and cleared. Paste a token mint address only.",
    "json-keypair": "That looks like a Solana JSON keypair. It was blocked and cleared.",
}


def _is_byte_value(item):
    if isinstance(item, bool) or not isinstance(item, (int, float)):
        return False
    return float(item).is_integer() and 0 <= item <= 255


def _is_secret_byte_array(value):
    return isinstance(value, list) and len(value) in (32, 64) and all(_is_byte_value(i) for i in value)


def _wrapped_secret_key(value):
    if not isinstance(value, dict):
        return False
    return _is_secret_byte_array(value.get("secretKey")) or _is_secret_byte_array(value.get("secret_key"))


def _js_number(s):
    try:
        return float(s)
    except ValueError:
        return math.nan


def looks_like_json_keypair(raw):
    text = js_trim(raw)
    if not text.startswith("[") and not text.startswith("{"):
        return False
    try:
        parsed = json.loads(text)
        ok = True
    except ValueError:
        parsed, ok = None, False
    if ok:
        if _is_secret_byte_array(parsed) or _wrapped_secret_key(parsed):
            return True
        if isinstance(parsed, list) and len(parsed) > 0 and all(_is_secret_byte_array(r) for r in parsed):
            return True
        return False
    nums = re.findall(r"\d+", text, re.ASCII)
    looks_truncated_array = re.match(r"^\[\s*\d", text, re.ASCII) is not None and len(nums) >= 32
    looks_truncated_wrapped = re.match(r'^\{\s*"(?:secretKey|secret_key)"\s*:\s*\[\s*\d', text, re.ASCII) is not None \
        and len(nums) >= 32
    if not looks_truncated_array and not looks_truncated_wrapped:
        return False

    def byte_ok(item):
        n = _js_number(item)
        return float(n).is_integer() and 0 <= n <= 255
    return all(byte_ok(i) for i in nums)


def _contains_hex_key(text):
    compact = re.sub(r"^0x", "", js_trim(text), flags=re.I | re.ASCII)
    if re.fullmatch(r"[0-9a-fA-F]{64}", compact) or re.fullmatch(r"[0-9a-fA-F]{128}", compact):
        return True
    return re.search(r"(?:^|[^0-9a-fA-F])(?:0x)?(?:[0-9a-fA-F]{128}|[0-9a-fA-F]{64})(?:[^0-9a-fA-F]|$)", text) is not None


def _is_base58_secret_length(n):
    return 85 <= n <= 90


def _contains_base58_secret(text):
    compact = "".join(ch for ch in js_trim(text) if ch not in JS_WS)
    if _is_base58_secret_length(len(compact)) and BASE58_RE.match(compact):
        return True
    tokens = [t for t in _NON_B58.split(text) if t]
    return any(_is_base58_secret_length(len(t)) and BASE58_RE.match(t) for t in tokens)


def _looks_like_seed_phrase(text):
    words = [_NON_LETTER.sub("", w) for w in _JS_SPLIT.split(js_trim(text))]
    words = [w for w in words if w]
    if len(words) not in SEED_LENGTHS:
        return False
    return all(WORD_RE.match(w) and 2 <= len(w) <= 12 for w in words)


def detect_secret(raw):
    if not raw or not js_trim(raw):
        return None
    text = js_trim(raw)
    if EXTENDED_KEY_RE.search(text):
        return "xprv"
    if looks_like_json_keypair(text):
        return "json-keypair"
    if _contains_hex_key(text):
        return "hex-key"
    if _contains_base58_secret(text):
        return "base58-secret"
    if _looks_like_seed_phrase(text):
        return "seed"
    return None


def guard_incoming_text(raw):
    reason = detect_secret(raw)
    if not reason:
        return {"blocked": False, "reason": None, "message": None}
    return {"blocked": True, "reason": reason, "message": STOP_MESSAGES[reason]}
