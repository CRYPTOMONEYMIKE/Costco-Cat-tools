"""Offline demos for Liquidity Drain Watch (made-up coins and pools, no network)."""
from . import scan

DEMO_ORDER = ["steady", "price-drop", "pulled", "dead-pool"]
DEMO_BLURB = {
    "steady": "a made-up coin whose pool has about the same SOL as before, with normal buys and sells.",
    "price-drop": "a made-up coin whose liquidity fell because people sold (SOL left the pool, tokens came in). Nobody pulled it.",
    "pulled": "a made-up coin where someone removed almost all the liquidity from the pool.",
    "dead-pool": "a made-up coin whose pool is almost empty after heavy selling.",
}
NOW = 1798200000  # fixed demo clock (Dec 25 2026)
SOL_USD = 125.0


def _addr(tag):
    # Made-up demo addresses (valid base58 shape, not real coins).
    t = tag.replace("0", "Z").replace("O", "Q").replace("I", "J").replace("l", "k")
    return ((t * 44)[:36]) + "demo"


def _ev(i, kind, qb, qa, bb, ba, names, signer="trader"):
    return {"sig": "demo%d" % i, "time": NOW - 3600 + i * 60, "slot": 1000 + i, "kind": kind,
            "db": ba - bb, "dq": qa - qb, "base_before": bb, "base_after": ba, "quote_before": qb, "quote_after": qa,
            "names": names, "signer": _addr(signer), "migrate": False}


def _market(tag, dex="PumpSwap", locked=100.0):
    return {"pool": _addr(tag + "pool"), "market_type": "pump_fun_amm", "dex": dex,
            "base_vault": _addr(tag + "bv"), "quote_vault": _addr(tag + "qv"), "quote_mint": scan.WSOL,
            "lp_locked_pct": locked, "usd": 0}


def _build(demo_id, market, events, base_now, quote_now, jup, symbol):
    rep = scan.judge(market, base_now, quote_now, events, jup, SOL_USD, True)
    times = [e["time"] for e in events]
    rep.update({
        "mint": _addr(demo_id.replace("-", "")), "input": _addr(demo_id.replace("-", "")), "symbol": symbol,
        "market": market, "base_now": base_now, "quote_now": quote_now, "events": events, "unreadable": 0,
        "txs_read": len(events), "signatures_seen": len(events), "pool_list_span_s": None,
        "window_start": min(times), "window_end": max(times), "partial": False, "other_pools": 0,
        "lp_locked_pct": market.get("lp_locked_pct"), "dex_liquidity_usd": None, "price_change_dex": {},
        "sol_usd": SOL_USD, "elapsed_s": 0.0, "sources": {"dexscreener": True, "jupiter": True, "rugcheck": True},
        "demo": demo_id,
    })
    return rep


def demo_report(demo_id):
    if demo_id == "steady":
        ev = [_ev(0, "buy", 120.0, 121.5, 50_000_000, 49_380_000, ["Buy"]),
              _ev(1, "sell", 121.5, 120.6, 49_380_000, 49_750_000, ["Sell"]),
              _ev(2, "buy", 120.6, 122.0, 49_750_000, 49_180_000, ["Buy"]),
              _ev(3, "sell", 122.0, 121.1, 49_180_000, 49_545_000, ["Sell"]),
              _ev(4, "fee", 121.1, 121.0, 49_545_000, 49_545_000, ["SweepProtocolFee", "SweepCreatorFee"])]
        jup = {"stats1h": {"liquidityChange": 0.8, "priceChange": 1.2},
               "stats6h": {"liquidityChange": -3.1, "priceChange": -2.0},
               "stats24h": {"liquidityChange": 4.5, "priceChange": 6.0}}
        return _build(demo_id, _market("steady"), ev, 49_545_000, 121.0, jup, "STEADY")
    if demo_id == "price-drop":
        ev = [_ev(0, "sell", 80.0, 74.0, 60_000_000, 64_860_000, ["Sell"]),
              _ev(1, "sell", 74.0, 68.5, 64_860_000, 70_070_000, ["SellV2"]),
              _ev(2, "buy", 68.5, 70.0, 70_070_000, 68_570_000, ["Buy"]),
              _ev(3, "sell", 70.0, 61.0, 68_570_000, 78_690_000, ["Sell"]),
              _ev(4, "sell", 61.0, 52.0, 78_690_000, 92_300_000, ["SellV2"]),
              _ev(5, "buy", 52.0, 53.5, 92_300_000, 89_710_000, ["BuyExactQuoteInV2", "WithdrawV2"])]
        jup = {"stats1h": {"liquidityChange": -33.1, "priceChange": -55.0},
               "stats6h": {"liquidityChange": -41.0, "priceChange": -62.0},
               "stats24h": {"liquidityChange": -38.0, "priceChange": -60.0}}
        return _build(demo_id, _market("drop"), ev, 89_710_000, 53.5, jup, "DIPPY")
    if demo_id == "pulled":
        ev = [_ev(0, "add", 0.0, 85.0, 0.0, 200_000_000, ["MigrateV2"]),
              _ev(1, "buy", 85.0, 90.0, 200_000_000, 188_900_000, ["Buy"]),
              _ev(2, "sell", 90.0, 88.0, 188_900_000, 193_200_000, ["Sell"]),
              _ev(3, "remove", 88.0, 1.2, 193_200_000, 2_630_000, ["Withdraw"], "dev"),
              _ev(4, "sell", 1.2, 0.9, 2_630_000, 3_500_000, ["Sell"])]
        ev[0]["migrate"] = True
        jup = {"stats1h": {"liquidityChange": -98.9, "priceChange": -20.0},
               "stats6h": {"liquidityChange": -98.9, "priceChange": -20.0},
               "stats24h": {"liquidityChange": -98.9, "priceChange": -20.0}}
        return _build(demo_id, _market("pull", locked=0.0), ev, 3_500_000, 0.9, jup, "RUGGO")
    ev = [_ev(0, "sell", 6.0, 3.1, 300_000_000, 580_000_000, ["Sell"]),
          _ev(1, "sell", 3.1, 1.2, 580_000_000, 1_500_000_000, ["SellV2"]),
          _ev(2, "sell", 1.2, 0.3, 1_500_000_000, 6_000_000_000, ["Sell"]),
          _ev(3, "sell", 0.3, 0.04, 6_000_000_000, 45_000_000_000, ["Sell"])]
    jup = {"stats1h": {"liquidityChange": -99.3, "priceChange": -99.9},
           "stats6h": {"liquidityChange": -99.3, "priceChange": -99.9},
           "stats24h": {"liquidityChange": -99.3, "priceChange": -99.9}}
    return _build("dead-pool", _market("dead"), ev, 45_000_000_000, 0.04, jup, "GHOST")
