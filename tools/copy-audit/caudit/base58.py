"""Faithful port of the Copy-Trader Wallet Audit web app src/lib/base58.ts."""
from .jsutil import js_trim

ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
INDEX = {ch: i for i, ch in enumerate(ALPHABET)}


def is_base58(value):
    if not value:
        return False
    return all(ch in INDEX for ch in value)


def decode_base58(value):
    if not is_base58(value):
        return None
    zeros = 0
    while zeros < len(value) and value[zeros] == "1":
        zeros += 1
    num = 0
    for ch in value[zeros:]:
        num = num * 58 + INDEX[ch]
    body = num.to_bytes((num.bit_length() + 7) // 8, "big") if num else b""
    return b"\x00" * zeros + body


def is_solana_public_key(value):
    trimmed = js_trim(value)
    n = len(trimmed.encode("utf-16-le")) // 2
    if n < 32 or n > 44:
        return False
    decoded = decode_base58(trimmed)
    return decoded is not None and len(decoded) == 32


def is_valid_solana_ca(value):
    """Alias used by the shared Telegram Secret Guard: a valid public 32-byte Solana address."""
    return is_solana_public_key(value)
