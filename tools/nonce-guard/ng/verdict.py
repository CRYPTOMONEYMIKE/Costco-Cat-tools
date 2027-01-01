"""Verdict rules and plain-English summaries (port of nonce-guard web v2 src/lib/verdict.ts)."""


def decide_verdict(owner_status, nonce_transactions, nonce_accounts):
    if owner_status == "reassigned":
        return "compromised"
    external_authority = any(a.get("externalAuthority") for a in nonce_accounts)
    nonce_activity = len(nonce_transactions) > 0
    if external_authority or nonce_activity:
        return "caution"
    if owner_status == "unfunded":
        return "unfunded"
    return "safe"


def verdict_badge(verdict):
    return {"safe": "Safe", "caution": "Caution", "compromised": "Compromised"}.get(verdict, "Unfunded")


def verdict_title(verdict):
    if verdict == "compromised":
        return "WALLET COMPROMISED / OWNER REASSIGNED"
    if verdict == "caution":
        return "Caution: durable nonce activity found"
    if verdict == "unfunded":
        return "Unfunded / never used on-chain"
    return "Safe: no takeover and no recent nonce traps found"


def verdict_summary(result):
    if result["verdict"] == "compromised":
        warning = ("Someone else's program now controls this wallet's SOL. This is a wallet takeover. Never send SOL "
                   "to this address again. Move any remaining assets to a wallet made from a brand-new seed phrase.")
        if result.get("historyIncomplete"):
            return warning + " Recent transaction history was incomplete, but the owner takeover is already confirmed."
        return warning
    if result["verdict"] == "caution":
        external = any(a.get("externalAuthority") for a in result.get("nonceAccounts") or [])
        if external:
            return ("This wallet is still owned by the System Program, but recent history shows durable nonce activity "
                    "with an outside authority. A scammer may be holding a signature that does not expire. Do not sign "
                    "anything else from this wallet until you understand the risk.")
        return ("This wallet is still owned by the System Program, but recent history includes durable nonce "
                "transactions. Those signatures do not expire in 60-90 seconds like normal Solana signatures. Review "
                "the nonce accounts below before you trust this wallet.")
    if result["verdict"] == "unfunded":
        return ("This address has no on-chain account yet. That means it is unfunded or never used. It is not a "
                "compromise. No recent durable nonce transactions were found in the last 35 signatures.")
    return ("The wallet owner is the System Program, and the last 35 transactions show no durable nonce trap. This is "
            "not a promise that the wallet is safe forever. Older offline signatures cannot be seen until they are "
            "broadcast.")


def can_show_safe(result):
    return result.get("ok") is True and result.get("verdict") in ("safe", "unfunded")
