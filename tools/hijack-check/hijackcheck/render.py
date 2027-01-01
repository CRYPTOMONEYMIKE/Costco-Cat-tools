"""Plain-English Telegram rendering for the Token-Account Hijack Check.

Plain-English verdict first, technical evidence below. Label-safe: no @ mentions and no clickable links."""
import datetime

from .demos import DEMO_BLURB, DEMO_ORDER

NFA = "NFA. Read-only check of public data. Not financial advice."
ICON = "\U0001F575\uFE0F"
SAFE = ("Read-only: it only looks at public on-chain data. No wallet connect, nothing is signed, "
        "and it never asks for keys or your wallet.")
STEPS = [
    "Stop using this wallet for anything new. Do not sign any more \"claim\", \"verify\" or \"airdrop\" requests with it.",
    "Move whatever you can still move to a brand-new wallet made on a clean device (new seed phrase).",
    "Token accounts that were handed to someone else cannot be taken back by you. Do not pay anyone who says they can \"recover\" them.",
    "Never share your seed phrase or private key with anyone.",
    "Run /firstaid for the full step-by-step safety checklist.",
]
LIMITS = ("How to read it: a hijack is when a transaction you signed changes who owns your token accounts "
          "(SetAuthority), or hands your wallet account to another program (Assign), without moving anything at "
          "that moment. This check reads the last transactions of the wallet, so an older hijack can be missed, and "
          "it only sees accounts that show up in that history. Some apps, exchanges and custodians change account "
          "owners on purpose (staking, escrow, vesting, LP positions, deposit flows); program-owned new owners are "
          "labelled instead of called hijacks. A foreign close authority is listed only as a note, because it is "
          "often set on purpose by rent-reclaim services or token locks.")


def short_addr(value):
    value = str(value or "")
    if len(value) < 12:
        return value or "unknown"
    return "%s\u2026%s" % (value[:4], value[-4:])


