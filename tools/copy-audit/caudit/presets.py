"""Faithful port of the Copy-Trader Wallet Audit web app src/lib/presets.ts (educational presets)."""
import math
import time

from .pnl import reconstruct_closed_trades
from .price_path import snipe_price_path, swing_price_path

PRESETS = [
    {
        "id": "exit-trap",
        "name": "The 97%-Win-Rate Exit-Liquidity Trap",
        "blurb": "Sells in block 1\u20132. Looks brilliant. Copiers lose about 12% median per trade.",
        "address": "Trap111111111111111111111111111111111111111",
    },
    {
        "id": "lottery",
        "name": "The One-Hit Lottery Ticket",
        "blurb": "Looks like +$180K PnL. Strip out 1 lucky trade and it is -$14K.",
        "address": "Lotto11111111111111111111111111111111111111",
    },
    {
        "id": "transfer-dump",
        "name": "The Fake PnL Transfer Dumper",
        "blurb": "Sells tokens it never bought. Inventory arrived by wallet transfer.",
        "address": "Dump111111111111111111111111111111111111111",
    },
    {
        "id": "swing",
        "name": "Steady Swing Trader",
        "blurb": "Longer holds, repeatable entries, and a copy delay that still leaves room.",
        "address": "Swing11111111111111111111111111111111111111",
    },
]

SOL_PRICE = 148

LOTTERY_SMALL_PNLS = [
    -1800, -1600, 900, -1400, -1200, 700, -1500, -1100, -900, 600, -1300, -800, -1700, 500, -1000, -700, -1250, 450, -900,
]


def _event(p):
    if "priceUsd" in p and p["priceUsd"] is not None:
        price = p["priceUsd"]
    else:
        price = p["quoteUsd"] / p["tokenAmount"] if p["tokenAmount"] > 0 else 0
    out = dict(p)
    out["priceUsd"] = price
    return out


def _round_trip(o):
    qty = 1000
    bought = o.get("bought", True)
    return [
        _event({
            "id": o["prefix"] + "-in",
            "slot": o["buySlot"],
            "blockTime": o["buyTime"],
            "mint": o["mint"],
            "symbol": o["symbol"],
            "side": "buy" if bought else "transfer_in",
            "tokenAmount": qty,
            "quoteUsd": o["costUsd"] if bought else 0,
            "marketCapUsd": o["marketCapUsd"],
            "liquidityUsd": o["liquidityUsd"],
        }),
        _event({
            "id": o["prefix"] + "-out",
            "slot": o["buySlot"] + o["holdBlocks"],
            "blockTime": o["buyTime"] + o["holdSeconds"],
            "mint": o["mint"],
            "symbol": o["symbol"],
            "side": "sell",
            "tokenAmount": qty,
            "quoteUsd": o["proceedsUsd"],
            "marketCapUsd": o["marketCapUsd"],
            "liquidityUsd": o["liquidityUsd"],
        }),
    ]


def _with_custom_path(trades, kind):
    out = []
    for trade in trades:
        entry = trade["costUsd"] / trade["tokenAmount"] if trade["costUsd"] > 0 else trade["proceedsUsd"] / trade["tokenAmount"]
        exit_ = trade["proceedsUsd"] / trade["tokenAmount"]
        t = dict(trade)
        t["pricePath"] = snipe_price_path(entry, exit_, trade["holdSeconds"]) if kind == "snipe" \
            else swing_price_path(entry, exit_, trade["holdSeconds"])
        out.append(t)
    return out


def _trap_events(now_sec):
    events = []
    for i in range(33):
        win = i != 17
        hold_blocks = 1 if i % 2 == 0 else 2
        hold_seconds = hold_blocks * 0.4
        cost = 220
        proceeds = 220 * (1.11 + (i % 5) * 0.01) if win else 220 * 0.93
        age_days = 18 - (i % 18)
        events.extend(_round_trip({
            "prefix": "trap-%d" % i,
            "mint": "TrapMint%s111111111111111111111111111" % str(i).zfill(2),
            "symbol": "SNP%d" % (i + 1),
            "buyTime": now_sec - age_days * 86400 - i * 90,
            "holdSeconds": hold_seconds,
            "buySlot": 280_000_000 + i * 40,
            "holdBlocks": hold_blocks,
            "costUsd": cost,
            "proceedsUsd": proceeds,
            "marketCapUsd": 180_000 + i * 4_000,
            "liquidityUsd": 22_000 + i * 300,
        }))
    return events


def _lottery_events(now_sec):
    events = []
    for i, pnl in enumerate(LOTTERY_SMALL_PNLS):
        cost = 4000
        events.extend(_round_trip({
            "prefix": "lotto-%d" % i,
            "mint": "LottoMint%s11111111111111111111111111" % str(i).zfill(2),
            "symbol": "TIX%d" % (i + 1),
            "buyTime": now_sec - (70 - i * 3) * 86400,
            "holdSeconds": 6 * 3600 + i * 400,
            "buySlot": 270_000_000 + i * 8000,
            "holdBlocks": 40_000 + i * 100,
            "costUsd": cost,
            "proceedsUsd": cost + pnl,
            "marketCapUsd": 4_500_000,
            "liquidityUsd": 320_000,
        }))
    events.extend(_round_trip({
        "prefix": "lotto-jackpot",
        "mint": "LottoMintJackpot1111111111111111111111111",
        "symbol": "JACKPOT",
        "buyTime": now_sec - 12 * 86400,
        "holdSeconds": 11 * 86400,
        "buySlot": 275_000_000,
        "holdBlocks": 2_200_000,
        "costUsd": 6000,
        "proceedsUsd": 200_000,
        "marketCapUsd": 9_000_000,
        "liquidityUsd": 20_000_000,
    }))
    return events


