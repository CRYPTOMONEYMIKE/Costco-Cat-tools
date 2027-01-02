"""Secret Guard + input parsing for Sandwich Check.

Part 1 is a faithful port of the approved sandwich-check web v2 src/lib/secretGuard.ts + validation.ts:
- seed phrases of exactly 12/15/18/21/24 BIP39 English words
- JSON byte arrays of 32/64 bytes, or 32/64 space/comma separated byte values
- private keys: base58 that decodes to a 64-byte Solana keypair (seed || matching public key), 128-hex that decodes to
  such a keypair, 64-hex (32-byte seed). A normal 64-byte transaction signature is NOT a keypair, so it passes.

Part 2 adds Telegram hardening on top (only ever refuses MORE, never less): numbered seed lists, seed phrases with
leading prose, 13-word phrases, longer word runs, PEM, xprv/yprv/zprv, nsec1, JSON keypair objects, and secrets hidden
inside links. Public transaction signatures (bare, or in a Solscan / explorer /tx/ link) stay allowed.
"""
import json
import re
import unicodedata
from urllib.parse import unquote

from .base58 import decode_base58, is_base58
from .bip39_english import BIP39_ENGLISH
from .ed25519 import is_solana_secret_key_bytes

STOP_TEXT = (
    "STOP. That looks like a secret. This checker never needs a seed phrase or private key. Nothing was "
                  "sent or checked. Never paste wallet secrets into any website or bot. If you already pasted it "
                  "somewhere else, move funds to a wallet made from a brand-new seed phrase.")
INVALID_ADDRESS = "That is not a valid Solana address. Public addresses decode to 32 bytes."
INVALID_SIGNATURE = "That is not a valid Solana transaction signature. Signatures decode to 64 bytes."

SEED_LENGTHS = (12, 15, 18, 21, 24)
_SECRET_WORDS = re.compile(r"(?i)\b(seed|mnemonic|recovery|secret|private)\s*(phrase|words?|key)\b|\bseedphrase\b")
_STRIP_CHARS = "()<>\"'~,;."


# ---------------------------------------------------------------- approved v2 secretGuard.ts
def _words_of(text):
    return [w for w in re.split(r"[^a-z]+", text.strip().lower()) if w]


def looks_like_seed_phrase(text):
    words = _words_of(text)
    if len(words) not in SEED_LENGTHS:
        return False
    return all(w in BIP39_ENGLISH for w in words)


def _parse_byte_array(value):
    if not isinstance(value, list):
        return None
    if len(value) not in (32, 64):
        return None
    out = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            return None
        if isinstance(item, float) and not item.is_integer():
            return None
        if item < 0 or item > 255:
            return None
        out.append(int(item))
    return out


def looks_like_json_keypair(text):
    trimmed = text.strip()
    if not (trimmed.startswith("[") and trimmed.endswith("]")):
        parts = [p for p in re.split(r"[\s,]+", trimmed) if p]
        if len(parts) in (64, 32):
            return all(re.fullmatch(r"(?:25[0-5]|2[0-4]\d|1?\d?\d)", p) for p in parts)
        return False
    try:
        return _parse_byte_array(json.loads(trimmed)) is not None
    except ValueError:
        return False


def _hex_to_bytes(h):
    if not re.fullmatch(r"[0-9a-fA-F]+", h) or len(h) % 2 != 0:
        return None
    return bytes.fromhex(h)


def looks_like_private_key(text):
    trimmed = re.sub(r"^0x", "", text.strip(), flags=re.I)
    b58 = decode_base58(trimmed)
    if b58 and is_solana_secret_key_bytes(b58):
        return True
    if len(trimmed) in (128, 64):
        h = _hex_to_bytes(trimmed)
        if h and len(h) == 64 and is_solana_secret_key_bytes(h):
            return True
        if h and len(h) == 32:
            return True
    return False


def inspect_secret_input(text):
    """Approved v2 inspectSecretInput. Returns None or 'seed_phrase' | 'json_keypair' | 'private_key'."""
    text = str(text or "")
    if not text.strip():
        return None
    if looks_like_seed_phrase(text):
        return "seed_phrase"
    if looks_like_json_keypair(text):
        return "json_keypair"
    if looks_like_private_key(text):
        return "private_key"
    return None


# ---------------------------------------------------------------- approved v2 validation.ts
def is_solana_address(value):
    decoded = decode_base58(str(value).strip())
    return decoded is not None and len(decoded) == 32


def is_solana_signature(value):
    decoded = decode_base58(str(value).strip())
    return decoded is not None and len(decoded) == 64


def validate_public_input(raw, kind):
    value = str(raw).strip()
    if not value:
        return {"ok": False, "reason": "empty", "message": "Paste a public value first."}
    if inspect_secret_input(value):
        return {"ok": False, "reason": "secret", "message": STOP_TEXT}
    if kind == "address":
        if not is_solana_address(value):
            return {"ok": False, "reason": "invalid", "message": INVALID_ADDRESS}
        return {"ok": True, "value": value}
    if not is_solana_signature(value):
        return {"ok": False, "reason": "invalid", "message": INVALID_SIGNATURE}
    return {"ok": True, "value": value}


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


