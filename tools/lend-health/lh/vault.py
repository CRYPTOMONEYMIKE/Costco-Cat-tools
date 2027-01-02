"""Vault helpers (port of approved v2 src/vault.ts)."""
import re

SOL_LIKE = {"SOL", "WSOL", "JUPSOL", "JITOSOL", "MSOL", "INF", "FWDSOL", "DFDVSOL", "JAPANSOL", "RKUSOL",
            "BSOL", "HSOL", "JSOL", "LAINESOL", "EDGESOL"}
STABLES = {"USDC", "USDT", "USDG", "USDS", "JUPUSD", "USDGO", "PYUSD", "USDE", "UXD", "EURC"}
BTC_LIKE = {"CBBTC", "WBTC", "XBTC", "LBTC", "ZBTC", "TBTC"}


def token_symbol(token):
    token = token or {}
    return token.get("uiSymbol") or token.get("symbol") or "?"


def _normalize(symbol):
    return re.sub(r"[^a-zA-Z0-9]", "", str(symbol)).upper()


def _is_sol_like(symbol):
    key = _normalize(symbol)
    return key in SOL_LIKE or key.endswith("SOL") or key.startswith("NS")


def is_correlated_vault(vault):
    if (vault.get("metadata") or {}).get("pegged"):
        return True
    collateral = token_symbol(vault.get("supplyToken"))
    debt = token_symbol(vault.get("borrowToken"))
    left, right = _normalize(collateral), _normalize(debt)
    if left == right:
        return True
    if left in ("SOL", "WSOL") and right in ("SOL", "WSOL"):
        return True
    if _is_sol_like(collateral) and _is_sol_like(debt):
        return True
    if left in STABLES and right in STABLES:
        return True
    if left in BTC_LIKE and right in BTC_LIKE:
        return True
    return False
