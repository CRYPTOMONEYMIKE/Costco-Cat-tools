"""Offline demos for Same-Dev Bag Check (made-up data, no network)."""
from .scan import coin_status, verdict_for_token

DEMO_ORDER = ["serialrug", "clean", "fresh", "wallet"]

DEMO_BLURB = {
    "serialrug": "a made-up coin whose dev launched 23 other coins, most of them dead or rugged.",
    "clean": "a made-up coin whose dev launched 2 other coins that are still alive.",
    "fresh": "a made-up coin from a brand-new dev with no other coins.",
    "wallet": "a made-up wallet whose bags are grouped by the dev who made each coin.",
}


def _coin(mint, symbol, mcap, liq, created, dev=None, rugged=False):
    c = {"mint": mint, "symbol": symbol, "name": symbol, "mcap": mcap, "liquidity": liq, "rugged": rugged,
         "createdAt": created, "dev": dev}
    c["status"] = coin_status(c)
    return c


def _mint(tag):
    # Made-up, clearly fake demo mints (valid base58 shape, not real coins).
    body = (tag.replace("0", "Z") * 44)[:40]
    return body + "demo"


SERIAL_DEV = "DeV5eria1RugDemo111111111111111111111111111"
CLEAN_DEV = "DeVC1eanDemo1111111111111111111111111111111"
FRESH_DEV = "DeVFreshDemo111111111111111111111111111111"
FUNDER = "Fund3rDemo111111111111111111111111111111111"


def demo_report(demo_id):
    if demo_id == "serialrug":
        rows = [
            ("MOONCAT", 2100, 40), ("ROCKETDOG", 900, 0), ("SAFEPEPE", 3400, 120), ("LAMBO", 1500, 10),
            ("GIGACHAD", 48000, 9000), ("BABYDOGE", 800, 0), ("ELONMARS", 1200, 30), ("PUMPKING", 2600, 300),
            ("SOLCAT", 6100, 700), ("WIFHAT", 950, 0), ("BONKJR", 1800, 20), ("TURBO", 3100, 60),
        ]
        others = []
        for i, (sym, mc, liq) in enumerate(rows):
            others.append(_coin(_mint("S%d" % (i % 10)), sym, mc, liq, "2026-12-%02dT10:00:00Z" % (24 - i),
                                SERIAL_DEV))
        token = _coin(_mint("T1"), "NEXTGEM", 42000, 8500, "2026-12-25T18:00:00Z", SERIAL_DEV)
        icon, level, verdict = verdict_for_token(others, 24, False, [])
        return {"kind": "token", "mint": token["mint"], "token": token, "creator": SERIAL_DEV, "creator_found": True,
                "sources_ok": True, "creator_list_available": True, "others": others, "dev_mints": 24,
                "dev_migrations": 1, "history_flag": False, "launchpad": "Pump.Fun", "creator_pct": 0.0,
                "funding": {"funder": FUNDER, "lamports": 1_500_000_000, "complete": True, "checked": True, "note": ""},
                "funder_coins": [], "icon": icon, "level": level, "verdict": verdict, "demo": "serialrug"}
    if demo_id == "clean":
        others = [
            _coin(_mint("C1"), "GOODDOG", 850000, 120000, "2026-11-02T10:00:00Z", CLEAN_DEV),
            _coin(_mint("C2"), "NICECAT", 210000, 45000, "2026-10-14T10:00:00Z", CLEAN_DEV),
        ]
        token = _coin(_mint("C3"), "HONEST", 1400000, 230000, "2026-12-20T10:00:00Z", CLEAN_DEV)
        icon, level, verdict = verdict_for_token(others, 3, False, [])
        return {"kind": "token", "mint": token["mint"], "token": token, "creator": CLEAN_DEV, "creator_found": True,
                "sources_ok": True, "creator_list_available": True, "others": others, "dev_mints": 3,
                "dev_migrations": 2, "history_flag": False, "launchpad": "Pump.Fun", "creator_pct": 1.2,
                "funding": {"funder": None, "lamports": 0, "complete": False, "checked": True,
                            "note": "creator has more than 3000 transactions, so its very first funding is not visible"},
                "funder_coins": [], "icon": icon, "level": level, "verdict": verdict, "demo": "clean"}
    if demo_id == "fresh":
        token = _coin(_mint("F1"), "FIRSTTRY", 18000, 5200, "2026-12-25T17:30:00Z", FRESH_DEV)
        icon, level, verdict = verdict_for_token([], 1, False, [])
        return {"kind": "token", "mint": token["mint"], "token": token, "creator": FRESH_DEV, "creator_found": True,
                "sources_ok": True, "creator_list_available": True, "others": [], "dev_mints": 1,
                "dev_migrations": 0, "history_flag": False, "launchpad": "Pump.Fun", "creator_pct": 4.5,
                "funding": {"funder": FUNDER, "lamports": 250_000_000, "complete": True, "checked": True, "note": ""},
                "funder_coins": [], "icon": icon, "level": level, "verdict": verdict, "demo": "fresh"}
    if demo_id == "wallet":
        from .scan import analyze_wallet  # noqa: F401  (kept for parity of shape; demo builds the shape directly)
        a = _coin(_mint("W1"), "ALPHA", 30000, 6000, None, SERIAL_DEV)
        b = _coin(_mint("W2"), "BETA", 1500, 20, None, SERIAL_DEV)
        c = _coin(_mint("W3"), "GAMMA", 900, 0, None, SERIAL_DEV)
        d = _coin(_mint("W4"), "DELTA", 500000, 80000, None, CLEAN_DEV)
        e = _coin(_mint("W5"), "EPSILON", 120000, 30000, None, FRESH_DEV)
        shared = [(SERIAL_DEV, [a, b, c])]
        return {"kind": "wallet", "wallet": "Wa11etDemo111111111111111111111111111111111", "held": 5, "checked": 5,
                "coins": [a, b, c, d, e], "shared": shared, "singles": [(CLEAN_DEV, [d]), (FRESH_DEV, [e])],
                "unknown": [], "icon": "\U0001F6A9", "level": "high",
                "verdict": "1 dev made more than one coin in this wallet. When several bags come from the same dev, "
                           "one person can dump them together, so the wallet is less spread out than it looks.",
                "demo": "wallet"}
    raise KeyError(demo_id)
