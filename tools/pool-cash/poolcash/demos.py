"""Offline demo reports for Pool Cash Check (made-up data, no network lookup)."""

DEMO_ORDER = ["healthy", "thin", "drained", "site-mismatch", "curve", "quote-other"]
DEMO_BLURB = {
    "healthy": "plenty of real SOL in the pool (real cash)",
    "thin": "only a little real money in the pool",
    "drained": "the pool holds almost no SOL (almost no cash)",
    "site-mismatch": "one site's liquidity number is far off from the vaults",
    "curve": "still on the pump.fun bonding curve",
    "quote-other": "the pool is paired with another coin, not SOL or USDC",
}
MINT = "DemoCoinMint1111111111111111111111111111111"
POOL = "DemoPoolAddr1111111111111111111111111111111"
ZEC = "DemoZcashMint111111111111111111111111111111"


def _main(quote_amt, quote_usd, coin_amt, coin_usd, **kw):
    m = {"address": POOL, "dex": "PumpSwap", "concentrated": False, "curve": False, "read": True,
         "how": "pool-owned", "coin_amount": coin_amt, "coin_usd": coin_usd, "quote_mint":
         "So11111111111111111111111111111111111111112", "quote_symbol": "SOL", "quote_amount": quote_amt,
         "quote_usd": quote_usd, "other_quotes": [], "vault_count": 2, "liq_usd": None, "source": "DexScreener"}
    m.update(kw)
    return m


def demo_report(demo_id):
    from . import scan
    base = {"mint": MINT, "input": MINT, "pasted_pair": None, "ticker": None, "name": "Demo Coin", "symbol": "DEMO",
            "price": 0.0015, "price_src": "DexScreener", "sol_price": 60.0, "mcap": 1_500_000.0, "side": [],
            "pool_count": 1, "all_pools_read": True, "all_quote_usd": None, "all_vault_total_usd": None, "cached": False, "demo": True,
            "sources": {"dexscreener": True, "rugcheck": True, "jupiter": True, "geckoterminal": True}}
    if demo_id == "healthy":
        base.update({"main": _main(734.9, 44094.0, 29590845.0, 45407.0), "ds_main_liq": 89572.0,
                     "ds_all_liq": 118145.0, "rc_liq": 110497.0, "jup_liq": 77374.0})
    elif demo_id == "thin":
        base.update({"main": _main(52.0, 3120.0, 41000000.0, 3300.0), "mcap": 80000.0, "ds_main_liq": 6420.0,
                     "ds_all_liq": 6420.0, "rc_liq": 6500.0, "jup_liq": 3300.0})
    elif demo_id == "drained":
        base.update({"main": _main(0.42, 25.2, 900000000.0, 31.0), "mcap": 3500.0, "ds_main_liq": 56.0,
                     "ds_all_liq": 56.0, "rc_liq": 55.0, "jup_liq": 30.0})
    elif demo_id == "site-mismatch":
        base.update({"main": _main(1267157.689, 1267157.69, 4579580.97, 465703.0, dex="Raydium CLMM",
                                   concentrated=True, quote_mint="EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
                                   quote_symbol="USDC", vault_count=3),
                     "mcap": 100_000_000.0, "ds_main_liq": 1734576.0, "ds_all_liq": 1736325.0, "rc_liq": 15404.0,
                     "jup_liq": 1275467.0})
    elif demo_id == "curve":
        base.update({"main": {"address": POOL, "dex": "pump.fun bonding curve", "concentrated": False, "curve": True,
                              "read": True, "how": "curve", "curve_sol": 12.4, "quote_mint":
                              "So11111111111111111111111111111111111111112", "quote_symbol": "SOL",
                              "quote_amount": 12.4, "quote_usd": 744.0, "coin_amount": None, "coin_usd": None},
                     "mcap": 24000.0, "ds_main_liq": None, "ds_all_liq": None, "rc_liq": 1500.0, "jup_liq": 1400.0})
    elif demo_id == "quote-other":
        base.update({"main": _main(38.6, 19300.0, 198874389.0, 5672.0, quote_mint=ZEC, quote_symbol="ZEC"),
                     "mcap": 60000.0, "ds_main_liq": 24972.0, "ds_all_liq": 27410.0, "rc_liq": 26785.0,
                     "jup_liq": 12336.0})
    else:
        raise KeyError(demo_id)
    scan.decide(base)
    return base