def stamp(ts):
    if not ts:
        return "?"
    return datetime.datetime.fromtimestamp(int(ts), datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _amt(v):
    if v is None:
        return "?"
    if isinstance(v, float) and v.is_integer():
        return "{:,}".format(int(v))
    return "{:,.4f}".format(v).rstrip("0").rstrip(".") if isinstance(v, float) else str(v)


def usage():
    return "\n".join([
        ICON + " Token-Account Hijack Check: did someone take control of your tokens without moving them?",
        "",
        "Paste a public wallet and it checks whether your token accounts still belong to you. A scam transaction can "
        "quietly change the owner of your token accounts (or of the wallet itself). Your tokens stay where they are, "
        "but afterwards someone else controls them, so you cannot move them.",
        "",
        "How to use:",
        "\u2022 /hijackcheck <public wallet address>",
        "\u2022 A Solscan or Solana Explorer account link works too",
        "\u2022 Try a demo: /hijackcheck demo hijacked | demo watch | demo clean",
        "",
        "Alias: /tokentakeover. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Token-Account Hijack Check demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /hijackcheck demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "The Token-Account Hijack Check never needs it. Do not paste your seed phrase or private key anywhere, "
        "including here. If you already pasted it somewhere else, treat that wallet as stolen: move your funds to a "
        "brand-new wallet on a clean device.",
        "",
        "Send only a public wallet address or a Solscan / Solana Explorer account link.",
    ])


def invalid(message):
    return ICON + " " + message + "\n\n" + NFA


def error(message):
    return ICON + " " + message + "\n\n" + NFA


def not_wallet(addr, kind):
    what = {"mint": "a token mint (a coin), not a wallet",
            "token_account": "a token account, not a wallet",  # nosec B105 - display text
            "program": "a program, not a wallet"}.get(kind, "not a wallet")
    return (ICON + " %s looks like %s. Send the public wallet address you want checked.\n\n" % (short_addr(addr), what)
            + NFA)


def _n(k, one, many):
    return "%d %s" % (k, one if k == 1 else many)


def verdict_lines(rep):
    v = rep["verdict"]
    if v == "hijacked":
        bits = []
        n = len(rep["hijacked"])
        if n:
            bits.append("someone else now controls " + _n(n, "token account", "token accounts") + " that belonged to "
                        "this wallet")
        if rep.get("wallet_takeover"):
            bits.append("the wallet account itself was handed to another program")
        lines = ["\U0001F6A8 HIJACKED. " + "; and ".join(bits).capitalize() + ". The tokens may still look like they "
                 "are there, but the real owner can move them and you cannot."]
        lines += ["", "What to do now:"]
        lines += ["%d. %s" % (i + 1, s) for i, s in enumerate(STEPS)]
        return lines
    if v == "watch":
        why = []
        if rep["delegates"]:
            why.append(_n(len(rep["delegates"]), "token account lets", "token accounts let") + " someone else move "
                       "the tokens (a delegate)")
        if rep["recovered"]:
            why.append(_n(len(rep["recovered"]), "token account was", "token accounts were") + " handed to someone "
                       "else and later came back to this wallet")
        if rep["program_owned"]:
            why.append(_n(len(rep["program_owned"]), "token account was", "token accounts were") + " handed to a "
                       "program or PDA, which apps like staking, escrow, vesting or LP positions can do on purpose")
        if rep.get("assign_recovered"):
            why.append("the wallet account was handed to another program in the past but is a normal wallet again now")
        return ["\u26A0\uFE0F CHECK THIS. " + "; ".join(why).capitalize() + ". Nothing shows a finished hijack, but "
                "review it if you did not set this up yourself.",
                "",
                "If you do not recognise this: " + STEPS[0] + " " + STEPS[4]]
    if v == "unknown":
        return ["\u26AA COULD NOT CHECK. Some public Solana data did not load (" +
                ", ".join(rep.get("missing_parts") or ["unknown"]) + "), so this is not an all-clear. "
                "Please try again in a minute."]
    extra = ""
    if rep.get("txs_read") == 0:
        extra = " No recent transactions were found for this wallet."
    return ["\u2705 NO HIJACK SIGNS. All your token accounts still belong to your wallet, and the wallet itself is "
            "still a normal wallet." + extra]


def render_report(rep, demo=False):
    head = ICON + " Token-Account Hijack Check: wallet %s" % short_addr(rep["wallet"])
    if demo:
        head += " (DEMO, made-up data)"
    lines = [head, ""]
    lines += verdict_lines(rep)
    lines += ["", "What was checked:"]
    if rep.get("wallet_exists") is False:
        lines.append("\u2022 Wallet account: not on Solana right now (never used, or fully emptied).")
    elif rep.get("wallet_takeover"):
        wt = rep["wallet_takeover"]
        lines.append("\u2022 Wallet account owner now: %s%s (NOT the System Program)." % (
            short_addr(wt["owner"]), " = " + wt["label"] if wt.get("label") else ""))
    elif rep.get("wallet_program_note"):
        lines.append("\u2022 This address holds program data and is owned by %s. It looks like a program account, "
                     "not a hijacked wallet." % short_addr(rep["wallet_program_note"]))
    else:
        lines.append("\u2022 Wallet account owner now: the System Program (normal).")
    if rep.get("token_accounts_now") is not None:
        lines.append("\u2022 Token accounts the wallet owns now: %d" % rep["token_accounts_now"])
    lines.append("\u2022 Recent transactions read: %d%s" % (
        rep.get("txs_read", 0), " (only the newest part of a busy history)" if rep.get("partial") else ""))
    if rep.get("oldest"):
        lines.append("\u2022 Time span: %s to %s" % (stamp(rep["oldest"]), stamp(rep.get("newest"))))

    lines += ["", "Technical evidence:"]
    if rep["hijacked"]:
        lines.append("Token accounts handed to another owner (SetAuthority AccountOwner):")
        for h in rep["hijacked"][:6]:
            now = {"closed": "closed afterwards", "unknown": "current state unknown"}.get(h.get("now"))
            if h.get("now") == "exists":
                now = "now owned by %s, balance %s" % (short_addr(h.get("owner_now")), _amt(h.get("amount_now")))
            lines.append("\u2022 account %s (token %s) \u2192 new owner %s at %s; %s%s" % (
                short_addr(h["account"]), short_addr(h.get("mint")), short_addr(h.get("new_owner")),
                stamp(h.get("time")), now, "; moved %d time%s after" % (h["moved_after"], "" if h["moved_after"] == 1
                                                                        else "s") if h.get("moved_after") else ""))
        if len(rep["hijacked"]) > 6:
            lines.append("\u2022 \u2026 and %d more" % (len(rep["hijacked"]) - 6))
        if rep.get("same_new_owner", 0) >= 2:
            lines.append("\u2022 The same new owner controls %d of these accounts." % rep["same_new_owner"])
    else:
        lines.append("\u2022 No token account was handed from this wallet to another owner in the transactions read.")
    if rep.get("wallet_takeover"):
        lines.append("\u2022 Wallet takeover (System Assign): the wallet account is owned by %s." %
                     short_addr(rep["wallet_takeover"]["owner"]))
    elif rep.get("past_assigns"):
        lines.append("\u2022 Past Assign on the wallet account: %d (the wallet is normal again now)." %
                     len(rep["past_assigns"]))
    for r in rep["program_owned"][:3]:
        lines.append("\u2022 account %s was handed to %s: %s." % (
            short_addr(r["account"]), short_addr(r.get("new_owner_now")), r.get("program_label")))
    for r in rep["recovered"][:3]:
        lines.append("\u2022 account %s was handed to %s but is owned by this wallet again." % (
            short_addr(r["account"]), short_addr(r.get("new_owner"))))
    if rep["delegates"]:
        lines.append("Delegates (see also /walletradar):")
        for d in rep["delegates"][:5]:
            lines.append("\u2022 token %s has delegate %s (balance %s%s)" % (
                short_addr(d.get("mint")), short_addr(d.get("who")), _amt(d.get("amount")),
                ", frozen" if d.get("state") == "frozen" else ""))
    if rep["closes"]:
        lines.append("\u2022 Note: %s a close authority that is not this wallet (%d with a balance). A close "
                     "authority can close an empty account for its rent, but cannot move tokens." % (
                         _n(len(rep["closes"]), "token account has", "token accounts have"), len(rep["close_nonzero"])))
    if rep.get("self_closed"):
        lines.append("\u2022 Token accounts closed by this wallet itself (normal rent reclaim): %d." % rep["self_closed"])
    if rep.get("unreadable"):
        lines.append("\u2022 Transactions that could not be read: %d." % rep["unreadable"])
    if rep.get("partial"):
        lines.append("\u2022 Busy wallet: checked the last %d transactions only." % rep.get("signatures_seen", 0))
    lines += ["", LIMITS, "", SAFE, "", NFA]
    return "\n".join(lines)
