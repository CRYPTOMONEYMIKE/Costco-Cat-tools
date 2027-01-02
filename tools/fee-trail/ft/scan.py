"""Fee Trail scan (port of fee-trail web v2 src/lib/scan.ts).

Answers: who gets paid the creator fees on this Pump.fun coin?
- bonding-curve PDA missing / wrong owner / undecodable -> not_pump
- creator missing (older curve or all-zero creator) -> unknown-creator
- creator == sharing-config PDA -> sharing (fetch sharing config ONLY then; verify sharing.mint == mint)
- otherwise -> single, or holder-rewards when the curve says so
- creator vault balance minus rent = unclaimed
- any RPC failure -> rpc_error ("Couldn't read this coin right now, try again"), never a fake $0 / "no fees"
"""
import base64

from .constants import NOT_PUMP_MESSAGE, PUMP_FEES_PROGRAM_ID, PUMP_PROGRAM_ID, RPC_ERROR_MESSAGE
from .decode import decode_bonding_curve, decode_sharing_config
from .market import fetch_token_market
from .net import RpcReadError
from .pda import bonding_curve_pda, creator_vault_pda, sharing_config_pda


def _usd(lamports, sol_price):
    if lamports is None or sol_price is None:
        return None
    return (lamports / 1_000_000_000) * sol_price


def get_account_info(client, address):
    result = client.rpc("getAccountInfo", [address, {"encoding": "base64", "commitment": "confirmed"}])
    if not isinstance(result, dict) or "value" not in result:
        raise RpcReadError("RPC account response malformed")
    value = result["value"]
    if value is None:
        return None
    if not isinstance(value, dict):
        raise RpcReadError("RPC account response malformed")
    data = value.get("data")
    encoded = data[0] if isinstance(data, list) and data else data
    if not isinstance(encoded, str):
        raise RpcReadError("Account data was not base64")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as e:
        raise RpcReadError("Account data was not base64") from e
    lamports = value.get("lamports")
    if not isinstance(lamports, int) or isinstance(lamports, bool) or lamports < 0:
        raise RpcReadError("Account lamports malformed")
    space = value.get("space")
    if not isinstance(space, int) or isinstance(space, bool):
        space = len(raw)
    return {"lamports": lamports, "owner": value.get("owner"), "data": raw, "space": space}


def get_min_rent(client, data_length):
    result = client.rpc("getMinimumBalanceForRentExemption", [int(data_length)])
    if not isinstance(result, int) or isinstance(result, bool) or result < 0:
        raise RpcReadError("Rent exemption lookup failed")
    return result


def read_creator_vault(client, creator):
    vault_pda, bump = creator_vault_pda(creator)
    account = get_account_info(client, vault_pda)
    if account is None:
        return {"pda": vault_pda, "bump": bump, "lamports": 0, "rent": 0, "unclaimed": 0}
    rent = get_min_rent(client, account["space"])
    return {"pda": vault_pda, "bump": bump, "lamports": account["lamports"], "rent": rent,
            "unclaimed": max(0, account["lamports"] - rent)}


def _vault_fields(vault):
    return {
        "creator_vault_pda": vault["pda"],
        "creator_vault_bump": vault["bump"],
        "vault_lamports": vault["lamports"],
        "vault_rent_lamports": vault["rent"],
        "unclaimed_lamports": vault["unclaimed"],
        "unclaimed_sol": None if vault["unclaimed"] is None else vault["unclaimed"] / 1_000_000_000,
    }