def _is_signature_token(tok):
    d = decode_base58(tok) if is_base58(tok) else None
    return d is not None and len(d) == 64


def looks_like_hex_extra(text):
    """64/128 hex chars. A 128-hex value that is a public signature but NOT a keypair is allowed (v2 rule)."""
    for tok in re.split(r"[\s,;]+", text.strip()):
        compact = tok[2:] if tok[:2] in ("0x", "0X") else tok
        if len(compact) in (64, 128) and re.fullmatch(r"[0-9a-fA-F]+", compact):
            if len(compact) == 128 and not is_solana_secret_key_bytes(bytes.fromhex(compact)):
                continue
            return True
    return False


def looks_like_base58_extra(text):
    """Long base58 secrets. A 64-byte value that is not a keypair is a public transaction signature: allowed."""
    for tok in text.split():
        tok = tok.strip(_STRIP_CHARS)
        if len(tok) < 64 or not is_base58(tok):
            continue
        decoded = decode_base58(tok)
        if decoded is None:
            continue
        if len(decoded) == 64:
            if is_solana_secret_key_bytes(decoded):
                return True
            continue
        if len(decoded) > 64 or 87 <= len(tok) <= 88:
            return True
    return False


def detect_secret_hardened(text):
    if looks_like_json_keypair_extra(text):
        return "json_keypair"
    if looks_like_seed_phrase_extra(text):
        return "seed_phrase"
    if looks_like_prefixed_extra(text) or looks_like_hex_extra(text):
        return "private_key"
    if looks_like_base58_extra(text):
        return "private_key"
    if re.search(r"[/?:#&=]", text):
        for part in re.split(r"[/?:#&=]+", text):
            part = unquote(part).strip()
            if part and (looks_like_hex_extra(part) or looks_like_base58_extra(part)
                         or looks_like_prefixed_extra(part) or looks_like_json_keypair_extra(part)
                         or looks_like_seed_phrase_extra(part)):
                return "private_key"
    return None


def detect_secret(text):
    """Approved v2 detector first, then the Telegram hardening. Returns a kind or None."""
    return inspect_secret_input(text) or detect_secret_hardened(text)


# ---------------------------------------------------------------- Telegram input parsing
_LINK = re.compile(
    r"(?i)^(?:https?://)?(?:www\.)?(solscan\.io|explorer\.solana\.com)/(tx|account|token)/"
    r"([1-9A-HJ-NP-Za-km-z]{32,90})(?:[/?#].*)?$")
_MODE_WORDS = {
    "wallet": "wallet", "w": "wallet",
    "tx": "transaction", "txn": "transaction", "transaction": "transaction", "sig": "transaction",
    "signature": "transaction",
    "pool": "pool", "token": "pool", "mint": "pool", "market": "pool",  # nosec B105 - mode words, not secrets
}


def extract_link(text):
    """Return (value, kind) for a Solscan / Solana Explorer link, else (text, None)."""
    m = _LINK.match(text.strip())
    if not m:
        return text.strip(), None
    kind = "transaction" if m.group(2).lower() == "tx" else ("pool" if m.group(2).lower() == "token" else None)
    return m.group(3), kind


def guard_input(raw):
    """Parse Telegram text after the command.

    Returns {"ok": True, "mode": wallet|transaction|pool|None, "value": ...} or
            {"ok": False, "kind": secret kind | "invalid" | "empty", "message": ...}.
    Secrets are checked on the FULL text before any link parsing or mode word is removed, and again on the value.
    """
    raw = unicodedata.normalize("NFKC", str(raw or "")).replace("\u00a0", " ")
    text = raw.strip()
    if not text:
        return {"ok": False, "kind": "empty", "message": ""}
    if detect_secret(text):
        return {"ok": False, "kind": detect_secret(text), "message": STOP_TEXT}
    mode = None
    parts = text.split(None, 1)
    if len(parts) == 2 and parts[0].lower().rstrip(":") in _MODE_WORDS:
        mode = _MODE_WORDS[parts[0].lower().rstrip(":")]
        text = parts[1].strip()
    value, link_kind = extract_link(text)
    if detect_secret(value) or detect_secret(text):
        return {"ok": False, "kind": "private_key", "message": STOP_TEXT}
    if mode is None:
        mode = link_kind
    if mode is None:
        if is_solana_signature(value) and not is_solana_address(value):
            mode = "transaction"
        else:
            mode = "wallet" if is_solana_address(value) else None
    if mode == "transaction":
        v = validate_public_input(value, "signature")
    elif mode in ("wallet", "pool"):
        v = validate_public_input(value, "address")
    else:
        # Unknown shape: say which kind of value was expected, without echoing the paste.
        if len(value) > 60:
            return {"ok": False, "kind": "invalid", "message": INVALID_SIGNATURE + " " + INVALID_ADDRESS}
        return {"ok": False, "kind": "invalid", "message": INVALID_ADDRESS}
    if not v["ok"]:
        if v["reason"] == "secret":
            return {"ok": False, "kind": "private_key", "message": STOP_TEXT}
        return {"ok": False, "kind": "invalid", "message": v["message"]}
    return {"ok": True, "mode": mode, "value": v["value"]}
