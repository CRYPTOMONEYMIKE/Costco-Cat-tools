"""Offline demo reports for Paired-With Check (made-up data, no network lookup)."""

DEMO_ORDER = ["sol", "usdc", "major-quote", "risky-quote", "mixed"]
DEMO_BLURB = {
    "sol": "the main pool trades against SOL (normal)",
    "usdc": "the main pool trades against USDC (normal)",
    "major-quote": "the main pool is paired with ZEC, a large verified token",
    "risky-quote": "the main pool is paired with a small unverified memecoin",
    "mixed": "the main pool is SOL, but a big side pool is paired with another token",
}
MINT = "DemoCoinMint1111111111111111111111111111111"
WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
ZEC = "DemoZcashMint111111111111111111111111111111"
MEME = "DemoMemeQuote111111111111111111111111111111"
POOL = "DemoPoolAddr1111111111111111111111111111111"


def _q(mint, symbol, name, verified, liq, holders, mcap, price, tags=(), rugged=False, risks=()):
    return {"mint": mint, "answered": True, "symbol": symbol, "name": name, "verified": verified,
            "tags": sorted(tags), "jup_liq": liq, "ds_liq": liq, "rc_liq": liq, "liquidity": liq,
            "holders": holders, "organic": 90.0 if verified else 0.0, "mcap": mcap, "price": price,
            "stock": "stocks" in tags, "stable_tag": "stable" in tags, "lst": "lst" in tags, "rugged": rugged,
            "risks": list(risks), "known_major": False}


def _side(mint, symbol, liq, share, kind, info=None, pools=1):
    return {"quote_mint": mint, "quote_symbol": symbol, "liq_usd": liq, "pools": pools, "normal": kind == "normal",
            "share": share, "kind": kind, "quote_info": info}


def demo_report(demo_id):
    base = {"mint": MINT, "input": MINT, "pasted_pair": None, "pasted_quote_side": False, "ticker": None,
            "name": "Demo Coin", "symbol": "DEMO", "price": 0.0015, "quote_side_pools": 0, "cached": False,
            "demo": True, "sources": {"dexscreener": True, "rugcheck": True, "jupiter": True, "geckoterminal": True}}
    if demo_id == "sol":
        base.update({"pool_count": 3, "total_liq": 120_000.0, "normal_share": 1.0,
                     "main": {"address": POOL, "dex": "PumpSwap", "quote_mint": WSOL, "quote_symbol": "SOL",
                              "liq_usd": 110_000.0, "curve": False, "source": "DexScreener", "share": 0.917,
                              "kind": "normal", "quote_info": None},
                     "sides": [], "meaningful_sides": [],
                     "route": {"hops": [{"label": "Pump.fun Amm", "in": MINT, "out": WSOL}], "first_out": WSOL,
                               "ends_sol": True, "price_impact": 0.002, "first_symbol": "SOL", "mid_symbols": []},
                     "verdict": "normal"})
    elif demo_id == "usdc":
        base.update({"pool_count": 2, "total_liq": 2_400_000.0, "normal_share": 1.0,
                     "main": {"address": POOL, "dex": "Raydium CLMM", "quote_mint": USDC, "quote_symbol": "USDC",
                              "liq_usd": 2_100_000.0, "curve": False, "source": "DexScreener", "share": 0.875,
                              "kind": "normal", "quote_info": None},
                     "sides": [], "meaningful_sides": [],
                     "route": {"hops": [{"label": "Raydium CLMM", "in": MINT, "out": USDC},
                                        {"label": "Whirlpool", "in": USDC, "out": WSOL}], "first_out": USDC,
                               "ends_sol": True, "price_impact": 0.0, "first_symbol": "USDC",
                               "mid_symbols": ["USDC"]},
                     "verdict": "normal"})
    elif demo_id == "major-quote":
        zec = _q(ZEC, "ZEC", "Zcash", True, 6_900_000.0, 169_000, 79_000_000.0, 811.0, tags=("verified",),
                 risks=("Mint Authority still enabled",))
        zec["known_major"] = True
        base.update({"name": "Demo Zcash Dog", "symbol": "DZEC", "pool_count": 4, "total_liq": 30_000.0,
                     "normal_share": 0.077,
                     "main": {"address": POOL, "dex": "PumpSwap", "quote_mint": ZEC, "quote_symbol": "ZEC",
                              "liq_usd": 27_500.0, "curve": False, "source": "DexScreener", "share": 0.917,
                              "kind": "major", "quote_info": zec},
                     "sides": [], "meaningful_sides": [],
                     "route": {"hops": [{"label": "Pump.fun Amm", "in": MINT, "out": ZEC},
                                        {"label": "GoonFi V2", "in": ZEC, "out": USDC},
                                        {"label": "Byreal", "in": USDC, "out": WSOL}], "first_out": ZEC,
                               "ends_sol": True, "price_impact": 0.0, "first_symbol": "ZEC",
                               "mid_symbols": ["ZEC", "USDC"]},
                     "verdict": "major"})
    elif demo_id == "risky-quote":
        meme = _q(MEME, "IFHC", "IFHC", False, 6_900.0, 305, 31_000.0, 0.00003, tags=("unknown",),
                  risks=("High holder correlation",))
        base.update({"name": "Demo Ball", "symbol": "BALL", "pool_count": 2, "total_liq": 864.0,
                     "normal_share": 0.0008,
                     "main": {"address": POOL, "dex": "Meteora DYN2", "quote_mint": MEME, "quote_symbol": "IFHC",
                              "liq_usd": 857.0, "curve": False, "source": "DexScreener", "share": 0.992,
                              "kind": "risky", "quote_info": meme},
                     "sides": [], "meaningful_sides": [],
                     "route": {"hops": [{"label": "Meteora DAMM v2", "in": MINT, "out": MEME},
                                        {"label": "Meteora DLMM", "in": MEME, "out": WSOL}], "first_out": MEME,
                               "ends_sol": True, "price_impact": 0.03, "first_symbol": "IFHC",
                               "mid_symbols": ["IFHC"]},
                     "verdict": "risky"})
    elif demo_id == "mixed":
        meme = _q(MEME, "Fartcoin", "Fartcoin", True, 40_000_000.0, 200_000, 300_000_000.0, 0.3, tags=("verified",))
        side = _side(MEME, "Fartcoin", 18_000.0, 0.18, "major", meme, pools=2)
        base.update({"pool_count": 6, "total_liq": 100_000.0, "normal_share": 0.82,
                     "main": {"address": POOL, "dex": "PumpSwap", "quote_mint": WSOL, "quote_symbol": "SOL",
                              "liq_usd": 70_000.0, "curve": False, "source": "DexScreener", "share": 0.70,
                              "kind": "normal", "quote_info": None},
                     "sides": [side], "meaningful_sides": [side],
                     "route": {"hops": [{"label": "Pump.fun Amm", "in": MINT, "out": WSOL}], "first_out": WSOL,
                               "ends_sol": True, "price_impact": 0.001, "first_symbol": "SOL", "mid_symbols": []},
                     "verdict": "mixed"})
    else:
        raise KeyError(demo_id)
    return base
