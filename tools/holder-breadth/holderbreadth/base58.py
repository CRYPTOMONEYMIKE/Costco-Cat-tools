"""Port of lib/base58.ts (Poison Radar web app)."""
from .jsutil import js_len

ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
ALPHABET_MAP = {ch: i for i, ch in enumerate(ALPHABET)}

# A Solana secret key is at most 88 base58 chars; cap decoding so huge pastes cannot stall.
MAX_BASE58_LENGTH = 4096


def is_base58(value):
    if not value:
        return False
    for ch in value:
        if ch not in ALPHABET_MAP:
            return False
    return True


def encode_base58(data):
    data = bytes(data)
    if len(data) == 0:
        return ""
    zeros = 0
    while zeros < len(data) and data[zeros] == 0:
        zeros += 1
    digits = [0]
    for i in range(zeros, len(data)):
        carry = data[i]
        for j in range(len(digits)):
            carry += digits[j] << 8
            digits[j] = carry % 58
            carry //= 58
        while carry > 0:
            digits.append(carry % 58)
            carry //= 58
    return "1" * zeros + "".join(ALPHABET[d] for d in reversed(digits))


def decode_base58(value):
    if not value or not is_base58(value):
        return None
    if js_len(value) > MAX_BASE58_LENGTH:
        return None
    zeros = 0
    while zeros < len(value) and value[zeros] == "1":
        zeros += 1
    out = bytearray([0])
    for i in range(zeros, len(value)):
        digit = ALPHABET_MAP.get(value[i])
        if digit is None:
            return None
        carry = digit
        for j in range(len(out)):
            carry += out[j] * 58
            out[j] = carry & 0xFF
            carry >>= 8
        while carry > 0:
            out.append(carry & 0xFF)
            carry >>= 8
    decoded = bytearray(zeros + len(out))
    for i in range(len(out)):
        decoded[len(decoded) - 1 - i] = out[i]
    return bytes(decoded)
