"""Plain-English verdicts (port of stake-check web v3 src/lib/verdict.ts, including all Kepler #2 fixes).

v1 fix 1: a missing validator no longer returns early; authority, lockup and stake-state checks still run.
v1 fix 7: an inactive stake is not told to deactivate because of its historical validator.
v2 fix: inactive + active lockup says the lockup can still block withdrawals.
"""

TITLES = {"healthy": "Healthy", "caution": "Caution", "action": "Action Needed",
          "unavailable": "Couldn't Check (RPC Unavailable)"}


def _verdict(level, summary, reasons):
    return {"level": level, "title": TITLES[level], "summary": summary, "reasons": list(reasons)}


def rpc_unavailable_verdict():
    return _verdict(
        "unavailable",
        "The public Solana servers did not answer, so this tool cannot say the stake or validator is healthy.",
        ["No live chain data was loaded.", "Try again in a minute, or check Solscan while the public RPC is busy."],
    )


def wallet_address_verdict():
    return _verdict(
        "caution",
        "This looks like a regular wallet address, not a stake account. Your staked SOL lives in a separate stake account.",
        ["Copy the stake account address from Phantom, Solflare, or Solscan.",
         "Then paste that stake account address here."],
    )


def missing_account_verdict():
    return _verdict(
        "caution",
        "No account was found at that address. Double-check that you copied the full stake account or vote account.",
        ["A brand-new unused address will also show up as missing."],
    )


def other_program_verdict(owner):
    vote_account = owner == "Vote111111111111111111111111111111111111111"
    return _verdict(
        "caution",
        "That address is a validator vote account, not a stake account. Check it as a validator instead."
        if vote_account else
        "That address exists, but it is not a stake account. It belongs to a different Solana program.",
        ["Account owner: %s" % owner, "Run /stake validator <vote account> to check this vote account."]
        if vote_account else
        ["Account owner: %s" % owner,
         "Paste a stake account address, or a validator vote account if this is a vote pubkey."],
    )


def validator_not_found_verdict():
    return _verdict(
        "caution",
        "That vote account was not in the current or delinquent validator lists. It may be inactive, unstaked, or mistyped.",
        ["Copy the vote account from a validator page, not the validator identity / node address, unless they match."],
    )


def _stake_state_reason(state):
    return {
        "Active": "This stake is Active, so it can earn rewards while the validator is voting.",
        "Activating": "This stake is still Activating. Rewards usually start after warmup finishes.",
        "Deactivating": "This stake is Deactivating. Wait until it is Inactive before you withdraw.",
        "Inactive": "This stake is already Inactive, so it is not earning new staking rewards. "
                    "You do not need to deactivate it again.",
        "Uninitialized": "This stake account is Uninitialized and is not delegated to a validator.",
    }.get(state)


def _stake_is_settled(state):
    return state in ("Inactive", "Uninitialized")


def build_stake_verdict(report):
    reasons = []
    state_reason = _stake_state_reason(report["stakeState"])
    if state_reason:
        reasons.append(state_reason)

    level = "healthy"
    validator = report.get("validator")

    if report.get("source") == "live" and report.get("validatorMissing") and report.get("votePubkey"):
        level = "caution"
        reasons.append("The stake account loaded, but the validator vote account was not in the live validator list.")
        reasons.append("Validator commission and delinquent status could not be confirmed.")

    if not _stake_is_settled(report["stakeState"]):
        if validator and validator.get("health") == "critical":
            level = "action"
            reasons.extend(validator.get("healthFlags") or [])
        elif validator and validator.get("health") == "caution":
            if level == "healthy":
                level = "caution"
            reasons.extend(validator.get("healthFlags") or [])
    elif validator:
        reasons.append("The vote account shown is historical. This inactive stake is no longer earning from that validator.")

    if report.get("authoritiesMatch") is False:
        level = "action"
        reasons.append("The withdraw authority is different from the stake authority. Only keep this setup if you "
                       "trust that withdrawer completely.")

    lockup = report.get("lockup")
    if lockup and lockup.get("active"):
        if level == "healthy":
            level = "caution"
        reasons.append("An active lockup is set. The custodian can block withdrawals until the lockup epoch or time ends.")

    if report["stakeState"] != "Active" and level == "healthy":
        level = "caution"

    if level == "action":
        return _verdict(
            "action",
            "This stake is already inactive, but a withdraw-authority or lockup detail still needs a closer look "
            "before you move the SOL."
            if report["stakeState"] == "Inactive" else
            "This stake needs a closer look. A 13-year-old version: something here can stop you from earning rewards "
            "or moving your SOL.",
            reasons,
        )
    if level == "caution":
        if report["stakeState"] == "Inactive":
            summary = ("This stake is inactive, but an active lockup can still block withdrawals until it expires or "
                       "the custodian signs."
                       if lockup and lockup.get("active") else
                       "This stake is already inactive. You can withdraw it when you are ready; there is nothing left "
                       "to deactivate.")
        else:
            summary = "This stake is readable, but one or more details deserve a second look before you leave it alone."
        return _verdict("caution", summary, reasons)
    return _verdict(
        "healthy",
        "This stake looks healthy: it is active, the validator is voting, commission is not high, and the withdraw "
        "authority matches.",
        reasons,
    )


def build_validator_verdict(validator):
    commission = validator["commission"]
    ctext = str(int(commission)) if float(commission).is_integer() else str(commission)
    if validator["health"] == "critical":
        return _verdict("action", "This validator is not a safe place to leave stake if you want rewards.",
                        validator["healthFlags"])
    if validator["health"] == "caution":
        return _verdict("caution", "This validator is voting, but the commission is high enough that you should "
                                   "compare other validators.", validator["healthFlags"])
    return _verdict("healthy", "This validator is voting and its commission is not in the caution range.",
                    ["Commission is %s%%." % ctext,
                     "It is in the current validator set, so it is not marked delinquent."])
