"""Byte readers (port of unlock-watch web v2 src/lib/bytes.ts)."""
import base64
import binascii

MAX_SAFE_INTEGER = 2 ** 53 - 1


def read_u64_le(data, offset):
    if offset < 0 or offset + 8 > len(data):
        raise ValueError("Account data is shorter than the field being read.")
    return int.from_bytes(data[offset:offset + 8], "little")


def read_pubkey(data, offset):
    if offset < 0 or offset + 32 > len(data):
        raise ValueError("Account data is shorter than the public key being read.")
    return bytes(data[offset:offset + 32])


def decode_base64(value):
    """Match atob(): standard base64. Raises on bad input (caller treats it as a read failure)."""
    try:
        return base64.b64decode(value, validate=False)
    except (binascii.Error, ValueError) as e:
        raise ValueError("Account data was not valid base64.") from e


def normalize_unix_seconds(raw):
    """Old lock accounts sometimes store milliseconds. Unix seconds stay below 1e12."""
    value = raw // 1000 if raw > 1_000_000_000_000 else raw
    if value > MAX_SAFE_INTEGER:
        return MAX_SAFE_INTEGER
    return int(value)
