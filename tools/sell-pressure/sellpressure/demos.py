"""Offline demos for Sell Pressure Check (made-up coins, no network)."""

DEMO_ORDER = ["buyers", "mixed", "dev-dump", "thin"]
DEMO_BLURB = {
    "buyers": "a made-up coin where buyers are in charge: buys are bigger than sells.",
    "mixed": "a made-up coin where selling is picking up: sells outweigh buys.",
    "dev-dump": "a made-up coin where the dev sold several times in a row.",
    "thin": "a made-up coin with only 3 recent trades, too few to judge.",
}
NOW = 1798200000  # fixed demo clock (Dec 25 2026)


def _addr(tag):
    t = tag.replace("0", "Z").replace("O", "Q").replace("I", "J").replace("l", "k")
    return ((t * 44)[:36]) + "demo"


def _w(tag):
    return _addr("w" + tag)


def _base(demo_id, symbol):
    return {
        "mint": _addr(demo_id.replace("-", "")), "input": _addr(demo_id.replace("-", "")), "symbol": symbol,
        "pool": _addr(demo_id.replace("-", "") + "pool"), "pool_dex": "pumpswap", "on_curve": False,
        "liquidity_usd": 48000.0, "holders": 1200, "jup_1h": None, "pools_seen": 2, "trades_ok": True,
        "sources": {"geckoterminal": True, "dexscreener": True, "jupiter": True, "rugcheck": True},
        "raw_trades": 0, "grouped_txs": 0, "merged_legs": 0, "quiet": False, "bots": 0, "bot_sell_share": 0.0,
        "largest_sells": [], "dev_sell_usd": 0.0, "dev_buy_usd": 0.0, "dev_sells": 0, "dev_known": True,
        "top_sell_usd": 0.0, "top_sellers": 0, "top_seller_list": [], "ladders": [], "one_wallet": [],
        "reasons": [], "now": NOW, "elapsed_s": 0.0, "cached": False, "demo": demo_id,
        "newest_ts": NOW - 60, "oldest_ts": NOW - 5400, "window_span_s": 5340,
    }


def _s(n, buys, sells, b, s):
    return {"n": n, "buys": buys, "sells": sells, "buy_usd": b, "sell_usd": s}


def demo_report(demo_id):
    if demo_id == "buyers":
        r = _base(demo_id, "MOON")
        r.update({"verdict": "buyers", "win_name": "1h", "win_span_s": 3500, "raw_trades": 212, "grouped_txs": 210,
                  "w15": _s(48, 31, 17, 6400.0, 2900.0), "w1h": _s(180, 112, 68, 24500.0, 13800.0),
                  "wall": _s(210, 128, 82, 27900.0, 16400.0), "win": _s(180, 112, 68, 24500.0, 13800.0),
                  "bots": 3, "bot_sell_share": 0.12, "jup_1h": {"buy": 25100.0, "sell": 14200.0, "buys": 115, "sells": 70},
                  "largest_sells": [{"w": _w("a"), "usd": 1250.0, "ts": NOW - 400, "role": "wallet"},
                                    {"w": _w("b"), "usd": 980.0, "ts": NOW - 900, "role": "bot"},
                                    {"w": _w("c"), "usd": 610.0, "ts": NOW - 1500, "role": "wallet"}]})
        return r
    if demo_id == "mixed":
        r = _base(demo_id, "SLIDE")
        r.update({"verdict": "selling", "reasons": ["sells_bigger", "short_sells_bigger"], "win_name": "1h",
                  "win_span_s": 3550, "raw_trades": 190, "grouped_txs": 188,
                  "w15": _s(40, 12, 28, 1500.0, 5200.0), "w1h": _s(160, 70, 90, 9800.0, 15600.0),
                  "wall": _s(188, 84, 104, 11200.0, 17100.0), "win": _s(160, 70, 90, 9800.0, 15600.0),
                  "bots": 2, "bot_sell_share": 0.08, "top_sellers": 1, "top_sell_usd": 900.0,
                  "top_seller_list": [{"w": _w("f"), "usd": 900.0, "pct": 1.4}],
                  "jup_1h": {"buy": 10100.0, "sell": 15900.0, "buys": 72, "sells": 93},
                  "largest_sells": [{"w": _w("d"), "usd": 2100.0, "ts": NOW - 300, "role": "wallet"},
                                    {"w": _w("e"), "usd": 1400.0, "ts": NOW - 700, "role": "wallet"},
                                    {"w": _w("f"), "usd": 900.0, "ts": NOW - 1200, "role": "top holder"}]})
        return r
    if demo_id == "dev-dump":
        r = _base(demo_id, "DUMPY")
        dev = _w("dev")
        r.update({"verdict": "dumping", "reasons": ["dev", "ladder"], "win_name": "1h", "win_span_s": 3400,
                  "raw_trades": 140, "grouped_txs": 140, "liquidity_usd": 21000.0,
                  "w15": _s(30, 9, 21, 900.0, 6100.0), "w1h": _s(120, 52, 68, 5200.0, 12400.0),
                  "wall": _s(140, 62, 78, 6400.0, 13900.0), "win": _s(120, 52, 68, 5200.0, 12400.0),
                  "dev_sell_usd": 4300.0, "dev_buy_usd": 0.0, "dev_sells": 5, "bots": 1, "bot_sell_share": 0.05,
                  "ladders": [{"w": dev, "run": 5, "usd": 4300.0, "role": "dev"}],
                  "jup_1h": {"buy": 5400.0, "sell": 12600.0, "buys": 53, "sells": 69},
                  "largest_sells": [{"w": dev, "usd": 1500.0, "ts": NOW - 200, "role": "dev"},
                                    {"w": dev, "usd": 1100.0, "ts": NOW - 260, "role": "dev"},
                                    {"w": _w("g"), "usd": 700.0, "ts": NOW - 800, "role": "wallet"}]})
        return r
    r = _base("thin", "QUIET")
    r.update({"verdict": "too_few", "reasons": ["few_trades"], "win_name": "window", "win_span_s": 1200,
              "raw_trades": 3, "grouped_txs": 3, "liquidity_usd": 3500.0, "holders": 40,
              "w15": _s(2, 1, 1, 20.0, 15.0), "w1h": _s(3, 2, 1, 60.0, 15.0),
              "wall": _s(3, 2, 1, 60.0, 15.0), "win": _s(3, 2, 1, 60.0, 15.0),
              "largest_sells": [{"w": _w("h"), "usd": 15.0, "ts": NOW - 500, "role": "wallet"}]})
    return r
