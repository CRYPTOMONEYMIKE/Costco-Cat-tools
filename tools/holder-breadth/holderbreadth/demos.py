"""Offline demo reports for Holder Breadth Check (made-up data, no network lookup)."""
import time

DEMO_ORDER = ["spread", "topheavy", "dust", "disagree"]
DEMO_BLURB = {
    "spread": "lots of holders and the supply is spread out (real crowd)",
    "topheavy": "a few wallets hold most of the supply",
    "dust": "many holders, but most hold almost nothing (holder count looks padded)",
    "disagree": "the holder-count sources disagree, so the range is shown",
}
MINT = "DemoCoinMint1111111111111111111111111111111"
POOL = "DemoPoolVault11111111111111111111111111111"


def _holder(i, pct, usd, label=None, excluded=False, exchange=False):
    price = 0.001
    return {"address": "DemoAcct%02d" % i + "A1b2C3d4E5f6G7h8J9k" + "XYZ%02d" % (i * 7 % 100),
            "owner": "DemoWall%02d" % i + "Q9w8E7r6T5y4U3i2O1p" + "KLM%02d" % (i * 13 % 100), "pct": pct,
            "ui_amount": usd / price, "label": label, "excluded": excluded, "exchange": exchange, "insider": False}


def _top(pcts, usds, pool_pct=None):
    out = []
    i = 1
    if pool_pct is not None:
        out.append({"address": POOL, "owner": POOL, "pct": pool_pct, "ui_amount": pool_pct * 1e7,
                    "label": {"name": "Pump Fun AMM", "type": "AMM"}, "excluded": True, "exchange": False,
                    "insider": False})
    for p, u in zip(pcts, usds, strict=True):
        out.append(_holder(i, p, u))
        i += 1
    return out


def demo_report(demo_id):
    from . import scan
    now = time.time()
    base = {"mint": MINT, "input": MINT, "pasted_pair": None, "ticker": None, "program": "spl",
            "name": "Demo Coin", "symbol": "DEMO", "price": 0.001, "price_src": "DexScreener", "supply": 1e9,
            "dist_updated": None, "organic": 55.0, "organic_label": "medium", "cached": False, "demo": True,
            "sources": {"rugcheck": True, "jupiter": True, "geckoterminal": True, "dexscreener": True}}
    if demo_id == "spread":
        base.update({"counts": {"GeckoTerminal": 12400, "Jupiter": 12450, "RugCheck": 30110},
                     "dist": {"top_10": 21.5, "11_20": 8.9, "21_40": 11.2, "rest": 58.4},
                     "top": _top([3.1, 2.8, 2.5, 2.2, 2.0, 1.9, 1.7, 1.6, 1.5, 1.4, 1.3, 1.2, 1.1, 1.0, 1.0,
                                  0.9, 0.9, 0.8],
                                 [31000, 28000, 25000, 22000, 20000, 19000, 17000, 16000, 15000, 14000, 13000,
                                  12000, 11000, 10000, 10000, 9000, 9000, 8000], pool_pct=6.0),
                     "mcap": 10_000_000.0, "created": [now - 40 * 86400]})
    elif demo_id == "topheavy":
        base.update({"counts": {"GeckoTerminal": 1850, "Jupiter": 1842, "RugCheck": 6400},
                     "dist": {"top_10": 63.0, "11_20": 9.5, "21_40": 10.5, "rest": 17.0},
                     "top": _top([14.0, 9.5, 8.0, 6.5, 5.5, 4.8, 4.2, 3.9, 3.5, 3.1, 2.6, 2.2, 1.9, 1.7, 1.5,
                                  1.3, 1.1, 1.0, 0.9],
                                 [70000, 47500, 40000, 32500, 27500, 24000, 21000, 19500, 17500, 15500, 13000,
                                  11000, 9500, 8500, 7500, 6500, 5500, 5000, 4500], pool_pct=8.0),
                     "mcap": 500_000.0, "created": [now - 6 * 86400]})
    elif demo_id == "dust":
        base.update({"counts": {"GeckoTerminal": 9800, "Jupiter": 9750, "RugCheck": 41000},
                     "dist": {"top_10": 88.0, "11_20": 6.0, "21_40": 4.0, "rest": 2.0},
                     "top": _top([22.0, 15.0, 12.0, 9.0, 7.5, 6.0, 5.0, 4.5, 3.8, 3.2, 0.4, 0.3, 0.2, 0.1,
                                  0.05, 0.02, 0.01, 0.01, 0.005],
                                 [4400, 3000, 2400, 1800, 1500, 1200, 1000, 900, 760, 640, 80, 60, 40, 20,
                                  3.0, 1.2, 0.6, 0.4, 0.2], pool_pct=3.0),
                     "mcap": 20_000.0, "created": [now - 9 * 86400]})
    elif demo_id == "disagree":
        base.update({"counts": {"GeckoTerminal": 900, "Jupiter": 3100, "RugCheck": 5200},
                     "dist": {"top_10": 44.0, "11_20": 12.0, "21_40": 14.0, "rest": 30.0},
                     "top": _top([7.0, 6.0, 5.2, 4.6, 4.1, 3.8, 3.5, 3.2, 3.0, 2.8, 2.5, 2.2, 2.0, 1.8, 1.6,
                                  1.4, 1.2, 1.1, 1.0],
                                 [7000, 6000, 5200, 4600, 4100, 3800, 3500, 3200, 3000, 2800, 2500, 2200,
                                  2000, 1800, 1600, 1400, 1200, 1100, 1000], pool_pct=5.0),
                     "mcap": 100_000.0, "created": [now - 3 * 86400]})
    else:
        raise KeyError(demo_id)
    scan.decide(base)
    return base
