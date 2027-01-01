"""Secret Guard for Sign Decoder.

Part 1 ports the web app's lib/secretGuard.ts:
- 12 or 24 word BIP39 seed phrases
- JSON byte arrays of 32 or 64 values (keypair files)
- base58 / base64 payloads that decode to exactly 64 bytes AND are a real ed25519 keypair
  (public key derived from the first 32 bytes equals the last 32 bytes). A 64-byte transaction signature is not a
  keypair, so signatures stay allowed.

Part 2 adds Telegram hardening (only ever refuses MORE, never less): 15/18/21-word phrases, numbered seed lists,
seed phrases with leading prose, "seed phrase"/"private key" wording followed by words, PEM, xprv/yprv/zprv, nsec1,
JSON keypair objects, and 64/128 hex private keys. Long base58/base64 transaction payloads are NOT treated as keys
unless they are exactly a 64-byte keypair, so pasted transactions keep working.
"""
import base64
import binascii
import json
import re
import unicodedata
from urllib.parse import unquote

from .base58 import decode_base58, is_base58
from .bip39_english import BIP39_ENGLISH

SECRET_WARNING = "STOP \u2014 That looks like a private key or seed phrase. Never paste it anywhere."  # noqa: S105  # nosec B105 - public program id / warning text, not a secret
STOP_MESSAGE = (SECRET_WARNING + " Sign Decoder never needs those, and nothing was sent or checked. Delete the message "
                "if it is still visible, clear your clipboard, and if you pasted it anywhere else, move funds to a "
                "wallet made from a brand-new seed phrase.")

SEED_LENGTHS = {12, 15, 18, 21, 24}
_SECRET_WORDS = re.compile(r"(?i)\b(seed|mnemonic|recovery|secret|private)\s*(phrase|words?|key)\b|\bseedphrase\b")
_B64_RE = re.compile(r"^[A-Za-z0-9+/]+={0,2}$")
_B64URL_RE = re.compile(r"^[A-Za-z0-9_-]+={0,2}$")


def is_base64(value):
    if len(value) < 4 or len(value) % 4 != 0:
        return False
    return _B64_RE.match(value) is not None


def decode_base64(value):
    """Strict base64 decode like atob (standard alphabet). Returns bytes or None."""
    try:
        return base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        return None


def decode_base64_loose(value):
    """Standard or URL-safe base64, padding optional. Returns bytes or None."""
    v = value.strip()
    if _B64URL_RE.match(v) and ("-" in v or "_" in v):
        v = v.replace("-", "+").replace("_", "/")
    if not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", v):
        return None
    v = v.rstrip("=")
    if len(v) % 4 == 1:
        return None
    v += "=" * ((4 - len(v) % 4) % 4)
    return decode_base64(v)


def encode_base64(data):
    return base64.b64encode(bytes(data)).decode("ascii")


def _normalize_words(text):
    text = re.sub(r"[^a-z\s]", " ", text.strip().lower())
    return [w for w in text.split() if w]


def looks_like_seed_phrase(text):
    words = _normalize_words(text)
    if len(words) not in (12, 24):
        return False
    return all(w in BIP39_ENGLISH for w in words)


def _parse_json_byte_array(text):
    trimmed = text.strip()
    if not trimmed.startswith("[") or not trimmed.endswith("]"):
        return None
    try:
        parsed = json.loads(trimmed)
        if not isinstance(parsed, list):
            return None
        if not all(isinstance(n, int) and not isinstance(n, bool) and 0 <= n <= 255 for n in parsed):
            return None
        return parsed
    except ValueError:
        inner = trimmed[1:-1].strip()
        if not inner:
            return None
        parts = [p.strip() for p in inner.split(",")]
        if not all(re.fullmatch(r"\d+", p) for p in parts):
            return None
        nums = [int(p) for p in parts]
        if not all(0 <= n <= 255 for n in nums):
            return None
        return nums


def looks_like_json_keypair(text):
    b = _parse_json_byte_array(text)
    if b is None:
        return False
    return len(b) in (64, 32)


def is_solana_secret_key(data):
    if len(data) != 64:
        return False
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        pub = Ed25519PrivateKey.from_private_bytes(bytes(data[:32])).public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        return pub == bytes(data[32:])
    except Exception:
        return False


def inspect_secret_input(raw):
    """Web-app parity check. Returns a kind string or None."""
    text = raw.strip()
    if not text:
        return None
    if looks_like_seed_phrase(text):
        return "seed-phrase"
    if looks_like_json_keypair(text):
        return "json-keypair"
    compact = re.sub(r"\s+", "", text)
    if is_base58(compact) and len(compact) > 80:
        decoded = decode_base58(compact)
        if decoded is not None and len(decoded) == 64 and is_solana_secret_key(decoded):
            return "base58-secret"
    if is_base64(compact):
        decoded = decode_base64(compact)
        if decoded is not None and len(decoded) == 64 and is_solana_secret_key(decoded):
            return "base64-secret"
    return None


