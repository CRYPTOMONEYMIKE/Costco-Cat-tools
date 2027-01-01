"""Faithful port of portfolio-scan v3 web src/lib/stopGuard.ts (used for parity and as the base of the
Telegram Secret Guard in secret_guard.py)."""
import base64
import binascii
import json
import re
import unicodedata

from .base58 import is_base58, is_solana_public_key
from .bip39_english import BIP39_ENGLISH as BIP39_WORDS

EXTENDED_PRIVATE_PREFIXES = ["xprv", "yprv", "zprv", "tprv", "uprv", "vprv"]
EXTENDED_PUBLIC_PREFIXES = ["xpub", "ypub", "zpub", "tpub", "upub", "vpub"]
CLEAR = {"blocked": False, "reason": None, "message": ""}
LABEL_RE = re.compile(r"(?:private[_\s-]?key|secret[_\s-]?key|secretkey|priv(?:ate)?key|privkey)\s*[:=]\s*[\"']?(.+?)[\"']?\s*$",
                      re.IGNORECASE | re.ASCII)

_ZW = "\u200b\u200c\u200d\ufeff"


def _nfkc(text):
    return unicodedata.normalize("NFKC", text)


def strip_zero_width(text):
    return _nfkc(text).translate({ord(c): None for c in _ZW})


def normalize_secret_text(text):
    return strip_zero_width(text).replace("\u3000", " ")


def zero_width_as_spaces(text):
    return _nfkc(text).translate({ord(c): " " for c in _ZW}).replace("\u3000", " ")


def _js_trim(s):
    from .base58 import _js_trim as t
    return t(s)


_SPLIT_RE = re.compile(r"[\s,;:|/\\_\-\u2013\u2014]+")


def words_of(text):
    parts = _SPLIT_RE.split(_js_trim(text))
    out = []
    for w in parts:
        w = re.sub(r"^[^A-Za-z]+", "", w)
        w = re.sub(r"[^A-Za-z]+$", "", w)
        if w:
            out.append(w)
    return out


def is_bip39_word(word):
    return word.lower() in BIP39_WORDS


def seed_like(lst):
    return 12 <= len(lst) <= 24 and all(is_bip39_word(w) for w in lst)


_RUN_RE = re.compile(r"\b([a-z]{2,12}[\s,;:|/\\_\-\u2013\u2014]+){11,23}[a-z]{2,12}\b", re.ASCII)


def looks_like_seed_phrase(text):
    for variant in (normalize_secret_text(text), zero_width_as_spaces(text)):
        if seed_like(words_of(variant)):
            return True
        runs = [m.group(0) for m in _RUN_RE.finditer(variant.lower())]
        if any(seed_like(words_of(run)) for run in runs):
            return True
    return False


def looks_like_extended_private_key(text):
    tokens = [t for t in re.split(r"[^1-9A-HJ-NP-Za-km-z]+", normalize_secret_text(text)) if t]
    for token in tokens:
        lower = token.lower()
        if any(lower.startswith(p) for p in EXTENDED_PUBLIC_PREFIXES):
            continue
        if not any(lower.startswith(p) for p in EXTENDED_PRIVATE_PREFIXES):
            continue
        if 100 <= len(token) <= 120 and is_base58(token):
            return True
    return False


def labeled_payload(text):
    m = LABEL_RE.search(normalize_secret_text(text))
    if not m:
        return None
    return m.group(1)


def hex_payload(text):
    lab = labeled_payload(text)
    source = lab if lab is not None else _js_trim(normalize_secret_text(text))
    compact = re.sub(r"^0x", "", source, flags=re.IGNORECASE)
    compact = re.sub(r"[:\s-]+", "", compact)
    if not re.fullmatch(r"[0-9a-fA-F]+", compact):
        return None
    return compact


def looks_like_hex_private_key(text):
    h = hex_payload(text)
    return h is not None and len(h) in (64, 128)


def unwrap_quotes(text):
    trimmed = _js_trim(text)
    m = re.match(r"^[\"'](.+)[\"']$", trimmed, re.DOTALL)
    if m and m.group(1) is not None:
        return _js_trim(m.group(1))
    return trimmed


def looks_like_base58_private_key(text):
    lab = labeled_payload(text)
    compact = re.sub(r"\s+", "", unwrap_quotes(lab if lab is not None else normalize_secret_text(text)))
    if len(compact) < 85 or len(compact) > 90:
        return False
    return is_base58(compact)


def _atob(candidate):
    padded = candidate.replace("-", "+").replace("_", "/")
    padded += "=" * ((4 - (len(padded) % 4)) % 4)
    if not re.fullmatch(r"[A-Za-z0-9+/]*={0,2}", padded):
        raise ValueError("bad base64")
    return base64.b64decode(padded, validate=False)


