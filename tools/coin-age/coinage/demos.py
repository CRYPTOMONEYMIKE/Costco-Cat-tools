"""Offline demos for Coin Age Check (made-up data, no network lookup)."""

DEMO_ORDER = ("minutes", "hours", "days", "old", "graduated", "no-date")
DEMO_BLURB = {
    "minutes": "a brand-new coin, under 1 hour old, still on its launchpad curve",
    "hours": "a new coin, a few hours old",
    "days": "a recent coin, a few days old",
    "old": "an older coin whose Jupiter listing date is later than its first pool (BONK-style)",
    "graduated": "a launchpad coin that graduated and moved to a new main pool",
    "no-date": "no creation date or pool date found, so it could not check",
}
BASE = 1798300000.0
M = 60.0
H = 3600.0
D = 86400.0


def _rep(symbol, created_ago, **kw):
    created = None if created_ago is None else BASE - created_ago
    rep = {
        "mint": kw.get("mint", "DemoMint1111111111111111111111111111111111"), "input": None, "pasted_pair": None,
        "ticker": None, "symbol": symbol, "name": kw.get("name", symbol),
        "created": created, "basis": kw.get("basis", "jupiter_created"),
        "age_s": created_ago,
        "jup_created": kw.get("jup_created", created), "first_pool": kw.get("first_pool", created),
        "first_pool_id": "DemoPoo11111111111111111111111111111111111",
        "gt_oldest": kw.get("gt_oldest", created), "gt_oldest_pool": "DemoPoo11111111111111111111111111111111111",
        "gt_oldest_dex": kw.get("dex", "pump-fun"),
        "dex_oldest": kw.get("dex_oldest", created), "dex_oldest_pair": "DemoPoo11111111111111111111111111111111111",
        "rug_detected": kw.get("rug", None if created is None else created + 2),
        "launchpad": kw.get("launchpad", "pump.fun"),
        "graduated": kw.get("graduated"), "graduated_pool": kw.get("graduated_pool"),
        "grad_after_s": kw.get("grad_after_s"), "grad_note": None,
        "main_pool": kw.get("main_pool", "DemoPoo11111111111111111111111111111111111"),
        "main_dex": kw.get("main_dex", kw.get("dex", "pump-fun")),
        "main_created": kw.get("main_created", created), "main_liq": kw.get("liq", 12000.0),
        "main_newer": kw.get("main_newer", False), "main_on_curve": kw.get("curve", False),
        "pools_seen": kw.get("pools_seen", 1), "checks": [], "disagree": [], "notes": kw.get("notes", []),
        "sources": kw.get("sources", {"jupiter": True, "rugcheck": True, "geckoterminal": True, "dexscreener": True}),
        "holders": kw.get("holders", 120), "verdict": "unknown",
        "now": BASE, "elapsed_s": 0.0, "cached": False, "demo": True,
    }
    if created is not None:
        if created_ago < 3600:
            rep["verdict"] = "brand_new"
        elif created_ago < 86400:
            rep["verdict"] = "new"
        elif created_ago < 30 * 86400:
            rep["verdict"] = "recent"
        else:
            rep["verdict"] = "older"
    rep["checks"] = [{"label": lab, "ts": t} for lab, t in (
        ("Jupiter createdAt", rep["jup_created"]), ("Jupiter first pool", rep["first_pool"]),
        ("GeckoTerminal oldest pool", rep["gt_oldest"]), ("DexScreener oldest pair", rep["dex_oldest"]),
        ("RugCheck first detected", rep["rug_detected"])) if t is not None]
    return rep


def demo_report(name):
    if name == "minutes":
        return _rep("DEMOBABY", 14 * M, curve=True, main_on_curve=True, liq=5200.0, holders=41)
    if name == "hours":
        return _rep("DEMOHRS", 5 * H, curve=True, liq=9800.0, holders=210)
    if name == "days":
        return _rep("DEMODAYS", 6 * D + 3 * H, main_dex="pumpswap", dex="pump-fun", liq=64000.0, holders=1900,
                    pools_seen=3)
    if name == "old":
        created = BASE - (4 * 365.25 + 1) * D
        listed = BASE - 2.55 * 365.25 * D
        return _rep("BONK", (4 * 365.25 + 1) * D, basis="earliest_pool", jup_created=listed,
                    first_pool=created + 140 * D, gt_oldest=created + 190 * D, dex_oldest=created,
                    rug=listed + 6 * D, launchpad=None, main_dex="raydium", main_created=BASE - 30 * D,
                    main_newer=True, liq=2100000.0, holders=1018000, pools_seen=40,
                    notes=["jupiter_created_is_listing"])
    if name == "graduated":
        created = BASE - 2 * D - 4 * H
        grad = created + 12 * M
        return _rep("DEMOGRAD", 2 * D + 4 * H, graduated=grad, grad_after_s=12 * M,
                    graduated_pool="DemoGrad1111111111111111111111111111111111",
                    main_pool="DemoGrad1111111111111111111111111111111111", main_dex="pumpswap",
                    main_created=grad, main_newer=True, liq=88000.0, holders=2400, pools_seen=6)
    if name == "no-date":
        return _rep("DEMONONE", None, launchpad=None, main_pool=None, main_dex=None, main_created=None,
                    main_newer=None, pools_seen=0, holders=None,
                    sources={"jupiter": True, "rugcheck": False, "geckoterminal": False, "dexscreener": False})
    raise KeyError(name)
