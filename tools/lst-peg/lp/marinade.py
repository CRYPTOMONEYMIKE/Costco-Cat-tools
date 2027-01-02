"""Marinade State decoding (port of lst-peg web v1 src/lib/marinade.ts).

Live-verified Marinade State layout on 2026-12-23 (and by Kepler #2): 8-byte Anchor discriminator, msol_mint at byte 8,
available_reserve_balance at 496, msol_supply at 504, msol_price at 512 (u64, divide by 2^32). Older docs listed
msol_price at byte 496; the live account no longer matches that offset, so the verified 512 layout is used.
"""
from .base58 import encode_base58
from .stake_pool import read_u64_le

MARINADE_PROGRAM = "MarBmsSgKXdrN1egZf5sqe1TMai9K1rChYNDJgjq7aD"
MARINADE_STATE = "8szGkuLTAux9XMgZ2vtY39jVSowEcpBfFfD8hXSEqdGC"
MSOL_MINT = "mSoLzYCxHdYgdzU16g5QSh3i5K3z3KZK7ytfqcJm7So"
MARINADE_DISCRIMINATOR = bytes.fromhex("d8926b5e684bb6b1")
MARINADE_PRICE_DENOMINATOR = 1 << 32
OFFSETS = {"discriminator": 0, "msolMint": 8, "availableReserveBalance": 496, "msolSupply": 504, "msolPrice": 512}


def decode_marinade_state(data):
    data = bytes(data)
    if len(data) < OFFSETS["msolPrice"] + 8:
        raise ValueError("Marinade state account is too short to decode.")
    if data[:8] != MARINADE_DISCRIMINATOR:
        raise ValueError("Marinade state discriminator does not match.")
    msol_mint = encode_base58(data[OFFSETS["msolMint"]:OFFSETS["msolMint"] + 32])
    if msol_mint != MSOL_MINT:
        raise ValueError("Marinade state msol_mint does not match the known mSOL mint.")
    raw = read_u64_le(data, OFFSETS["msolPrice"])
    scale = 1_000_000_000_000
    fair = ((raw * scale) // MARINADE_PRICE_DENOMINATOR) / 1e12
    if not (0.5 < fair < 5):
        raise ValueError("Decoded Marinade msol_price is outside a believable range.")
    return {"msolMint": msol_mint,
            "availableReserveBalance": read_u64_le(data, OFFSETS["availableReserveBalance"]),
            "msolSupply": read_u64_le(data, OFFSETS["msolSupply"]),
            "msolPriceRaw": raw, "fairSolPerLst": fair}
