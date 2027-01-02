"""Solana program-derived addresses (port of fee-trail web v2 src/lib/pda.ts).

Kepler #2 v1 BLOCKER context: base58 must round-trip the all-zero key (DEFAULT_PUBKEY = 32 '1's) to exactly 32 bytes,
otherwise an all-zero creator would be misread. ft.base58 handles leading '1' chars correctly (tested).
"""
import hashlib

from .base58 import decode_base58, encode_base58
from .constants import (BONDING_CURVE_SEED, CREATOR_VAULT_SEED, PUMP_FEES_PROGRAM_ID, PUMP_PROGRAM_ID,
                        SHARING_CONFIG_SEED)
from .ed25519 import is_on_curve

PDA_MARKER = b"ProgramDerivedAddress"


def decode_public_key(value):
    decoded = decode_base58((value or "").strip())
    if decoded is None or len(decoded) != 32:
        return None
    return decoded


def create_program_address(seeds, program_id):
    program_bytes = decode_public_key(program_id)
    if program_bytes is None:
        raise ValueError("Program id is not a 32-byte public key.")
    for seed in seeds:
        if len(seed) > 32:
            raise ValueError("PDA seed is longer than 32 bytes.")
    digest = hashlib.sha256(b"".join(seeds) + program_bytes + PDA_MARKER).digest()
    if is_on_curve(digest):
        return None
    return encode_base58(digest)


def find_program_address(seeds, program_id):
    for bump in range(255, -1, -1):
        address = create_program_address(list(seeds) + [bytes([bump])], program_id)
        if address:
            return address, bump
    raise ValueError("Could not derive a program address.")


def _require_key(value, label):
    key = decode_public_key(value)
    if key is None:
        raise ValueError("%s is not a 32-byte public key." % label)
    return key


def bonding_curve_pda(mint):
    return find_program_address([BONDING_CURVE_SEED, _require_key(mint, "Mint")], PUMP_PROGRAM_ID)


def creator_vault_pda(creator):
    return find_program_address([CREATOR_VAULT_SEED, _require_key(creator, "Creator")], PUMP_PROGRAM_ID)


def sharing_config_pda(mint):
    return find_program_address([SHARING_CONFIG_SEED, _require_key(mint, "Mint")], PUMP_FEES_PROGRAM_ID)
