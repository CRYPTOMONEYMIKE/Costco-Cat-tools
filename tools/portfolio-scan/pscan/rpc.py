"""Wallet holdings parsing, port of portfolio-scan v3 web src/lib/rpc.ts (pure parts)."""
import math

from .base58 import is_solana_public_key
from .constants import WRAPPED_SOL_MINT
from .jsnum import js_number

PUBLIC_RPCS = ["https://solana-rpc.publicnode.com", "https://api.mainnet-beta.solana.com"]


def _finite(x):
    return isinstance(x, float) and math.isfinite(x) or isinstance(x, int) and not isinstance(x, bool)


def token_amount_to_ui(token_amount):
    if not token_amount or not isinstance(token_amount, dict):
        return 0
    s = token_amount.get("uiAmountString")
    if isinstance(s, str) and s.strip():
        parsed = js_number(s)
        if math.isfinite(parsed):
            return parsed
    a = token_amount.get("amount")
    if isinstance(a, str) and a.strip():
        raw = js_number(a)
        decimals = token_amount.get("decimals")
        if decimals is None:
            decimals = 0
        if math.isfinite(raw) and isinstance(decimals, (int, float)) and math.isfinite(decimals):
            return raw / 10 ** decimals
    return 0


def _dig(obj, *keys):
    cur = obj
    for k in keys:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(k)
    return cur


def map_accounts(value, program):
    out = []
    for row in (value or []):
        info = _dig(row, "account", "data", "parsed", "info")
        mint = info.get("mint") if isinstance(info, dict) else None
        if not mint:
            continue
        ta = info.get("tokenAmount")
        dec = ta.get("decimals") if isinstance(ta, dict) else None
        out.append({
            "mint": mint,
            "symbol": mint[:4],
            "name": mint,
            "amount": token_amount_to_ui(ta),
            "decimals": dec if dec is not None else 0,
            "program": program,
        })
    return out


def holdings_from_rpc(wallet, lamports, spl, token2022):
    """Build holdings exactly like web fetchWalletHoldings after the three RPC results arrive."""
    if not is_solana_public_key(wallet):
        raise ValueError("Enter a valid public Solana wallet address.")
    holdings = []
    lv = lamports.get("value") if isinstance(lamports, dict) else None
    sol_amount = (lv if lv is not None else 0) / 1e9
    if sol_amount > 0:
        holdings.append({"mint": WRAPPED_SOL_MINT, "symbol": "SOL", "name": "Solana", "amount": sol_amount,
                         "decimals": 9, "program": "native"})
    merged = {}
    spl_v = spl.get("value") if isinstance(spl, dict) else None
    t22_v = token2022.get("value") if isinstance(token2022, dict) else None
    for row in map_accounts(spl_v, "spl") + map_accounts(t22_v, "token2022"):
        prev = merged.get(row["mint"])
        if prev:
            prev["amount"] += row["amount"]
        else:
            merged[row["mint"]] = dict(row)
    holdings.extend(merged.values())
    return holdings
