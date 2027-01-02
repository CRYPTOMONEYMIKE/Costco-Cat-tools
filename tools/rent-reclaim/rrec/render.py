"""Plain-English Telegram rendering for Rent Reclaim (web summary.ts / RentApp.tsx text, adapted for chat).

Label-safe: no @ mentions and no links. Sites are named without a URL.
"""
from .demos import DEMO_ORDER, DEMO_WALLETS
from .jsnum import format_usd, to_fixed
from .phishing import check_reclaim_url
from .rent import format_sol
from .summary import build_summary

NFA = "NFA. Read-only estimate. Not financial advice."
ICON = "\U0001F4B0"
MAX_LIST = 6

VERDICT_ICON = {"STOP": "\U0001F534", "CAUTION": "\U0001F7E1", "OFFICIAL": "\U0001F7E2"}

CHECKLIST = [
    "A real rent-reclaim transaction ONLY contains CloseAccount instructions.",
    "The SOL from those closed accounts should come into your wallet.",
    "Reject the request if you see SystemProgram.Transfer sending SOL out.",
    "Reject Assign, SetAuthority, or Approve. Those are not part of a normal empty-account close.",
    "Never paste a seed phrase to reclaim rent. A public address is enough to estimate.",
    "Frozen accounts cannot be closed. A stranger cannot safely \u201cunfreeze\u201d them for you.",
]


def short_addr(value):
    value = str(value or "")
    if len(value) < 12:
        return value
    return "%s\u2026%s" % (value[:4], value[-4:])


def _u16(text):
    return len(text.encode("utf-16-le")) // 2


def usage():
    lines = [
        ICON + " Rent Reclaim: find SOL locked in your empty Solana token accounts",
        "",
        "Every token account on Solana holds a small rent deposit (about 0.002 SOL). When a token account is "
        "empty, closing it sends that deposit back to your wallet. This scan counts the empty SPL Token and "
        "Token-2022 accounts in a PUBLIC wallet and adds up the rent you could get back.",
        "",
        "How to use:",
        "\u2022 /rentreclaim <public wallet address>",
        "\u2022 A Solscan account link works too",
        "\u2022 /rentreclaim url <link> \u2014 check a \u201creclaim SOL\u201d or incinerator link for fake-site signs",
        "\u2022 Try a demo: /rentreclaim demo clean | demo big-bag | demo frozen",
        "",
        "Alias: /reclaim. Read-only: no wallet connect, nothing is signed, and it never asks for keys.",
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ]
    return "\n".join(lines)


def demo_list():
    lines = [ICON + " Rent Reclaim demos (made-up wallets, no network scan)", ""]
    names = {"trader": "demo big-bag", "clean": "demo clean", "frozen": "demo frozen"}
    for d in DEMO_ORDER:
        w = DEMO_WALLETS[d]
        lines.append("\u2022 /rentreclaim %s \u2014 %s. %s" % (names[d], w["name"], w["blurb"]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "It was not saved, not logged and not sent anywhere, and your message was deleted if the bot has "
        "permission. Rent Reclaim only needs a PUBLIC wallet address.",
        "",
        "If you pasted your seed phrase or private key into any chat, site or app, treat that wallet as "
        "compromised: move your funds to a new wallet with a new seed phrase. Ignore anyone who DMs you "
        "offering \u201crecovery\u201d help. Those are recovery scams.",
        "",
        "Type /firstaid if you need the emergency checklist.",
    ])


def invalid(message):
    return "\n".join([ICON + " " + message, "", "Type /rentreclaim to see how to use it.", "", NFA])


def error(message):
    return "\n".join([ICON + " Rent Reclaim could not finish that scan.", "", message, "", NFA])


def url_report(url):
    res = check_reclaim_url(url)
    lines = [ICON + " Rent Reclaim: fake-incinerator link check", "",
             "%s %s %s" % (VERDICT_ICON.get(res["verdict"], ""), res["verdict"], res["headline"])]
    if res["host"]:
        host = res["host"].replace(".", "[.]")
        lines.append("Host checked: %s" % host)
    lines.append("")
    for reason in res["reasons"]:
        lines.append("\u2022 " + reason)
    lines += ["", "Before-you-sign checklist:"]
    lines += ["\u2610 " + c for c in CHECKLIST[:4]]
    lines += ["", NFA]
    return "\n".join(lines)


def _acct_line(acct, extra=""):
    return "\u2022 %s \u00b7 mint %s \u00b7 %s%s" % (short_addr(acct["pubkey"]), short_addr(acct["mint"]),
                                                acct["program"], extra)


