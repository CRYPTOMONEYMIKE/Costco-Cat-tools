"""Seeded parity cases for the Fee Meter Python port vs the approved web v2 TypeScript."""
import json
import random


def build():
    rnd = random.Random(20261225)  # noqa: S311  # nosec B311 - deterministic fixtures
    compare = []
    venues = ["jupiter", "phantom", "metamask", "bots", "custom"]
    base_custom = {"platformFeePct": 0.5, "priorityFeeSol": 0.0001, "jitoTipSol": 0, "slippagePct": 1.5}
    fixed = [
        {"tradeSizeUsd": 25, "frequencyMode": "day", "tradesPerPeriod": 5, "solPriceUsd": 59.06, "priorityFeeSol": 0.0001,
         "jitoTipSol": 0.002, "slippagePct": 1.5, "custom": dict(base_custom)},
        {"tradeSizeUsd": 250, "frequencyMode": "week", "tradesPerPeriod": 4, "solPriceUsd": 59.06, "priorityFeeSol": 0.0001,
         "jitoTipSol": 0, "slippagePct": 0.3, "custom": dict(base_custom, slippagePct=0.3)},
        {"tradeSizeUsd": 300, "frequencyMode": "day", "tradesPerPeriod": 8, "solPriceUsd": 59.06, "priorityFeeSol": 0.00015,
         "jitoTipSol": 0.005, "slippagePct": 1, "custom": dict(base_custom, priorityFeeSol=0.00015, slippagePct=1)},
        {"tradeSizeUsd": 0, "frequencyMode": "day", "tradesPerPeriod": 3, "solPriceUsd": 100, "priorityFeeSol": 0.0001,
         "jitoTipSol": 0.002, "slippagePct": 1, "custom": dict(base_custom)},
        {"tradeSizeUsd": 100, "frequencyMode": "day", "tradesPerPeriod": 0, "solPriceUsd": 100, "priorityFeeSol": 0,
         "jitoTipSol": 0, "slippagePct": 0, "custom": dict(base_custom, priorityFeeSol=0, slippagePct=0)},
        {"tradeSizeUsd": 1, "frequencyMode": "day", "tradesPerPeriod": 1, "solPriceUsd": 59.06, "priorityFeeSol": 0.0001,
         "jitoTipSol": 0.002, "slippagePct": 80, "custom": dict(base_custom, slippagePct=80)},
        {"tradeSizeUsd": 100, "frequencyMode": "week", "tradesPerPeriod": 1, "solPriceUsd": 0, "priorityFeeSol": 0,
         "jitoTipSol": 0, "slippagePct": 0, "custom": {"platformFeePct": 0, "priorityFeeSol": 0, "jitoTipSol": 0, "slippagePct": 0}},
        {"tradeSizeUsd": "NaN", "frequencyMode": "day", "tradesPerPeriod": "Infinity", "solPriceUsd": "-Infinity",
         "priorityFeeSol": -1, "jitoTipSol": 0, "slippagePct": 0, "custom": dict(base_custom)},
        {"tradeSizeUsd": 250000, "frequencyMode": "day", "tradesPerPeriod": 40, "solPriceUsd": 210.5, "priorityFeeSol": 0.01,
         "jitoTipSol": 0.02, "slippagePct": 3, "custom": dict(base_custom)},
    ]
    for f in fixed:
        for v in venues:
            compare.append({"inputs": f, "venueId": v})
    for _ in range(400):
        inp = {"tradeSizeUsd": rnd.choice([0, 1, 5, 25, 99.99, 250, 1234.5, 9999, 10000, 12345.5, 999999, 1e6, 2.5e6, 3e7]),
               "frequencyMode": rnd.choice(["day", "week"]),
               "tradesPerPeriod": rnd.choice([0, 1, 1.5, 2, 3, 4, 5, 8, 2.25, 12]),
               "solPriceUsd": rnd.choice([0, 12.345, 59.06, 100, 150, 231.77]),
               "priorityFeeSol": rnd.choice([0, 0.00001, 0.0001, 0.00015, 0.001, 0.005]),
               "jitoTipSol": rnd.choice([0, 0.0005, 0.001, 0.002, 0.005, 0.01]),
               "slippagePct": rnd.choice([0, 0.1, 0.3, 0.5, 1, 1.5, 3, 10, 49, 50, 60]),
               "custom": {"platformFeePct": rnd.choice([0, 0.1, 0.25, 0.5, 0.85, 1, 2]),
                          "priorityFeeSol": rnd.choice([0, 0.0001, 0.001]),
                          "jitoTipSol": rnd.choice([0, 0.001, 0.003]),
                          "slippagePct": rnd.choice([0, 0.3, 1.5, 5, 55])}}
        compare.append({"inputs": inp, "venueId": rnd.choice(venues)})
    fmt = [0, 0.004, 0.005, 0.125, 1, 1.005, 2.675, 9.999, 10, 999.995, 9999.994, 9999.995, 10000, 12345.5, 99999.5,
           999999.994, 999999.995, 1000000, 1234567.891, 1e9, 0.15, 0.17647058823529413, 1.0, 1.25, 0.99999, -3.5,
           0.000005, 0.002, 0.0001, 0.01, 0.009999, 59.06, 3.14159e-7, 1e21, 123456789012345680000]
    fmt = [{"v": v} for v in fmt] + [{"v": "NaN"}, {"v": "Infinity"}]
    pair = lambda chain, price, liq, base="SOL", quote="USDC": {
        "chainId": chain, "priceUsd": price, "liquidity": {"usd": liq}, "baseToken": {"symbol": base},
        "quoteToken": {"symbol": quote}}
    sol = [
        {}, {"pairs": None}, {"pairs": []},
        {"pairs": [pair("solana", "10", 100), pair("solana", "59.5", 9000000), pair("solana", "1", 99000000, "BONK", "SOL")]},
        {"pairs": [pair("ethereum", "12", 50000000), pair("solana", "59.2", 8000000)]},
        {"pairs": [pair("ethereum", "12", 50000000)]},
        {"pairs": [pair("solana", "0", 50000000), pair("solana", "-3", 5), pair("solana", "abc", 5), pair("solana", "70", 1, "SOL", "USDT")]},
        {"pairs": [pair("SOLANA", "61", 10), {"priceUsd": "62", "liquidity": {"usd": 20}, "baseToken": {"symbol": "sol"}, "quoteToken": {"symbol": "usdt"}}]},
        {"pairs": [{"chainId": "solana", "baseToken": {"symbol": "SOL"}, "quoteToken": {"symbol": "USDC"}}]},
        {"pairs": [pair("solana", "55", None), pair("solana", "56", 0)]},
    ]
    return {"compare": compare, "format": fmt, "sol": sol}


if __name__ == "__main__":
    print(json.dumps(build()))
