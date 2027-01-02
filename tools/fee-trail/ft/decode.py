"""Bonding-curve and fee sharing-config decoders (port of fee-trail web v2 src/lib/decode.ts)."""
from .base58 import encode_base58
from .constants import BONDING_CURVE_DISCRIMINATOR, DEFAULT_PUBKEY, SHARING_CONFIG_DISCRIMINATOR


def _u(data, offset, size):
    if offset < 0 or offset + size > len(data):
        return None
    return int.from_bytes(data[offset:offset + size], "little")


def _bool(data, offset):
    v = _u(data, offset, 1)
    return None if v is None else v != 0


def _pubkey(data, offset):
    if offset < 0 or offset + 32 > len(data):
        return None
    return encode_base58(data[offset:offset + 32])


def _layout(length):
    if length == 49:
        return "classic-49"
    if length == 81:
        return "classic-81"
    if length == 166:
        return "v166"
    if length >= 206:
        return "v206"
    if length > 81:
        return "extended"
    return "unknown"


def _known(key):
    return None if key == DEFAULT_PUBKEY else key


def decode_bonding_curve(data):
    data = bytes(data)
    if len(data) < 49 or data[:8] != BONDING_CURVE_DISCRIMINATOR:
        return None
    fields = [_u(data, o, 8) for o in (8, 16, 24, 32, 40)]
    complete = _bool(data, 48)
    if any(f is None for f in fields) or complete is None:
        return None
    creator = _pubkey(data, 49) if len(data) >= 81 else None
    quote_mint = _pubkey(data, 83) if len(data) >= 115 else None
    tax_exempt = _pubkey(data, 174) if len(data) >= 206 else None
    return {
        "byte_length": len(data),
        "layout": _layout(len(data)),
        "virtual_token_reserves": fields[0],
        "virtual_quote_reserves": fields[1],
        "real_token_reserves": fields[2],
        "real_quote_reserves": fields[3],
        "token_total_supply": fields[4],
        "complete": complete,
        "creator": _known(creator),
        "is_mayhem_mode": _bool(data, 81) if len(data) >= 82 else None,
        "is_cashback_coin": _bool(data, 82) if len(data) >= 83 else None,
        "quote_mint": _known(quote_mint),
        "creator_fee_bps": _u(data, 115, 8) if len(data) >= 124 else None,
        "can_edit_creator_fee": _bool(data, 123) if len(data) >= 124 else None,
        "is_holder_reward": _bool(data, 124) if len(data) >= 125 else None,
        "creator_fee_lamports": _u(data, 125, 8) if len(data) >= 141 else None,
        "protocol_fees_lamports": _u(data, 133, 8) if len(data) >= 141 else None,
        "created_at_slot": _u(data, 166, 8) if len(data) >= 206 else None,
        "tax_exempt_creator": _known(tax_exempt),
    }


def decode_sharing_config(data):
    data = bytes(data)
    if len(data) < 80 or data[:8] != SHARING_CONFIG_DISCRIMINATOR:
        return None
    bump = _u(data, 8, 1)
    version = _u(data, 9, 1)
    status_byte = _u(data, 10, 1)
    mint = _pubkey(data, 11)
    admin = _pubkey(data, 43)
    admin_revoked = _bool(data, 75)
    count = _u(data, 76, 4)
    if None in (bump, version, status_byte, mint, admin, admin_revoked, count):
        return None
    if count > 32:
        return None
    shareholders = []
    offset = 80
    for _ in range(count):
        address = _pubkey(data, offset)
        share_bps = _u(data, offset + 32, 2)
        if address is None or share_bps is None:
            return None
        shareholders.append({"address": address, "share_bps": share_bps})
        offset += 34
    status = "unknown"
    if status_byte == 0:
        status = "paused"
    if status_byte == 1:
        status = "active"
    return {
        "byte_length": len(data),
        "bump": bump,
        "version": version,
        "status": status,
        "mint": mint,
        "admin": admin,
        "admin_revoked": admin_revoked,
        "shareholders": shareholders,
    }
