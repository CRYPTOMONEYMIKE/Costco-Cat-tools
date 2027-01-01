"""Secret Guard + wallet input parsing (port of nonce-guard web v2 src/lib/secretGuard.ts).

Approved v2 behaviour (kept exactly):
- JSON byte-array secret: "[..]" with 8+ comma-separated byte values
- seed phrases of 12/15/18/21/24 words (v1 only caught 12/24)
- private keys: hex (optional 0x, 64 or 128 chars), PEM, xprv, nsec1, base58 87-88 chars or decoding to 64 bytes
- Solscan account URLs (with www / query) are accepted; Solscan transaction URLs are not wallet addresses

Telegram hardening added on top (only ever refuses MORE, never less): numbered seed lists, seed phrases with leading
prose ("my seed phrase is ..."), 13-word phrases, longer word runs, yprv/zprv, JSON keypair objects, and secrets hidden
inside links. A Solscan /tx/ signature is a public 64-byte signature, so it is not treated as a secret.
"""
import json
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from .base58 import decode_base58, is_base58

SEED_WARNING = ("STOP. That looks like a seed phrase. Never paste a seed phrase into any website or bot, including this "
                "one. This check was blocked before any network request. If you already pasted it somewhere else, move "
                "funds to a wallet made from a brand-new seed phrase.")
PRIVATE_KEY_WARNING = ("STOP. That looks like a private key. Never paste a private key into any website or bot, "
                       "including this one. This check was blocked before any network request. If you already pasted it "
                       "somewhere else, move funds to a wallet made from a brand-new seed phrase.")
JSON_BYTES_WARNING = ("STOP. That looks like a JSON byte-array secret key. Never paste wallet secret bytes into any "
                      "website or bot, including this one. This check was blocked before any network request. If you "
                      "already pasted it somewhere else, move funds to a wallet made from a brand-new seed phrase.")
INVALID_WARNING = ("That is not a valid Solana public wallet address. Paste a public address (usually 32-44 base58 "
                   "characters) or a Solscan account URL. Never paste a seed phrase or private key.")
EMPTY_WARNING = "Paste a public Solana wallet address or a Solscan wallet URL."

SEED_LENGTHS = {12, 15, 18, 21, 24}
_SECRET_WORDS = re.compile(r"(?i)\b(seed|mnemonic|recovery|secret|private)\s*(phrase|words?|key)\b|\bseedphrase\b")
_STRIP_CHARS = "()<>\"'~,;."


# ---------------------------------------------------------------- approved v2 detectors
def looks_like_json_byte_array(text):
    trimmed = text.strip()
    if not trimmed.startswith("[") or not trimmed.endswith("]"):
        return False
    inner = trimmed[1:-1].strip()
    if not inner:
        return False
    parts = [p.strip() for p in inner.split(",")]
    parts = [p for p in parts if p]
    if len(parts) < 8:
        return False
    return all(re.fullmatch(r"\d{1,3}", p) and int(p) <= 255 for p in parts)


def seed_words(text):
    words = re.split(r"[\s,]+", text.strip().lower())
    words = [re.sub(r"^\d+[.)-]?", "", w) for w in words]
    return [w for w in words if w]


def looks_like_seed_phrase(text):
    words = seed_words(text)
    if len(words) not in SEED_LENGTHS:
        return False
    return all(re.fullmatch(r"[a-z]+", w) for w in words)


def looks_like_hex_private_key(text):
    compact = text.strip()
    if re.search(r"\s", compact):
        return False
    hexpart = compact[2:] if compact[:2] in ("0x", "0X") else compact
    if not re.fullmatch(r"[0-9a-fA-F]+", hexpart):
        return False
    return len(hexpart) in (64, 128)


