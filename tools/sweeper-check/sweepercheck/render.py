"""Plain-English Telegram rendering for the Sweeper-Bot Detector.

Plain-English verdict first, technical evidence below. Label-safe: no @ mentions and no clickable links."""
import datetime

from .demos import DEMO_BLURB, DEMO_ORDER

NFA = "NFA. Read-only check of public data. Not financial advice."
ICON = "\U0001F9F9"
SAFE = ("Read-only: it only looks at public on-chain data. No wallet connect, nothing is signed, "
        "and it never asks for keys or your wallet.")
STEPS = [
    "DO NOT send more SOL or tokens to this wallet.",
    "Move any remaining assets only if it is safe to do so (if they vanish right away, the sweeper is still active).",
    "Create a brand-new wallet on a clean device, and move what you can there.",
    "Never share your seed phrase or private key with anyone, including anyone offering to \"recover\" funds.",
    "Check the token approvals too: a delegate left on a token account can still move those tokens.",
]
LIMITS = ("How to read it: a sweeper bot is a program that watches a stolen wallet and moves out any SOL that arrives, "
          "usually within seconds. This check looks for that pattern in recent public transactions. It can miss a "
          "sweeper that is quiet right now, and a fast manual transfer can look similar. It is a warning sign, not proof.")


def short_addr(value):
    value = str(value or "")
    if len(value) < 12:
        return value or "unknown"
    return "%s\u2026%s" % (value[:4], value[-4:])


def sol(lamports, digits=4):
    v = (lamports or 0) / 1_000_000_000
    if v and abs(v) < 0.0001:
        return "%.6f SOL" % v
    return ("%." + str(digits) + "f SOL") % v


