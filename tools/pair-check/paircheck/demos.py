"""Offline demos for Real Pool / Side-Pool Check (made-up coins, no network)."""

DEMO_ORDER = ["single", "multi", "quote-side", "pair-link-sidepool"]
DEMO_BLURB = {
    "single": "a made-up coin with one clear main pool.",
    "multi": "a made-up coin with several pools whose prices are close.",
    "quote-side": "a made-up coin that also shows up as the quote token in other coins' pools.",
    "pair-link-sidepool": "a made-up pair link that points at a thin side pool, not the main pool.",
}


def _addr(tag):
    t = tag.replace("0", "Z").replace("O", "Q").replace("I", "J").replace("l", "k")
    return ((t * 44)[:36]) + "demo"


def _pool(pair_tag, dex, role, base_sym, quote_sym, other_sym, price, liq, vol, tx, flags=None):
    return {
        "pair": _addr(pair_tag), "dex": dex, "role": role, "base_sym": base_sym, "quote_sym": quote_sym,
        "other_sym": other_sym, "other_addr": None, "price_usd": price, "liq": liq, "liq_known": True,
        "vol24": vol, "vol6": vol / 4.0, "tx24": tx, "tx6": max(0, tx // 4), "tx1": max(0, tx // 20),
        "created": None, "source": "demo", "gap": None, "is_main": False, "no_recent": tx == 0,
        "thin": False, "meaningful": False, "flags": flags or [],
    }


def _finish(rep, pools, main_pair):
    for p in pools:
        p["is_main"] = p["pair"] == main_pair
    rep["pools"] = pools
    rep["base_pools"] = [p for p in pools if p["role"] == "base"]
    rep["quote_pools"] = [p for p in pools if p["role"] == "quote"]
    rep["main"] = next(p for p in pools if p["is_main"])
    rep["base_count"] = len(rep["base_pools"])
    rep["quote_count"] = len(rep["quote_pools"])
    rep["pool_count"] = len(pools)
    return rep


def demo_report(demo_id):
    base = {
        "mint": _addr(demo_id.replace("-", "")), "input": _addr(demo_id.replace("-", "")),
        "pasted_pair": None, "input_was_pool": False, "gecko_fallback": False,
        "sources": {"dexscreener": True, "geckoterminal": True},
        "elapsed_s": 0.0, "cached": False, "demo": demo_id, "big_gaps": [], "mild_gaps": [],
        "reasons": [], "pasted": None,
    }
    if demo_id == "single":
        main = _pool("singlemain", "pumpswap", "base", "SOLO", "SOL", "SOL", 0.0020, 42000.0, 180000.0, 2400, ["main"])
        dust = _pool("singledust", "meteora", "base", "SOLO", "SOL", "SOL", 0.0021, 40.0, 12.0, 3, ["side", "thin"])
        dust["thin"] = True
        dust["gap"] = 0.05
        pools = [main, dust]
        base.update({"verdict": "single", "symbol": "SOLO", "main_share": 0.999, "reasons": []})
        return _finish(base, pools, main["pair"])
    if demo_id == "multi":
        main = _pool("multimain", "raydium", "base", "MANY", "SOL", "SOL", 0.1200, 800000.0, 400000.0, 5000, ["main"])
        s1 = _pool("multiside1", "orca", "base", "MANY", "SOL", "SOL", 0.1210, 180000.0, 90000.0, 900, ["side"])
        s2 = _pool("multiside2", "meteora", "base", "MANY", "USDC", "USDC", 0.1194, 60000.0, 20000.0, 200, ["side"])
        s1["gap"] = abs(0.1210 - 0.1200) / 0.1200
        s2["gap"] = abs(0.1194 - 0.1200) / 0.1200
        s1["meaningful"] = True
        s2["meaningful"] = True
        pools = [main, s1, s2]
        base.update({"verdict": "several", "symbol": "MANY", "main_share": 0.769, "reasons": ["healthy_sides"]})
        return _finish(base, pools, main["pair"])
    if demo_id == "quote-side":
        main = _pool("quotemain", "pumpswap", "base", "HELPY", "SOL", "SOL", 0.00157, 90000.0, 2000000.0, 20000, ["main"])
        side = _pool("quotesideb", "meteora", "base", "HELPY", "SOL", "SOL", 0.00155, 8000.0, 120000.0, 1500, ["side"])
        q1 = _pool("quoteother", "pumpswap", "quote", "OTHER", "HELPY", "OTHER", 0.00158, 3700.0, 80000.0, 1600, ["quote-side"])
        q2 = _pool("quotecurve", "pumpfun", "quote", "COPY", "HELPY", "COPY", None, 0.0, 0.0, 40, ["quote-side", "thin"])
        side["gap"] = abs(0.00155 - 0.00157) / 0.00157
        q1["gap"] = abs(0.00158 - 0.00157) / 0.00157
        q2["thin"] = True
        pools = [main, side, q1, q2]
        base.update({"verdict": "several", "symbol": "HELPY", "main_share": 0.918, "reasons": ["quote_pools", "healthy_sides"]})
        return _finish(base, pools, main["pair"])
    main = _pool("linkmain", "pumpswap", "base", "LINKY", "SOL", "SOL", 0.0040, 55000.0, 300000.0, 4000, ["main"])
    side = _pool("linkside", "meteora", "base", "LINKY", "SOL", "SOL", 0.0062, 180.0, 90.0, 8, ["side", "thin"])
    side["thin"] = True
    side["gap"] = abs(0.0062 - 0.0040) / 0.0040
    pools = [main, side]
    base.update({
        "verdict": "bad_link", "symbol": "LINKY", "main_share": 0.997, "reasons": ["pasted_side"],
        "pasted_pair": side["pair"], "input_was_pool": True, "input": side["pair"],
        "pasted": {"pair": side["pair"], "kind": "side", "role": "base", "liq": 180.0, "gap": side["gap"],
                   "dex": "meteora", "other_sym": "SOL", "price_usd": 0.0062},
    })
    return _finish(base, pools, main["pair"])
