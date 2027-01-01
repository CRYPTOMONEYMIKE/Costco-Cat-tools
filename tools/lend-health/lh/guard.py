"""Secret-input guard for lend-health (port of approved v2 src/guard.ts).

Only a public Solana wallet address (base58, decodes to 32 bytes) is accepted. Seed phrases,
base58 private keys, hex private keys and JSON keypair files are refused BEFORE any network call,
and the refused text is never echoed back or logged.
"""
import json
import re

BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
BASE58_MAP = {ch: i for i, ch in enumerate(BASE58_ALPHABET)}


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
        if isinstance(parsed, list) and len(parsed) >= 32 and all(_is_byte(x) for x in parsed):
            return True
        if isinstance(parsed, dict):
            for key in ("secretKey", "secret", "privateKey", "keypair"):
                value = parsed.get(key)
                if isinstance(value, list) and len(value) >= 32 and all(_is_byte(x) for x in value):
                    return True
    except ValueError:
        numbers = re.findall(r"\d+", trimmed)
        if "[" in trimmed and len(numbers) >= 32:
            return True
    return False


def looks_like_hex_secret(raw):
    compact = re.sub(r"\s+", "", raw.strip())
    if compact[:2] in ("0x", "0X"):
        compact = compact[2:]
    return len(compact) in (64, 128) and re.fullmatch(r"[0-9a-fA-F]+", compact) is not None


def looks_like_base58_secret(raw):
    compact = re.sub(r"\s+", "", raw.strip())
    if len(compact) < 64:
        return False
    if not all(ch in BASE58_MAP for ch in compact):
        return False
    decoded = decode_base58(compact)
    return decoded is not None and len(decoded) >= 64


def _tokenize_secret_candidate(raw):
    out = []
    for token in re.split(r"[\s,;]+", raw.strip()):
        token = re.sub(r"^\d+\s*[-:.)]\s*", "", token)
        token = re.sub(r"^\d+[-:.)]", "", token)
        token = re.sub(r"[^a-zA-Z]", "", token).lower()
        if token:
            out.append(token)
    return out


def looks_like_seed_phrase(raw):
    words = _tokenize_secret_candidate(raw)
    if not 12 <= len(words) <= 24:
        return False
    if len(words) not in (12, 15, 18, 21, 24):
        return False
    return all(3 <= len(w) <= 8 for w in words)


def inspect_wallet_input(raw):
    """Return {"ok": True, "wallet": w} or {"ok": False, "reason": text, "refused_private": bool}."""
    trimmed = (raw or "").strip()
    if not trimmed:
        return {"ok": False, "reason": "Paste a public Solana wallet address to check.", "refused_private": False}
    if looks_like_json_keypair(trimmed):
        return {"ok": False, "refused_private": True,
                "reason": "That looks like a private keypair file. This check only accepts a public wallet address. Nothing was sent."}
    if looks_like_hex_secret(trimmed):
        return {"ok": False, "refused_private": True,
                "reason": "That looks like a hex private key. This check only accepts a public wallet address. Nothing was sent."}
    if looks_like_seed_phrase(trimmed):
        return {"ok": False, "refused_private": True,
                "reason": "That looks like a seed phrase. Never share your recovery words with anyone, including bots. "
                          "Use only a public wallet address. Nothing was sent."}
    if looks_like_base58_secret(trimmed):
        return {"ok": False, "refused_private": True,
                "reason": "That looks like a base58 private key. This check only accepts a public wallet address. Nothing was sent."}
    # A single token that is not a valid public key: if it is one of several words, still fine to reject as invalid.
    candidate = trimmed
    if not is_solana_public_key(candidate):
        return {"ok": False, "refused_private": False,
                "reason": "That is not a valid public Solana wallet address. Check the spelling and try again."}
    return {"ok": True, "wallet": candidate}
