"""Demo wallets (faithful port of rent-reclaim web lib/demos.ts)."""
from .constants import SPL_TOKEN_PROGRAM, STANDARD_ATA_LAMPORTS, TOKEN_2022_PROGRAM
from .demo_keys import DEMO_KEYS
from .rent import build_rent_report

MINTS = {
    "sampleA": "pYTgqppLWYruHUfDiV7JRC8VL8KMLVoYeRtJCCDJSHk",
    "sampleB": "7TfXMj8vzkUvXfCquwbChL9iB8ZT1Vz7BczV5YYREvnh",
    "sampleC": "6yS4gcNnhoYoBm4WxDrEDFHgvFhoHGi3syAh95Z5xdk4",
    "sampleD": "FcfsFFM1TkSu8ZmBjmFNsiw4ZUTRvksFimy4T1Au6upn",
    "frozenA": "Ey1LbL4PSiecyhHRwLLEUk8jeA1u65q43RpazgwFcKbn",
    "frozenB": "FMaveTTNNeWKzrUk3RJqkpbwXkNNoeA4Unzq1FytqZzB",
    "frozenC": "GG9QJs68xD41Zw2yX5Nm2R1syu8wCYXPmf1Ttm97iRWS",
    "frozenD": "5PxnbjmDJy6e9LwSQAgDAJYTy8Sg3VDRFmFdchRn3bLy",
    "frozenE": "AT2QNVSNLYFMRzsjB1hZJsKQuqinw4z3NfQEszLqD8ph",
    "dustA": "2dPRNE3WJUN7x2cZv3YLHoCQr61hsbaGbRPhCVaWCh57",
    "dustB": "4HDBWeKCYKjkFwDRz8cC5HSALXsU2keguNpgeP2yXeNA",
}


def _account(pubkey, program_id, mint, amount, decimals=None, ui_amount=None, state=None, lamports=None,
             is_native=None):
    if ui_amount is None:
        ui_amount = 0 if amount == "0" else float(amount) / 1_000_000
    return {
        "pubkey": pubkey,
        "programId": program_id,
        "mint": mint,
        "amount": amount,
        "decimals": 6 if decimals is None else decimals,
        "uiAmount": ui_amount,
        "state": "initialized" if state is None else state,
        "lamports": STANDARD_ATA_LAMPORTS if lamports is None else lamports,
        "isNative": False if is_native is None else is_native,
    }


def _trader_accounts():
    accounts = []
    for i in range(64):
        accounts.append(_account(DEMO_KEYS["trader-spl"][i], SPL_TOKEN_PROGRAM, MINTS["sampleA"], "0"))
    for i in range(18):
        accounts.append(_account(DEMO_KEYS["trader-t22"][i], TOKEN_2022_PROGRAM, MINTS["sampleB"], "0"))
    accounts.append(_account(DEMO_KEYS["dust"][0], SPL_TOKEN_PROGRAM, MINTS["dustA"], "1200", ui_amount=0.0012))
    accounts.append(_account(DEMO_KEYS["dust"][1], TOKEN_2022_PROGRAM, MINTS["dustB"], "400", ui_amount=0.0004))
    accounts.append(_account(DEMO_KEYS["held"][0], SPL_TOKEN_PROGRAM, MINTS["sampleC"], "250000000", ui_amount=250))
    accounts.append(_account(DEMO_KEYS["held"][1], SPL_TOKEN_PROGRAM, MINTS["sampleD"], "80000000", ui_amount=80))
    return accounts


def _clean_accounts():
    return [
        _account(DEMO_KEYS["clean"][0], SPL_TOKEN_PROGRAM, MINTS["sampleC"], "150000000", ui_amount=150),
        _account(DEMO_KEYS["clean"][1], TOKEN_2022_PROGRAM, MINTS["sampleD"], "42000000", ui_amount=42),
    ]


def _frozen_accounts():
    accounts = []
    # 8 empty SPL: 3 frozen, 5 closeable
    for i in range(8):
        accounts.append(_account(DEMO_KEYS["frozen-spl"][i], SPL_TOKEN_PROGRAM,
                                 MINTS["frozenA"] if i < 3 else MINTS["sampleA"], "0",
                                 state="frozen" if i < 3 else "initialized"))
    # 4 empty Token-2022: 2 frozen, 2 closeable
    for i in range(4):
        accounts.append(_account(DEMO_KEYS["frozen-t22"][i], TOKEN_2022_PROGRAM,
                                 MINTS["frozenB"] if i < 2 else MINTS["sampleB"], "0",
                                 state="frozen" if i < 2 else "initialized"))
    accounts.append(_account(DEMO_KEYS["dust"][2], SPL_TOKEN_PROGRAM, MINTS["dustA"], "900", ui_amount=0.0009))
    return accounts


DEMO_WALLETS = {
    "trader": {
        "id": "trader",
        "name": "Active Memecoin Trader",
        "blurb": "64 empty SPL accounts and 18 empty Token-2022 accounts, about 0.167 SOL locked in rent.",
        "address": "4ob5vsWSvoA8CVJX7V5TjZXT9HeHyTeBVTCgtnjVQQrS",
        "solBalanceLamports": 1_420_000_000,
        "accounts": _trader_accounts(),
        "priceByMint": {MINTS["dustA"]: 0.02, MINTS["dustB"]: 0.01, MINTS["sampleC"]: 0.04, MINTS["sampleD"]: 0.08},
    },
    "clean": {
        "id": "clean",
        "name": "Clean Minimal Wallet",
        "blurb": "0 empty accounts. Nothing to reclaim.",
        "address": "Hvd3A47vNxV8c1bPaR3iwbaviQyXg2A71hoTqRq5qFV3",
        "solBalanceLamports": 860_000_000,
        "accounts": _clean_accounts(),
        "priceByMint": {MINTS["sampleC"]: 0.04, MINTS["sampleD"]: 0.08},
    },
    "frozen": {
        "id": "frozen",
        "name": "Frozen-Trap Wallet",
        "blurb": "12 empty accounts, 5 of them frozen by scam mints. Frozen accounts cannot be closed.",
        "address": "EV7gjd3N4xNGZwhgZshWg88owoN6mT5UHh38NRMFqrVg",
        "solBalanceLamports": 310_000_000,
        "accounts": _frozen_accounts(),
        "priceByMint": {MINTS["dustA"]: 0.02},
    },
}

DEMO_ORDER = ["trader", "clean", "frozen"]

# Telegram aliases. "big-bag" is the big active-trader demo (82 empty accounts).
DEMO_ALIASES = {
    "trader": "trader", "big-bag": "trader", "bigbag": "trader", "big_bag": "trader", "big": "trader",
    "active": "trader", "clean": "clean", "minimal": "clean", "frozen": "frozen", "frozen-trap": "frozen",
    "frozentrap": "frozen",
}


def demo_report(demo_id, sol_usd):
    demo = DEMO_WALLETS[demo_id]
    return build_rent_report(demo["accounts"], sol_usd, demo["priceByMint"])
