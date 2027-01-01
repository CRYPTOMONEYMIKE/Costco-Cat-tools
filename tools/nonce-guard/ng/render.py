"""Plain-English Telegram rendering for Nonce Guard (text version of the web v2 result panel).

Label-safe: no @ mentions, no links. Public addresses are shown shortened.
"""
import re

from .constants import NONCE_SCOPE_LABEL, SYSTEM_PROGRAM_ID
from .owner_check import owner_headline
from .verdict import verdict_summary, verdict_title

NFA = "Read-only check of public on-chain data. Not financial advice. Not affiliated with Costco Wholesale."
TITLE = "\U0001F570\uFE0F NONCE GUARD"
MAX_LIST = 5


def shorten(value, n=4):
    s = str(value or "")
    if len(s) <= n * 2 + 3:
        return s
    return s[:n] + "..." + s[-n:]


def clean_text(value, limit=60):
    s = re.sub(r"[^\x20-\x7E]", "", str(value or ""))
    return s[:limit]


def usage():
    return "\n".join([
        TITLE + " - wallet takeover and durable nonce trap check", "",
        "Type: /nonceguard <public Solana wallet address>",
        "Example: /nonceguard GDSgESGNYEJFmYpRecA1yuG8t1rcyJnuwUpMqMztGsk9",
        "A Solscan account link also works.", "",
        "It checks two things:",
        "\u2022 who owns the wallet account (a takeover means another program controls its SOL)",
        "\u2022 durable nonce activity in the last 35 transactions (the \"sign now, drain later\" trick)", "",
        "Try a demo (offline): /nonceguard demo clean \u00B7 /nonceguard demo takeover \u00B7 /nonceguard demo nonce", "",
        "Related: /nonce is the older durable-nonce check.", "",
        "Paste a PUBLIC wallet address only, never your seed phrase or private key.", "", NFA])


def demo_list():
    return "\n".join([
        TITLE + " - offline demos", "",
        "\u2022 /nonceguard demo clean - Clean Normal Wallet",
        "\u2022 /nonceguard demo takeover - Wallet-Takeover Victim",
        "\u2022 /nonceguard demo nonce - Suspicious Durable-Nonce Activity", "", NFA])


def _checklist(compromised):
    lines = ["What to do if flagged:"]
    if compromised:
        lines.append("1. Never send more SOL or tokens to this wallet. The owner is no longer the System Program.")
    else:
        lines.append("1. Stop signing prompts from this wallet until you know why nonce activity appeared.")
    lines.append("2. Move remaining assets to a wallet created from a brand-new seed phrase. Do not reuse the old phrase.")
    lines.append("3. Do not type the old seed phrase into any \"recovery\" page, bot, or form.")
    lines.append("4. Read the Costco Cat Stay Safe guide on costcocat.com (Crypto First-Aid / Safety Hub).")
    return lines


def render_result(r):
    icon = {"safe": "\u2705", "unfunded": "\u2705", "caution": "\u26A0\uFE0F", "compromised": "\U0001F6A8"}[r["verdict"]]
    lines = [TITLE + (" \u00B7 DEMO" if r.get("demo") else ""), ""]
    if r.get("demo"):
        lines += ["Offline demo - no network request was made.", ""]
    lines.append("Wallet: " + shorten(r["address"], 6))
    lines.append("")
    lines.append(icon + " " + verdict_title(r["verdict"]))
    lines.append(verdict_summary(r))
    lines.append("")
    lines.append("Check 1 - Wallet account owner")
    lines.append("Status: " + owner_headline(r["ownerStatus"], shorten(r.get("ownerProgram"), 6)
                                             if r.get("ownerProgram") else None))
    if r["ownerStatus"] == "unfunded":
        lines.append("Unfunded / never used on-chain. This is not a compromise. Nobody has created this account on "
                     "Solana yet.")
    elif r["ownerStatus"] == "system":
        lines.append("A normal wallet is owned by the System Program (" + SYSTEM_PROGRAM_ID + "). This wallet still "
                     "has that owner.")
    else:
        lines.append("\U0001F6A8 WALLET COMPROMISED / OWNER REASSIGNED. A different program now owns this account. That "
                     "program can control the SOL in this wallet. Never send SOL here again.")
    lines.append("")
    lines.append("Check 2 - " + NONCE_SCOPE_LABEL)
    lines.append("This scanner can only see durable nonce activity that already landed on-chain in the last 35 "
                 "transactions. A signature a scammer is still holding offline cannot be seen by any scanner until it "
                 "is broadcast.")
    count = "Recent nonce transactions found: %d" % r["nonceTxCount"]
    if not r.get("demo"):
        count += " \u00B7 signatures checked: %d" % r["signaturesChecked"]
    lines.append(count)
    if r.get("historyIncomplete"):
        lines.append("\u26A0\uFE0F Recent history was incomplete. The owner takeover is already confirmed, so this "
                     "wallet is still treated as compromised.")
    hits = r.get("nonceTransactions") or []
    if not hits:
        lines.append("No durable nonce instructions were found in this recent window.")
    for hit in hits[:MAX_LIST]:
        text = "\u2022 Types: " + ", ".join(hit["kinds"])
        if hit.get("firstInstructionIsAdvanceNonce"):
            text += " \u00B7 first instruction is advanceNonce"
        text += " \u00B7 tx " + shorten(hit["signature"], 6)
        lines.append(text)
    if len(hits) > MAX_LIST:
        lines.append("\u2022 +%d more" % (len(hits) - MAX_LIST))
    accounts = r.get("nonceAccounts") or []
    for acc in accounts[:MAX_LIST]:
        lines.append("")
        lines.append("Nonce account: " + shorten(acc["address"], 6))
        if not acc.get("exists"):
            lines.append("Authority: unknown or account closed")
            continue
        lines.append("Authority: " + (shorten(acc["authority"], 6) if acc.get("authority") else "unknown or account closed"))
        if acc.get("blockhash"):
            lines.append("Blockhash: " + shorten(acc["blockhash"], 6))
        lines.append("Balance: " + ("%d lamports" % acc["lamports"] if acc.get("lamports") is not None else "-"))
        if acc.get("externalAuthority"):
            lines.append("\u26A0\uFE0F External third party is the nonce authority. That is not this wallet.")
        elif acc.get("authorityIsWallet"):
            lines.append("The nonce authority is this wallet.")
    if len(accounts) > MAX_LIST:
        lines.append("+%d more nonce accounts" % (len(accounts) - MAX_LIST))
    if r["verdict"] in ("compromised", "caution"):
        lines.append("")
        lines += _checklist(r["verdict"] == "compromised")
    lines += ["", NFA]
    return "\n".join(lines)


def render(outcome):
    status = outcome.get("status")
    if status == "ok":
        return render_result(outcome["result"])
    if status == "usage":
        return usage()
    if status == "demo-list":
        return demo_list()
    if status == "secret":
        return TITLE + "\n\n\U0001F6D1 " + outcome["message"] + "\n\n" + NFA
    if status == "invalid":
        return TITLE + "\n\n" + outcome["message"] + "\n\nType /nonceguard to see how to use it.\n\n" + NFA
    return TITLE + "\n\n\u23F3 " + (outcome.get("message") or "Couldn't read this wallet right now, try again") + \
        ".\nNo Safe verdict is shown when the wallet could not be read.\n\n" + NFA
