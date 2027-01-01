"""Port of lib/demos.ts (Poison Radar web app): offline demo wallets and paste fixtures."""
import json
import os

from .poison import analyze_transfers

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "demoFixtures.json"), encoding="utf-8") as _f:
    FIXTURES = json.load(_f)

USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"


def _transfer(signature, counterparty, direction, asset, amount, mint=None):
    t = {"signature": signature, "counterparty": counterparty, "direction": direction, "asset": asset,
         "amount": amount}
    if mint is not None:
        t["mint"] = mint
    from .parse_tx import js_number_to_string
    t["rawAmount"] = js_number_to_string(amount)
    t["dust"] = False
    return t


_P = FIXTURES["wallets"]["poisoned"]
_D = FIXTURES["wallets"]["dust"]
_C = FIXTURES["wallets"]["clean"]
_S = FIXTURES["signatures"]

DEMO_WALLETS = [
    {
        "id": "poisoned",
        "buttonLabel": "Poisoned Active Wallet",
        "title": "Poisoned Active Wallet",
        "wallet": _P["wallet"],
        "summaryHint": "HIGH RISK",
        "transfers": [
            _transfer(_S["poisoned"][0], _P["friendDeposit"], "out", "SOL", 2.45),
            _transfer(_S["poisoned"][1], _P["friendDeposit"], "out", "USDC", 180, USDC),
            _transfer(_S["poisoned"][2], _P["friendDeposit"], "in", "SOL", 0.35),
            _transfer(_S["poisoned"][3], _P["binanceDeposit"], "out", "SOL", 1.2),
            _transfer(_S["poisoned"][4], _P["binanceDeposit"], "out", "USDC", 95.5, USDC),
            _transfer(_S["poisoned"][5], _P["spoofs"][0], "in", "SOL", 0),
            _transfer(_S["poisoned"][6], _P["spoofs"][1], "in", "SOL", 0.000001),
            _transfer(_S["poisoned"][7], _P["spoofs"][2], "in", "USDC", 0.000001, USDC),
        ],
    },
    {
        "id": "dust",
        "buttonLabel": "Dust-Spammed Wallet",
        "title": "Dust-Spammed Wallet",
        "wallet": _D["wallet"],
        "summaryHint": "CAUTION",
        "transfers": [
            _transfer(_S["dust"][0], _D["friend"], "out", "SOL", 1.05),
            _transfer(_S["dust"][1], _D["friend"], "in", "USDC", 42, USDC),
        ] + [_transfer(_S["dust"][i + 2], sender, "in", "SOL", 0.000001) for i, sender in enumerate(_D["senders"])],
    },
    {
        "id": "clean",
        "buttonLabel": "Clean Wallet",
        "title": "Clean Wallet",
        "wallet": _C["wallet"],
        "summaryHint": "CLEAN",
        "transfers": [
            _transfer(_S["clean"][0], _C["friend"], "out", "SOL", 0.75),
            _transfer(_S["clean"][1], _C["friend"], "in", "SOL", 0.2),
            _transfer(_S["clean"][2], _C["exchange"], "out", "USDC", 60, USDC),
            _transfer(_S["clean"][3], _C["exchange"], "in", "SOL", 3.1),
            _transfer(_S["clean"][4], _C["merchant"], "out", "USDC", 18.25, USDC),
            _transfer(_S["clean"][5], _C["merchant"], "in", "SOL", 0.05),
        ],
    },
]

PASTE_FIXTURES = FIXTURES["paste"]
GUARD_FIXTURES = {"xprvPubkey": FIXTURES["xprvPubkey"], "yprvPubkey": FIXTURES["yprvPubkey"]}


def get_demo_wallet(demo_id):
    for w in DEMO_WALLETS:
        if w["id"] == demo_id:
            return w
    raise ValueError("Unknown demo wallet: %s" % demo_id)


def scan_demo_wallet(demo_id):
    demo = get_demo_wallet(demo_id)
    return analyze_transfers(demo["wallet"], demo["transfers"],
                             {"source": "demo", "demoId": demo["id"], "demoLabel": demo["title"]})
