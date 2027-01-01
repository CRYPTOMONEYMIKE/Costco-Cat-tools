"""Validator vote account scoring (port of stake-check web v3 src/lib/validator.ts) plus concentration info."""

from .stake import as_bigint

# Concentration is shown as information only; it never changes the approved v3 verdict level.
CONCENTRATION_NOTE_SHARE = 0.01   # >= 1% of all activated stake: mention it
SUPERMAJORITY_NOTE_SHARE = 0.33   # >= 33.3%: one validator alone could halt finality if it stopped voting


def score_validator_health(commission, delinquent):
    flags = []
    if delinquent:
        flags.append("This validator is delinquent, so it is earning 0% staking rewards right now.")
    if commission >= 100:
        flags.append("Zero-Reward / 100% Commission Trap: the validator keeps every reward.")
    elif commission > 10:
        flags.append("Caution: commission is %s%%, which is higher than 10%%." % _num(commission))
    if delinquent or commission >= 100:
        return {"level": "critical", "flags": flags}
    if commission > 10:
        return {"level": "caution", "flags": flags}
    return {"level": "healthy", "flags": flags}


def _num(v):
    return str(int(v)) if isinstance(v, (int, float)) and float(v).is_integer() else str(v)


def to_epoch_credits(rows):
    out = []
    if not isinstance(rows, list):
        return out
    for row in rows:
        if not (isinstance(row, list) and len(row) >= 3):
            continue
        current = as_bigint(row[1]) or 0
        previous = as_bigint(row[2]) or 0
        earned = current - previous if current >= previous else 0
        out.append({"epoch": row[0], "credits": str(current), "previousCredits": str(previous), "earned": str(earned)})
    return out


def find_vote_account(vote_accounts, vote_pubkey):
    for item in vote_accounts.get("current") or []:
        if isinstance(item, dict) and item.get("votePubkey") == vote_pubkey:
            return {"record": item, "delinquent": False}
    for item in vote_accounts.get("delinquent") or []:
        if isinstance(item, dict) and item.get("votePubkey") == vote_pubkey:
            return {"record": item, "delinquent": True}
    return None


def find_by_node_identity(vote_accounts, node_pubkey):
    """A validator identity (node) address pasted by mistake: find its vote account."""
    for group, delinq in (("current", False), ("delinquent", True)):
        for item in vote_accounts.get(group) or []:
            if isinstance(item, dict) and item.get("nodePubkey") == node_pubkey:
                return {"record": item, "delinquent": delinq}
    return None


def total_activated_stake(vote_accounts):
    total = 0
    for item in list(vote_accounts.get("current") or []) + list(vote_accounts.get("delinquent") or []):
        if isinstance(item, dict):
            total += as_bigint(item.get("activatedStake")) or 0
    return total


def rank_by_stake(vote_accounts, vote_pubkey):
    rows = [v for v in list(vote_accounts.get("current") or []) + list(vote_accounts.get("delinquent") or [])
            if isinstance(v, dict)]
    rows.sort(key=lambda v: -(as_bigint(v.get("activatedStake")) or 0))
    for i, v in enumerate(rows):
        if v.get("votePubkey") == vote_pubkey:
            return i + 1, len(rows)
    return None, len(rows)


def to_validator_snapshot(record, delinquent, network_stake_lamports):
    activated = as_bigint(record.get("activatedStake")) or 0
    commission = record.get("commission")
    if not isinstance(commission, (int, float)) or isinstance(commission, bool):
        commission = 0
    health = score_validator_health(commission, delinquent)
    share = None
    if network_stake_lamports and network_stake_lamports > 0:
        share = activated / network_stake_lamports
    bps = record.get("inflationRewardsCommissionBps")
    return {
        "votePubkey": record.get("votePubkey"),
        "nodePubkey": record.get("nodePubkey"),
        "commission": commission,
        "commissionBps": bps if isinstance(bps, (int, float)) and not isinstance(bps, bool) else None,
        "delinquent": bool(delinquent),
        "activatedStakeLamports": activated,
        "activatedStakeShare": share,
        "lastVote": record.get("lastVote"),
        "rootSlot": record.get("rootSlot"),
        "epochCredits": to_epoch_credits(record.get("epochCredits")),
        "health": health["level"],
        "healthFlags": health["flags"],
    }


def concentration_notes(snapshot):
    share = snapshot.get("activatedStakeShare")
    if share is None:
        return []
    pct = share * 100
    notes = ["Concentration: this validator holds %.2f%% of all activated stake on Solana." % pct]
    if share >= SUPERMAJORITY_NOTE_SHARE:
        notes.append("That is over 33%, which is a lot of the network in one validator. Spreading stake across "
                     "validators helps keep Solana decentralized.")
    elif share >= CONCENTRATION_NOTE_SHARE:
        notes.append("Large validators are reliable, but spreading stake across smaller healthy validators helps "
                     "keep Solana decentralized.")
    return notes
