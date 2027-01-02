"""Base58 decode (same as the Exit Ladder Telegram build's el/base58.py)."""

ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
ALPHABET_MAP = {ch: i for i, ch in enumerate(ALPHABET)}


def decode_base58(value):
    """Return bytes, or None if empty / contains a non-base58 character. Leading '1' chars become 0x00 bytes."""
    if not value:
        return None
    zeros = 0
    while zeros < len(value) and value[zeros] == "1":
        zeros += 1
    num = 0
    for ch in value:
        digit = ALPHABET_MAP.get(ch)
        if digit is None:
            return None
        num = num * 58 + digit
    body = num.to_bytes((num.bit_length() + 7) // 8, "big") if num else b""
    return b"\x00" * zeros + body
