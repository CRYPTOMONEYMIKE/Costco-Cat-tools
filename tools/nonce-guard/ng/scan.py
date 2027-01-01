"""Wallet scan (port of nonce-guard web v2 src/lib/scan.ts).

1. getAccountInfo -> owner is System Program (normal), missing (unfunded) or reassigned (takeover).
2. getSignaturesForAddress (last 35). A funded wallet with blank history from the pocket.network fallback is NOT Safe.
3. getTransaction for each signature (220 ms throttle); any null / failed read -> read failure.
4. Referenced nonce accounts are read to see who holds the nonce authority.
v2 fix: once ownerStatus == "reassigned" is confirmed, a later history / tx / nonce-account failure never downgrades
the takeover to a generic read error; the compromised verdict is returned with historyIncomplete = True.
"""
import time

from .constants import READ_FAILURE_MESSAGE, SIGNATURE_LIMIT, TX_THROTTLE_MS
from .nonce_parse import parse_nonce_account_data, parse_nonce_transaction
from .owner_check import classify_owner
from .verdict import decide_verdict


def read_failure(address):
    return {"ok": False, "demo": False, "address": address, "verdict": "error", "message": READ_FAILURE_MESSAGE}


def compromised_with_incomplete_history(address, takeover, nonce_transactions=None, nonce_accounts=None,
                                        signatures_checked=0):
    nonce_transactions = nonce_transactions or []
    snapshot = takeover["snapshot"]
    return {
        "ok": True,
        "demo": False,
        "address": address,
        "verdict": "compromised",
        "ownerStatus": "reassigned",
        "ownerProgram": snapshot.get("owner") if snapshot else None,
        "account": snapshot,
        "nonceTxCount": len(nonce_transactions),
        "nonceTransactions": nonce_transactions,
        "nonceAccounts": nonce_accounts or [],
        "signaturesChecked": signatures_checked,
        "rpcEndpoint": takeover["endpoint"],
        "historyIncomplete": True,
    }


def nonce_view_from_account(address, wallet, snapshot, raw):
    if not snapshot:
        return {"address": address, "exists": False, "authority": None, "blockhash": None, "lamports": None,
                "authorityIsWallet": None, "externalAuthority": False}
    root = raw if isinstance(raw, dict) else None
    parsed = parse_nonce_account_data(root.get("value") if root else None)
    authority = parsed["authority"]
    return {
        "address": address,
        "exists": True,
        "authority": authority,
        "blockhash": parsed["blockhash"],
        "lamports": snapshot.get("lamports"),
        "authorityIsWallet": None if authority is None else authority == wallet,
        "externalAuthority": bool(authority and authority != wallet),
    }


def _default_sleep(ms):
    time.sleep(ms / 1000.0)


def scan_wallet(address, deps, sleep=None):
    """deps: object with get_account_info / get_signatures_for_address / get_transaction (NonceGuardClient)."""
    wait = sleep or getattr(deps, "sleep", None) or _default_sleep
    confirmed = None
    try:
        wallet_account = deps.get_account_info(address)
        owner_status = classify_owner(wallet_account["snapshot"])
        if owner_status == "reassigned":
            confirmed = {"snapshot": wallet_account["snapshot"], "endpoint": wallet_account["endpoint"]}

        history = deps.get_signatures_for_address(address, SIGNATURE_LIMIT)
        snapshot = wallet_account["snapshot"]

        # A funded wallet with a blank history from a weak fallback is not a Safe result.
        if (len(history["signatures"]) == 0 and snapshot and (snapshot.get("lamports") or 0) > 0
                and "pocket.network" in history["endpoint"]):
            if confirmed:
                return compromised_with_incomplete_history(address, confirmed)
            return read_failure(address)

        nonce_transactions = []
        sigs = history["signatures"]
        for i, signature in enumerate(sigs):
            tx = deps.get_transaction(signature)
            if tx is None:
                if confirmed:
                    return compromised_with_incomplete_history(address, confirmed, nonce_transactions, [], i)
                return read_failure(address)
            hit = parse_nonce_transaction(signature, tx)
            if hit:
                nonce_transactions.append(hit)
            if i < len(sigs) - 1:
                wait(TX_THROTTLE_MS / 1000.0)

        nonce_addresses = []
        for hit in nonce_transactions:
            for a in hit["nonceAccounts"]:
                if a not in nonce_addresses:
                    nonce_addresses.append(a)
        nonce_accounts = []
        for nonce_address in nonce_addresses:
            nonce_account = deps.get_account_info(nonce_address)
            nonce_accounts.append(nonce_view_from_account(nonce_address, address, nonce_account["snapshot"],
                                                          nonce_account["raw"]))

        verdict = decide_verdict(owner_status, nonce_transactions, nonce_accounts)
        return {
            "ok": True,
            "demo": False,
            "address": address,
            "verdict": verdict,
            "ownerStatus": owner_status,
            "ownerProgram": snapshot.get("owner") if snapshot else None,
            "account": snapshot,
            "nonceTxCount": len(nonce_transactions),
            "nonceTransactions": nonce_transactions,
            "nonceAccounts": nonce_accounts,
            "signaturesChecked": len(sigs),
            "rpcEndpoint": wallet_account["endpoint"],
            "historyIncomplete": False,
        }
    except Exception:
        if confirmed:
            return compromised_with_incomplete_history(address, confirmed)
        return read_failure(address)
