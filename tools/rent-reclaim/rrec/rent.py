"""Rent classification and math (faithful port of rent-reclaim web lib/rent.ts).

Accounts are plain dicts with the web TokenAccountInput keys:
  pubkey, programId, mint, amount, decimals, uiAmount, state, lamports, isNative
plus the Telegram-only extras owner and closeAuthority (ignored by the web-parity classification).
"""
import math

from .constants import (DUST_USD_LIMIT, LAMPORTS_PER_SOL, SPL_TOKEN_PROGRAM, STANDARD_ATA_LAMPORTS,
                        TOKEN_2022_PROGRAM)
from .jsnum import format_usd, to_fixed

_MISSING = object()


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _finite(v):
    return _num(v) and math.isfinite(v)


def program_kind(program_id):
    if program_id == TOKEN_2022_PROGRAM:
        return "token-2022"
    return "spl-token"


def account_lamports(account):
    lamports = account.get("lamports")
    if _finite(lamports) and lamports > 0:
        return math.floor(lamports)
    return STANDARD_ATA_LAMPORTS


def lamports_to_sol(lamports):
    return lamports / LAMPORTS_PER_SOL


def format_sol(lamports, digits=6):
    return to_fixed(lamports_to_sol(lamports), digits)


def _raw_amount_of(amount):
    # BigInt(amount || "0"): empty string is falsy -> 0; anything not an integer literal throws -> 0.
    if amount is None or amount == "" or amount is False:
        return 0
    if isinstance(amount, bool):
        return 1
    if isinstance(amount, int):
        return amount
    if isinstance(amount, float):
        return int(amount) if amount.is_integer() else 0
    if isinstance(amount, str):
        s = amount.strip()
        body = s[1:] if s[:1] in "+-" else s
        if body and body.isascii() and body.isdigit():
            return int(s)
        if s[:2].lower() in ("0x", "0o", "0b"):
            try:
                return int(s, 0)
            except ValueError:
                return 0
        return 0
    return 0


def _ui_amount_of(account, raw):
    ui = account.get("uiAmount")
    if _finite(ui):
        return ui
    decimals = account.get("decimals", 0)
    decimals = decimals if _finite(decimals) else 0
    try:
        return float(raw) / (10 ** decimals)
    except OverflowError:
        return math.inf


def classify_account(account, price_by_mint=None):
    price_by_mint = price_by_mint or {}
    raw_amount = _raw_amount_of(account.get("amount"))
    ui_amount = _ui_amount_of(account, raw_amount)
    price = price_by_mint.get(account.get("mint"))
    usd_value = ui_amount * price if (_finite(price) and price >= 0) else None
    out = dict(account)
    out.update({
        "program": program_kind(account.get("programId")),
        "lamportsExact": account_lamports(account),
        "rawAmount": raw_amount,
        "frozen": account.get("state") == "frozen",
        "empty": raw_amount == 0,
        "uiAmount": ui_amount,
        "usdValue": usd_value,
    })
    return out


def is_dust_account(account):
    if account["empty"] or account.get("isNative"):
        return False
    if account["usdValue"] is not None:
        return account["usdValue"] < DUST_USD_LIMIT
    ui = account["uiAmount"] if account["uiAmount"] is not None else 0
    return ui > 0 and ui < 1


def build_rent_report(accounts, sol_usd, price_by_mint=None):
    price_by_mint = price_by_mint or {}
    classified = [classify_account(a, price_by_mint) for a in accounts]
    empty_closeable, frozen_empty, frozen_with_balance = [], [], []
    dust, held, wrapped_sol = [], [], []

    for account in classified:
        if account.get("isNative") and not account["empty"]:
            wrapped_sol.append(account)
            continue
        if account["frozen"] and account["empty"]:
            frozen_empty.append(account)
            continue
        if account["frozen"]:
            frozen_with_balance.append(account)
            continue
        if account["empty"]:
            empty_closeable.append(account)
            continue
        if is_dust_account(account):
            dust.append(account)
            continue
        held.append(account)

    recoverable_lamports = 0
    for account in empty_closeable:
        recoverable_lamports += account["lamportsExact"]
    recoverable_sol = lamports_to_sol(recoverable_lamports)
    price = sol_usd if (_finite(sol_usd) and sol_usd > 0) else 0

    return {
        "emptyCloseable": empty_closeable,
        "frozenEmpty": frozen_empty,
        "frozenWithBalance": frozen_with_balance,
        "dust": dust,
        "held": held,
        "wrappedSol": wrapped_sol,
        "splEmptyCloseable": len([a for a in empty_closeable if a["program"] == "spl-token"]),
        "token2022EmptyCloseable": len([a for a in empty_closeable if a["program"] == "token-2022"]),
        "frozenCount": len(frozen_empty) + len(frozen_with_balance),
        "recoverableLamports": recoverable_lamports,
        "recoverableSol": recoverable_sol,
        "recoverableUsd": recoverable_sol * price,
        "dustCount": len(dust),
    }


def _get(obj, *path):
    cur = obj
    for key in path:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
    return cur


def _nullish(v, default):
    return default if v is None else v


def parse_rpc_token_accounts(value, program_id):
    if not isinstance(value, list):
        return []
    parsed = []
    for entry in value:
        if not entry or not isinstance(entry, dict):
            continue
        info = _get(entry, "account", "data", "parsed", "info")
        pubkey = entry.get("pubkey")
        mint = _get(info, "mint") if isinstance(info, dict) else None
        amount = _get(info, "tokenAmount", "amount") if isinstance(info, dict) else None
        # JS truthiness: the string "0" is truthy, so empty (zero-balance) accounts are kept.
        if not pubkey or not mint or amount is None or amount == "" or amount is False or \
                (isinstance(amount, (int, float)) and not isinstance(amount, bool) and amount == 0):
            continue
        ta = info.get("tokenAmount") or {}
        parsed.append({
            "pubkey": pubkey,
            "programId": program_id,
            "mint": mint,
            "amount": amount,
            "decimals": _nullish(ta.get("decimals"), 0),
            "uiAmount": _nullish(ta.get("uiAmount"), None),
            "state": _nullish(info.get("state"), "initialized"),
            "lamports": _nullish(_get(entry, "account", "lamports"), None),
            "isNative": bool(info.get("isNative")),
            # Telegram extras (not used by the web classification)
            "owner": info.get("owner"),
            "closeAuthority": info.get("closeAuthority"),
        })
    return parsed


__all__ = ["SPL_TOKEN_PROGRAM", "TOKEN_2022_PROGRAM", "build_rent_report", "parse_rpc_token_accounts",
           "format_sol", "format_usd"]