# ------------------------------------------------------------------ Telegram hardening
def _hardened_words(text):
    words = []
    for token in re.split(r"[\s,;|/]+", text.strip()):
        token = re.sub(r"^\d+\s*[-:.)\]]\s*", "", token)
        token = re.sub(r"^\d+[-:.)\]]", "", token)
        token = re.sub(r"[^a-zA-Z]", "", token)
        if token:
            words.append(token)
    return words


def looks_like_seed_phrase_extra(text):
    words = _hardened_words(text)
    lower = [w.lower() for w in words]
    if len(lower) in SEED_LENGTHS and sum(1 for w in lower if w in BIP39_ENGLISH) >= 0.8 * len(lower):
        return True
    run = []
    for w in lower + [""]:
        if w.isalpha() and w in BIP39_ENGLISH:
            run.append(w)
            continue
        if len(run) >= 12:
            return True
        run = []
    if _SECRET_WORDS.search(text) and sum(1 for w in lower if w in BIP39_ENGLISH) >= 6:
        return True
    numbered = re.findall(r"(?:^|\s)\d{1,2}\s*[-:.)\]]\s*([A-Za-z]{3,8})", text)
    return len(numbered) >= 12 and sum(1 for w in numbered if w.lower() in BIP39_ENGLISH) >= 9


def _byte_list(value):
    def ok(x):
        if isinstance(x, bool):
            return False
        if isinstance(x, int):
            return 0 <= x <= 255
        if isinstance(x, float):
            return x.is_integer() and 0 <= x <= 255
        return False
    return isinstance(value, list) and len(value) >= 8 and all(ok(x) for x in value)


def looks_like_json_keypair_extra(text):
    trimmed = text.strip()
    start = min([i for i in (trimmed.find("["), trimmed.find("{")) if i >= 0] or [-1])
    if start < 0:
        nums = [t for t in re.split(r"[\s,]+", trimmed) if t]
        return len(nums) in (32, 64) and all(re.fullmatch(r"\d{1,3}", n) and int(n) <= 255 for n in nums)
    body = trimmed[start:]
    try:
        parsed = json.loads(body)
        if _byte_list(parsed):
            return True
        if isinstance(parsed, dict):
            for key in ("secretKey", "secret", "privateKey", "keypair", "_keypair"):
                if _byte_list(parsed.get(key)):
                    return True
    except ValueError:
        if "[" in body:
            numbers = re.findall(r"\d+", body)
            if len(numbers) >= 32 and all(len(n) <= 3 for n in numbers):
                return True
    return False


def looks_like_prefixed_key(text):
    if re.search(r"-----BEGIN", text, re.I):
        return True
    compact = re.sub(r"\s+", "", text)
    return re.search(r"(?i)(xprv|yprv|zprv|nsec1)[0-9a-z]{10,}", compact) is not None


def looks_like_hex_key(text):
    for tok in re.split(r"[\s,;]+", text.strip()):
        compact = tok[2:] if tok[:2] in ("0x", "0X") else tok
        if len(compact) in (64, 128) and re.fullmatch(r"[0-9a-fA-F]+", compact):
            # A 64-hex token can only be a key/seed (a signature is 128 hex chars = 64 bytes, a tx is longer).
            if len(compact) == 64:
                return True
            # 128 hex chars = 64 bytes: refuse unless it is clearly not a keypair? 64-byte hex could also be a tx
            # signature. Refuse only real keypairs, matching the base58 rule; otherwise treat as a signature.
            raw = bytes.fromhex(compact)
            if is_solana_secret_key(raw):
                return True
    return False


def looks_like_keypair_token(text):
    """Any single token that decodes (base58/base64/hex) to a real 64-byte ed25519 keypair."""
    for tok in text.split():
        tok = tok.strip("()<>\"'~,;.")
        if len(tok) < 80:
            continue
        candidates = []
        if is_base58(tok):
            candidates.append(decode_base58(tok))
        candidates.append(decode_base64_loose(tok))
        for c in candidates:
            if c is not None and len(c) == 64 and is_solana_secret_key(c):
                return True
    return False


def detect_secret(text):
    """Return a secret kind or None. Checks the web rules first, then the hardening."""
    text = unicodedata.normalize("NFKC", str(text or "")).replace("\u00a0", " ")
    kind = inspect_secret_input(text)
    if kind:
        return kind
    if looks_like_json_keypair_extra(text):
        return "json-keypair"
    if looks_like_seed_phrase_extra(text):
        return "seed-phrase"
    if looks_like_prefixed_key(text) or looks_like_hex_key(text):
        return "private-key"
    if looks_like_keypair_token(text):
        return "base58-secret"
    if re.search(r"[/?:#&=]", text):
        for part in re.split(r"[/?:#&=]+", text):
            part = unquote(part).strip()
            if part and part != text and (looks_like_hex_key(part) or looks_like_prefixed_key(part)
                                          or looks_like_json_keypair_extra(part) or looks_like_keypair_token(part)
                                          or looks_like_seed_phrase_extra(part)):
                return "private-key"
    return None
