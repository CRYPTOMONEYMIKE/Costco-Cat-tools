"""Faithful port of the Launch Radar web app v2 src/lib/base58.ts."""
import re

from .jsutil import js_trim

CA_REGEX = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
BASE58_REGEX = re.compile(r"^[1-9A-HJ-NP-Za-km-z]+$")
WIF_REGEX = re.compile(r"^[5KL][1-9A-HJ-NP-Za-km-z]{50,51}$")
SOLANA_SECRET_KEY_REGEX = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{80,90}$")
MAX_INPUT_CHARS = 4000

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
    # Leading "1"s are counted as zero bytes; the numeric part of an all-"1" string is empty.
    if zeros == len(value):
        return b"\x00" * zeros
    return b"\x00" * zeros + body


def is_valid_solana_ca(value):
    trimmed = js_trim(value)
    if not CA_REGEX.match(trimmed):
        return False
    decoded = decode_base58(trimmed)
    return decoded is not None and len(decoded) == 32


def is_wif_private_key(value):
    if not WIF_REGEX.match(value):
        return False
    decoded = decode_base58(value)
    if not decoded:
        return False
    return len(decoded) in (37, 38)


def is_solana_secret_key(value):
    if not SOLANA_SECRET_KEY_REGEX.match(value):
        return False
    decoded = decode_base58(value)
    return decoded is not None and len(decoded) == 64
