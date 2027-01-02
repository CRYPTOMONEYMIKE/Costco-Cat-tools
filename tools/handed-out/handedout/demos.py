"""Offline demo reports for Handed-Out Supply Check (made-up data, no network lookup)."""

DEMO_ORDER = ["all-bought", "some-handed", "dev-side-bags", "fee-account-sender", "history-too-long"]
DEMO_BLURB = {
    "all-bought": "the big holders paid for their coins",
    "some-handed": "a few big holders got coins sent to them by other wallets",
    "dev-side-bags": "wallets that got coins from the creator hold a big share while the creator shows almost 0%",
    "fee-account-sender": "coins were sent out by the creator's pump.fun fee-sharing account",
    "history-too-long": "most big holders have histories too long to reach the first transaction",
}
MINT = "DemoCoinMint1111111111111111111111111111111"
CREATOR = "DemoCreatorWa11et1111111111111111111111111"
FEE = "DemoFeeSharingAccount111111111111111111111"


def _h(i, pct, status="ok", how="bought", link=None, **kw):
    row = {"token_account": "DemoAcct%02dxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx" % i,
           "owner": "DemoWall%02dxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx" % i, "pct": pct, "label": None,
           "exchange": False, "insider": False, "status": status, "how": how if status == "ok" else None,
           "link": link, "sender": None, "time": 1798200000 + i * 600}
    row.update(kw)
    return row


def demo_report(demo_id):
    from . import scan
    base = {"mint": MINT, "input": MINT, "pasted_pair": None, "ticker": None, "name": "Demo Coin", "symbol": "DEMO",
            "creators": [CREATOR], "fee_accounts": [], "creator_sources": {CREATOR: ["Jupiter", "RugCheck"]},
            "creator_pct": 0.4, "skipped": [{"account": "DemoVaultX", "owner": "DemoVaultXxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
                                             "pct": 18.0, "skip": "Pump Fun AMM"}],
            "top_available": True, "creator_scan": {"complete": True, "txs_read": 12, "accounts": 1},
            "creator_receivers": 0, "sources": {"rugcheck": True, "jupiter": True, "geckoterminal": True,
                                                "dexscreener": True},
            "supply": 1e9, "cached": False, "demo": True}
    if demo_id == "all-bought":
        base["holders"] = [_h(i, p) for i, p in enumerate([4.2, 3.1, 2.6, 2.2, 1.9, 1.5, 1.2, 0.9], 1)]
        base["n_real"] = 8
    elif demo_id == "some-handed":
        base["holders"] = [_h(1, 3.8), _h(2, 2.4, how="received", link="other"), _h(3, 2.0),
                           _h(4, 1.6, how="received", link="other"), _h(5, 1.1), _h(6, 0.8)]
        base["n_real"] = 6
    elif demo_id == "dev-side-bags":
        base["creator_pct"] = 0.1
        base["holders"] = [_h(1, 6.5, how="received", link="creator", sender=CREATOR),
                           _h(2, 4.1, how="received", link="linked", link_via="sender's first SOL came from the creator"),
                           _h(3, 3.0), _h(4, 2.2), _h(5, 1.4)]
        base["creator_receivers"] = 2
        base["n_real"] = 5
    elif demo_id == "fee-account-sender":
        base["creators"] = [CREATOR]
        base["fee_accounts"] = [FEE]
        base["creator_sources"] = {CREATOR: ["Jupiter"], FEE: ["RugCheck"]}
        base["creator_pct"] = 1.2
        base["holders"] = [_h(1, 7.0, how="received", link="fee", sender=FEE), _h(2, 2.5), _h(3, 1.8), _h(4, 1.0)]
        base["n_real"] = 4
    elif demo_id == "history-too-long":
        base["holders"] = [_h(1, 5.0, status="too_long"), _h(2, 4.4, status="too_long"), _h(3, 3.9, status="too_long"),
                           _h(4, 2.1), _h(5, 1.7, status="too_long")]
        base["n_real"] = 5
    else:
        raise KeyError(demo_id)
    scan.decide(base)
    return base
