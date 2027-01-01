"""Port of src/lib/base58.ts (Safety Hub web app)."""
import re

from .jsutil import js_len

ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
INDEX = {ch: i for i, ch in enumerate(ALPHABET)}
_NOT_B58 = re.compile(r"[^1-9A-HJ-NP-Za-km-z]")

# Solana secrets are at most 88 base58 chars; keep a hard cap so huge pastes cannot stall.
MAX_BASE58_LENGTH = 128


def decode_base58(text):
    if not text or js_len(text) > MAX_BASE58_LENGTH:
        return None
    if _NOT_B58.search(text):
        return None
    zeros = 0
    while zeros < len(text) and text[zeros] == "1":
        zeros += 1
    out = bytearray()
    for i in range(zeros, len(text)):
        value = INDEX.get(text[i])
        if value is None:
            return None
        carry = value
        for j in range(len(out)):
            carry += out[j] * 58
            out[j] = carry & 0xFF
            carry >>= 8
        while carry > 0:
            out.append(carry & 0xFF)
            carry >>= 8
    return bytes(zeros) + bytes(reversed(out))


def encode_base58(data):
    data = bytes(data)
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


def is_solana_pubkey(text):
    n = js_len(text)
    if n < 32 or n > 44:
        return False
    decoded = decode_base58(text)
    return decoded is not None and len(decoded) == 32


def is_solana_secret_key(text):
    n = js_len(text)
    if n < 64 or n > 90:
        return False
    decoded = decode_base58(text)
    return decoded is not None and len(decoded) == 64


def is_wif_private_key(text):
    n = js_len(text)
    if n != 51 and n != 52:
        return False
    if not re.match(r"^[5KL]", text):
        return False
    decoded = decode_base58(text)
    if not decoded or decoded[0] != 0x80:
        return False
    if len(decoded) == 37:
        return True
    return len(decoded) == 38 and decoded[33] == 0x01
