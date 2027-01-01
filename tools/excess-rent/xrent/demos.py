"""Offline demos for Excess Rent Finder (made-up wallets, fixed rent minimums, no network)."""
from .constants import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM
from .excess import build_excess_report

# Current minimums (live RPC, Dec 25 2026) and the pre-cut deposit for a 165-byte account.
DEMO_MIN_RENT = {165: 754_475, 170: 767_350, 175: 780_225, 179: 790_525, 182: 798_250, 191: 821_425}
OLD_165 = 2_039_280
OLD_170 = 2_052_155
DEMO_SOL_USD = 61.14

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def _fake(prefix, i):
    """Deterministic made-up base58-looking label for demo rows (not a real account)."""
    n = i * 7919 + 104729
    s = ""
    while n:
        n, r = divmod(n, 58)
        s = _B58[r] + s
    return (prefix + s + "Demo")[:8]


def _acct(i, program, space, lamports, amount, native=False, state="initialized"):
    return {"pubkey": _fake("Ac", i), "programId": program, "program": "token-2022" if program == TOKEN_2022_PROGRAM
            else "spl-token", "mint": _fake("Mt", i * 3 + 1), "amount": amount, "uiAmount": None, "state": state,
            "lamports": lamports, "space": space, "isNative": native, "owner": "demo"}


def _whale():
    rows = []
    i = 0
    for _ in range(1180):  # old empty accounts: full old deposit still sitting there
        i += 1
        rows.append(_acct(i, SPL_TOKEN_PROGRAM, 165, OLD_165, 0))
    for _ in range(390):
        i += 1
        rows.append(_acct(i, TOKEN_2022_PROGRAM, 170, OLD_170, 0))
    for _ in range(60):  # held accounts with the old deposit
        i += 1
        rows.append(_acct(i, SPL_TOKEN_PROGRAM, 165, OLD_165, 5_000_000))
    for _ in range(40):  # new accounts already at the new minimum
        i += 1
        rows.append(_acct(i, SPL_TOKEN_PROGRAM, 165, 754_475, 0))
    return rows


def _held():
    rows = []
    i = 0
    for k in range(117):
        i += 1
        prog = TOKEN_2022_PROGRAM if k % 3 == 0 else SPL_TOKEN_PROGRAM
        space = 170 if prog == TOKEN_2022_PROGRAM else 165
        rows.append(_acct(i, prog, space, 1_488_440 if space == 165 else 1_513_840, 12_000 + k))
    for _ in range(3):
        i += 1
        rows.append(_acct(i, SPL_TOKEN_PROGRAM, 165, OLD_165, 0))
    for _ in range(8):
        i += 1
        rows.append(_acct(i, SPL_TOKEN_PROGRAM, 165, 754_475, 900))
    return rows


DEMO_WALLETS = {
    "whale": {
        "id": "whale",
        "name": "Old Power-Trader Wallet",
        "blurb": "1,570 old empty accounts plus 60 old accounts that still hold tokens: about 2.0 SOL stuck as excess.",
        "accounts": _whale(),
    },
    "held": {
        "id": "held",
        "name": "Still-Holding Wallet",
        "blurb": "Almost all of its excess sits in 117 accounts that still hold tokens, which /rentreclaim does not count.",
        "accounts": _held(),
    },
}

DEMO_LINKS = {
    "scamlink": "https://claim-excess-sol-refund.xyz/claim",
}

DEMO_ORDER = ["whale", "held", "scamlink"]

DEMO_ALIASES = {
    "whale": "whale", "power": "whale", "big": "whale", "trader": "whale",
    "held": "held", "holding": "held", "still-holding": "held",
    "scamlink": "scamlink", "scam": "scamlink", "scam-link": "scamlink", "fake": "scamlink", "link": "scamlink",
}


def demo_report(demo_id):
    demo = DEMO_WALLETS[demo_id]
    return build_excess_report(demo["accounts"], DEMO_MIN_RENT, DEMO_SOL_USD)
