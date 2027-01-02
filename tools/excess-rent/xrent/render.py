"""Plain-English Telegram rendering for Excess Rent Finder.

Label-safe: no @ mentions and no clickable links. Sites are named without a URL, and checked hosts are shown
with [.] instead of dots.
"""
from .demos import DEMO_LINKS, DEMO_ORDER, DEMO_SOL_USD, DEMO_WALLETS
from .excess import format_sol
from .jsnum import format_usd
from .phishing import check_excess_url

NFA = "NFA. Read-only estimate. Not financial advice."
ICON = "\U0001F4B8"
MAX_LIST = 6

VERDICT_ICON = {"STOP": "\U0001F534", "CAUTION": "\U0001F7E1", "OFFICIAL": "\U0001F7E2"}

GUIDE = [
    "Excess rent is the SOL an older token account still holds above today's lower rent minimum. The account "
    "owner can withdraw just that extra with the token program's WithdrawExcessLamports instruction. The account "
    "stays open and the tokens stay put.",
    "Use a wallet or tool you open yourself from the official app or by typing the address. Never connect your "
    "wallet through a \"claim your excess SOL\" link from a DM, reply, ad or post.",
    "A real excess-rent withdrawal only moves the surplus lamports into your wallet. Reject anything that sends "
    "SOL out, changes authorities, approves a delegate, or asks for your seed phrase.",
    "Before you approve, read the transaction with /signdecoder.",
]


def short_addr(value):
    value = str(value or "")
    if len(value) < 12:
        return value
    return "%s\u2026%s" % (value[:4], value[-4:])


def _u16(text):
    return len(text.encode("utf-16-le")) // 2


def _plural(n, word="account"):
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


def usage():
    return "\n".join([
        ICON + " Excess Rent Finder: find SOL stuck above Solana's new, lower rent minimum",
        "",
        "Solana lowered the rent deposit that token accounts must hold. Older token accounts still hold the old, "
        "bigger deposit, and the extra can be withdrawn, even from accounts that still hold tokens (which "
        "/rentreclaim does not count). This scan checks a PUBLIC wallet and shows the exact excess.",
        "",
        "How to use:",
        "\u2022 /excessrent <public wallet address>",
        "\u2022 A Solscan account link works too",
        "\u2022 /excessrent url <link> \u2014 check a \"claim excess SOL\" or rent-refund link (STOP / CAUTION / OFFICIAL)",
        "\u2022 Try a demo: /excessrent demo whale | demo held | demo scamlink",
        "",
        "Alias: /rentexcess. Read-only: no wallet connect, nothing is signed, and it never asks for keys.",
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Excess Rent Finder demos (made-up data, no network scan)", ""]
    for d in DEMO_ORDER:
        if d in DEMO_WALLETS:
            w = DEMO_WALLETS[d]
            lines.append("\u2022 /excessrent demo %s \u2014 %s. %s" % (d, w["name"], w["blurb"]))
        else:
            lines.append("\u2022 /excessrent demo %s \u2014 a fake \"claim excess SOL\" link, checked for drainer signs." % d)
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "It was not saved, not logged and not sent anywhere, and your message was deleted if the bot has "
        "permission. Excess Rent Finder only needs a PUBLIC wallet address.",
        "",
        "If you pasted your seed phrase or private key into any chat, site or app, treat that wallet as "
        "compromised: move your funds to a new wallet with a new seed phrase. Ignore anyone who DMs you "
        "offering \"recovery\" help. Those are recovery scams.",
        "",
        "Type /firstaid if you need the emergency checklist.",
    ])


def invalid(message):
    return "\n".join([ICON + " " + message, "", "Type /excessrent to see how to use it.", "", NFA])


def error(message):
    return "\n".join([ICON + " Excess Rent Finder could not finish that scan.", "", message, "", NFA])


def url_report(url, demo=False):
    res = check_excess_url(url)
    lines = [ICON + " Excess Rent Finder: \"claim excess SOL\" link check" + (" (demo)" if demo else ""), "",
             "%s %s %s" % (VERDICT_ICON.get(res["verdict"], ""), res["verdict"], res["headline"])]
    if res["host"]:
        lines.append("Host checked: %s" % res["host"].replace(".", "[.]"))
    lines.append("")
    for reason in res["reasons"]:
        lines.append("\u2022 " + reason)
    lines += ["", "Remember:"]
    lines += ["\u2610 " + g for g in GUIDE[1:3]]
    lines += ["", NFA]
    return "\n".join(lines)


