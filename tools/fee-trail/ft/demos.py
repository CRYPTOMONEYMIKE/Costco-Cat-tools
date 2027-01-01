"""Offline demo reports (port of fee-trail web v2 src/lib/demos.ts). No network calls."""
from .base58 import encode_base58
from .pda import bonding_curve_pda, creator_vault_pda, sharing_config_pda
from .rent import rent_exempt_lamports

DEMO_SOL_PRICE = 148.25
DEMO_VAULT_RENT = rent_exempt_lamports(0)   # Kepler #2 v1 polish: 0-byte rent-exempt minimum is 890,880 lamports


def demo_key(fill):
    return encode_base58(bytes([fill]) * 32)


def _pdas(mint, creator):
    curve = bonding_curve_pda(mint)
    vault = creator_vault_pda(creator)
    sharing = sharing_config_pda(mint)
    return {
        "bonding_curve_pda": curve[0], "bonding_curve_bump": curve[1],
        "creator_vault_pda": vault[0], "creator_vault_bump": vault[1],
        "sharing_config_pda": sharing[0], "sharing_config_bump": sharing[1],
    }


def _flags():
    return {"is_mayhem_mode": False, "is_cashback_coin": False, "is_holder_reward": False,
            "can_edit_creator_fee": False, "creator_fee_bps": "0", "quote_mint": None}


DEMO_BUTTONS = [
    ("single", "Single-creator coin", "One wallet gets 100%, with unclaimed SOL in the vault"),
    ("sharing-open", "Fee-sharing coin", "60/40 split, and the admin can still change it"),
    ("sharing-locked", "Locked community split", "Admin revoked, so the split cannot be changed"),
]


def _vault(unclaimed):
    return {
        "vault_lamports": unclaimed + DEMO_VAULT_RENT,
        "vault_rent_lamports": DEMO_VAULT_RENT,
        "unclaimed_lamports": unclaimed,
        "unclaimed_sol": unclaimed / 1_000_000_000,
        "unclaimed_usd": (unclaimed / 1_000_000_000) * DEMO_SOL_PRICE,
        "curve_creator_fee_lamports": 0,
        "flags": _flags(),
    }


def build_demo_report(demo_id):
    if demo_id == "single":
        mint, creator = demo_key(21), demo_key(42)
        r = {"demo": True, "demo_id": demo_id, "mint": mint, "token_name": "Trail Sample", "token_symbol": "TRAIL",  # nosec B105 - demo token name, not a secret
             "price_usd": 0.00042, "sol_price_usd": DEMO_SOL_PRICE, "account_byte_length": 166, "layout": "v166",
             "complete": False, "creator": creator, "sharing_config_byte_length": None, "fee_mode": "single",
             "recipients": [{"address": creator, "share_bps": 10_000}], "admin": None, "admin_revoked": None,
             "sharing_status": None}
        r.update(_pdas(mint, creator))
        r.update(_vault(1_284_000_000))
        return r
    if demo_id == "sharing-open":
        mint = demo_key(22)
        sharing_creator = sharing_config_pda(mint)[0]
        r = {"demo": True, "demo_id": demo_id, "mint": mint, "token_name": "Split Sample", "token_symbol": "SPLIT",  # nosec B105 - demo token name, not a secret
             "price_usd": 0.0011, "sol_price_usd": DEMO_SOL_PRICE, "account_byte_length": 206, "layout": "v206",
             "complete": True, "creator": sharing_creator, "sharing_config_byte_length": 1024, "fee_mode": "sharing",
             "recipients": [{"address": demo_key(51), "share_bps": 6000}, {"address": demo_key(52), "share_bps": 4000}],
             "admin": demo_key(53), "admin_revoked": False, "sharing_status": "active"}
        r.update(_pdas(mint, sharing_creator))
        r.update(_vault(420_000_000))
        return r
    mint = demo_key(23)
    sharing_creator = sharing_config_pda(mint)[0]
    r = {"demo": True, "demo_id": demo_id, "mint": mint, "token_name": "Commons Sample", "token_symbol": "COMMONS",  # nosec B105 - demo token name, not a secret
         "price_usd": 0.0008, "sol_price_usd": DEMO_SOL_PRICE, "account_byte_length": 206, "layout": "v206",
         "complete": True, "creator": sharing_creator, "sharing_config_byte_length": 1024, "fee_mode": "sharing",
         "recipients": [{"address": demo_key(61), "share_bps": 5000}, {"address": demo_key(62), "share_bps": 3000},
                        {"address": demo_key(63), "share_bps": 2000}],
         "admin": demo_key(64), "admin_revoked": True, "sharing_status": "active"}
    r.update(_pdas(mint, sharing_creator))
    r.update(_vault(75_000_000))
    return r