def scan_mint(client, mint):
    try:
        curve_pda, curve_bump = bonding_curve_pda(mint)
        sharing_pda, sharing_bump = sharing_config_pda(mint)
        curve_account = get_account_info(client, curve_pda)
        if not curve_account:
            return {"status": "not_pump", "mint": mint, "message": NOT_PUMP_MESSAGE}
        curve = decode_bonding_curve(curve_account["data"])
        if not curve or curve_account["owner"] != PUMP_PROGRAM_ID:
            return {"status": "not_pump", "mint": mint, "message": NOT_PUMP_MESSAGE}

        try:
            market = fetch_token_market(client, mint)
        except Exception:
            market = {"name": None, "symbol": None, "price_usd": None, "price_native": None, "sol_price_usd": None}

        curve_fee = curve["creator_fee_lamports"]
        base = {
            "demo": False,
            "demo_id": None,
            "mint": mint,
            "token_name": market["name"],
            "token_symbol": market["symbol"],
            "price_usd": market["price_usd"],
            "sol_price_usd": market["sol_price_usd"],
            "bonding_curve_pda": curve_pda,
            "bonding_curve_bump": curve_bump,
            "account_byte_length": curve["byte_length"],
            "layout": curve["layout"],
            "complete": curve["complete"],
            "sharing_config_pda": sharing_pda,
            "sharing_config_bump": sharing_bump,
            "flags": {
                "is_mayhem_mode": curve["is_mayhem_mode"],
                "is_cashback_coin": curve["is_cashback_coin"],
                "is_holder_reward": curve["is_holder_reward"],
                "can_edit_creator_fee": curve["can_edit_creator_fee"],
                "creator_fee_bps": None if curve["creator_fee_bps"] is None else str(curve["creator_fee_bps"]),
                "quote_mint": curve["quote_mint"],
            },
            "curve_creator_fee_lamports": None if curve_fee is None else int(curve_fee),
        }

        if not curve["creator"]:
            base.update({
                "creator": None, "creator_vault_pda": None, "creator_vault_bump": None,
                "sharing_config_byte_length": None, "fee_mode": "unknown-creator", "recipients": [],
                "admin": None, "admin_revoked": None, "sharing_status": None,
                "vault_lamports": None, "vault_rent_lamports": None, "unclaimed_lamports": None,
                "unclaimed_sol": None, "unclaimed_usd": None,
            })
            return {"status": "ok", "report": base}

        creator_is_sharing_pda = curve["creator"] == sharing_pda
        if creator_is_sharing_pda:
            sharing_account = get_account_info(client, sharing_pda)
            if not sharing_account or sharing_account["owner"] != PUMP_FEES_PROGRAM_ID:
                return {"status": "rpc_error", "message": RPC_ERROR_MESSAGE}
            sharing = decode_sharing_config(sharing_account["data"])
            if not sharing or sharing["mint"] != mint:
                return {"status": "rpc_error", "message": RPC_ERROR_MESSAGE}
            vault = read_creator_vault(client, curve["creator"])
            base.update(_vault_fields(vault))
            base.update({
                "creator": curve["creator"],
                "sharing_config_byte_length": sharing["byte_length"],
                "fee_mode": "sharing",
                "recipients": [{"address": h["address"], "share_bps": h["share_bps"]} for h in sharing["shareholders"]],
                "admin": sharing["admin"],
                "admin_revoked": sharing["admin_revoked"],
                "sharing_status": sharing["status"],
                "unclaimed_usd": _usd(vault["unclaimed"], market["sol_price_usd"]),
            })
            return {"status": "ok", "report": base}

        vault = read_creator_vault(client, curve["creator"])
        holder_rewards = curve["is_holder_reward"] is True
        base.update(_vault_fields(vault))
        base.update({
            "creator": curve["creator"],
            "sharing_config_byte_length": None,
            "fee_mode": "holder-rewards" if holder_rewards else "single",
            "recipients": [{"address": curve["creator"], "share_bps": 10_000}],
            "admin": None, "admin_revoked": None, "sharing_status": None,
            "unclaimed_usd": _usd(vault["unclaimed"], market["sol_price_usd"]),
        })
        return {"status": "ok", "report": base}
    except Exception:
        return {"status": "rpc_error", "message": RPC_ERROR_MESSAGE}
