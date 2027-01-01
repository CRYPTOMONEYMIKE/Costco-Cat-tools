"""Offline demos for the SPL Approval & Drain Checker (made-up data, no network)."""
from decimal import Decimal

DEMO_ORDER = ("delegates", "drained", "clean")
DEMO_BLURB = {
    "delegates": "a wallet with 2 active token approvals (delegates) to revoke",
    "drained": "a wallet that was swept: several tokens and SOL left in one burst, plus an Approve",
    "clean": "a wallet with no active approvals and no suspicious outbound moves",
}
# demo wallet used in reports: Demo1111111111111111111111111111111111111111


def _base(verdict):
    return {"wallet": "Demo1111111111111111111111111111111111111111", "kind": "wallet", "verdict": verdict,
            "partial": False, "notes": [], "token_accounts": 5, "active": [], "zero": [], "close": [],  # nosec B105 - public count, not a secret
            "permanent": [], "flags": [], "tx_checked": 32, "tx_listed": 40, "oldest": 1798000000,
            "newest": 1798300000, "rpc_hosts": [], "demo": True}


def demo_report(name):
    if name == "delegates":
        r = _base("RISK FOUND")
        r["active"] = [
            {"account": "DemoTokAcct1111111111111111111111111111111", "mint": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
             "delegate": "Dra1nErXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX"[:44], "program": "spl-token",
             "delegated": "1250000", "balance": "1250000"},
            {"account": "DemoTokAcct2222222222222222222222222222222", "mint": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
             "delegate": "Dra1nErXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX"[:44], "program": "spl-token",
             "delegated": "480.5", "balance": "480.5"},
        ]
        return r
    if name == "drained":
        r = _base("RISK FOUND")
        rows = [{"signature": "DemoSig1111111111111111111111111111111111111111111111111111111111", "time": 1798200000},
                {"signature": "DemoSig2222222222222222222222222222222222222222222222222222222222", "time": 1798200120}]
        r["flags"] = [
            {"kind": "sweep", "rows": rows[:1], "assets": ["SOL", "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
                                                           "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"],
             "receivers": ["FreshWa11etXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX"[:44]],
             "fresh": ["FreshWa11etXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX"[:44]]},
            {"kind": "approve", "rows": rows[1:], "event": {
                "kind": "approve", "delegate": "Dra1nErXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX"[:44],
                "mint": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "amount": "480.5", "account": None}},
        ]
        return r
    return _base("NO APPROVALS OR DRAINS FOUND")


_ = Decimal