def looks_like_prefixed_private_key(text):
    trimmed = text.strip()
    if re.search(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----", trimmed, re.I):
        return True
    if re.match(r"xprv", trimmed, re.I):
        return True
    if re.match(r"nsec1", trimmed, re.I):
        return True
    return False


def looks_like_private_key(text):
    if looks_like_prefixed_private_key(text) or looks_like_hex_private_key(text):
        return True
    compact = text.strip()
    if re.search(r"\s", compact):
        return False
    if not is_base58(compact):
        return False
    if 87 <= len(compact) <= 88:
        return True
    decoded = decode_base58(compact)
    return decoded is not None and len(decoded) == 64


def detect_secret(text):
    """Approved v2 detectSecret: 'json-bytes' | 'seed' | 'private-key' | None."""
    if looks_like_json_byte_array(text):
        return "json-bytes"
    if looks_like_seed_phrase(text):
        return "seed"
    if looks_like_private_key(text):
        return "private-key"
    return None


def secret_warning(kind):
    if kind == "seed":
        return SEED_WARNING
    if kind == "private-key":
        return PRIVATE_KEY_WARNING
    return JSON_BYTES_WARNING


# ---------------------------------------------------------------- Telegram hardening (extra refusals only)
def _is_byte(v):
    if isinstance(v, bool):
        return False
    if isinstance(v, int):
        return 0 <= v <= 255
    if isinstance(v, float):
        return v.is_integer() and 0 <= v <= 255
    if isinstance(v, str) and re.fullmatch(r"\d{1,3}", v.strip()):
        return 0 <= int(v.strip()) <= 255
    return False


def _byte_list(value):
    return isinstance(value, list) and len(value) >= 8 and all(_is_byte(x) for x in value)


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
    if len(words) in SEED_LENGTHS and all(2 <= len(w) <= 12 for w in words):
        return True
    run = []
    for w in words + [""]:
        if w.isalpha() and len(w) <= 12:
            run.append(w)
            continue
        if len(run) >= 12:
            bip_like = sum(1 for x in run if 3 <= len(x) <= 8)
            if bip_like >= 0.75 * len(run):
                return True
        run = []
    if _SECRET_WORDS.search(text) and sum(1 for w in words if 3 <= len(w) <= 8) >= 6:
        return True
    numbered = re.findall(r"(?:^|\s)\d{1,2}\s*[-:.)\]]\s*[A-Za-z]{3,8}", text)
    return len(numbered) >= 12


def looks_like_prefixed_extra(text):
    if re.search(r"-----BEGIN", text, re.I):
        return True
    compact = re.sub(r"\s+", "", text)
    return re.search(r"(?i)(xprv|yprv|zprv|nsec1)[0-9a-z]{10,}", compact) is not None


def looks_like_hex_extra(text):
    for tok in re.split(r"[\s,;]+", text.strip()):
        compact = tok[2:] if tok[:2] in ("0x", "0X") else tok
        if len(compact) in (64, 128) and re.fullmatch(r"[0-9a-fA-F]+", compact):
            return True
    return False


def looks_like_base58_extra(text):
    for tok in text.split():
        tok = tok.strip(_STRIP_CHARS)
        if len(tok) < 64 or not is_base58(tok):
            continue
        if 87 <= len(tok) <= 88:
            return True
        decoded = decode_base58(tok)
        if decoded is not None and len(decoded) >= 64:
            return True
    return False


_TX_URL = re.compile(r"(?i)(?:https?://)?(?:www\.)?(?:solscan\.io|explorer\.solana\.com)/tx/")


def detect_secret_hardened(text):
    """Extra Telegram refusals. Returns a secret kind or None."""
    if looks_like_json_keypair_extra(text):
        return "json-bytes"
    if looks_like_seed_phrase_extra(text):
        return "seed"
    if looks_like_prefixed_extra(text) or looks_like_hex_extra(text):
        return "private-key"
    if not _TX_URL.search(text) and looks_like_base58_extra(text):
        return "private-key"
    if re.search(r"[/?:#&=]", text) and not _TX_URL.search(text):
        for part in re.split(r"[/?:#&=]+", text):
            part = unquote(part).strip()
            if part and (looks_like_hex_extra(part) or looks_like_base58_extra(part)
                         or looks_like_prefixed_extra(part) or looks_like_json_keypair_extra(part)):
                return "private-key"
    return None


# ---------------------------------------------------------------- address parsing (approved v2)
def extract_candidate_address(raw):
    trimmed = raw.strip()
    if re.match(r"(?i)^[a-z][a-z0-9+.-]*://", trimmed):
        try:
            url = urlsplit(trimmed)
            host = (url.hostname or "").lower()
            host = host[4:] if host.startswith("www.") else host
            if host == "solscan.io":
                parts = [p for p in url.path.split("/") if p]
                if "account" in parts:
                    i = parts.index("account")
                    if i + 1 < len(parts) and parts[i + 1]:
                        return parts[i + 1]
        except ValueError:
            pass
    m = re.search(r"(?:https?://)?(?:www\.)?solscan\.io/account/([1-9A-HJ-NP-Za-km-z]+)", trimmed, re.I)
    if m:
        return m.group(1)
    return trimmed


def is_valid_public_key(address):
    if not is_base58(address):
        return False
    if not (32 <= len(address) <= 44):
        return False
    decoded = decode_base58(address)
    return decoded is not None and len(decoded) == 32


def guard_wallet_input(raw):
    """Return {"ok": True, "address": ...} or {"ok": False, "kind": secret kind | "invalid", "message": ...}."""
    raw = unicodedata.normalize("NFKC", str(raw or "")).replace("\u00a0", " ")
    trimmed = raw.strip()
    if not trimmed:
        return {"ok": False, "kind": "invalid", "message": EMPTY_WARNING}
    secret = detect_secret(trimmed)
    if secret:
        return {"ok": False, "kind": secret, "message": secret_warning(secret)}
    address = extract_candidate_address(trimmed)
    nested = detect_secret(address)
    if nested:
        return {"ok": False, "kind": nested, "message": secret_warning(nested)}
    extra = detect_secret_hardened(trimmed) or (detect_secret_hardened(address) if address != trimmed else None)
    if extra:
        return {"ok": False, "kind": extra, "message": secret_warning(extra)}
    if not is_valid_public_key(address):
        return {"ok": False, "kind": "invalid", "message": INVALID_WARNING}
    return {"ok": True, "address": address}
