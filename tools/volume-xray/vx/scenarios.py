"""Built-in demo scenarios (port of volume-xray web v2 src/lib/scenarios.ts). Fictional sample tapes, no real tokens."""
import math

B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
M32 = 0xFFFFFFFF


def _imul(a, b):
    return (a * b) & M32


def fake_address(seed):
    x = (seed * 1103515245 + 12345) & M32
    out = []
    for _ in range(44):
        x = (_imul(x, 1664525) + 1013904223) & M32
        out.append(B58[x % len(B58)])
    return "".join(out)


def wallet(n):
    return fake_address(9000 + n)


def retail_wallet(n):
    return fake_address(1000 + n)


def _utc(y, mo, d, h, mi, s):
    import datetime
    return datetime.datetime(y, mo, d, h, mi, s, tzinfo=datetime.timezone.utc).timestamp() * 1000


def market(symbol, name, address, liq, volume, txns=None):
    return {"chainId": "solana", "dexId": "scenario", "pairAddress": "ScenarioPool111111111111111111111111111111",
            "priceUsd": 0.0025, "tokenSymbol": symbol, "tokenName": name, "tokenAddress": address, "liquidityUsd": liq,
            "volume": volume,
            "txns": txns or {k: {"buys": 18, "sells": 16} for k in ("m5", "h1", "h6", "h24")}}


def build_wash_loop():
    trades = []
    start = _utc(2026, 11, 22, 12, 0, 0)
    wallets = [wallet(n) for n in (1, 2, 3, 4, 5, 6)]
    t = start
    for i in range(123):
        w = wallets[i % len(wallets)]
        trades.append({"wallet": w, "side": "buy", "volumeUsd": 25, "timestamp": t})
        trades.append({"wallet": w, "side": "sell", "volumeUsd": 25, "timestamp": t + 40_000})
        t += 55_000
    for i in range(54):
        w = wallets[i % len(wallets)]
        trades.append({"wallet": w, "side": "buy" if i % 2 == 0 else "sell", "volumeUsd": 25,
                       "timestamp": t + i * 12 * 60_000})
    return sorted(trades, key=lambda x: x["timestamp"])[:300]


def build_mixed_hype():
    trades = []
    start = _utc(2026, 11, 22, 15, 0, 0)
    bots = [wallet(21), wallet(22)]
    for i in range(55):
        w = bots[i % 2]
        trades.append({"wallet": w, "side": "buy", "volumeUsd": 50, "timestamp": start + i * 70_000})
        trades.append({"wallet": w, "side": "sell", "volumeUsd": 50 * 0.98, "timestamp": start + i * 70_000 + 50_000})
    sizes = [12.4, 18.75, 27.1, 33.8, 49.2, 61.5, 88.0, 104.3, 141.6, 176.2, 220.4, 310.9, 455.0, 18.2, 73.4]
    for i in range(190):
        w = retail_wallet((i % 58) + 1)
        trades.append({"wallet": w, "side": "sell" if (i % 5 == 0 or i % 3 == 0) else "buy",
                       "volumeUsd": sizes[i % len(sizes)] * (1 + ((i % 7) - 3) * 0.03),
                       "timestamp": start + 3_000 + i * 18_000})
    return sorted(trades, key=lambda x: x["timestamp"])[:300]


def build_organic_tape():
    trades = []
    start = _utc(2026, 11, 22, 18, 0, 0)
    sizes = [8.15, 11.4, 14.9, 19.25, 23.7, 29.05, 34.8, 41.2, 48.6, 57.3, 66.1, 74.9, 89.4, 103.2, 128.5, 151.7,
             188.0, 214.6, 267.3, 319.8, 402.1, 518.4, 640.0, 812.5, 955.2, 1204.0]
    for i in range(300):
        w = retail_wallet((i % 198) + 1)
        size = sizes[i % len(sizes)] * (0.92 + ((i * 17) % 13) * 0.015)
        trades.append({"wallet": w, "side": "sell" if i % 9 == 0 else ("buy" if i % 2 == 0 else "sell"),
                       "volumeUsd": float("%.2f" % size), "timestamp": start + i * 21_000 + ((i * 37) % 9_000)})
    return trades


SCENARIOS = {
    "wash-loop": {
        "id": "wash-loop", "name": "Classic Volume-Bot Wash Loop", "expectedVerdict": "wash",
        "blurb": "300 trades from 6 wallets, heavy ping-pong, identical $25 prints.",
        "trades": build_wash_loop,
        "market": market("LOOP", "Sample Wash Loop", "ScenarioWashLoop1111111111111111111111111", 4200,
                         {"m5": 1800, "h1": 9200, "h6": 41000, "h24": 189000},
                         {"m5": {"buys": 22, "sells": 21}, "h1": {"buys": 140, "sells": 138},
                          "h6": {"buys": 820, "sells": 810}, "h24": {"buys": 3100, "sells": 3080}})},
    "mixed-hype": {
        "id": "mixed-hype", "name": "Mixed Launch Hype", "expectedVerdict": "mixed",
        "blurb": "Real retail wallets mixed with a couple of market-maker bots printing $50 loops.",
        "trades": build_mixed_hype,
        "market": market("HYPE", "Sample Launch Hype", "ScenarioMixedHype111111111111111111111111", 18000,
                         {"m5": 2400, "h1": 18000, "h6": 92000, "h24": 340000})},
    "organic-tape": {
        "id": "organic-tape", "name": "Healthy Organic Tape", "expectedVerdict": "organic",
        "blurb": "Broad unique wallets, varied trade sizes, normal volume versus liquidity.",
        "trades": build_organic_tape,
        "market": market("MART", "Sample Organic Market", "ScenarioOrganicTape1111111111111111111111", 185000,
                         {"m5": 2100, "h1": 14000, "h6": 68000, "h24": 410000},
                         {"m5": {"buys": 11, "sells": 9}, "h1": {"buys": 70, "sells": 62},
                          "h6": {"buys": 340, "sells": 310}, "h24": {"buys": 1280, "sells": 1190}})},
}


def run_scenario(sid):
    from .score import analyze_tape
    s = SCENARIOS[sid]
    m = s["market"]
    r = analyze_tape(s["trades"](), m, source="scenario", scenario_id=sid, token_label=m["tokenSymbol"],
                     token_address=m["tokenAddress"])
    r["scenarioName"] = s["name"]
    r["scenarioBlurb"] = s["blurb"]
    return r


_ = math
