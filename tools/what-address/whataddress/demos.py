"""Offline demos for What Is This Address? (made-up addresses and data, no network lookup)."""

DEMO_ORDER = ("mint", "pool", "wallet", "token-account", "fee-account", "program", "empty")
DEMO_BLURB = {
    "mint": "a coin's contract address (token mint)",
    "pool": "a trading pool address, which is not the coin",
    "wallet": "a normal wallet address",
    "token-account": "a token account that holds a coin for a wallet",
    "fee-account": "a pump.fun fee-sharing account (not a dev wallet)",
    "program": "a program (smart contract code)",
    "empty": "an address that has never been used (an empty wallet)",
}

D_MINT = "DemoMint1111111111111111111111111111111CATS"
D_POOL = "DemoPoo11111111111111111111111111111111CATS"
D_WALLET = "DemoWa11et11111111111111111111111111111CATS"
D_TA = "DemoTokenAcct11111111111111111111111111CATS"
D_FEE = "DemoFeeAcct1111111111111111111111111111CATS"
D_PROG = "DemoProgram1111111111111111111111111111CATS"
D_EMPTY = "DemoEmpty111111111111111111111111111111CATS"
D_OWNER = "DemoOwnerWa11et111111111111111111111111CATS"


def _coin(mint, name, symbol, program="token2022", supply=1_000_000_000.0, decimals=6, mint_auth=None, freeze=None):
    return {"mint": mint, "name": name, "symbol": symbol, "program": program, "decimals": decimals,
            "supply": supply, "mint_authority": mint_auth, "freeze_authority": freeze, "found": True,
            "name_source": "demo"}


def demo_report(demo_id):
    if demo_id == "mint":
        return {"address": D_MINT, "kind": "mint", "lamports": 1461600, "space": 399,
                "owner_program": "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb",
                "coin": _coin(D_MINT, "Demo Cat", "DCAT")}
    if demo_id == "pool":
        return {"address": D_POOL, "kind": "pool", "lamports": 1104675, "space": 301,
                "owner_program": "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA", "pool_program": "PumpSwap",
                "is_curve": False, "pool_confirmed_by": "DexScreener",
                "pool_pair": {"base_mint": D_MINT, "base_symbol": "DCAT", "quote_mint":
                              "So11111111111111111111111111111111111111112", "quote_symbol": "SOL",
                              "coin_mint": D_MINT, "dex": "pumpswap", "labels": [], "liquidity_usd": 48210.0},
                "coin": _coin(D_MINT, "Demo Cat", "DCAT"),
                "quote": {"mint": "So11111111111111111111111111111111111111112", "symbol": "SOL", "name": "Wrapped SOL"}}
    if demo_id == "wallet":
        return {"address": D_WALLET, "kind": "wallet", "lamports": 2_345_000_000,
                "owner_program": "11111111111111111111111111111111", "space": 0}
    if demo_id == "token-account":
        return {"address": D_TA, "kind": "token_account", "lamports": 2039280, "space": 165,
                "owner_program": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "token_program": "spl",  # nosec B105 - public token program label, not a secret
                "token_account": {"mint": D_MINT, "amount": 1250000.5, "owner": D_OWNER, "state": "initialized"},
                "holder_kind": "wallet", "holder_program": None,
                "coin": _coin(D_MINT, "Demo Cat", "DCAT", program="spl")}
    if demo_id == "fee-account":
        return {"address": D_FEE, "kind": "fee_account", "lamports": 2966400, "space": 1024,
                "owner_program": "pfeeUxB6jkeY1Hxd7CsFCAjcbHA9rWtchMGdZ6VojVZ", "fee_mint": D_MINT,
                "coin": _coin(D_MINT, "Demo Cat", "DCAT")}
    if demo_id == "program":
        return {"address": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "kind": "program", "lamports": 326409566,
                "space": 36, "program_name": "SPL Token Program", "loader": "BPF Upgradeable Loader",
                "owner_program": "BPFLoaderUpgradeab1e11111111111111111111111"}
    if demo_id == "empty":
        return {"address": D_EMPTY, "kind": "empty", "lamports": 0}
    raise KeyError(demo_id)
