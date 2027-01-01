"""Offline demos for LP Owner Check (made-up data, no network lookup)."""
from . import scan

DEMO_ORDER = ["burned", "locked", "pumpswap", "unlocked-dev", "dlmm", "mixed"]
DEMO_BLURB = {
    "burned": "LP tokens burned: nobody can pull the liquidity",
    "locked": "LP locked in the Raydium locker with no end date",
    "pumpswap": "pump.fun coin on PumpSwap: LP locked by the launchpad, plus Meteora DLMM side pools",
    "unlocked-dev": "almost all LP sits in the creator's wallet",
    "dlmm": "only position-based pools (Meteora DLMM): LP lock does not apply the same way",
    "mixed": "main pool locked, small side pool unlocked",
}

CREATOR = "DemoCreator1111111111111111111111111111111"


def _pool(pair, mt, kind, liq, locked=None, holders=None, lockers=None, quote="SOL", burned=None):
    return {"pair": pair, "market_type": mt, "kind": kind, "type_name": scan.TYPE_NAMES.get(mt, mt), "liq": liq,
            "quote_sym": quote, "lp_locked_pct": locked, "burned_share": burned, "holders": holders or [],
            "lockers": lockers or [], "raw_holders": [], "in_rugcheck": True}


def _h(owner, pct, kind="wallet", creator=False, name=None):
    d = {"owner": owner, "pct": pct, "kind": kind, "creator": creator}
    if name:
        d["name"] = name
    return d


def demo_report(demo_id):
    base = {"mint": "DemoMint11111111111111111111111111111111111", "input": "demo", "pasted_pair": None,
            "creator": CREATOR, "rugcheck_ok": True, "ticker": None, "used_dex": True,
            "sources": {"rugcheck": True, "dexscreener": True, "geckoterminal": True}, "elapsed_s": 0.0,
            "cached": False, "launchpad": None}
    if demo_id == "burned":
        pools = [_pool("DemoPoolBurned1111111111111111111111111111", "raydium", "lp", 84000.0, 100.0,
                       [_h("11111111111111111111111111111111", 100.0, "burn")], burned=0.999)]
        sym = "BURNY"
    elif demo_id == "locked":
        pools = [_pool("DemoPoolLocked1111111111111111111111111111", "raydium_cpmm", "lp", 152000.0, 99.4,
                       [_h("DemoLpHolder11111111111111111111111111111", 0.4)],
                       [{"type": "raydium_locker", "unlockDate": 0}])]
        sym = "LOCKY"
    elif demo_id == "pumpswap":
        pools = [_pool("DemoPoolPumpSwap11111111111111111111111111", "pump_fun_amm", "pumpswap", 61000.0, 100.0,
                       burned=1.0),
                 _pool("DemoPoolDlmmSide1111111111111111111111111", "meteoraDlmm", "position", 9000.0, 0.0)]
        sym = "PUMPY"
        base["launchpad"] = "Pump.Fun"
    elif demo_id == "unlocked-dev":
        pools = [_pool("DemoPoolUnlocked1111111111111111111111111", "raydium_cpmm", "lp", 12300.0, 0.0,
                       [_h(CREATOR, 100.0, creator=True)], quote="USDC")]
        sym = "DEVLP"
    elif demo_id == "dlmm":
        pools = [_pool("DemoPoolDlmmMain1111111111111111111111111", "meteoraDlmm", "position", 48000.0, 0.0),
                 _pool("DemoPoolWhirlpool111111111111111111111111", "orca", "position", 7000.0, 0.0)]
        sym = "DLMMY"
    else:
        pools = [_pool("DemoPoolMixedMain111111111111111111111111", "raydium", "lp", 96000.0, 98.9,
                       [_h("DemoLpHolder22222222222222222222222222222", 1.1)],
                       [{"type": "raydium_locker", "unlockDate": 0}]),
                 _pool("DemoPoolMixedSide111111111111111111111111", "raydium_cpmm", "lp", 2400.0, 0.0,
                       [_h("DemoSideWallet1111111111111111111111111111", 100.0)], quote="USDC")]
        sym = "MIXY"
    rep = scan.analyze(pools, CREATOR, now=1798000000.0)
    rep.update(base)
    rep["symbol"] = sym
    return rep
