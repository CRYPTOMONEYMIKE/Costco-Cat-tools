"""Plain-English Telegram rendering for Sandwich Check (text version of the web v2 result panel).

Label-safe: no @ mentions, no links. Public addresses and signatures are shown shortened.
"""
from .constants import DISCLAIMER
from .loss_estimate import format_hero_loss, format_usd
from .report_format import format_check_row

TITLE = "\U0001F96A SANDWICH CHECK"
MAX_HITS = 3
MAX_ROWS = 8
MODE_LABEL = {"wallet": "Wallet swap check", "transaction": "Single transaction check", "pool": "Token / pool block check"}


def short(value):
    value = str(value or "")
    if len(value) <= 12:
        return value
    return value[:4] + "\u2026" + value[-4:]


def usage():
    return "\n".join([
        TITLE + " - was I sandwiched? (MEV check)", "",
        "Type one of these:",
        "\u2022 /sandwichcheck <public wallet> - checks up to 25 recent swap blocks of that wallet",
        "\u2022 /sandwichcheck tx <transaction signature> - checks one swap's exact place in its block",
        "\u2022 /sandwichcheck pool <token mint or pool address> - scans recent blocks on that market",
        "Alias: /mevcheck works the same way. A Solscan link (tx, account or token) also works.", "",
        "A sandwich is when a bot buys right before your swap and sells right after it in the same block, which can "
        "make your fill worse.", "",
        "Offline examples: /sandwichcheck demo sandwich \u00B7 /sandwichcheck demo clean \u00B7 "
        "/sandwichcheck demo partial", "",
        "Related: /sandwich is the older MEV / sandwich detector.", "",
        "Send PUBLIC wallets, signatures, mints or pools only, never a seed phrase or private key.", "", DISCLAIMER])


def demo_list():
    return "\n".join([TITLE + " - offline examples", "",
                      "\u2022 /sandwichcheck demo sandwich - a swap that was sandwiched (Example / Replay Data)",
                      "\u2022 /sandwichcheck demo clean - a normal swap with no sandwich (Example / Replay Data)",
                      "\u2022 /sandwichcheck demo partial - incomplete block, no fake all-clear (Example / Replay Data)",
                      "", DISCLAIMER])


def sandwich_story(hits):
    directions = {h.get("victimDirection") for h in hits}
    if directions == {"sell"}:
        return "A bot likely sold the same token right before a swap, waited for the sell, then bought back."
    if directions == {"buy"}:
        return ("A bot likely jumped in front of a swap, bought the same token first, waited for the swap, then sold. "
                "That can make the fill worse.")
    return "A bot likely traded the same token on both sides of a swap in the same block."


def kid_summary(report):
    if report["hits"]:
        story = sandwich_story(report["hits"])
        if report["status"] == "partial":
            return (story + " Some blocks were missing or rate-limited, so this is not a full scan. The loss number "
                    "below is an estimate.")
        return story + " The loss number below is an estimate."
    status = report["status"]
    if status == "clean":
        return ("In the blocks this tool could read, it did not see a bot trade the same token on both sides of the "
                "swap on the same pool.")
    if status == "not_a_swap":
        return "This transaction does not look like a token swap, so there is no sandwich pattern to score."
    if status == "no_swaps":
        return "No recent swaps turned up in the public history this checker could read."
    if status == "partial":
        return ("Some blocks were missing or rate-limited. Those parts are marked Couldn't check. This is not a full "
                "all-clear.")
    return "The checker could not read enough public data to answer. That is different from saying the swap was safe."


def _icon(status, hits):
    if hits or status == "sandwiched":
        return "\U0001F6A8"
    if status == "clean":
        return "\u2705"
    if status in ("not_a_swap", "no_swaps"):
        return "\u2139\uFE0F"
    return "\u23F3"


def render_report(report):
    hits = report["hits"]
    lines = [TITLE]
    if report.get("source") == "demo":
        lines.append("Example / Verified Replay Data - not live on-chain data.")
    lines.append("")
    lines.append(_icon(report["status"], hits) + " " + report["title"])
    lines.append(kid_summary(report))
    if report.get("summary") and report["summary"] not in lines:
        lines.append(report["summary"])
    if hits:
        hero = format_hero_loss(hits)
        lines += ["", "ESTIMATED MEV LOSS", hero["amount"], hero["detail"]]
    lines += ["", "3 ways to avoid this next time",
              "1. Use tighter slippage so a bot cannot push your fill very far.",
              "2. Send swaps through an MEV-protected route or RPC, such as Jito or Jupiter MEV protection.",
              "3. Avoid thin-liquidity pools during hype spikes, when sandwich bots hunt the hardest."]

    lines += ["", "TECHNICAL DETAILS",
              "Scanned blocks: %s. Mode: %s. Source: %s." % (report["scannedBlocks"], report["mode"],
                                                            report["source"])]
    ctx = report.get("context") or {}
    if ctx.get("poolName") or ctx.get("symbol"):
        s = "Market context: %s" % (ctx.get("poolName") or ctx.get("name") or "Unknown")
        if ctx.get("symbol"):
            s += " (%s)" % ctx["symbol"]
        if ctx.get("priceUsd") is not None:
            s += " \u00B7 about " + format_usd(ctx["priceUsd"])
        lines.append(s)
    for hit in hits[:MAX_HITS]:
        lines.append("")
        lines.append("Slot: %s" % hit["slot"])
        lines.append("Block indices: front-run %s, victim %s, back-run %s" % (
            hit["frontRunIndex"], hit["victimIndex"], hit["backRunIndex"]))
        lines.append("Attacker: " + short(hit["attacker"]))
        lines.append("Pool: " + short(hit["poolAddress"]))
        lines.append("Token mint: " + short(hit["tokenMint"]))
        lines.append("Front-run: %s \u00B7 Victim: %s \u00B7 Back-run: %s" % (
            short(hit["frontRunSignature"]), short(hit["victimSignature"]), short(hit["backRunSignature"])))
        one = format_hero_loss([hit])
        lines.append("Estimated loss for this sandwich: " + one["amount"])
        for h in hit["heuristics"]:
            lines.append("  \u2022 " + _shorten_ids(h))
    if len(hits) > MAX_HITS:
        lines.append("")
        lines.append("+%d more sandwich pattern(s) not shown." % (len(hits) - MAX_HITS))
    rows = [format_check_row(c) for c in report["checks"]]
    if rows and (len(report["checks"]) > 1 or not hits):
        lines.append("")
        lines.append("Checked swaps / blocks:")
        for row in rows[:MAX_ROWS]:
            lines.append("  \u2022 " + row)
        if len(rows) > MAX_ROWS:
            lines.append("  \u2022 +%d more" % (len(rows) - MAX_ROWS))
    lines += ["", DISCLAIMER]
    return "\n".join(lines)


def _shorten_ids(text):
    import re
    return re.sub(r"[1-9A-HJ-NP-Za-km-z]{20,90}", lambda m: short(m.group(0)), text)


def render(outcome):
    status = outcome.get("status")
    if status == "report":
        return render_report(outcome["report"])
    if status == "usage":
        return usage()
    if status == "demo-list":
        return demo_list()
    if status == "blocked":
        return TITLE + "\n\n\U0001F6D1 " + outcome["message"] + "\n\n" + DISCLAIMER
    if status == "invalid":
        return (TITLE + "\n\n" + outcome["message"] + "\n\nType /sandwichcheck to see how to use it.\n\n"
                + DISCLAIMER)
    return TITLE + "\n\n" + DISCLAIMER
