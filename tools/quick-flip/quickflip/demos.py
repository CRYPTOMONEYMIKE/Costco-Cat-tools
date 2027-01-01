"""Offline demos for Quick-Flip Check (made-up data, no network lookup)."""

DEMO_ORDER = ("holding", "mixed", "flipping", "bots", "thin")
DEMO_BLURB = {
    "holding": "most recent buyers have not sold yet in this window",
    "mixed": "some wallets bought and sold again quickly",
    "flipping": "most of the recent trading is wallets buying and selling again (JOB-style)",
    "bots": "bots / market makers do most of the trading on both sides (BIRB-style)",
    "thin": "too few trades to tell",
}
BASE = 1798300000.0


def _w(w, kind, buy, sell, nb, ns, **kw):
    n = nb + ns
    return {"w": w, "kind": kind, "buy_usd": buy, "sell_usd": sell, "vol": buy + sell, "buys": nb, "sells": ns,
            "trades": n, "avg_trade_usd": (buy + sell) / n if n else 0.0, "dev": kw.get("dev", False),
            "top_holder_now": kw.get("top", False)}


def _rep(groups, verdict, symbol, **kw):
    flip, bots, ob, os_ = groups
    total = sum(r["vol"] for g in groups for r in g)
    fv = sum(r["vol"] for r in flip)
    bv = sum(r["vol"] for r in bots)
    ov = sum(r["vol"] for r in ob)
    sv = sum(r["vol"] for r in os_)
    span = kw.get("span", 2760)
    rep = {
        "mint": kw.get("mint", "DemoMint1111111111111111111111111111111111"), "input": None, "pasted_pair": None,
        "ticker": None, "symbol": symbol, "pool": "DemoPoo11111111111111111111111111111111111",
        "pool_dex": kw.get("dex", "pumpswap"), "on_curve": False, "liquidity_usd": kw.get("liq", 42000.0),
        "holders": kw.get("holders", 812),
        "sources": {"geckoterminal": True, "dexscreener": True, "jupiter": True, "rugcheck": True},
        "trades_ok": True, "now": BASE, "elapsed_s": 0.0, "cached": False, "pools_seen": 2,
        "raw_trades": kw.get("raw", 300), "grouped_txs": kw.get("grouped", 291), "merged_legs": 6,
        "newest_ts": BASE - 60, "oldest_ts": BASE - 60 - span, "window_span_s": span,
        "short_window": span < 300,
        "wallets_total": sum(len(g) for g in groups), "excluded_accounts": 1, "excluded_volume_usd": 0.0,
        "total_volume_usd": total,
        "flippers": len(flip), "bots": len(bots), "only_bought": len(ob), "only_sold": len(os_),
        "flip_volume_usd": fv, "bot_volume_usd": bv, "only_bought_volume_usd": ov, "only_sold_volume_usd": sv,
        "flip_share": fv / total if total else None, "bot_share": bv / total if total else None,
        "two_sided_share": (fv + bv) / total if total else None,
        "only_bought_share": ov / total if total else None, "only_sold_share": sv / total if total else None,
        "median_trade_usd": kw.get("median", 85.0), "bots_small_sizes": kw.get("small", False),
        "buy_volume_usd": sum(r["buy_usd"] for g in groups for r in g),
        "sell_volume_usd": sum(r["sell_usd"] for g in groups for r in g),
        "top_flippers": sorted(flip, key=lambda r: -r["vol"])[:3],
        "top_bots": sorted(bots, key=lambda r: -r["vol"])[:3],
        "wallets": [], "verdict": verdict, "reasons": kw.get("reasons", []), "demo": True,
    }
    return rep


def demo_report(name):
    if name == "holding":
        flip = [_w("Flip1111111111111111111111111111111111111a", "flipper", 900, 700, 1, 1)]
        bots = []
        ob = [_w("Buy%02d1111111111111111111111111111111111111" % i, "only_bought", 1400 - 40 * i, 0, 1 + i % 2, 0)
              for i in range(14)]
        os_ = [_w("Sell%02d111111111111111111111111111111111111" % i, "only_sold", 0, 600 - 50 * i, 0, 1)
               for i in range(4)]
        return _rep((flip, bots, ob, os_), "holding", "DEMOHOLD", span=5400)
    if name == "mixed":
        flip = [_w("Flip%02d11111111111111111111111111111111111" % i, "flipper", 1100 - 100 * i, 950 - 90 * i, 2, 1)
                for i in range(4)]
        bots = [_w("Bot11111111111111111111111111111111111111a", "bot", 700, 650, 5, 4)]
        ob = [_w("Buy%02d1111111111111111111111111111111111111" % i, "only_bought", 1100 - 60 * i, 0, 1, 0)
              for i in range(8)]
        os_ = [_w("Sell%02d111111111111111111111111111111111111" % i, "only_sold", 0, 800 - 70 * i, 0, 1)
               for i in range(5)]
        return _rep((flip, bots, ob, os_), "mixed", "DEMOMIX", span=2760)
    if name == "flipping":
        flip = [_w("Flip%02d11111111111111111111111111111111111" % i, "flipper", 2600 - 120 * i, 2500 - 110 * i,
                   2 + i % 2, 1 + i % 2) for i in range(12)]
        bots = []
        ob = [_w("Buy%02d1111111111111111111111111111111111111" % i, "only_bought", 500 - 40 * i, 0, 1, 0)
              for i in range(4)]
        os_ = [_w("Sell%02d111111111111111111111111111111111111" % i, "only_sold", 0, 400 - 30 * i, 0, 1)
               for i in range(3)]
        return _rep((flip, bots, ob, os_), "flipping", "JOB", span=1500)
    if name == "bots":
        flip = [_w("Flip1111111111111111111111111111111111111a", "flipper", 300, 250, 1, 1)]
        bots = [_w("Bot%02d111111111111111111111111111111111111" % i, "bot", 9000 - 900 * i, 8800 - 850 * i,
                   20 - i, 18 - i) for i in range(4)]
        ob = [_w("Buy%02d1111111111111111111111111111111111111" % i, "only_bought", 200, 0, 1, 0) for i in range(3)]
        os_ = [_w("Sell1111111111111111111111111111111111111a", "only_sold", 0, 150, 0, 1)]
        return _rep((flip, bots, ob, os_), "bots", "BIRB", span=900, median=520.0, small=True)
    if name == "thin":
        r = _rep(([], [], [], []), "too_few", "DEMOTHIN", raw=4, grouped=4, span=900, reasons=["few_trades"])
        r.update({"wallets_total": 2, "flip_share": None})
        return r
    raise KeyError(name)
