"""Scenario and ladder presets: port of approved web v2 src/lib/scenarios.ts (neutral tickers PLAN/MICRO/SWING/FOMO)."""
import copy

DEFAULT_SOL_PRICE_USD = 150


def rung(rid, label, multiplier, sell_pct):
    return {"id": rid, "label": label, "targetMode": "multiplier", "multiplier": multiplier,
            "targetMcap": 0, "sellPct": sell_pct}


LADDER_PRESETS = {
    "initialOut": {
        "name": "Initial-Out 2x + Moonbag",
        "blurb": "Sell 50% at 2x, 25% at 5x, 15% at 10x, and keep 10% as a moonbag.",
        "rungs": [rung("io-2x", "Initial out", 2, 50), rung("io-5x", "Second scale", 5, 25),
                  rung("io-10x", "Third scale", 10, 15)],
    },
    "scalper": {
        "name": "Conservative Scalper",
        "blurb": "Take 40% at 1.3x, 35% at 1.8x, and the last 25% at 2.5x.",
        "rungs": [rung("sc-13", "First scalp", 1.3, 40), rung("sc-18", "Second scalp", 1.8, 35),
                  rung("sc-25", "Final scalp", 2.5, 25)],
    },
    "degen": {
        "name": "Degen 10x Hunter",
        "blurb": "Sell 20% at 3x, 25% at 6x, 30% at 10x, 15% at 20x, and keep 10%.",
        "rungs": [rung("dg-3", "First runner", 3, 20), rung("dg-6", "Second runner", 6, 25),
                  rung("dg-10", "10x target", 10, 30), rung("dg-20", "Stretch target", 20, 15)],
    },
}


def clone_rungs(rungs):
    return copy.deepcopy(rungs)


def default_inputs():
    return {
        "bankrollUsd": 2000, "riskMode": "percent", "riskPct": 3, "maxLossUsd": 60,
        "stopMode": "rugZero", "stopLossPct": 100, "entryPriceUsd": 0.00015, "entryMcapUsd": 150000,
        "tokenSymbol": "PLAN", "tokenName": "Planned token", "mint": "",
        "fees": {"botFeePct": 1, "slippagePct": 2, "priorityFeeSol": 0.001, "solPriceUsd": DEFAULT_SOL_PRICE_USD},
        "rungs": clone_rungs(LADDER_PRESETS["initialOut"]["rungs"]), "ladderPreset": "initialOut",
    }


def _merge(base, over):
    out = copy.deepcopy(base)
    out.update(copy.deepcopy(over))
    return out


SCENARIOS = [
    {"id": "micro", "name": "Micro-Cap Memecoin Launch",
     "blurb": "$150k market cap, 100% rug-zero risk, 1% bot fee.",
     "inputs": _merge(default_inputs(), {
         "bankrollUsd": 2000, "riskMode": "percent", "riskPct": 3, "maxLossUsd": 60,
         "stopMode": "rugZero", "stopLossPct": 100, "entryPriceUsd": 0.00015, "entryMcapUsd": 150000,
         "tokenSymbol": "MICRO", "tokenName": "Micro-cap launch", "mint": "",
         "fees": {"botFeePct": 1, "slippagePct": 4, "priorityFeeSol": 0.002, "solPriceUsd": DEFAULT_SOL_PRICE_USD},
         "rungs": clone_rungs(LADDER_PRESETS["initialOut"]["rungs"]), "ladderPreset": "initialOut"})},
    {"id": "swing", "name": "Mid-Cap Swing Trade",
     "blurb": "$25M market cap, 25% stop-loss, 3-rung ladder.",
     "inputs": _merge(default_inputs(), {
         "bankrollUsd": 2000, "riskMode": "percent", "riskPct": 2, "maxLossUsd": 40,
         "stopMode": "percent", "stopLossPct": 25, "entryPriceUsd": 0.025, "entryMcapUsd": 25_000_000,
         "tokenSymbol": "SWING", "tokenName": "Mid-cap swing", "mint": "",
         "fees": {"botFeePct": 1, "slippagePct": 0.5, "priorityFeeSol": 0.0005, "solPriceUsd": DEFAULT_SOL_PRICE_USD},
         "rungs": [rung("sw-15", "First trim", 1.5, 40), rung("sw-25", "Second trim", 2.5, 35),
                   rung("sw-40", "Final trim", 4, 25)],
         "ladderPreset": "custom"})},
    {"id": "fomo", "name": "Over-Sized FOMO Warning",
     "blurb": "$2,000 bankroll with a 40% position size.",
     "inputs": _merge(default_inputs(), {
         "bankrollUsd": 2000, "riskMode": "maxLoss", "riskPct": 40, "maxLossUsd": 800,
         "stopMode": "rugZero", "stopLossPct": 100, "entryPriceUsd": 0.002, "entryMcapUsd": 2_000_000,
         "tokenSymbol": "FOMO", "tokenName": "Over-sized example", "mint": "",
         "fees": {"botFeePct": 1, "slippagePct": 3, "priorityFeeSol": 0, "solPriceUsd": DEFAULT_SOL_PRICE_USD},
         "rungs": clone_rungs(LADDER_PRESETS["degen"]["rungs"]), "ladderPreset": "degen"})},
]


def scenario_by_id(sid):
    for s in SCENARIOS:
        if s["id"] == sid:
            return copy.deepcopy(s)
    raise KeyError("Unknown scenario %s" % sid)
