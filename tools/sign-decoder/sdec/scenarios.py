"""Built-in demo scenarios (port of web lib/scenarios.ts)."""
import base64

from .analyze import analyze_raw_bytes
from .base58 import decode_base58
from .encode_tx import encode_legacy_transaction, fake_pubkey
from .programs import COMPUTE_BUDGET_PROGRAM, JUPITER_V6_PROGRAM, MEMO_PROGRAM, SYSTEM_PROGRAM, TOKEN_PROGRAM

BLOCKHASH = fake_pubkey(90)
VICTIM = fake_pubkey(1)
ATTACKER = fake_pubkey(2)
VICTIM_TOKEN = fake_pubkey(3)
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
NONCE = fake_pubkey(5)
JUPITER_USER_DEST = fake_pubkey(6)


def _u32(n):
    return int(n).to_bytes(4, "little")


def _u64(n):
    return int(n).to_bytes(8, "little")


def system_transfer(frm, to, lamports):
    return {"programId": SYSTEM_PROGRAM, "accounts": [{"pubkey": frm, "signer": True, "writable": True},
                                                      {"pubkey": to, "writable": True}],
            "data": _u32(2) + _u64(lamports)}


def system_assign(account, owner):
    return {"programId": SYSTEM_PROGRAM, "accounts": [{"pubkey": account, "signer": True, "writable": True}],
            "data": _u32(1) + decode_base58(owner)}


def authorize_nonce(nonce, authority, new_authority):
    return {"programId": SYSTEM_PROGRAM,
            "accounts": [{"pubkey": nonce, "writable": True},
                         {"pubkey": "SysvarRecentB1ockHashes11111111111111111111"},
                         {"pubkey": authority, "signer": True}],
            "data": _u32(7) + decode_base58(new_authority)}


def set_authority(account, current, nxt):
    return {"programId": TOKEN_PROGRAM, "accounts": [{"pubkey": account, "writable": True},
                                                     {"pubkey": current, "signer": True}],
            "data": bytes([6, 2, 1]) + decode_base58(nxt)}


def approve_checked(source, mint, delegate, owner, amount, decimals):
    return {"programId": TOKEN_PROGRAM,
            "accounts": [{"pubkey": source, "writable": True}, {"pubkey": mint}, {"pubkey": delegate},
                         {"pubkey": owner, "signer": True}],
            "data": bytes([13]) + _u64(amount) + bytes([decimals])}


def memo(text):
    return {"programId": MEMO_PROGRAM, "accounts": [], "data": text.encode("utf-8")}


def compute_limit(units):
    return {"programId": COMPUTE_BUDGET_PROGRAM, "accounts": [], "data": bytes([2]) + _u32(units)}


def compute_price(micro):
    return {"programId": COMPUTE_BUDGET_PROGRAM, "accounts": [], "data": bytes([3]) + _u64(micro)}


def token_transfer_checked(source, mint, dest, owner, amount, decimals):
    return {"programId": TOKEN_PROGRAM,
            "accounts": [{"pubkey": source, "writable": True}, {"pubkey": mint}, {"pubkey": dest, "writable": True},
                         {"pubkey": owner, "signer": True}],
            "data": bytes([12]) + _u64(amount) + bytes([decimals])}


def _legacy(ixs):
    return encode_legacy_transaction(VICTIM, BLOCKHASH, ixs)


SCENARIOS = [
    {"id": "fake-airdrop", "aliases": ("airdrop", "fake", "claim"), "title": "Fake Airdrop Claim",
     "blurb": "A friendly \u201cClaim 5,000 $BONK\u201d memo hiding a SOL drain and a token takeover.",
     "build": lambda: _legacy([memo("Claim 5,000 $BONK"), system_transfer(VICTIM, ATTACKER, 2_500_000_000),
                               set_authority(VICTIM_TOKEN, VICTIM, ATTACKER)])},
    {"id": "wallet-takeover", "aliases": ("takeover",), "title": "Wallet Takeover",
     "blurb": "System Assign plus AuthorizeNonce: a durable nonce trap that can empty a wallet later.",
     "build": lambda: _legacy([authorize_nonce(NONCE, VICTIM, ATTACKER), system_assign(VICTIM, ATTACKER)])},
    {"id": "unlimited-delegate", "aliases": ("delegate", "unlimited", "approve"), "title": "Unlimited Token Delegate",
     "blurb": "ApproveChecked lets a spender move all of your USDC later, without another signature.",
     "build": lambda: _legacy([approve_checked(VICTIM_TOKEN, USDC_MINT, ATTACKER, VICTIM, 2 ** 64 - 1, 6)])},
    {"id": "clean-jupiter", "aliases": ("clean", "jupiter", "swap"), "title": "Clean Jupiter Swap",
     "blurb": "A normal swap: compute budget, a Jupiter route, and a token transfer. Learn the difference.",
     "build": lambda: _legacy([
         compute_limit(200_000), compute_price(5_000),
         {"programId": JUPITER_V6_PROGRAM,
          "accounts": [{"pubkey": VICTIM, "signer": True, "writable": True},
                       {"pubkey": VICTIM_TOKEN, "writable": True}, {"pubkey": JUPITER_USER_DEST, "writable": True}],
          "data": bytes([0xE5, 0x17, 0xCB, 0x97, 0x7A, 0xE3, 0xAD, 0x2A, 1, 0, 0, 0])},
         token_transfer_checked(VICTIM_TOKEN, USDC_MINT, JUPITER_USER_DEST, VICTIM, 25_000_000, 6)])},
]


def find_scenario(name):
    name = (name or "").strip().lower()
    for s in SCENARIOS:
        if name == s["id"] or name in s["aliases"]:
            return s
    return None


def load_scenario(sid):
    scenario = next((s for s in SCENARIOS if s["id"] == sid), None)
    if scenario is None:
        raise ValueError("Unknown scenario %s" % sid)
    data = scenario["build"]()
    analysis = analyze_raw_bytes(data, {"source": "scenario", "scenarioId": scenario["id"],
                                        "scenarioTitle": scenario["title"]})
    return {"scenario": scenario, "analysis": analysis, "base64": base64.b64encode(data).decode("ascii")}
