"""Base58 decode/encode (port of sandwich-check web v2 src/lib/base58.ts)."""

ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
INDEX = {ch: i for i, ch in enumerate(ALPHABET)}


def decode_base58(value):
    """Return bytes, or None when empty or containing a non-base58 character."""
    if not value:
        return None
    zeros = 0
    while zeros < len(value) and value[zeros] == "1":
        zeros += 1
    num = 0
    for ch in value[zeros:]:
        digit = INDEX.get(ch)
        if digit is None:
            return None
        num = num * 58 + digit
    body = num.to_bytes((num.bit_length() + 7) // 8, "big") if num else b""
    return b"\x00" * zeros + body


def encode_base58(data):
    data = bytes(data)
    if not data:
        return ""
    zeros = 0
    while zeros < len(data) and data[zeros] == 0:
        zeros += 1
    num = int.from_bytes(data[zeros:], "big")
    out = ""
    while num > 0:
        num, rem = divmod(num, 58)
        out = ALPHABET[rem] + out
    return "1" * zeros + out


def is_solana_pubkey(value):
    """A Solana public key is base58 text that decodes to exactly 32 bytes."""
    trimmed = str(value or "").strip()
    if not (32 <= len(trimmed) <= 44):
        return False
    decoded = decode_base58(trimmed)
    return decoded is not None and len(decoded) == 32


def is_base58(value):
    if not value:
        return False
    return all(ch in INDEX for ch in value)
