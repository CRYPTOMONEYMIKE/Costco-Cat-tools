"""Input guard for honest-bags.

Only a public Solana wallet address (base58, decodes to 32 bytes) or a Solscan wallet/token link is accepted.
Seed phrases, base58/hex private keys, JSON keypair files, PEM / xprv / nsec1 secrets are refused BEFORE any
network call, and the refused text is never echoed back or logged.

Port of the Kepler #2 approved honest-bags web v2 secretGuard.ts, including its v1 must-fix #2
(64-hex / 0x 32-byte seeds, PEM blocks, xprv and nsec1 prefixes), plus the numbered-word seed check used by
the other Telegram tools.
"""
import json
import re
import unicodedata
from urllib.parse import unquote, urlsplit

BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
BASE58_MAP = {ch: i for i, ch in enumerate(BASE58_ALPHABET)}
SOLSCAN_HOSTS = {"solscan.io", "www.solscan.io"}
BIP39_LENGTHS = (12, 15, 18, 21, 24)

REFUSAL_TEXT = ("That looks like a private key or seed phrase, so it was NOT checked and nothing was sent. "
                  "Never share your seed phrase or private key with anyone, including bots. "
                  "Honest Bags only needs a PUBLIC wallet address.")


def decode_base58(value):
    if not value:
        return None
    zeros = 0
    while zeros < len(value) and value[zeros] == "1":
        zeros += 1
    num = 0
    for ch in value:
        digit = BASE58_MAP.get(ch)
        if digit is None:
            return None
        num = num * 58 + digit
    body = num.to_bytes((num.bit_length() + 7) // 8, "big") if num else b""
    return b"\x00" * zeros + body


def is_solana_public_key(value):
    if not (32 <= len(value) <= 44):
        return False
    decoded = decode_base58(value)
    return decoded is not None and len(decoded) == 32


def _is_byte(v):
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 255


def looks_like_json_keypair(raw):
    trimmed = raw.strip()
    if not (trimmed.startswith("[") or trimmed.startswith("{")):
        return False
    try:
        parsed = json.loads(trimmed)
        # web v2: a JSON array of 8+ byte values is already treated as key material
        if isinstance(parsed, list) and len(parsed) >= 8 and all(_is_byte(x) for x in parsed):
            return True
        if isinstance(parsed, dict):
            for key in ("secretKey", "secret", "privateKey", "keypair"):
                value = parsed.get(key)
                if isinstance(value, list) and len(value) >= 8 and all(_is_byte(x) for x in value):
                    return True
    except ValueError:
        numbers = re.findall(r"\d+", trimmed)
        if "[" in trimmed and len(numbers) >= 32:
            return True
    return False


def looks_like_hex_secret(raw):
    """64-hex (32-byte seed / EVM key, v1 must-fix #2) or 128-hex (64-byte keypair), with or without 0x."""
    compact = re.sub(r"\s+", "", raw.strip())
    if compact[:2] in ("0x", "0X"):
        compact = compact[2:]
    return len(compact) in (64, 128) and re.fullmatch(r"[0-9a-fA-F]+", compact) is not None


def looks_like_prefixed_secret(raw):
    trimmed = raw.strip()
    compact = re.sub(r"\s+", "", trimmed)
    if re.search(r"-----BEGIN [A-Z ]*PRIVATE KEY-----", trimmed, re.I):
        return True
    return re.match(r"(?i)^(xprv|nsec1)", compact) is not None


def looks_like_base58_secret(raw):
    compact = re.sub(r"\s+", "", raw.strip())
    if len(compact) < 64 or not all(ch in BASE58_MAP for ch in compact):
        return False
    if 87 <= len(compact) <= 88:
        return True
    decoded = decode_base58(compact)
    return decoded is not None and len(decoded) >= 64


def looks_like_seed_phrase(raw):
    words = []
    for token in re.split(r"[\s,;]+", raw.strip()):
        token = re.sub(r"^\d+\s*[-:.)]\s*", "", token)
        token = re.sub(r"^\d+[-:.)]", "", token)
        token = re.sub(r"[^a-zA-Z]", "", token)
        if token:
            words.append(token)
    if len(words) not in BIP39_LENGTHS:
        return False
    return all(len(w) >= 2 for w in words)


def extract_address_candidate(raw):
    """Pull the address out of a Solscan /account/, /address/ or /token/ link (v1 should-fix #5 added /token/)."""
    trimmed = raw.strip()
    if not trimmed:
        return ""
    maybe = trimmed
    if "solscan.io" in trimmed.lower() and not re.match(r"(?i)^https?://", trimmed):
        maybe = "https://" + trimmed
    try:
        url = urlsplit(maybe)
    except ValueError:
        return trimmed
    if (url.hostname or "").lower() in SOLSCAN_HOSTS:
        parts = [p for p in url.path.split("/") if p]
        for i, part in enumerate(parts):
            if part in ("account", "address", "token") and i + 1 < len(parts):
                return unquote(parts[i + 1]).strip()
    return trimmed


def _secret(raw):
    return (looks_like_json_keypair(raw) or looks_like_prefixed_secret(raw) or looks_like_hex_secret(raw)
            or looks_like_base58_secret(raw) or looks_like_seed_phrase(raw))


def inspect_wallet_input(raw):
    """Return {"ok": True, "wallet": w} or {"ok": False, "reason": text, "refused_private": bool, "usage": bool}."""
    text = unicodedata.normalize("NFKC", str(raw or "")).strip()
    if not text:
        return {"ok": False, "refused_private": False, "usage": True,
                "reason": "Paste a public Solana wallet address or a Solscan wallet link."}
    if len(text) > 2000:
        secret = _secret(text[:2000]) or looks_like_json_keypair(text)
        return {"ok": False, "refused_private": secret, "usage": False,
                "reason": REFUSAL_TEXT if secret else "That is too long. Send one public wallet address."}
    if _secret(text):
        return {"ok": False, "refused_private": True, "usage": False, "reason": REFUSAL_TEXT}
    candidate = extract_address_candidate(text)
    if candidate != text and _secret(candidate):
        return {"ok": False, "refused_private": True, "usage": False, "reason": REFUSAL_TEXT}
    parts = candidate.split()
    if len(parts) == 1 and is_solana_public_key(parts[0]):
        return {"ok": True, "wallet": parts[0]}
    return {"ok": False, "refused_private": False, "usage": False,
            "reason": "That does not look like a Solana public wallet address. Use a 32-byte base58 address "
                      "or a Solscan wallet link."}
