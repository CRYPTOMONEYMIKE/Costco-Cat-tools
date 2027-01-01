"""Plain-English Telegram rendering for Fee Trail (text version of web v2 verdict.ts).

Label-safe: no @ mentions, no links. Addresses are shown shortened.
"""
from .constants import NOT_PUMP_MESSAGE, RPC_ERROR_MESSAGE, WRAPPED_SOL_MINT
from .demos import DEMO_BUTTONS
from .fmt import bps_to_percent, clean_text, format_sol, format_usd, shorten_address

NFA = "Read-only check of public on-chain data. Not financial advice. Not affiliated with Costco Wholesale."
TITLE = "\U0001F9FE FEE TRAIL"


def usage():
    lines = [TITLE + " \u2014 who gets paid the creator fees on a Pump.fun coin?", "",
             "Type: /feetrail <coin mint>",
             "Example: /feetrail 4dZiccXcNN3NJ9kCMb9vdccntHQYDPibGYCowXvKpump",
             "A pump.fun, DexScreener or Solscan link also works. Alias: /feetrace", "",
             "It shows:",
             "\u2022 who receives the creator fees: one wallet, a fee split, or holder rewards",
             "\u2022 each wallet's share, and whether the split's admin can still change it",
             "\u2022 unclaimed SOL waiting in the creator vault (rent deposit not counted)", "",
             "Try a demo (offline): /feetrail demo single \u00B7 /feetrail demo sharing \u00B7 /feetrail demo locked",
             "",
             "Paste a PUBLIC coin address only, never your seed phrase or private key.", "", NFA]
    return "\n".join(lines)


def demo_list():
    lines = [TITLE + " \u2014 offline demos", ""]
    for demo_id, label, hint in DEMO_BUTTONS:
        cmd = {"single": "single", "sharing-open": "sharing", "sharing-locked": "locked"}[demo_id]
        lines.append("\u2022 /feetrail demo %s \u2014 %s: %s" % (cmd, label, hint))
    lines += ["", NFA]
    return "\n".join(lines)


def is_sol_quoted(report):
    q = report["flags"].get("quote_mint")
    return not q or q == WRAPPED_SOL_MINT


def format_curve_waiting(report):
    fee = report.get("curve_creator_fee_lamports")
    if not fee or fee <= 0:
        return None
    if is_sol_quoted(report):
        return format_sol(fee)
    return "%d quote-token units" % fee


def verdict_headline(report):
    mode = report["fee_mode"]
    if mode == "unknown-creator":
        return "This older curve does not store a creator address"
    if mode == "holder-rewards":
        return "Creator fees go to the holder-rewards vault"
    if mode == "single":
        return "100% of creator fees go to one wallet"
    if report.get("admin_revoked"):
        return "Creator fees follow a locked split"
    return "Creator fees are split, and the split can still change"


def render_report(report):
    name = clean_text(report.get("token_name"))
    symbol = clean_text(report.get("token_symbol"), 16)
    bits = [b for b in (name, ("$" + symbol) if symbol else None) if b]
    lines = [TITLE + (" \u00B7 DEMO" if report.get("demo") else ""), ""]
    lines.append("Coin: " + (" \u00B7 ".join(bits) if bits else "Pump.fun coin"))
    lines.append("Mint: " + shorten_address(report["mint"], 6))
    lines.append("")
    lines.append("\U0001F449 " + verdict_headline(report))
    recipients = report.get("recipients") or []
    if recipients:
        lines.append("")
        lines.append("Who gets paid:")
        shown = recipients[:8]
        for r in shown:
            lines.append("\u2022 %s \u2192 %s" % (bps_to_percent(r["share_bps"]), shorten_address(r["address"], 6)))
        if len(recipients) > len(shown):
            lines.append("\u2022 +%d more" % (len(recipients) - len(shown)))
        total = sum(r["share_bps"] for r in recipients)
        if report["fee_mode"] == "sharing" and total != 10_000:
            lines.append("Note: the shares add up to %s, not 100%%." % bps_to_percent(total))
    if report["fee_mode"] == "sharing":
        lines.append("")
        if report.get("admin_revoked") is False:
            lines.append("\u26A0\uFE0F Admin is still active \u2014 the split can still be changed")
            if report.get("admin"):
                lines.append("Admin: " + shorten_address(report["admin"], 6))
        elif report.get("admin_revoked") is True:
            lines.append("\U0001F512 Admin revoked \u2014 this split is locked")
        if report.get("sharing_status") == "paused":
            lines.append("Sharing status: paused")
    lines.append("")
    if report.get("unclaimed_lamports") is None:
        lines.append("Unclaimed vault balance was not available for this layout")
    else:
        usd = format_usd(report.get("unclaimed_usd"))
        vault = "Unclaimed in creator vault: " + format_sol(report["unclaimed_lamports"])
        if usd:
            vault += " (%s)" % usd
        waiting = format_curve_waiting(report)
        if waiting:
            vault += " \u00B7 curve waiting: " + waiting
        lines.append(vault)
        if report.get("vault_rent_lamports"):
            lines.append("(The vault's rent deposit of %s is not counted as fees.)"
                         % format_sol(report["vault_rent_lamports"]))
    lines.append("")
    status = "graduated (bonding curve complete)" if report.get("complete") else "still on the bonding curve"
    lines.append("Curve: %s \u00B7 layout %s (%s bytes)" % (status, report.get("layout"),
                                                           report.get("account_byte_length")))
    flags = report.get("flags") or {}
    tags = []
    if flags.get("is_mayhem_mode"):
        tags.append("mayhem mode")
    if flags.get("is_cashback_coin"):
        tags.append("cashback coin")
    if flags.get("is_holder_reward"):
        tags.append("holder rewards")
    if flags.get("can_edit_creator_fee"):
        tags.append("creator fee can be edited")
    if tags:
        lines.append("Flags: " + ", ".join(tags))
    lines += ["", NFA]
    return "\n".join(lines)


def render(outcome):
    kind = outcome.get("status")
    if kind == "ok":
        return render_report(outcome["report"])
    if kind == "usage":
        return usage()
    if kind == "demo-list":
        return demo_list()
    if kind == "secret":
        return TITLE + "\n\n\U0001F6D1 " + outcome["message"] + "\n\n" + NFA
    if kind == "invalid":
        return TITLE + "\n\n" + outcome["message"] + "\n\nType /feetrail to see how to use it.\n\n" + NFA
    if kind == "not_pump":
        return (TITLE + "\n\nMint: " + shorten_address(outcome.get("mint", ""), 6) + "\n\n"
                + NOT_PUMP_MESSAGE + ". Fee Trail only reads Pump.fun bonding curves, so there is no creator-fee "
                "trail to show for this address.\n\n" + NFA)
    return TITLE + "\n\n\u23F3 " + RPC_ERROR_MESSAGE + ".\n\n" + NFA
