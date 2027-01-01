"""Input guard for stock-check.

Accepts a tokenized-stock ticker (TSLAx, $NVDAx, TSLA) or a Solana mint address (base58, 32 bytes).
Seed phrases, base58/hex private keys and JSON keypair files are refused BEFORE any network call,
and the refused text is never echoed back or logged.
"""
import json
import re
import unicodedata

BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
BASE58_MAP = {ch: i for i, ch in enumerate(BASE58_ALPHABET)}
TICKER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,19}$")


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
    if len(compact) < 64 or not all(ch in BASE58_MAP for ch in compact):
        return False
    decoded = decode_base58(compact)
    return decoded is not None and len(decoded) >= 64


def looks_like_seed_phrase(raw):
    words = []
    for token in re.split(r"[\s,;]+", raw.strip()):
        token = re.sub(r"^\d+\s*[-:.)]\s*", "", token)
        token = re.sub(r"^\d+[-:.)]", "", token)
        token = re.sub(r"[^a-zA-Z]", "", token).lower()
        if token:
            words.append(token)
    if len(words) not in (12, 15, 18, 21, 24):
        return False
    return all(3 <= len(w) <= 8 for w in words)


REFUSAL_TEXT = ("That looks like a private key or seed phrase, so it was NOT checked and nothing was sent. "
                 "Never share your seed phrase or private key with anyone, including bots. "
                 "Use a ticker like TSLAx or a token's mint address.")


def inspect_input(raw):
    """Return {"ok": True, "kind": "ticker"|"mint", "value": v} or {"ok": False, "reason": text, "refused_private": bool}."""
    text = unicodedata.normalize("NFKC", str(raw or "")).strip()
    if not text:
        return {"ok": False, "refused_private": False, "reason": "usage"}
    if len(text) > 400:
        # Long pastes are never a ticker or mint; refuse without inspecting further or echoing.
        secret = looks_like_seed_phrase(text[:400]) or looks_like_json_keypair(text)
        return {"ok": False, "refused_private": secret, "reason": REFUSAL_TEXT if secret else
                "That is too long. Send a ticker like TSLAx or a token mint address."}
    if looks_like_json_keypair(text) or looks_like_hex_secret(text) or looks_like_base58_secret(text) \
            or looks_like_seed_phrase(text):
        return {"ok": False, "refused_private": True, "reason": REFUSAL_TEXT}
    parts = text.split()
    if len(parts) > 2 or (len(parts) == 2 and parts[0].lower() not in ("$",)):
        # allow "$ TSLAx"; anything else with spaces is not a ticker/mint
        if not (len(parts) == 2 and parts[0] == "$"):
            return {"ok": False, "refused_private": False,
                    "reason": "Send just one ticker (like TSLAx) or one mint address."}
    value = "".join(parts).lstrip("$")
    if not value:
        return {"ok": False, "refused_private": False, "reason": "usage"}
    if is_solana_public_key(value):
        return {"ok": True, "kind": "mint", "value": value}
    if 32 <= len(value) <= 44 and all(ch in BASE58_MAP for ch in value):
        return {"ok": False, "refused_private": False,
                "reason": "That looks like an address but is not a valid Solana mint. Check the spelling and try again."}
    if TICKER_RE.match(value):
        return {"ok": True, "kind": "ticker", "value": value}
    return {"ok": False, "refused_private": False,
            "reason": "Tickers can only use letters, numbers, dots, dashes or underscores. Try TSLAx."}