def render_report(report, wallet_label, price=None, balance_lamports=None, demo_name=None,
                  token2022_error=None, restricted=None, demo=False):
    restricted = restricted or []
    summary = build_summary(report, demo_name)
    detail = summary["detail"].replace("This page never", "This bot never")
    lines = [ICON + " Rent Reclaim" + (" (demo)" if demo else ""), "Wallet: %s" % wallet_label, "",
             summary["headline"], detail, ""]
    lines.append("Empty accounts ready to close: %d (%d SPL Token / %d Token-2022)"
                 % (len(report["emptyCloseable"]), report["splEmptyCloseable"], report["token2022EmptyCloseable"]))
    lines.append("Recoverable rent: %s SOL (~%s)" % (format_sol(report["recoverableLamports"], 6),
                                                     format_usd(report["recoverableUsd"])))
    lines.append("Frozen accounts that cannot be closed: %d" % report["frozenCount"])
    lines.append("Dust accounts that need a burn first: %d" % report["dustCount"])
    if restricted:
        lines.append("Empty accounts with a different close authority (not counted): %d" % len(restricted))
    if report["wrappedSol"]:
        lines.append("Wrapped SOL accounts (unwrap instead of closing blindly): %d" % len(report["wrappedSol"]))
    if balance_lamports is not None:
        bal = "Wallet SOL balance: %s SOL" % to_fixed(balance_lamports / 1_000_000_000, 4)
        if price:
            bal += " \u00b7 SOL %s%s" % (format_usd(price["usd"]),
                                      " (fallback price)" if price.get("source") == "fallback" else "")
        lines.append(bal)
    if token2022_error:
        lines += ["", "Token-2022 scan note: the Token-2022 lookup failed, so SPL Token results are shown."]

    if report["frozenEmpty"]:
        lines += ["", "Frozen empty accounts:",
                  "These accounts have a zero token balance, but the mint froze them. A close instruction will fail "
                  "until the freeze authority thaws the account. Do not trust a site that asks you to connect a "
                  "wallet or pay a fee to \u201cunfreeze\u201d it."]
        lines += [_acct_line(a) for a in report["frozenEmpty"][:MAX_LIST]]
        if len(report["frozenEmpty"]) > MAX_LIST:
            lines.append("\u2022 \u2026 and %d more" % (len(report["frozenEmpty"]) - MAX_LIST))
    if restricted:
        lines += ["", "Close-authority restricted accounts:",
                  "Another wallet is set as the close authority on these empty accounts, so your wallet cannot "
                  "close them by itself. Do not sign anything a stranger sends to \u201crelease\u201d them."]
        lines += [_acct_line(a) for a in restricted[:MAX_LIST]]
    if report["dust"]:
        lines += ["", "Dust accounts:",
                  "These accounts still hold a tiny balance, under $0.50 or a leftover crumb. They are not empty "
                  "yet. A burn is required before the account can be closed. Burning is permanent."]
        for a in report["dust"][:MAX_LIST]:
            extra = " \u00b7 %s tokens" % _fmt_ui(a["uiAmount"])
            if a["usdValue"] is not None:
                extra += " \u00b7 %s" % format_usd(a["usdValue"])
            lines.append("\u2022 %s%s" % (short_addr(a["pubkey"]), extra))
        if len(report["dust"]) > MAX_LIST:
            lines.append("\u2022 \u2026 and %d more" % (len(report["dust"]) - MAX_LIST))
    if report["held"]:
        lines += ["", "Accounts that still hold tokens: %d" % len(report["held"]),
                  "Do not close an account that still holds tokens you want to keep."]

    if report["emptyCloseable"]:
        lines += ["", "How to reclaim safely:",
                  "1. Open Phantom or Solflare from the official app you already installed (not from a DM, ad or "
                  "search ad). Many wallets can close empty accounts from their own settings.",
                  "2. Or type the address of a well-known reclaim tool yourself. Never use a link someone sent you.",
                  "3. Before you approve, read the transaction with /signdecoder."]
    lines += ["", "Before-you-sign checklist:"]
    lines += ["\u2610 " + c for c in CHECKLIST]
    lines += ["", "Got a \u201creclaim\u201d link? Check it: /rentreclaim url <link>", "", NFA]
    text = "\n".join(lines)
    if _u16(text) > 4000:
        text = text[:3600].rsplit("\n", 1)[0] + "\n\n(Shortened.) " + NFA
    return text


def _fmt_ui(v):
    if v is None:
        return "?"
    s = ("%.9f" % float(v)).rstrip("0").rstrip(".")
    return s or "0"
