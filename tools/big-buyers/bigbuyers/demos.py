"""Offline demos for Big Buyers Check (made-up data, no network lookup)."""

DEMO_ORDER = ("many", "some", "few", "thin")
DEMO_BLURB = {
    "many": "recent buys came from lots of different wallets",
    "some": "a few wallets made a large share of the recent buys",
    "few": "the buy count looks big, but a few wallets made most of the buys (YANG-style)",
    "thin": "too few trades to tell",
}
BASE = 1798300000.0


def _b(w, buy, nb, sells=0, sell=0.0, **kw):
    return {"w": w, "buy_usd": buy, "buys": nb, "sells": sells, "sell_usd": sell,
            "avg_buy_usd": buy / nb if nb else 0.0, "repeat": nb >= 5, "dev": kw.get("dev", False),
            "top_holder_now": kw.get("top", False)}


def _rep(rows, verdict, symbol, buys, buyers, buy_usd, **kw):
    span = kw.get("span", 2760)
    top1 = rows[0]["buy_usd"] / buy_usd if rows and buy_usd else None
    top3 = sum(r["buy_usd"] for r in rows[:3]) / buy_usd if rows and buy_usd else None
    rep = {
        "mint": "DemoMint1111111111111111111111111111111111", "input": None, "pasted_pair": None,
        "ticker": None, "symbol": symbol, "pool": "DemoPoo11111111111111111111111111111111111",
        "pool_dex": "pumpswap", "on_curve": False, "liquidity_usd": kw.get("liq", 42000.0),
        "holders": kw.get("holders", 812),
        "sources": {"geckoterminal": True, "dexscreener": True, "jupiter": True, "rugcheck": True},
        "trades_ok": True, "now": BASE, "elapsed_s": 0.0, "cached": False, "pools_seen": 2,
        "raw_trades": kw.get("raw", 300), "grouped_txs": kw.get("grouped", 292), "merged_legs": 5,
        "newest_ts": BASE - 60, "oldest_ts": BASE - 60 - span, "window_span_s": span,
        "excluded_accounts": 1, "excluded_buy_usd": 0.0,
        "buys": buys, "sells": kw.get("sells", 90), "buying_wallets": buyers, "buy_volume_usd": buy_usd,
        "top1_share": top1, "top3_share": top3, "buys_per_buyer": buys / buyers if buyers else None,
        "repeat_buyers": kw.get("repeat", sum(1 for r in rows if r["repeat"])),
        "one_buy_buyers": kw.get("one_buy", 0), "median_buy_usd": kw.get("median", 60.0),
        "buyers_list": rows[:5], "basis": "trades",
        "gecko_h1": kw.get("h1"), "gecko_h6": kw.get("h6"), "jup_1h": kw.get("jup"),
        "verdict": verdict, "reasons": kw.get("reasons", []), "demo": True,
    }
    return rep


def _g(buys, buyers, sells, sellers):
    return {"buys": buys, "buyers": buyers, "sells": sells, "sellers": sellers,
            "buys_per_buyer": buys / buyers if buyers else None}


def demo_report(name):
    if name == "many":
        rows = [_b("Buy%02d1111111111111111111111111111111111111" % i, 1500 - 60 * i, 1 + i % 2) for i in range(5)]
        return _rep(rows, "many", "DEMOMANY", 150, 104, 48000.0, one_buy=81, sells=110,
                    h1=_g(96, 71, 60, 44), h6=_g(520, 330, 410, 260),
                    jup={"buys": 101.0, "traders": 120.0, "organic_buyers": 64.0, "buy_volume": 31000.0})
    if name == "some":
        rows = [_b("Big%02d1111111111111111111111111111111111111" % i, 6200 - 700 * i, 4 + i) for i in range(3)]
        rows += [_b("Buy%02d1111111111111111111111111111111111111" % i, 900 - 50 * i, 1 + i % 3) for i in range(2)]
        return _rep(rows, "some", "DEMOSOME", 118, 46, 38000.0, one_buy=27, sells=95,
                    h1=_g(80, 38, 66, 40), h6=_g(430, 190, 380, 170),
                    jup={"buys": 84.0, "traders": 70.0, "organic_buyers": 25.0, "buy_volume": 21000.0})
    if name == "few":
        rows = [_b("Big011111111111111111111111111111111111111", 21000, 140),
                _b("Big021111111111111111111111111111111111111", 12500, 96),
                _b("Big031111111111111111111111111111111111111", 7400, 61),
                _b("Buy011111111111111111111111111111111111111", 1500, 3),
                _b("Buy021111111111111111111111111111111111111", 900, 2)]
        return _rep(rows, "few", "YANG", 296, 21, 52000.0, one_buy=9, sells=140, median=35.0,
                    h1=_g(4224, 21, 3900, 30), h6=_g(15000, 60, 14000, 70),
                    jup={"buys": 4224.0, "traders": 40.0, "organic_buyers": 6.0, "buy_volume": 90000.0})
    if name == "thin":
        r = _rep([], "too_few", "DEMOTHIN", 3, 2, 120.0, raw=5, grouped=5, span=900, reasons=["few_buys"])
        r.update({"top1_share": None, "top3_share": None, "buys_per_buyer": None})
        return r
    raise KeyError(name)
