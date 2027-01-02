"""Faithful port of the Tokenomics Lab web app src/lib/presets.ts."""
import copy

CUSTOM_DEFAULTS = {
    "circulatingSupply": 800_000_000,
    "totalSupply": 1_000_000_000,
    "price": 0.002,
    "poolLiquidityUsd": 400_000,
    "top10HolderPct": 18,
    "monthlyUnlockPct": 1,
    "nextCliffPct": 0,
    "positionUsd": 500,
}

PRESETS = [
    {
        "id": "healthy-fair-launch",
        "name": "Healthy Fair-Launch Memecoin",
        "blurb": "Most supply already trades, the pool is deep, and unlocks are small.",
        "inputs": {
            "circulatingSupply": 800_000_000,
            "totalSupply": 1_000_000_000,
            "price": 0.002,
            "poolLiquidityUsd": 400_000,
            "top10HolderPct": 18,
            "monthlyUnlockPct": 1,
            "nextCliffPct": 0,
            "positionUsd": 500,
        },
    },
    {
        "id": "low-float-unlock",
        "name": "Low-Float / High-FDV VC Unlock Trap",
        "blurb": "Only a sliver of supply is live. FDV looks huge while unlock cliffs wait.",
        "inputs": {
            "circulatingSupply": 120_000_000,
            "totalSupply": 1_000_000_000,
            "price": 0.5,
            "poolLiquidityUsd": 3_000_000,
            "top10HolderPct": 42,
            "monthlyUnlockPct": 4,
            "nextCliffPct": 8,
            "positionUsd": 2_000,
        },
    },
    {
        "id": "thin-lp-microcap",
        "name": "Thin-LP Microcap Exit Trap",
        "blurb": "The chart can look fine until you try to sell into a tiny pool.",
        "inputs": {
            "circulatingSupply": 50_000_000,
            "totalSupply": 100_000_000,
            "price": 0.01,
            "poolLiquidityUsd": 8_000,
            "top10HolderPct": 35,
            "monthlyUnlockPct": 2,
            "nextCliffPct": 0,
            "positionUsd": 1_000,
        },
    },
    {
        "id": "bundled-insider",
        "name": "Bundled Insider Dump",
        "blurb": "A few wallets hold most of the supply and can hit the pool together.",
        "inputs": {
            "circulatingSupply": 200_000_000,
            "totalSupply": 1_000_000_000,
            "price": 0.05,
            "poolLiquidityUsd": 250_000,
            "top10HolderPct": 78,
            "monthlyUnlockPct": 0,
            "nextCliffPct": 0,
            "positionUsd": 1_000,
        },
    },
    {
        "id": "custom",
        "name": "Custom Token",
        "blurb": "Type your own numbers. Every gauge updates as you edit.",
        "inputs": dict(CUSTOM_DEFAULTS),
    },
]


def get_preset(pid):
    for preset in PRESETS:
        if preset["id"] == pid:
            return copy.deepcopy(preset)
    return copy.deepcopy(PRESETS[-1])