def _transfer_events(now_sec):
    events = []
    for i in range(8):
        events.extend(_round_trip({
            "prefix": "dump-gift-%d" % i,
            "mint": "GiftMint%s111111111111111111111111111" % str(i).zfill(2),
            "symbol": "GIFT%d" % (i + 1),
            "buyTime": now_sec - (40 - i * 3) * 86400,
            "holdSeconds": 2 * 3600,
            "buySlot": 260_000_000 + i * 5000,
            "holdBlocks": 18_000,
            "costUsd": 0,
            "proceedsUsd": 18_000 + i * 1500,
            "marketCapUsd": 900_000,
            "liquidityUsd": 70_000,
            "bought": False,
        }))
    real = [{"pnl": 820, "symbol": "REAL1"}, {"pnl": -410, "symbol": "REAL2"},
            {"pnl": 260, "symbol": "REAL3"}, {"pnl": -190, "symbol": "REAL4"}]
    for i, row in enumerate(real):
        events.extend(_round_trip({
            "prefix": "dump-real-%d" % i,
            "mint": "RealMint%s111111111111111111111111111" % str(i).zfill(2),
            "symbol": row["symbol"],
            "buyTime": now_sec - (10 - i) * 86400,
            "holdSeconds": 9 * 3600,
            "buySlot": 276_000_000 + i * 3000,
            "holdBlocks": 70_000,
            "costUsd": 2500,
            "proceedsUsd": 2500 + row["pnl"],
            "marketCapUsd": 6_000_000,
            "liquidityUsd": 410_000,
        }))
    return events


def _swing_events(now_sec):
    rows = [
        {"pnl": 420, "holdH": 18, "symbol": "RVR1"},
        {"pnl": -160, "holdH": 30, "symbol": "RVR2"},
        {"pnl": 310, "holdH": 22, "symbol": "RVR3"},
        {"pnl": 540, "holdH": 40, "symbol": "RVR4"},
        {"pnl": -210, "holdH": 16, "symbol": "RVR5"},
        {"pnl": 280, "holdH": 28, "symbol": "RVR6"},
        {"pnl": 190, "holdH": 36, "symbol": "RVR7"},
        {"pnl": -140, "holdH": 20, "symbol": "RVR8"},
        {"pnl": 360, "holdH": 44, "symbol": "RVR9"},
        {"pnl": 250, "holdH": 26, "symbol": "RVR10"},
        {"pnl": -180, "holdH": 14, "symbol": "RVR11"},
        {"pnl": 470, "holdH": 52, "symbol": "RVR12"},
        {"pnl": 150, "holdH": 19, "symbol": "RVR13"},
        {"pnl": -90, "holdH": 24, "symbol": "RVR14"},
        {"pnl": 330, "holdH": 33, "symbol": "RVR15"},
        {"pnl": 210, "holdH": 29, "symbol": "RVR16"},
    ]
    events = []
    for i, row in enumerate(rows):
        cost = 1800
        events.extend(_round_trip({
            "prefix": "swing-%d" % i,
            "mint": "SwingMint%s11111111111111111111111111" % str(i).zfill(2),
            "symbol": row["symbol"],
            "buyTime": now_sec - (48 - i * 2.5) * 86400,
            "holdSeconds": row["holdH"] * 3600,
            "buySlot": 250_000_000 + i * 20_000,
            "holdBlocks": math.floor((row["holdH"] * 3600) / 0.4 + 0.5),
            "costUsd": cost,
            "proceedsUsd": cost + row["pnl"],
            "marketCapUsd": 12_000_000,
            "liquidityUsd": 900_000,
        }))
    return events


def load_preset(preset_id, now_sec=None):
    if now_sec is None:
        now_sec = math.floor(time.time())
    info = PRESETS[0]
    for p in PRESETS:
        if p["id"] == preset_id:
            info = p
            break
    path_kind = "swing"
    if info["id"] == "exit-trap":
        events = _trap_events(now_sec)
        path_kind = "snipe"
    elif info["id"] == "lottery":
        events = _lottery_events(now_sec)
    elif info["id"] == "transfer-dump":
        events = _transfer_events(now_sec)
    else:
        events = _swing_events(now_sec)
    trades = _with_custom_path(reconstruct_closed_trades(events), path_kind)
    return {
        "meta": {
            "source": "preset",
            "label": info["name"],
            "address": info["address"],
            "partialHistory": False,
            "windowNote": "Educational reconstruction with a full built-in trade list. Not a live wallet.",
            "txCount": len(events),
            "eventCount": len(events),
            "solPriceUsd": SOL_PRICE,
            "scannedAt": now_sec * 1000,
        },
        "events": events,
        "trades": trades,
    }


def lottery_small_pnl_sum():
    total = 0
    for n in LOTTERY_SMALL_PNLS:
        total += n
    return total
