"""Verdict text (port of web v2 src/lib/verdict.ts, including the v2 24-hour unlock wave fix)."""
from .constants import NO_VAULTS_HEADLINE, UNAVAILABLE_HEADLINE
from .format import format_exact_amount, format_percent, format_token_amount, format_utc, raw_to_ui

MAX_SAFE_INTEGER = 2 ** 53 - 1


def _sum_raw(vaults, key):
    total = 0
    for v in vaults:
        value = v[key]
        if value is None:
            return None
        total += value
    return total


def _event_amount_ui(vault, amount_raw, decimals):
    if not vault["decoded"]:
        return vault["balanceUi"]
    return raw_to_ui(amount_raw, decimals)


def summarize_unlock_wave(vaults, decimals):
    """Sum every vault whose next unlock falls inside the first 24-hour wave (inclusive of +24h)."""
    dated = sorted([v for v in vaults if v["nextUnlock"] is not None], key=lambda v: v["nextUnlock"]["timestamp"])
    if not dated:
        return None
    first = dated[0]
    window_end = first["nextUnlock"]["timestamp"] + 24 * 60 * 60
    amount_ui = 0
    count = 0
    for v in dated:
        ev = v["nextUnlock"]
        if not ev or ev["timestamp"] > window_end:
            continue
        amount_ui += _event_amount_ui(v, ev["amountRaw"], decimals)
        count += 1
    return {"timestamp": first["nextUnlock"]["timestamp"], "amountUi": amount_ui, "vaultCount": count}


def build_verdict(result):
    status = result["status"]
    if status == "blocked":
        return {"tone": "blocked", "headline": "Secret input rejected", "paragraphs": [result["message"]],
                "nextUnlockLabel": None}
    if status == "invalid":
        return {"tone": "invalid", "headline": "That mint address is not valid", "paragraphs": [result["message"]],
                "nextUnlockLabel": None}
    if status == "unavailable":
        reason = result.get("reason")
        return {
            "tone": "unavailable",
            "headline": UNAVAILABLE_HEADLINE,
            "paragraphs": [
                "The public holder list or a Solana RPC did not answer, so this check cannot say whether lock vaults "
                "are present.",
                "A failed check is not a clean bill of health. Try again in a minute.",
                ("Detail: " + reason) if reason and reason != UNAVAILABLE_HEADLINE
                else "No lock result was recorded for this mint.",
            ],
            "nextUnlockLabel": None,
        }

    vaults = result["vaults"]
    cov = result["coverage"]
    missing_note = None
    if cov["accountsMissing"] > 0:
        missing_note = ("%d of the top holder accounts had no on-chain account data (such as empty PDAs or closed "
                        "accounts), so this check may have missed a vault." % cov["accountsMissing"])

    if len(vaults) == 0:
        paras = ["This check looked at %d of the top %d holders for this mint."
                 % (cov["holdersChecked"], cov["holdersReturned"])]
        if missing_note:
            paras.append(missing_note)
        paras.append("That only means none of those top holders were Jupiter Lock or Streamflow vaults. Smaller "
                     "vaults, or vaults outside the top 100, can still exist.")
        paras.append("It is still worth reading the project's own unlock notes, and checking again later if a large "
                     "wallet suddenly appears.")
        return {"tone": "clear", "headline": NO_VAULTS_HEADLINE, "paragraphs": paras, "nextUnlockLabel": None}

    held = 0
    for v in vaults:
        held += v["balanceUi"]
    held_pct = format_percent(held, cov["supplyUi"])
    still_raw = _sum_raw(vaults, "stillTimeLockedRaw")
    claim_raw = _sum_raw(vaults, "claimableNowRaw")
    nxt = summarize_unlock_wave(vaults, cov["decimals"])
    n = len(vaults)
    paras = [
        "We found %d lock or vesting vault%s among the top 100 holders." % (n, "" if n == 1 else "s"),
        "Those vaults still hold about %s tokens (%s), which is %s of the total supply."
        % (format_token_amount(held), format_exact_amount(held), held_pct),
    ]
    if still_raw is not None and claim_raw is not None:
        still_ui = raw_to_ui(still_raw, cov["decimals"])
        claim_ui = raw_to_ui(claim_raw, cov["decimals"])
        paras.append("About %s of that is still time-locked, so the recipient cannot take it yet. About %s is already "
                     "unlocked and could be claimed now." % (format_token_amount(still_ui), format_token_amount(claim_ui)))
    else:
        paras.append("At least one vault was detected without a fully readable schedule, so the locked-versus-claimable "
                     "split is incomplete. The timeline still shows the vault balance.")
    if nxt:
        if nxt["vaultCount"] > 1:
            paras.append("The next unlock wave starts %s. %d vaults unlock within 24 hours, totaling about %s tokens "
                         "(%s of supply)." % (format_utc(nxt["timestamp"]), nxt["vaultCount"],
                                              format_token_amount(nxt["amountUi"]),
                                              format_percent(nxt["amountUi"], cov["supplyUi"])))
        else:
            paras.append("The next major unlock is %s. About %s tokens (%s of supply) become claimable around then."
                         % (format_utc(nxt["timestamp"]), format_token_amount(nxt["amountUi"]),
                            format_percent(nxt["amountUi"], cov["supplyUi"])))
        paras.append("For a buyer, that date matters because newly claimable tokens can be moved or sold after the "
                     "recipient claims them. A lock is a timer, not a promise that the tokens will never reach the "
                     "market.")
    else:
        paras.append("No future unlock date is left on the decoded schedules. Tokens still sitting in a vault may "
                     "already be claimable, or the schedule could not be read.")
    if missing_note:
        paras.append(missing_note)
    paras.append("This check only inspected the top 100 holders. It is a flashlight, not a full map of every lock on "
                 "Solana.")
    return {
        "tone": "locks",
        "headline": "%d lock vault%s found in the top 100 holders" % (n, "" if n == 1 else "s"),
        "paragraphs": paras,
        "nextUnlockLabel": format_utc(nxt["timestamp"]) if nxt else None,
    }
