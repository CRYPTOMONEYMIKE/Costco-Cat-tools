"""Wallet owner classification (port of nonce-guard web v2 src/lib/ownerCheck.ts)."""
from .constants import SYSTEM_PROGRAM_ID


def classify_owner(account):
    if account is None:
        return "unfunded"
    if account.get("owner") == SYSTEM_PROGRAM_ID:
        return "system"
    return "reassigned"


def owner_headline(status, owner_program):
    if status == "unfunded":
        return "Unfunded / never used on-chain"
    if status == "system":
        return "Owner is the System Program (normal wallet)"
    return "Owner reassigned to %s" % (owner_program or "an unknown program")


def is_takeover(status):
    return status == "reassigned"
