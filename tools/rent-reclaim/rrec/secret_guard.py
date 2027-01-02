"""Secret-input guard.

web_detect_secret is a faithful port of rent-reclaim web lib/secret-guard.ts (used for parity).
detect() is the Telegram Secret Guard: the web guard plus the extra secret shapes the other Costco Cat Telegram
tools already refuse (base64 64-byte keypairs, JSON keypair objects, nsec1, WIF, xprv family, PEM, seed phrases
split by commas / semicolons / pipes, and secrets embedded in a longer message). It only ever refuses MORE."""
import base64
import binascii
import json
import re
import unicodedata

from .base58 import decode_base58
from .bip39_english import BIP39_ENGLISH as BIP39_WORDS

SEED_LENGTHS = (12, 15, 18, 21, 24)

SECRET_STOP_MESSAGE = (  # noqa: S105  # nosec B105 - public warning text, not a secret
    "STOP. That looks like a seed phrase or private key. It was erased immediately and was not sent "  # noqa: S105  # nosec B105 - public warning text, not a secret
                       "anywhere. This tool only needs a public wallet address. Never paste a seed phrase, keypair "
                       "file, or private key into any website, chat, or app.")  # noqa: S105  # nosec B105 - public warning text, not a secret


def is_solana_pubkey(value):
    trimmed = str(value).strip()
    if len(trimmed) < 32 or len(trimmed) > 44:
        return False
    decoded = decode_base58(trimmed)
    return decoded is not None and len(decoded) == 32


def is_likely_secret_key_base58(value):
    trimmed = str(value).strip()
    if len(trimmed) < 80 or len(trimmed) > 90:
        return False
    decoded = decode_base58(trimmed)
    return decoded is not None and len(decoded) in (64, 32)


def _words_of(text):
    s = re.sub(r"[^a-z\s]", " ", text.lower(), flags=re.ASCII)
    return [w for w in re.split(r"\s+", s) if w]


def _window_looks_like_seed(words, start, length):
    if start + length > len(words):
        return False
    hits = 0
    unique = set()
    for i in range(start, start + length):
        word = words[i]
        unique.add(word)
        if word in BIP39_WORDS:
            hits += 1
    needed = 11 if length <= 12 else math_ceil(length * 0.9)
    unique_needed = 8 if length <= 12 else 12
    return hits >= needed and len(unique) >= unique_needed


def math_ceil(x):
    import math
    return math.ceil(x)


def looks_like_seed_phrase(text):
    words = _words_of(text)
    if len(words) < 12:
        return False
    for length in SEED_LENGTHS:
        if len(words) < length:
            continue
        for start in range(0, len(words) - length + 1):
            if _window_looks_like_seed(words, start, length):
                return True
    return False


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def looks_like_json_keypair(text):
    trimmed = text.strip()
    if not trimmed.startswith("[") or not trimmed.endswith("]"):
        return False
    try:
        parsed = json.loads(trimmed)
        if not isinstance(parsed, list):
            return False
        if len(parsed) not in (64, 32):
            return False
        return all(_is_int(item) and 0 <= item <= 255 for item in parsed)
    except ValueError:
        nums = [n for n in re.split(r"[\s,]+", trimmed[1:-1]) if n]
        if len(nums) not in (64, 32):
            return False
        return all(re.fullmatch(r"\d{1,3}", item) and int(item) <= 255 for item in nums)


def looks_like_private_key(text):
    compact = re.sub(r"\s+", "", text.strip())
    if is_likely_secret_key_base58(compact):
        return True
    if re.fullmatch(r"(0x)?[0-9a-fA-F]{64}", compact) or re.fullmatch(r"(0x)?[0-9a-fA-F]{128}", compact):
        return True
    if re.match(r"^(?:secret(?:Key)?|private(?:Key)?)\s*[:=]", text.strip(), re.IGNORECASE) and len(compact) > 40:
        return True
    return False


def web_detect_secret(text):
    """Port of web detectSecret: returns {"secret": bool, "kind": str|None}."""
    if not text or not str(text).strip():
        return {"secret": False, "kind": None}  # nosec B105 - boolean/None result flags, not a secret
    if looks_like_json_keypair(text):
        return {"secret": True, "kind": "json-keypair"}  # nosec B105 - boolean/None result flags, not a secret
    if looks_like_private_key(text):
        return {"secret": True, "kind": "private-key"}  # nosec B105 - boolean/None result flags, not a secret
    if looks_like_seed_phrase(text):
        return {"secret": True, "kind": "seed-phrase"}  # nosec B105 - boolean/None result flags, not a secret
    return {"secret": False, "kind": None}  # nosec B105 - boolean/None result flags, not a secret


