"""Offline demos (port of nonce-guard web v2 src/lib/demos.ts). No network request is made."""
from .constants import SYSTEM_PROGRAM_ID

DEMO_CLEAN_ADDRESS = "GDSgESGNYEJFmYpRecA1yuG8t1rcyJnuwUpMqMztGsk9"
DEMO_TAKEOVER_ADDRESS = "6mboRAMkbkE4LTheduDyxNLdDNPqf7kw15RXkLwGs5A6"
DEMO_NONCE_ADDRESS = "7TenxrBq49rka8UX9tWZJLsaoKUGRJPuieHV3ztG9vEQ"
DEMO_UNKNOWN_PROGRAM = "563aTZEbHpc6JNLfzyT69c9C2qGYGtc7jXAXa9uEReHB"
DEMO_NONCE_ACCOUNT = "HgddiNb3Se6hVUWY2geEcNPfHRfS5mJg5MUKuovJh8TL"
DEMO_EXTERNAL_AUTHORITY = "FBzupAuWEF8tEQn8skjLHvu5BSUmWFTf9QdFfpedRBNe"

DEMO_ALIASES = {
    "clean": "clean", "safe": "clean", "normal": "clean",
    "takeover": "takeover", "compromised": "takeover", "victim": "takeover",
    "nonce": "nonce", "durable": "nonce", "caution": "nonce", "suspicious": "nonce",
}


def _account(owner, lamports):
    return {"owner": owner, "lamports": lamports, "executable": False, "space": 0, "dataPreview": "",
            "parsedProgram": None}


def load_demo(demo_id):
    if demo_id == "clean":
        return {"ok": True, "demo": True, "address": DEMO_CLEAN_ADDRESS, "verdict": "safe", "ownerStatus": "system",
                "ownerProgram": SYSTEM_PROGRAM_ID, "account": _account(SYSTEM_PROGRAM_ID, 1_250_000_000),
                "nonceTxCount": 0, "nonceTransactions": [], "nonceAccounts": [], "signaturesChecked": 8,
                "rpcEndpoint": None, "historyIncomplete": False}
    if demo_id == "takeover":
        return {"ok": True, "demo": True, "address": DEMO_TAKEOVER_ADDRESS, "verdict": "compromised",
                "ownerStatus": "reassigned", "ownerProgram": DEMO_UNKNOWN_PROGRAM,
                "account": _account(DEMO_UNKNOWN_PROGRAM, 420_000_000), "nonceTxCount": 0, "nonceTransactions": [],
                "nonceAccounts": [], "signaturesChecked": 4, "rpcEndpoint": None, "historyIncomplete": False}
    return {
        "ok": True, "demo": True, "address": DEMO_NONCE_ADDRESS, "verdict": "caution", "ownerStatus": "system",
        "ownerProgram": SYSTEM_PROGRAM_ID, "account": _account(SYSTEM_PROGRAM_ID, 880_000_000),
        "nonceTxCount": 1,
        "nonceTransactions": [{
            "signature": "DemoNonceAdvance1111111111111111111111111111111111111111111111111",
            "kinds": ["advanceNonce"],
            "firstInstructionIsAdvanceNonce": True,
            "nonceAccounts": [DEMO_NONCE_ACCOUNT],
            "authorities": [DEMO_EXTERNAL_AUTHORITY],
        }],
        "nonceAccounts": [{
            "address": DEMO_NONCE_ACCOUNT, "exists": True, "authority": DEMO_EXTERNAL_AUTHORITY,
            "blockhash": "DemoBlockhash1111111111111111111111111111111", "lamports": 1_500_000,
            "authorityIsWallet": False, "externalAuthority": True,
        }],
        "signaturesChecked": 12, "rpcEndpoint": None, "historyIncomplete": False,
    }
