"""Associated token account derivation (read-only address math, no keys).

Used to find a wallet's token account for a requested coin even when that account was closed after selling."""
import hashlib

from .base58 import decode_base58, encode_base58
from .ed25519 import is_on_curve

ATA_PROGRAM = "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL"
SPL_TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"  # noqa: S105  # nosec B105 - public program id
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"  # noqa: S105  # nosec B105 - public program id
_MARKER = b"ProgramDerivedAddress"


def _key(value):
    d = decode_base58((value or "").strip())
    if d is None:
        return None
    d = bytes(d)
    if len(d) > 32:
        return None
    return b"\x00" * (32 - len(d)) + d


def find_program_address(seeds, program_id):
    prog = _key(program_id)
    if prog is None:
        return None
    for bump in range(255, -1, -1):
        digest = hashlib.sha256(b"".join(seeds) + bytes([bump]) + prog + _MARKER).digest()
        if not is_on_curve(digest):
            return encode_base58(digest)
    return None


def associated_token_address(owner, mint, token_program=SPL_TOKEN_PROGRAM):
    o, m, tp = _key(owner), _key(mint), _key(token_program)
    if o is None or m is None or tp is None:
        return None
    return find_program_address([o, tp, m], ATA_PROGRAM)
