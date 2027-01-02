"""Base58 decode/encode (port of wallet-radar web (same decoder) src/lib/base58.ts, incl. the v2 all-zero encode fix)."""

ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
ALPHABET_MAP = {ch: i for i, ch in enumerate(ALPHABET)}


def is_base58(value):
    if not value:
        return False
    return all(ch in ALPHABET_MAP for ch in value)


def decode_base58(value):
    """Return bytes, or None when empty or containing a non-base58 character."""
    if not is_base58(value):
        return None
    zeros = 0
    while zeros < len(value) and value[zeros] == "1":
        zeros += 1
    num = 0
    for ch in value[zeros:]:
        num = num * 58 + ALPHABET_MAP[ch]
    body = num.to_bytes((num.bit_length() + 7) // 8, "big") if num else b""
    return b"\x00" * zeros + body


def encode_base58(data):
    data = bytes(data)
    if not data:
        return ""
    zeros = 0
    while zeros < len(data) and data[zeros] == 0:
        zeros += 1
    # v2 fix: an all-zero key is only the leading "1" digits (no extra "1").
    if zeros == len(data):
        return "1" * zeros
    num = int.from_bytes(data[zeros:], "big")
    out = ""
    while num > 0:
        num, rem = divmod(num, 58)
        out = ALPHABET[rem] + out
    return "1" * zeros + out


def decoded_byte_length(value):
    decoded = decode_base58(value)
    return len(decoded) if decoded is not None else None