def looks_like_base64_private_key(text):
    normalized = _js_trim(normalize_secret_text(text))
    lab = labeled_payload(normalized)
    # Seed phrases contain spaces. Do not strip those spaces and then treat the compacted letters as base64.
    if lab is None and re.search(r"\s", normalized):
        return False
    candidate = re.sub(r"\s+", "", unwrap_quotes(lab if lab is not None else normalized))
    if not re.fullmatch(r"[A-Za-z0-9+/_-]+={0,2}", candidate):
        return False
    if len(candidate) < 43 or len(candidate) > 90:
        return False
    if lab is None and is_solana_public_key(candidate):
        return False
    if is_base58(candidate) and 32 <= len(candidate) <= 44:
        return False
    try:
        decoded = _atob(candidate)
        # JS atob returns a binary string; length is the byte length.
        return len(decoded) in (32, 64)
    except (ValueError, binascii.Error):
        return bool(lab)


def _byte_value(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and float(value).is_integer() and 0 <= value <= 255:
        return int(value)
    if isinstance(value, str) and re.fullmatch(r"\d{1,3}", _js_trim(value)):
        parsed = int(_js_trim(value))
        if 0 <= parsed <= 255:
            return parsed
    return None


def is_byte_array(value):
    if not isinstance(value, list):
        return False
    if len(value) not in (64, 32):
        return False
    return all(_byte_value(v) is not None for v in value)


def is_numeric_byte_object(value):
    if not value or not isinstance(value, dict):
        return False
    keys = list(value.keys())
    if len(keys) not in (64, 32):
        return False
    return all(k == str(i) and _byte_value(value[k]) is not None for i, k in enumerate(keys))


def extract_json_candidate(text):
    trimmed = _js_trim(normalize_secret_text(text))
    m = re.search(r"[\[\{]", trimmed)
    if not m:
        return None
    return trimmed[m.start():]


def looks_like_json_keypair(text):
    candidate = extract_json_candidate(text)
    if not candidate:
        return False
    try:
        parsed = json.loads(candidate)
    except ValueError:
        if re.match(r"^\s*\[\s*\"?\d{1,3}\"?\s*,", candidate) and len(re.findall(",", candidate)) >= 31:
            return True
        if re.search(r'"secretKey"\s*:\s*\[', candidate):
            return True
        return False
    if is_byte_array(parsed) or is_numeric_byte_object(parsed):
        return True
    if isinstance(parsed, dict):
        secret = parsed.get("secretKey")
        if is_byte_array(secret) or is_numeric_byte_object(secret):
            return True
    return False


MESSAGES = {
    "seed-phrase": "STOP: that looks like a seed phrase. This scanner only accepts a public wallet address. The field was cleared.",
    "extended-key": "STOP: extended private keys (xprv/yprv/zprv/tprv/uprv/vprv) are blocked. Paste a public address only.",
    "hex-private-key": "STOP: that looks like a hex private key. The field was cleared. Paste a public wallet address only.",
    "base58-private-key": "STOP: that looks like a Solana private key. The field was cleared. Public addresses are 32\u201344 characters.",
    "base64-private-key": "STOP: that looks like a base64 or labeled private key. The field was cleared. Paste a public wallet address only.",
    "json-keypair": "STOP: JSON keypair / secretKey arrays are blocked. The field was cleared. Never paste wallet secrets here.",
}


def _blocked(reason):
    return {"blocked": True, "reason": reason, "message": MESSAGES[reason]}


def inspect_secret_input(raw):
    text = raw if raw is not None else ""
    if not _js_trim(text):
        return dict(CLEAR)
    if looks_like_json_keypair(text):
        return _blocked("json-keypair")
    if looks_like_extended_private_key(text):
        return _blocked("extended-key")
    if looks_like_hex_private_key(text):
        return _blocked("hex-private-key")
    if looks_like_base58_private_key(text):
        return _blocked("base58-private-key")
    if looks_like_base64_private_key(text):
        return _blocked("base64-private-key")
    if looks_like_seed_phrase(text):
        return _blocked("seed-phrase")
    return dict(CLEAR)


def guard_incoming_text(current, incoming):
    combined = "%s%s" % (current, incoming)
    m = inspect_secret_input(incoming)
    if m["blocked"]:
        return m
    return inspect_secret_input(combined)


def is_partial_public_address(value):
    trimmed = _js_trim(value)
    return len(trimmed) > 0 and len(trimmed) <= 44 and re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]+", trimmed) is not None