# ---- Telegram additions -------------------------------------------------------------------------------
_B64_RE = re.compile(r"(?<![A-Za-z0-9+/=_\-])([A-Za-z0-9+/_\-]{43,90}={0,2})(?![A-Za-z0-9+/=_\-])")
_NSEC_RE = re.compile(r"(?i)\bnsec1[02-9ac-hj-np-z]{50,}")
_XPRV_RE = re.compile(r"\b(?:xprv|yprv|zprv|tprv)[1-9A-HJ-NP-Za-km-z]{100,112}\b", re.ASCII)
_PEM_RE = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")
_WIF_RE = re.compile(r"(^|[^1-9A-HJ-NP-Za-km-z])([5KL][1-9A-HJ-NP-Za-km-z]{50,51})(?![1-9A-HJ-NP-Za-km-z])")
_B58_LONG_RE = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])([1-9A-HJ-NP-Za-km-z]{80,90})(?![1-9A-HJ-NP-Za-km-z])")
_HEX_LONG_RE = re.compile(r"(?<![0-9a-fA-F])(?:0x)?([0-9a-fA-F]{64}|[0-9a-fA-F]{128})(?![0-9a-fA-F])")
_BYTE_LIST_RE = re.compile(r"\[\s*(?:\d{1,3}(?:\s*,\s*|\s+)){30,}\d{1,3}\s*\]")
_JSON_KEY_RE = re.compile(r"(?i)[\"']?(?:secret_?key|private_?key|priv_?key|seed(?:_?phrase)?|mnemonic)[\"']?\s*[:=]")


def _b64_keypair(text):
    for m in _B64_RE.finditer(text):
        cand = m.group(1).replace("-", "+").replace("_", "/")
        cand += "=" * (-len(cand) % 4)
        try:
            raw = base64.b64decode(cand, validate=True)
        except (binascii.Error, ValueError):
            continue
        if len(raw) in (64, 32) and len(m.group(1).rstrip("=")) >= 43:
            # 32-byte base64 is 44 chars and could be a public key in base64; only 64-byte blobs are keypairs.
            if len(raw) == 64:
                return True
    return False


def _wif(text):
    for m in _WIF_RE.finditer(text):
        data = decode_base58(m.group(2))
        if data is not None and len(data) in (37, 38) and data[0] == 0x80:
            return True
    return False


def _embedded_base58_secret(text):
    for m in _B58_LONG_RE.finditer(text):
        if is_likely_secret_key_base58(m.group(1)):
            return True
    return False


def _json_secret(text):
    s = text.strip()
    m = _BYTE_LIST_RE.search(s)
    if m:
        nums = [int(x) for x in re.findall(r"\d{1,3}", m.group(0))]
        if len(nums) in (32, 64) or len(nums) >= 32:
            if all(n <= 255 for n in nums):
                return True
    if "{" in s and _JSON_KEY_RE.search(s):
        return True
    return False


def detect(text):
    """Return a secret kind string, or None. Never returns or logs the secret itself."""
    s = unicodedata.normalize("NFKC", str(text or "")).replace("\u00a0", " ")
    if not s.strip():
        return None
    web = web_detect_secret(s)
    if web["secret"]:
        return web["kind"]
    if _PEM_RE.search(s):
        return "pem"
    if _XPRV_RE.search(s):
        return "xprv"
    if _NSEC_RE.search(s):
        return "nsec"
    if _wif(s):
        return "wif"
    if _embedded_base58_secret(s):
        return "private-key"
    if _HEX_LONG_RE.search(s):
        return "private-key"
    if _json_secret(s):
        return "json-keypair"
    if _b64_keypair(s):
        return "private-key"
    if re.search(r"[,;|]", s) and looks_like_seed_phrase(re.sub(r"[,;|]+", " ", s)):
        return "seed-phrase"
    # Seed phrases whose words repeat (e.g. the standard test vector "abandon ... about"): every word is BIP39 and
    # the word count is a seed length, ignoring list numbers.
    words = [w for w in _words_of(re.sub(r"[,;|]+", " ", s))]
    if len(words) in SEED_LENGTHS and all(w in BIP39_WORDS for w in words):
        return "seed-phrase"
    if len(words) > 12:
        for length in SEED_LENGTHS:
            for start in range(0, len(words) - length + 1):
                sl = words[start:start + length]
                if all(w in BIP39_WORDS for w in sl):
                    return "seed-phrase"
    # Numbered seed lists: "1. abandon 2. ability ..." -> digits are stripped by _words_of already.
    return None


def is_secret(text):
    try:
        return detect(text) is not None
    except Exception:
        s = str(text or "")
        return len(s.split()) >= 12 or len(s.strip()) >= 64
