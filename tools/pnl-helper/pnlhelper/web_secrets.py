"""Port of lib/secretGuard.ts (Poison Radar web STOP guard)."""
import json
import re
import unicodedata

from .addresses import INVISIBLE_CHARS, is_evm_address, is_solana_address, normalize_address_input, strip_invisible
from .base58 import decode_base58, is_base58
from .bip39_english import BIP39_ENGLISH
from .jsutil import JS_S, js_lower, js_trim

BIP39_SET = frozenset(BIP39_ENGLISH)

SAFE = {"blocked": False, "kind": None, "message": ""}

BLOCK_MESSAGE = ("That looks like a secret (seed phrase, keypair, or private key). It was cleared and never sent "
                 "anywhere. Paste a public wallet address only.")

_LABEL_RE = re.compile(
    r"\A(?:my" + JS_S + r"+)?(?:seed(?:" + JS_S + r"+phrase)?|mnemonic(?:" + JS_S + r"+phrase)?|recovery(?:" + JS_S
    + r"+phrase)?|backup(?:" + JS_S + r"+phrase)?|secret(?:" + JS_S + r"+phrase|" + JS_S + r"+key)?|private(?:" + JS_S
    + r"+key)?|priv(?:ate)?[_-]?key|keypair|wallet" + JS_S + r"+secret)" + JS_S + r"*[:=\-]?" + JS_S + r"*",
    re.IGNORECASE | re.ASCII)
_NON_AZ = re.compile(r"[^a-z]+")
_NOT_AZ = re.compile(r"[^a-z]")
_JSON_ARR_RE = re.compile(r"\[[\d,\s]+\]")
_BYTE_RE = re.compile(r"\A(?:25[0-5]|2[0-4]\d|1?\d?\d)\Z")
_WS_RE = re.compile(JS_S + "+")
_HEX_RE = re.compile(r"\A(?:[0-9a-fA-F]{64}|[0-9a-fA-F]{128})\Z")
_XPRV_RE = re.compile(r"\A(?:xprv|yprv|zprv|Yprv|Zprv)[1-9A-HJ-NP-Za-km-z]{100,120}\Z")
_ZW_RE = re.compile("[" + INVISIBLE_CHARS + "]")


def _blocked(kind):
    return {"blocked": True, "kind": kind, "message": BLOCK_MESSAGE}


def strip_labels(value):
    return _LABEL_RE.sub("", value, count=1)


def extract_words(value):
    return [w for w in _NON_AZ.split(js_lower(value)) if len(w) > 0]


def segment_bip39(compact):
    letters = _NOT_AZ.sub("", js_lower(compact))
    if len(letters) < 36:
        return None
    memo = {}

    def walk(index):
        if index == len(letters):
            return []
        if index in memo:
            return memo[index]
        for length in range(8, 2, -1):
            piece = letters[index:index + length]
            if piece not in BIP39_SET:
                continue
            rest = walk(index + length)
            if rest is not None:
                found = [piece] + rest
                memo[index] = found
                return found
        memo[index] = None
        return None

    words = walk(0)
    if not words or len(words) < 12 or len(words) > 24:
        return None
    return words


def looks_like_seed_phrase(value):
    words = extract_words(value)
    if 12 <= len(words) <= 24:
        bip39ish = [w for w in words if 3 <= len(w) <= 8]
        if len(bip39ish) >= 12 and len(bip39ish) / len(words) >= 0.85:
            return True
        if all(w in BIP39_SET for w in words):
            return True
    return segment_bip39(value) is not None


def _byte_ok(item):
    return isinstance(item, (int, float)) and not isinstance(item, bool) and float(item).is_integer() \
        and 0 <= item <= 255


def looks_like_json_keypair(value):
    trimmed = js_trim(value)
    if not (trimmed.startswith("[") and trimmed.endswith("]")):
        m = _JSON_ARR_RE.search(trimmed)
        if not m:
            return False
        return looks_like_json_keypair(m.group(0))
    try:
        parsed = json.loads(trimmed)
        if not isinstance(parsed, list):
            return False
        if len(parsed) != 64 and len(parsed) != 32:
            return False
        return all(_byte_ok(item) for item in parsed)
    except ValueError:
        numbers = [p for p in (part.strip() for part in trimmed[1:-1].split(",")) if p]
        if len(numbers) != 64 and len(numbers) != 32:
            return False
        return all(_BYTE_RE.match(p) for p in numbers)


def looks_like_hex_private_key(value):
    h = _WS_RE.sub("", re.sub(r"\A0x", "", value, flags=re.IGNORECASE))
    return _HEX_RE.match(h) is not None


def looks_like_base58_private_key(value):
    compact = _WS_RE.sub("", value)
    if len(compact) < 64 or len(compact) > 90:
        return False
    if not is_base58(compact):
        return False
    decoded = decode_base58(compact)
    return decoded is not None and len(decoded) == 64


def looks_like_extended_private_key(value):
    compact = _WS_RE.sub("", value)
    return _XPRV_RE.match(compact) is not None


def inspect_secret_input(raw):
    if not raw or not js_trim(raw):
        return dict(SAFE)
    visible = strip_invisible(raw)
    normalized = normalize_address_input(raw)

    # Valid public addresses are always allowed, even if they contain substrings such as "xprv" or "yprv".
    if is_solana_address(normalized) or is_evm_address(normalized):
        return dict(SAFE)

    unlabeled = js_trim(strip_labels(visible))
    zw_as_space = _ZW_RE.sub(" ", unicodedata.normalize("NFKC", raw))
    candidates = [visible, unlabeled, normalized, strip_labels(normalized), zw_as_space, strip_labels(zw_as_space)]

    for candidate in candidates:
        if looks_like_json_keypair(candidate):
            return _blocked("keypair")
        if looks_like_seed_phrase(candidate):
            return _blocked("seed")
        if looks_like_base58_private_key(candidate):
            return _blocked("privateKey")
        if looks_like_hex_private_key(candidate):
            return _blocked("privateKey")
        if looks_like_extended_private_key(candidate):
            return _blocked("privateKey")
    return dict(SAFE)


def is_secret_input(raw):
    return inspect_secret_input(raw)["blocked"]
