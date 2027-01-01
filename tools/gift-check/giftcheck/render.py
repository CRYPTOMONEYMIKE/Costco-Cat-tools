"""Plain-English Telegram rendering for Bought or Gifted Check.

Plain-English verdict first (clear for a 13-year-old), technical evidence below. Label-safe: no @ mentions and
no clickable links."""
import datetime

from .demos import DEMO_BLURB, DEMO_ORDER

NFA = "NFA. Read-only check of public data. Not financial advice. Not a buy or sell signal."
ICON = "\U0001F381"
SAFE = ("Read-only: it only looks at public on-chain data. No wallet connect, nothing is signed, "
        "and it never asks for keys or your wallet.")
LIMITS = ("How to read it: \"sent for free\" means the coins arrived without this wallet paying for them. That can be "
          "a marketing plant, an airdrop, or a move between someone's own wallets, so it is a warning sign, not proof "
          "of a scam. \"From the creator\" is only said when the sender is the coin's creator or was first funded by "
          "the creator.")


def short_addr(value):
    value = str(value or "")
    if len(value) < 12:
        return value or "unknown"
    return "%s\u2026%s" % (value[:4], value[-4:])


def stamp(ts):
    if not ts:
        return "?"
    return datetime.datetime.fromtimestamp(int(ts), datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def usd(v):
    if v is None:
        return "?"
    if v >= 1000:
        return "$%s" % format(int(round(v)), ",")
    if v >= 1:
        return "$%.2f" % v
    if v > 0:
        return "<$1"
    return "$0"


def name(c):
    s = c.get("symbol")
    return "%s (%s)" % (s, short_addr(c["mint"])) if s else short_addr(c["mint"])


def usage():
    return "\n".join([
        ICON + " Bought or Gifted Check: did this wallet BUY the coins it holds, or were they sent to it?",
        "",
        "Token teams sometimes send free coins to famous traders' wallets, so copy-traders think the trader bought "
        "in. Paste a public wallet and this check looks at how each coin first arrived: paid for (bought), or sent "
        "for free (gifted), and whether the sender was the coin's creator.",
        "",
        "How to use:",
        "\u2022 /giftcheck <public wallet address>",
        "\u2022 /giftcheck <public wallet address> <token mint> for one coin",
        "\u2022 A Solscan or Solana Explorer account link works too",
        "\u2022 Try a demo: /giftcheck demo bought | demo gifted | demo devgift | demo spam | demo partial",
        "",
        "Alias: /boughtor. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Bought or Gifted Check demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /giftcheck demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "Bought or Gifted Check never needs it. Do not paste your seed phrase or private key anywhere, including "
        "here. If you already pasted it somewhere else, treat that wallet as stolen: move your funds to a brand-new "
        "wallet on a clean device.",
        "",
        "Send only a public wallet address (optionally followed by a token mint) or a Solscan / Solana Explorer "
        "account link.",
    ])


def invalid(message):
    return ICON + " " + message + "\n\n" + NFA


def error(message):
    return ICON + " \u26AA COULD NOT CHECK. " + message + "\n\n" + NFA


def not_wallet(addr, kind):
    what = {"mint": "a token mint (a coin), not a wallet",
            "token_account": "a token account, not a wallet",  # nosec B105 - display text
            "program": "a program, not a wallet"}.get(kind, "not a wallet")
    return (ICON + " %s looks like %s. Send the public wallet address you want checked, then optionally the coin: "
            "/giftcheck <wallet> [mint].\n\n" % (short_addr(addr), what) + NFA)


STATUS_TEXT = {
    "too_long": "history too long to reach the first transaction",
    "unreadable": "history could not be read",
    "no_history": "no transaction history found",
    "timeout": "ran out of time",
    "unclear": "could not see how it first arrived",
}


def coin_label(c):
    if c["status"] != "ok":
        return "\u26AA " + STATUS_TEXT.get(c["status"], "could not check")
    if c["how"] == "bought":
        return "\u2705 bought"
    if c["dev_link"]:
        return "\U0001F6A9 sent for free by the creator" + (" (junk/spam)" if c["spam"] else "")
    if c["spam"]:
        return "\U0001F5D1\uFE0F sent for free (junk/spam token)"
    if c.get("dust"):
        return "\U0001F381 sent for free (dust, worth under $1)"
    return "\U0001F381 sent for free"


def _plural(n, one, many):
    return "%d %s" % (n, one if n == 1 else many)


def single_lines(rep):
    c = rep.get("target") or {}
    v = rep["verdict"]
    nm = name(c) if c else short_addr(rep.get("mint"))
    if v == "bought":
        return ["\u2705 BOUGHT. This wallet paid for %s. It was not sent for free." % nm]
    if v == "devgift":
        link = ("the coin's creator" if c.get("dev_link") == "sender"
                else "a wallet first funded by the coin's creator")
        extra = " It is also a junk/spam token." if c.get("spam") else ""
        return ["\U0001F6A9 GIFTED BY THE CREATOR. %s was sent to this wallet for free by %s. That can be a "
                "marketing plant, not a real buy.%s" % (nm, link, extra)]
    if v == "spam":
        return ["\U0001F5D1\uFE0F GIFTED JUNK. %s was sent to this wallet for free, and it looks like a worthless "
                "spam token. Nobody paid for it, and it is not worth copying." % nm]
    if v == "gifted":
        return ["\U0001F381 GIFTED. %s was sent to this wallet for free, not bought. That can be a gift, an airdrop, "
                "or a move from another wallet. Don't assume the wallet chose to buy it." % nm]
    if v == "exchange":
        return ["\U0001F3E6 EXCHANGE WALLET. This is a known %s exchange wallet. Exchange wallets get coins by "
                "deposit, so bought vs gifted does not mean the same thing here." % rep.get("exchange")]
    why = STATUS_TEXT.get(c.get("status"), "history could not be read") if c else "history could not be read"
    if c and rep.get("requested_missing") and c.get("status") == "no_history":
        why = "this wallet has no history with that coin"
    return ["\u26AA COULD NOT CHECK. %s for %s, so I can't say if it was bought or gifted." % (why[0].upper() + why[1:], nm)]


def wallet_lines(rep):
    v = rep["verdict"]
    gifts = [c for c in rep["coins"] if c["status"] == "ok" and c["how"] in ("gifted", "minted") and not c["spam"]]
    devs = [c for c in rep["coins"] if c["status"] == "ok" and c["dev_link"] and not c["spam"]]
    if v == "empty":
        return ["\u26AA COULD NOT CHECK. This wallet holds no coins right now, so there is nothing to check. "
                "Add a token mint to check one coin: /giftcheck <wallet> <mint>."]
    if v == "unknown":
        return ["\u26AA COULD NOT CHECK. The history of the coins in this wallet could not be read, so I can't say "
                "if they were bought or gifted. Try again in a minute."]
    if v == "exchange":
        return ["\U0001F3E6 EXCHANGE WALLET. This is a known %s exchange wallet. Exchange wallets get coins by "
                "deposit, so bought vs gifted does not mean the same thing here." % rep.get("exchange")]
    if v == "devgift":
        return ["\U0001F6A9 GIFTED BY THE CREATOR. %s in this wallet %s sent for free by the coin's own creator "
                "(or a wallet the creator funded). That is a marketing plant, not a real buy. Don't copy that."
                % (_plural(len(devs), "coin", "coins"), "was" if len(devs) == 1 else "were")]
    if v == "gifts":
        return ["\U0001F7E1 SOME GIFTS. %s in this wallet %s sent for free, not bought. Don't copy those."
                % (_plural(len(gifts), "coin", "coins"), "was" if len(gifts) == 1 else "were")]
    if v == "spam_only":
        return ["\U0001F5D1\uFE0F ONLY JUNK GIFTS. Every coin checked in this wallet was sent for free, and they all "
                "look like worthless spam tokens."]
    junk = rep["spam_gifts"]
    real = rep["bought"] + rep["real_gifts"]
    if rep["bought"] * 2 >= real and real:
        head = ("🟢 MOSTLY BOUGHT. This wallet paid for most of the coins it holds that are worth "
                "something (%d of %d)." % (rep["bought"], real))
    else:
        head = ("🟢 MOSTLY BOUGHT. No coin worth $1 or more was sent to this wallet for free. It paid for "
                "%d of the %d coins checked that are worth something." % (rep["bought"], real))
    if junk:
        head += " %d junk, spam or dust token%s %s also sent for free, which is common and not a trap by itself." % (
            junk, "" if junk == 1 else "s", "was" if junk == 1 else "were")
    return [head]


def render_report(rep, demo=False):
    single = bool(rep.get("mint"))
    head = ICON + " Bought or Gifted Check: wallet %s" % short_addr(rep["wallet"])
    if single:
        head += ", coin %s" % short_addr(rep["mint"])
    if demo:
        head += " (DEMO, made-up data)"
    lines = [head, ""]
    lines += single_lines(rep) if single else wallet_lines(rep)
    if not single and rep["verdict"] not in ("empty", "unknown") and rep.get("unchecked"):
        lines.append("Note: %d coin%s could not be checked (history too long or unreadable), so this answer covers "
                     "the %d coin%s that could be checked." % (rep["unchecked"], "" if rep["unchecked"] == 1 else "s",
                                                             rep["checked"], "" if rep["checked"] == 1 else "s"))
    if single and rep.get("requested_missing"):
        lines.append("Note: this wallet does not hold that coin right now (it may have sold it). The answer is about "
                     "how it first arrived.")

    lines += ["", "What was checked:"]
    lines.append("\u2022 Coins held now: %d%s" % (rep.get("held_total", 0),
                                               " (checked the %d biggest by value)" % len(rep["coins"])
                                               if rep.get("skipped") else ""))
    lines.append("\u2022 Coins checked: %d \u00b7 bought: %d \u00b7 sent for free: %d (junk/spam/dust: %d) \u00b7 could not "
                 "check: %d" % (rep["checked"], rep["bought"], rep["gifts"], rep["spam_gifts"], rep["unchecked"]))

    lines += ["", "Coin by coin:" if not single else "Details:"]
    coins = rep["coins"]
    if single and rep.get("target"):
        coins = [rep["target"]] + [c for c in coins if c is not rep["target"]][:6]
    for c in coins[:MAX_SHOW]:
        bits = [coin_label(c)]
        if c.get("usd"):
            bits.append("worth about %s" % usd(c["usd"]))
        if not c.get("held_now"):
            bits.append("not held now")
        lines.append("\u2022 %s: %s" % (name(c), " \u00b7 ".join(bits)))
    if len(coins) > MAX_SHOW:
        lines.append("\u2022 \u2026 and %d more" % (len(coins) - MAX_SHOW))

    lines += ["", "Technical evidence:"]
    shown = 0
    for c in coins:
        if c["status"] != "ok" or not c.get("arrival"):
            continue
        a = c["arrival"]
        shown += 1
        if shown > 8:
            break
        how = {"bought": "bought", "minted": "minted into the wallet"}.get(c["how"], "sent for free")
        s = "\u2022 %s: first arrived %s, %s" % (name(c), stamp(a.get("time")), how)
        if c["how"] == "bought" and a.get("swap_programs"):
            s += " via %s" % ", ".join(a["swap_programs"][:2])
        elif c["how"] == "bought" and c.get("why"):
            s += " (%s)" % c["why"]
        if c.get("sender"):
            s += ", sender %s" % short_addr(c["sender"])
        if c.get("dev_link") == "sender":
            s += " = creator"
        elif c.get("dev_link") == "funder":
            s += ", sender first funded by the creator"
        if c.get("sold_later"):
            s += "; sold some later"
        elif c.get("moved_later"):
            s += "; moved some out later"
        if a.get("n_recipients", 0) >= 5 and c["how"] != "bought":
            s += "; same transaction sent this coin to %d wallets (mass send)" % (a["n_recipients"] + 1)
        lines.append(s)
    for c in coins:
        if c["status"] != "ok":
            lines.append("\u2022 %s: %s." % (name(c), STATUS_TEXT.get(c["status"], "could not check")))
    if shown == 0 and not any(c["status"] != "ok" for c in coins):
        lines.append("\u2022 No coin history to show.")
    lines += ["", LIMITS, "", SAFE, "", NFA]
    return "\n".join(lines)


MAX_SHOW = 15
