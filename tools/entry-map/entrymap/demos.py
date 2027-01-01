"""Offline demos for the Holder Entry Map (made-up coins and holders, no network)."""
from . import scan

DEMO_ORDER = ["sniperheavy", "organic", "underwater"]
DEMO_BLURB = {
    "sniperheavy": "a made-up coin where most big holders bought in the first hour and are sitting on big profit.",
    "organic": "a made-up coin where the big holders got in at different times, with mixed profit and loss.",
    "underwater": "a made-up coin where most big holders bought higher than today's price.",
}
NOW = 1798200000.0          # fixed demo clock (Dec 25 2026)
SOL_USD = 120.0


def _addr(tag):
    # Made-up demo addresses (valid base58 shape, not real wallets).
    t = tag.replace("0", "Z").replace("O", "Q").replace("I", "J").replace("l", "k")
    return ((t * 44)[:38]) + "demo"


def _h(tag, pct, bucket, hours_after, how, entry_price, price_now, insider=False):
    pnl, mult = scan.pnl_state(entry_price, price_now)
    return {"address": _addr(tag + "T"), "owner": _addr(tag), "pct": pct, "insider": insider, "bucket": bucket,
            "entry_time": None, "hours_after": hours_after, "reached_start": True, "how": how,
            "entry_price_sol": entry_price, "pnl": pnl, "multiple": mult, "note": ""}


def demo_report(demo_id):
    if demo_id == "sniperheavy":
        price = 0.0000040
        launch = NOW - 3 * 86400
        hs = [_h("SnA", 6.2, "launch", 0.1, "buy", 0.0000002, price, True),
              _h("SnB", 4.8, "launch", 0.2, "buy", 0.0000003, price, True),
              _h("SnC", 3.9, "launch", 0.4, "transfer", None, price),
              _h("SnD", 3.1, "early", 5, "buy", 0.0000009, price),
              _h("SnE", 2.2, "mid", 30, "buy", 0.0000025, price),
              _h("SnF", 1.6, "late", 66, "buy", 0.0000042, price)]
        skipped = [{"address": _addr("PoolT"), "owner": _addr("Pool"), "pct": 14.0, "skip": "Pump Fun AMM"},
                   {"address": _addr("DevT"), "owner": _addr("Dev"), "pct": 2.0, "skip": "dev wallet"}]
        sym, mc, liq = "SNIPECAT", 400000.0, 60000.0
    elif demo_id == "organic":
        price = 0.0000015
        launch = NOW - 40 * 86400
        hs = [_h("OrA", 3.4, "early", 6, "buy", 0.0000006, price),
              _h("OrB", 2.9, "mid", 24 * 9, "buy", 0.0000012, price),
              _h("OrC", 2.5, "mid", 24 * 15, "buy", 0.0000019, price),
              _h("OrD", 2.1, "mid", 24 * 22, "transfer", None, price),
              _h("OrE", 1.8, "late", 24 * 36, "buy", 0.0000014, price),
              _h("OrF", 1.5, "late", 24 * 38, "buy", 0.0000016, price),
              _h("OrG", 1.2, "launch", 0.5, "buy", 0.0000003, price)]
        skipped = [{"address": _addr("PoolT"), "owner": _addr("Pool"), "pct": 9.5, "skip": "Raydium Pool"}]
        sym, mc, liq = "SLOWCAT", 1500000.0, 180000.0
    elif demo_id == "underwater":
        price = 0.0000004
        launch = NOW - 12 * 86400
        hs = [_h("UnA", 4.1, "mid", 24 * 2, "buy", 0.0000018, price),
              _h("UnB", 3.3, "mid", 24 * 3, "buy", 0.0000021, price),
              _h("UnC", 2.7, "late", 24 * 9, "buy", 0.0000009, price),
              _h("UnD", 2.0, "late", 24 * 10, "buy", 0.0000007, price),
              _h("UnE", 1.4, "early", 10, "buy", 0.0000003, price),
              _h("UnF", 1.1, "unknown", None, "busy", None, price)]
        hs[-1]["reached_start"] = False
        hs[-1]["note"] = "very busy account; first transaction not reached"
        skipped = [{"address": _addr("PoolT"), "owner": _addr("Pool"), "pct": 11.0, "skip": "Meteora DAMM v2 Pool"},
                   {"address": _addr("LockT"), "owner": _addr("Lock"), "pct": 5.0, "skip": "Streamflow Vault"}]
        sym, mc, liq = "DIPCAT", 40000.0, 9000.0
    else:
        raise KeyError(demo_id)
    for h in hs:
        if h["hours_after"] is not None:
            h["entry_time"] = launch + h["hours_after"] * 3600
    rep = {"mint": _addr("Mint" + demo_id[:3]), "symbol": sym, "launch": launch, "now": NOW, "price_sol": price,
           "price_usd": price * SOL_USD, "sol_usd": SOL_USD, "liquidity_usd": liq, "market_cap": mc,
           "holders": hs, "skipped": skipped, "top_listed": len(hs) + len(skipped), "wallet_holders": len(hs),
           "source": "demo", "creator": _addr("Dev"), "total_holders": 1200, "rugcheck_ok": True, "dex_ok": True,
           "pages": 0, "supply": None, "demo": demo_id}
    icon, level, verdict = scan.verdict_for(rep)
    rep.update({"icon": icon, "level": level, "verdict": verdict})
    return rep