def demo_link_report():
    return url_report(DEMO_LINKS["scamlink"], demo=True)


def _row(r):
    kind = "empty" if r["amount"] == 0 else "holds tokens"
    return "\u2022 %s \u00b7 %s \u00b7 %s bytes \u00b7 excess %s SOL \u00b7 %s" % (
        short_addr(r["pubkey"]), r["program"], r["space"], format_sol(r["excess"], 6), kind)


def render_report(report, wallet_label, price=None, demo_name=None, token2022_error=None, demo=False):
    r = report
    total = r["totalExcessLamports"]
    prefix = "%s: " % demo_name if demo_name else ""
    lines = [ICON + " Excess Rent Finder" + (" (demo)" if demo else ""), "Wallet: %s" % wallet_label, ""]
    if total > 0:
        lines.append("%sAbout %s SOL (~%s) is stuck as excess rent above today's minimum, in %s."
                     % (prefix, format_sol(total, 6), format_usd(r["totalExcessUsd"]),
                        _plural(r["heldExcessCount"] + r["emptyExcessCount"])))
    else:
        lines.append("%sNo excess rent found. Every checked token account is already at (or below) today's "
                     "rent minimum." % prefix)
    lines.append("Token accounts checked: %d (%d SPL Token / %d Token-2022)"
                 % (r["checkedCount"], r["splCount"], r["token2022Count"]))
    lines.append("")
    lines.append("Still holding tokens: %s SOL excess in %s"
                 % (format_sol(r["heldExcessLamports"], 6), _plural(r["heldExcessCount"])))
    lines.append("  Withdrawable without closing the account. /rentreclaim does not count these.")
    lines.append("Empty (0 tokens): %s SOL excess in %s"
                 % (format_sol(r["emptyExcessLamports"], 6), _plural(r["emptyExcessCount"])))
    lines.append("  Or close all %s (with or without excess) to get all of their lamports back: %s SOL (~%s). Do NOT "
                 "add that to the excess above, because the excess is part of it."
                 % (_plural(r["emptyCount"]), format_sol(r["emptyFullLamports"], 6), format_usd(r["emptyFullUsd"])))
    if r["wrapped"]:
        lines.append("Wrapped SOL accounts skipped (their lamports include the wrapped SOL): %d" % len(r["wrapped"]))
    if r["unknown"]:
        lines.append("Accounts skipped because their size or rent minimum was unknown: %d" % len(r["unknown"]))
    if r["frozenCount"]:
        lines.append("Frozen accounts included (excess is counted; frozen tokens cannot move until thawed): %d"
                     % r["frozenCount"])
    if price:
        lines.append("SOL price used: %s%s" % (format_usd(price["usd"]),
                                              " (fallback price)" if price.get("source") == "fallback" else ""))
    if demo:
        lines.append("Demo price: SOL %s (fixed for the demo)" % format_usd(DEMO_SOL_USD))
    if token2022_error:
        lines += ["", "Token-2022 scan note: the Token-2022 lookup failed, so only SPL Token accounts are shown."]

    if r["top"]:
        lines += ["", "Largest stuck excess:"]
        lines += [_row(x) for x in r["top"][:MAX_LIST]]
        if len(r["top"]) > MAX_LIST:
            lines.append("\u2022 \u2026 and %d more accounts with excess" % (len(r["top"]) - MAX_LIST))

    lines += ["", "How to get it back safely:"]
    lines += ["%d. %s" % (i + 1, g) for i, g in enumerate(GUIDE)]
    if r["emptyCount"]:
        lines += ["", "Empty accounts can also be closed for their full deposit. See /rentreclaim."]
    lines += ["", "Got a \"claim excess SOL\" link? Check it: /excessrent url <link>", "", NFA]
    text = "\n".join(lines)
    if _u16(text) > 4000:
        text = text[:3600].rsplit("\n", 1)[0] + "\n\n(Shortened.) " + NFA
    return text
