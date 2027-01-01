"""Plain-English Telegram rendering for Unlock Watch (text version of the web v2 result panel).

Label-safe: no @ mentions, no links. Public addresses are shown shortened.
"""
from .constants import DISCLAIMER
from .format import (format_exact_amount, format_percent, format_token_amount, format_utc, raw_to_ui,
                     shorten_address)
from .verdict import build_verdict

TITLE = "\U0001F513 UNLOCK WATCH"
MAX_VAULTS = 8
MAX_EVENTS = 4


def usage():
    return "\n".join([
        TITLE + " - token unlock and vesting watch", "",
        "Type: /unlockwatch <Solana token mint>",
        "Alias: /unlocks <Solana token mint>. A Solscan token link also works.",
        "Example (live): /unlockwatch JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN", "",
        "It looks for Jupiter Lock and Streamflow vaults among the top 100 holders, how much of the supply they "
        "hold, and when the next cliff or unlock hits (dates in UTC).", "",
        "Offline examples: /unlockwatch demo cliff \u00B7 /unlockwatch demo clear", "",
        "Related: /locks is the older token locks check.", "",
        "Send a PUBLIC token mint only, never a seed phrase or private key.", "", DISCLAIMER])


def demo_list():
    return "\n".join([TITLE + " - offline examples", "",
                      "\u2022 /unlockwatch demo cliff - Upcoming cliff unlock (Example / Replay Data)",
                      "\u2022 /unlockwatch demo clear - No locks found in top 100 (Example / Replay Data)", "",
                      DISCLAIMER])


def program_label(v):
    return "Jupiter Lock" if v["program"] == "jupiter-lock" else "Streamflow"


def _timeline(result):
    cov = result["coverage"]
    dec = cov["decimals"]
    lines = ["", "UNLOCK TIMELINE (dates in UTC)"]
    vaults = result["vaults"]
    for v in vaults[:MAX_VAULTS]:
        lines.append("")
        head = program_label(v) + (" \u00B7 Example / Replay Data" if v.get("synthetic") else "")
        lines.append(head)
        lines.append(format_utc(v["nextUnlock"]["timestamp"]) if v["nextUnlock"]
                     else "No future unlock left on this schedule")
        nxt = v["nextUnlock"]
        claim = raw_to_ui(v["claimableNowRaw"], dec) if v["claimableNowRaw"] is not None else None
        if nxt and v["decoded"]:
            amt = raw_to_ui(nxt["amountRaw"], dec)
            lines.append("Next amount: %s (%s) \u00B7 %s" % (format_token_amount(amt), format_exact_amount(amt),
                                                           nxt["kind"]))
        elif claim is not None and claim > 0:
            lines.append("Already claimable: %s (%s)" % (format_token_amount(claim), format_exact_amount(claim)))
        else:
            lines.append("No upcoming amount decoded")
        lines.append("Vault balance: %s (%s of supply) \u00B7 holder rank #%s" % (
            format_exact_amount(v["balanceUi"]), format_percent(v["balanceUi"], cov["supplyUi"]), v["holderRank"]))
        if not v.get("synthetic"):
            lines.append("Vault: " + shorten_address(v["address"]))
        flags = []
        if v["cancelable"] is not None:
            flags.append("cancelable: " + ("yes" if v["cancelable"] else "no"))
        if v["cancelled"]:
            flags.append("cancelled: yes")
        if flags:
            lines.append(", ".join(flags).capitalize())
        lines.append(v["scheduleNote"])
        events = v.get("upcomingEvents") or []
        if len(events) > 1:
            for ev in events[:MAX_EVENTS]:
                lines.append("  \u2022 %s \u00B7 %s (%s)" % (format_utc(ev["timestamp"]),
                                                           format_token_amount(raw_to_ui(ev["amountRaw"], dec)),
                                                           ev["kind"]))
            if len(events) > MAX_EVENTS:
                lines.append("  \u2022 +%d more scheduled" % (len(events) - MAX_EVENTS))
        if v.get("forensicCaveat"):
            lines.append("Note: " + v["forensicCaveat"])
    if len(vaults) > MAX_VAULTS:
        lines.append("")
        lines.append("+%d more vaults not shown." % (len(vaults) - MAX_VAULTS))
    return lines


def render_result(result):
    verdict = build_verdict(result)
    icon = {"locks": "\U0001F512", "clear": "\u2705"}.get(verdict["tone"], "\u23F3")
    lines = [TITLE]
    if result.get("replay"):
        lines.append("Example / Replay Data - not live on-chain data.")
    lines.append("")
    if not result.get("replay"):
        lines.append("Mint: " + shorten_address(result["mint"]))
        lines.append("")
    lines.append(icon + " " + verdict["headline"])
    lines += verdict["paragraphs"]
    if result["status"] == "success" and result["vaults"]:
        lines += _timeline(result)
    if result["status"] == "success" and not result.get("replay"):
        cov = result["coverage"]
        lines += ["", "Checked %d of the top %d holders. Supply source: %s." % (
            cov["holdersChecked"], cov["holdersReturned"], cov["supplySource"].replace("https://", ""))]
    lines += ["", DISCLAIMER]
    return "\n".join(lines)


def render(outcome):
    status = outcome.get("status")
    if status in ("success", "unavailable"):
        return render_result(outcome)
    if status == "usage":
        return usage()
    if status == "demo-list":
        return demo_list()
    if status == "blocked":
        return TITLE + "\n\n\U0001F6D1 " + outcome["message"] + "\n\n" + DISCLAIMER
    if status == "invalid":
        v = build_verdict(outcome)
        return TITLE + "\n\n" + v["headline"] + ". " + outcome["message"] + "\n\nType /unlockwatch to see how to " \
            "use it.\n\n" + DISCLAIMER
    return TITLE + "\n\n" + DISCLAIMER
