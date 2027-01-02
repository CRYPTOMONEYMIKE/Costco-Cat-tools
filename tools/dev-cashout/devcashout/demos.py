"""Offline demo reports for Dev Cash-Out Trace (made-up data, no network lookup)."""
from . import scan

DEMO_ORDER = ["holding", "partial", "cashed-exchange", "transferred-not-sold", "unknown-creator"]
DEMO_BLURB = {
    "holding": "the creator still holds the coins and never sold",
    "partial": "the creator sold part of the coins and took some profit",
    "cashed-exchange": "the creator sold almost everything and moved the SOL to an exchange",
    "transferred-not-sold": "the creator moved the coins to another wallet instead of selling",
    "unknown-creator": "an older coin whose creator is not recorded",
}
T0 = 1797900000
MINT = "DemoCoinMint1111111111111111111111111111111"
CREATOR = "DemoCreatorWallet1111111111111111111111111"
SUPPLY = 1_000_000_000.0


def _ev(kind, dt_h, tokens, sol=0.0, stable=0.0, recipients=None, swap=None):
    return {"kind": kind, "time": T0 + int(dt_h * 3600), "signature": "demo", "tokens": tokens, "sol": sol,
            "stable": stable, "swap": swap or [], "signed": True, "recipients": recipients or [], "paid_sol": 0.0}


def demo_report(demo_id):
    base = {"mint": MINT, "symbol": "DEMO", "supply": SUPPLY, "decimals": 6, "creator": CREATOR,
            "history_source": "token_account", "history_complete": True, "tx_checked": 6, "tx_total_ok": 6,
            "sources": {"rugcheck": True, "jupiter": True, "geckoterminal": True, "dexscreener": True},
            "creator_pick": {"creator": CREATOR, "sources": ["RugCheck", "Jupiter", "GeckoTerminal"], "others": [],
                             "vault": None, "disagree": False},
            "launchpad": "pump_fun", "notes": []}
    if demo_id == "unknown-creator":
        base.update({"creator": None, "verdict": "unknown_creator", "symbol": "OLDY",
                     "creator_pick": {"creator": None, "sources": [], "others": [], "vault": None,
                                      "disagree": False}})
        return base
    if demo_id == "holding":
        evs = [_ev("bought", 0, 40_000_000.0)]
        evs[0]["paid_sol"] = 1.2
        bal, sym = 40_000_000.0, "HOLDY"
    elif demo_id == "partial":
        evs = [_ev("bought", 0, 60_000_000.0), _ev("sold", 5, -18_000_000.0, 22.4, swap=["PumpSwap"]),
               _ev("incoming_sol", 9, 0.0, 1.8)]
        evs[0]["paid_sol"] = 2.0
        bal, sym = 42_000_000.0, "PARTY"
        base["flow"] = {"checked": 12, "listed": 30, "out_sol": 4.0, "balance_sol": 19.6, "complete": True,
                        "moved_share": 4.0 / 22.4, "more_destinations": 0,
                        "destinations": [{"address": "DemoOtherWallet11111111111111111111111111", "sol": 4.0,
                                          "n": 1, "kind": "wallet", "label": "another wallet"}]}
        base["price"] = {"label": "near the top", "ratio": 0.86, "drop_after": 0.35}
    elif demo_id == "cashed-exchange":
        evs = [_ev("bought", 0, 80_000_000.0), _ev("sold", 3, -50_000_000.0, 61.0, swap=["pump.fun"]),
               _ev("sold", 4, -28_000_000.0, 25.5, swap=["PumpSwap"])]
        evs[0]["paid_sol"] = 3.1
        bal, sym = 2_000_000.0, "CASHY"
        base["flow"] = {"checked": 9, "listed": 14, "out_sol": 84.0, "balance_sol": 0.4, "complete": True,
                        "moved_share": 84.0 / 86.5, "more_destinations": 0,
                        "destinations": [{"address": "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9", "sol": 84.0,
                                          "n": 2, "kind": "exchange", "label": "Binance (known exchange wallet)"}]}
        base["price"] = {"label": "near the top", "ratio": 0.93, "drop_after": 0.82}
    else:
        evs = [_ev("bought", 0, 70_000_000.0),
               _ev("moved_out", 6, -65_000_000.0, recipients=["DemoReceiverWallet1111111111111111111111"])]
        evs[0]["paid_sol"] = 2.5
        bal, sym = 5_000_000.0, "MOVEY"
        base["hop"] = {"address": "DemoReceiverWallet1111111111111111111111", "sold": True,
                       "sold_tokens": 60_000_000.0, "proceeds_sol": 48.0, "moved_on": False, "checked": 5,
                       "balance": 5_000_000.0, "moved_tokens": 65_000_000.0}
    a = scan.analyze(evs, SUPPLY, bal, True)
    base["analysis"] = a
    base["events"] = evs
    base["creator_balance"] = bal
    base["verdict"] = scan.decide_verdict(a)
    base["symbol"] = sym
    return base
