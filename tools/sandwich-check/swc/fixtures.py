"""Offline example blocks (port of approved sandwich-check web v2 src/data/fixtures.ts)."""
from .constants import USDC_MINT, WSOL_MINT

DEMO_TOKEN = "TokenMint111111111111111111111111111111111"  # noqa: S105  # nosec B105 - public demo token mint label, not a secret
DEMO_POOL = "PoolAccount1111111111111111111111111111111"
DEMO_VAULT_TOKEN = "VaultToken11111111111111111111111111111111"  # noqa: S105  # nosec B105 - public demo vault label, not a secret
DEMO_VAULT_QUOTE = "VaultQuote11111111111111111111111111111111"
DEMO_ATTACKER = "AttackerWallet11111111111111111111111111111"
DEMO_VICTIM = "VictimWallet111111111111111111111111111111"
DEMO_OTHER = "OtherTrader1111111111111111111111111111111"
DEMO_ARB = "ArbBotWallet111111111111111111111111111111"

SIG_FRONT = "FrontRunSig111111111111111111111111111111111111111111111111111111111111111111111111"
SIG_VICTIM = "VictimTxSig111111111111111111111111111111111111111111111111111111111111111111111111"
SIG_BACK = "BackRunSig1111111111111111111111111111111111111111111111111111111111111111111111111"
SIG_CLEAN = "CleanSwapSig11111111111111111111111111111111111111111111111111111111111111111111111"
SIG_ARB = "ArbTxSig111111111111111111111111111111111111111111111111111111111111111111111111111"
SIG_ROUTE = "RouteTxSig1111111111111111111111111111111111111111111111111111111111111111111111111"


def delta(account, owner, mint, delta_ui):
    return {"account": account, "owner": owner, "mint": mint, "deltaUi": delta_ui,
            "decimals": 9 if mint == WSOL_MINT else 6}


def _js_round(x):
    import math
    return math.floor(x + 0.5)


def make_swap_tx(signature, index, trader, direction, token_amount, quote_sol, vault_token=None, vault_quote=None,
                token_mint=None, extra_deltas=None):
    token_mint = token_mint or DEMO_TOKEN
    vault_token = vault_token or DEMO_VAULT_TOKEN
    vault_quote = vault_quote or DEMO_VAULT_QUOTE
    token_sign = 1 if direction == "buy" else -1
    quote_sign = -1 if direction == "buy" else 1
    token_deltas = [
        delta(trader + "-ata", trader, token_mint, token_sign * token_amount),
        delta(vault_token, DEMO_POOL, token_mint, -token_sign * token_amount),
        delta(vault_quote, DEMO_POOL, WSOL_MINT, -quote_sign * quote_sol),
    ] + list(extra_deltas or [])
    return {
        "signature": signature, "index": index, "success": True, "feePayer": trader, "signers": [trader],
        "accountKeys": [trader, vault_token, vault_quote, DEMO_POOL], "feeLamports": 5000,
        "solDeltaLamports": {trader: _js_round(quote_sign * quote_sol * 1e9)},
        "tokenDeltas": token_deltas,
    }


def make_sandwich_block():
    def filler(index):
        return {"signature": "Filler%d" % index + "1" * 63, "index": index, "success": True,
                "feePayer": DEMO_OTHER, "signers": [DEMO_OTHER], "accountKeys": [DEMO_OTHER],
                "feeLamports": 5000, "solDeltaLamports": {DEMO_OTHER: -5000}, "tokenDeltas": []}
    txs = [filler(i) for i in range(700)]
    txs[491] = make_swap_tx(SIG_FRONT, 491, DEMO_ATTACKER, "buy", 1000, 1.0)
    txs[495] = make_swap_tx(SIG_VICTIM, 495, DEMO_VICTIM, "buy", 400, 0.45)
    txs[647] = make_swap_tx(SIG_BACK, 647, DEMO_ATTACKER, "sell", 1000, 1.103)
    return {"slot": 284_991_337, "transactions": txs, "complete": True}


def make_clean_block():
    return {"slot": 284_991_100, "complete": True, "transactions": [
        make_swap_tx(SIG_CLEAN, 12, DEMO_VICTIM, "buy", 250, 0.2),
        make_swap_tx(SIG_ARB, 18, DEMO_OTHER, "sell", 80, 0.07),
    ]}


def make_arb_noise_block():
    victim = make_swap_tx(SIG_VICTIM, 5, DEMO_VICTIM, "buy", 300, 0.3)
    arb = {"signature": SIG_ARB, "index": 3, "success": True, "feePayer": DEMO_ARB, "signers": [DEMO_ARB],
           "accountKeys": [DEMO_ARB, "VaultA", "VaultB"], "feeLamports": 5000,
           "solDeltaLamports": {DEMO_ARB: 20_000_000},
           "tokenDeltas": [delta("VaultA", "PoolA", DEMO_TOKEN, -500), delta("VaultB", "PoolB", DEMO_TOKEN, 500),
                           delta("ArbAta", DEMO_ARB, DEMO_TOKEN, 0.0000001)]}
    route = {"signature": SIG_ROUTE, "index": 8, "success": True, "feePayer": DEMO_OTHER, "signers": [DEMO_OTHER],
             "accountKeys": [DEMO_OTHER], "feeLamports": 5000, "solDeltaLamports": {DEMO_OTHER: 10_000_000},
             "tokenDeltas": [delta("UsdcAta", DEMO_OTHER, USDC_MINT, -25), delta("WsolAta", DEMO_OTHER, WSOL_MINT, 0.16)]}
    return {"slot": 42, "complete": True, "transactions": [arb, victim, route]}


def make_out_of_order_block():
    return {"slot": 99, "complete": True, "transactions": [
        make_swap_tx(SIG_BACK, 1, DEMO_ATTACKER, "sell", 1000, 1.103),
        make_swap_tx(SIG_VICTIM, 2, DEMO_VICTIM, "buy", 400, 0.45),
        make_swap_tx(SIG_FRONT, 3, DEMO_ATTACKER, "buy", 1000, 1.0),
    ]}


def make_sell_sandwich_block():
    return {"slot": 55, "complete": True, "transactions": [
        make_swap_tx(SIG_FRONT, 2, DEMO_ATTACKER, "sell", 1000, 1.103),
        make_swap_tx(SIG_VICTIM, 4, DEMO_VICTIM, "sell", 400, 0.4),
        make_swap_tx(SIG_BACK, 7, DEMO_ATTACKER, "buy", 1000, 1.0),
    ]}


def make_incomplete_block():
    return {"slot": 77, "complete": False, "transactions": [
        make_swap_tx(SIG_VICTIM, 4, DEMO_VICTIM, "buy", 100, 0.1)]}
