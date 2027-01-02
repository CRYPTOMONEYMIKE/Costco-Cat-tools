"""Offline demos for Sold-and-Gone Check (made-up data, no network lookup)."""
import time

DEMO_ORDER = ("still-hold", "some-left", "all-left", "bots", "thin")
DEMO_BLURB = {
    "still-hold": "the biggest recent sellers still hold most of their coins",
    "some-left": "some of the biggest recent sellers now hold nothing",
    "all-left": "most of the biggest recent sellers sold everything and left (JESUS-style)",
    "bots": "the biggest recent sellers are traders / bots that buy and sell over and over",
    "thin": "too few trades to tell",
}
BASE = 1798300000.0


def _seller(w, status, sold_usd, bought_usd, sold_amt, bought_amt, balance, sells, buys, **kw):
    d = {"w": w, "status": status, "balance": balance, "note": kw.get("note"), "bot": status == "bot",
         "sold_usd": sold_usd, "bought_usd": bought_usd, "net_usd": sold_usd - bought_usd,
         "sold_amt": sold_amt, "bought_amt": bought_amt, "sells": sells, "buys": buys,
         "got_earlier": bought_amt <= 0.01 * sold_amt, "dev": kw.get("dev", False),
         "top_holder_now": kw.get("top", False), "last_sell": BASE - kw.get("ago", 600),
         "supply_sold_pct": sold_amt / 1e9 * 100.0,
         "balance_pct_supply": (balance / 1e9 * 100.0) if balance is not None else None}
    return d


def _rep(sellers, verdict, symbol, **kw):
    counted = [r for r in sellers if r["status"] in ("left", "sold_part")]
    left = [r for r in counted if r["status"] == "left"]
    rep = {
        "mint": kw.get("mint", "DemoMint1111111111111111111111111111111111"), "input": None, "pasted_pair": None,
        "ticker": None, "symbol": symbol, "pool": "DemoPoo11111111111111111111111111111111111",
        "pool_dex": kw.get("dex", "pumpswap"), "on_curve": False, "liquidity_usd": kw.get("liq", 42000.0),
        "supply": 1e9, "holders": kw.get("holders", 812), "sources": {"geckoterminal": True, "dexscreener": True,
                                                                     "jupiter": True, "rugcheck": True},
        "trades_ok": True, "now": BASE, "elapsed_s": 0.0, "cached": False, "pools_seen": 2,
        "raw_trades": kw.get("raw", 300), "grouped_txs": kw.get("grouped", 287), "merged_legs": 9,
        "newest_ts": BASE - 120, "oldest_ts": BASE - kw.get("span", 5400), "window_span_s": kw.get("span", 5400),
        "net_sellers_total": kw.get("total", 23), "sellers": sellers, "counted": len(counted), "left": len(left),
        "bots": sum(1 for r in sellers if r["status"] == "bot"),
        "not_found": sum(1 for r in sellers if r["status"] == "not_found"),
        "left_supply_pct": sum(r["sold_amt"] for r in left) / 1e9 * 100.0,
        "left_sold_usd": sum(r["sold_usd"] for r in left),
        "got_earlier": sum(1 for r in left if r["got_earlier"]),
        "dev_in_sellers": any(r["dev"] for r in sellers),
        "biggest_is_top_holder": sellers[0]["top_holder_now"] if sellers else False,
        "verdict": verdict, "reasons": kw.get("reasons", []), "demo": True,
    }
    return rep


def demo_report(name):
    if name == "still-hold":
        s = [
            _seller("Hold1111111111111111111111111111111111111a", "sold_part", 5200, 900, 41e6, 7e6, 36e6, 2, 1),
            _seller("Hold2222222222222222222222222222222222222b", "sold_part", 3100, 0, 25e6, 0, 18e6, 1, 0, top=True),
            _seller("Hold3333333333333333333333333333333333333c", "sold_part", 2400, 400, 19e6, 3e6, 12e6, 3, 1),
            _seller("Hold4444444444444444444444444444444444444d", "sold_part", 1800, 0, 14e6, 0, 9e6, 1, 0),
        ]
        return _rep(s, "still_hold", "DEMOHOLD")
    if name == "some-left":
        s = [
            _seller("Some1111111111111111111111111111111111111a", "left", 6100, 0, 48e6, 0, 0.0, 2, 0,
                    note="token account closed"),
            _seller("Some2222222222222222222222222222222222222b", "sold_part", 4300, 300, 33e6, 2e6, 21e6, 2, 1,
                    top=True),
            _seller("Some3333333333333333333333333333333333333c", "left", 2900, 1200, 22e6, 9e6, 0.0, 1, 1,
                    note="token account closed"),
            _seller("Some4444444444444444444444444444444444444d", "sold_part", 2100, 0, 16e6, 0, 11e6, 1, 0),
            _seller("Some5555555555555555555555555555555555555e", "sold_part", 1500, 200, 12e6, 1e6, 8e6, 2, 1),
        ]
        return _rep(s, "some_left", "DEMOSOME")
    if name == "all-left":
        s = [
            _seller("Left1111111111111111111111111111111111111a", "left", 9800, 0, 62e6, 0, 0.0, 3, 0,
                    note="token account closed", dev=True),
            _seller("Left2222222222222222222222222222222222222b", "left", 7400, 300, 47e6, 2e6, 0.0, 2, 1,
                    note="token account closed"),
            _seller("Left3333333333333333333333333333333333333c", "left", 5100, 0, 33e6, 0, 120.0, 1, 0,
                    note="account open but empty"),
            _seller("Left4444444444444444444444444444444444444d", "left", 3600, 800, 23e6, 5e6, 0.0, 2, 1,
                    note="token account closed"),
            _seller("Left5555555555555555555555555555555555555e", "sold_part", 2200, 100, 14e6, 1e6, 9e6, 1, 1,
                    top=True),
            _seller("Left6666666666666666666666666666666666666f", "bot", 9000, 8600, 58e6, 55e6, 1e6, 14, 12),
        ]
        return _rep(s, "all_left", "JESUS")
    if name == "bots":
        s = [
            _seller("Bots1111111111111111111111111111111111111a", "bot", 12000, 11200, 80e6, 75e6, 2e6, 21, 19),
            _seller("Bots2222222222222222222222222222222222222b", "bot", 8000, 6900, 52e6, 45e6, 0.0, 12, 9),
            _seller("Bots3333333333333333333333333333333333333c", "bot", 5000, 4700, 31e6, 29e6, 1e6, 8, 8),
        ]
        return _rep(s, "bots", "DEMOBots", reasons=["all_bots"])
    if name == "thin":
        r = _rep([], "too_few", "DEMOTHIN", raw=4, grouped=4, reasons=["few_trades"], span=900)
        r["net_sellers_total"] = 1
        return r
    raise KeyError(name)


def _unused():
    return time.time()