def stamp(ts):
    if not ts:
        return "?"
    return datetime.datetime.fromtimestamp(int(ts), datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def gap(s):
    if s.get("seconds") is not None:
        n = s["seconds"]
        txt = "%d second%s" % (n, "" if n == 1 else "s")
    elif s.get("slots") is not None:
        n = s["slots"]
        txt = "%d slot%s" % (n, "" if n == 1 else "s")
    else:
        txt = "quickly"
    if s.get("seconds") is not None and s.get("slots") is not None:
        txt += " (%d slot%s)" % (s["slots"], "" if s["slots"] == 1 else "s")
    return txt


def usage():
    return "\n".join([
        ICON + " Sweeper-Bot Detector: is a stolen wallet being auto-drained?",
        "",
        "Paste a public wallet and it reads the wallet's recent public Solana transactions. It looks for sweeper-bot "
        "signs: SOL that arrives and is sent away again within seconds, the same destination wallet getting the "
        "money again and again, a wallet left near empty, outflows started by someone else, and token accounts that "
        "still let someone else move the tokens.",
        "",
        "How to use:",
        "\u2022 /sweepcheck <public wallet address>",
        "\u2022 A Solscan or Solana Explorer account link works too",
        "\u2022 Try a demo: /sweepcheck demo compromised | demo watch | demo clean",
        "",
        "Alias: /solsweep. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Sweeper-Bot Detector demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /sweepcheck demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "The Sweeper-Bot Detector never needs it. Do not paste your seed phrase or private key anywhere, including "
        "here. If you already pasted it somewhere else, treat that wallet as stolen: move your funds to a brand-new "
        "wallet on a clean device.",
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


def verdict_lines(rep):
    v = rep["verdict"]
    n = len(rep["sweeps"])
    if v == "compromised":
        lines = ["\U0001F6A8 LIKELY COMPROMISED. This wallet shows sweeper-bot signs: money that arrives keeps getting "
                 "moved out fast" + (", mostly to the same wallet." if rep["top_dest_n"] >= 2 else ".")]
        lines += ["", "What to do now:"]
        lines += ["%d. %s" % (i + 1, s) for i, s in enumerate(STEPS)]
        return lines
    if v == "watch":
        why = []
        if n == 1:
            why.append("one incoming SOL deposit was sent on again within seconds")
        elif n >= 2:
            why.append("%d incoming SOL deposits were sent on again within seconds" % n)
        if "delegate" in rep["reasons"]:
            why.append("a token account still lets someone else move the tokens (delegate)")
        if "close_authority" in rep["reasons"]:
            why.append("a token account has a close authority that is not this wallet (it can close the account "
                       "and take its rent deposit, but it cannot move the tokens)")
        if rep["other_paid"]:
            why.append("someone else paid the fee for an outgoing transfer")
        if "repeat_drain" in rep["reasons"]:
            why.append("SOL was sent to the same wallet several times, leaving this wallet near empty")
        if not why:
            why.append("some activity looks unusual")
        return ["\u26A0\uFE0F WATCH. Some signs need a closer look: " + "; ".join(why) + ". This is not proof of a "
                "sweeper, but do not send more funds here until you know why.",
                "",
                "If this is your wallet and you did not make these moves: " + STEPS[0] + " " + STEPS[2] + " " + STEPS[3]]
    if rep["txs_read"] == 0:
        return ["\u2705 NO SWEEPER SIGNS. No recent successful transactions were found for this wallet, so there is "
                "nothing that looks like auto-draining."]
    return ["\u2705 NO SWEEPER SIGNS. In the recent transactions checked, incoming SOL was not swept away within "
            "seconds, and no delegate was found on its token accounts."]


def render_report(rep, demo=False):
    head = ICON + " Sweeper-Bot Detector: wallet %s" % short_addr(rep["wallet"])
    if demo:
        head += " (DEMO, made-up data)"
    lines = [head, ""]
    lines += verdict_lines(rep)
    lines += ["", "What was checked:"]
    lines.append("\u2022 SOL balance now: %s" % sol(rep.get("balance_lamports")))
    lines.append("\u2022 Recent transactions read: %d%s" % (
        rep["txs_read"], " (only the newest part of a busy history)" if rep.get("partial") else ""))
    if rep.get("oldest"):
        lines.append("\u2022 Time span: %s to %s" % (stamp(rep["oldest"]), stamp(rep.get("newest"))))
    lines.append("\u2022 SOL deposits seen: %d \u00b7 SOL sends seen: %d" % (len(rep["sol_in"]), len(rep["sol_out"])))
    if rep.get("account_missing"):
        lines.append("\u2022 This address has no account on Solana right now (never used, or fully emptied).")

    lines += ["", "Technical evidence:"]
    if rep["sweeps"]:
        lines.append("Rapid sweeps (SOL in, then out again fast):")
        for s in rep["sweeps"][:6]:
            lines.append("\u2022 in %s from %s at %s \u2192 out %s to %s after %s%s" % (
                sol(s["in_lamports"]), short_addr(s.get("from")), stamp(s.get("in_time")),
                sol(s["out_lamports"]), short_addr(s.get("to")), gap(s),
                ", left %s" % sol(s["left_lamports"]) if s["near_empty"] else ""))
        if len(rep["sweeps"]) > 6:
            lines.append("\u2022 \u2026 and %d more" % (len(rep["sweeps"]) - 6))
    else:
        lines.append("\u2022 No rapid in-then-out SOL sweeps found.")
    if rep["top_dest"] and rep["top_dest_n"] >= 2:
        lines.append("\u2022 Recurring destination: %s received %d of the %d rapid sweeps." % (
            short_addr(rep["top_dest"]), rep["top_dest_n"], len(rep["sweeps"])))
    if rep["near_empty"]:
        lines.append("\u2022 Left near empty (0.003 SOL or less) after %d sweep%s." % (
            rep["near_empty"], "" if rep["near_empty"] == 1 else "s"))
    if rep["other_paid"]:
        lines.append("\u2022 Outgoing SOL transfers where another wallet paid the fee: %d." % rep["other_paid"])
    if rep["top_out"] and rep["top_out_n"] >= 3:
        lines.append("\u2022 Most common SOL destination: %s (%d sends, %d left the wallet near empty)." % (
            short_addr(rep["top_out"]), rep["top_out_n"], rep["empty_to_top"]))
    if rep["token_sweeps"]:
        lines.append("\u2022 Tokens that arrived and left again within minutes: %d." % len(rep["token_sweeps"]))
    if rep["delegates"]:
        lines.append("Token account permissions:")
        for d in rep["delegates"][:5]:
            if d["kind"] == "delegate":
                lines.append("\u2022 %s has a delegate %s (can move the tokens)" % (
                    short_addr(d.get("mint")), short_addr(d.get("who"))))
            else:
                lines.append("\u2022 %s has a close authority %s (can close the account)" % (
                    short_addr(d.get("mint")), short_addr(d.get("who"))))
    else:
        lines.append("\u2022 No delegate or foreign close authority on its token accounts.")
    if rep.get("unreadable"):
        lines.append("\u2022 Transactions that could not be read: %d." % rep["unreadable"])
    lines += ["", LIMITS, "", SAFE, "", NFA]
    return "\n".join(lines)
