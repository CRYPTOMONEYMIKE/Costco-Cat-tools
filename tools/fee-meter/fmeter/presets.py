"""Trader presets ported from the approved Fee Meter web v2 src/lib/presets.ts."""
import copy

DEFAULT_CUSTOM = {"platformFeePct": 0.5, "priorityFeeSol": 0.0001, "jitoTipSol": 0, "slippagePct": 1.5}

PRESETS = [
    {"id": "small-bag", "label": "Small-Bag Memecoin Scalper",
     "blurb": "$25 trades, 5 a day, 1% bot + 0.002 SOL tip", "venueId": "bots", "tradeSizeUsd": 25,
     "frequencyMode": "day", "tradesPerPeriod": 5, "priorityFeeSol": 0.0001, "jitoTipSol": 0.002, "slippagePct": 1.5},
    {"id": "casual", "label": "Casual Weekly Swapper",
     "blurb": "$250 trades, 4 a week, Phantom 0.85% vs Jupiter", "venueId": "phantom", "tradeSizeUsd": 250,
     "frequencyMode": "week", "tradesPerPeriod": 4, "priorityFeeSol": 0.0001, "jitoTipSol": 0, "slippagePct": 0.3},
    {"id": "degen", "label": "Active Degen Trencher",
     "blurb": "$300 trades, 8 a day, 1% bot + 0.005 SOL Jito tip", "venueId": "bots", "tradeSizeUsd": 300,
     "frequencyMode": "day", "tradesPerPeriod": 8, "priorityFeeSol": 0.00015, "jitoTipSol": 0.005, "slippagePct": 1},
]


def inputs_from_preset(preset, sol_price_usd):
    custom = dict(DEFAULT_CUSTOM)
    custom["priorityFeeSol"] = preset["priorityFeeSol"]
    custom["slippagePct"] = preset["slippagePct"]
    return {"tradeSizeUsd": preset["tradeSizeUsd"], "frequencyMode": preset["frequencyMode"],
            "tradesPerPeriod": preset["tradesPerPeriod"], "solPriceUsd": sol_price_usd,
            "priorityFeeSol": preset["priorityFeeSol"], "jitoTipSol": preset["jitoTipSol"],
            "slippagePct": preset["slippagePct"], "custom": custom}


def preset_by_id(pid):
    for p in PRESETS:
        if p["id"] == pid:
            return copy.deepcopy(p)
    raise RuntimeError("Unknown preset: %s" % pid)
