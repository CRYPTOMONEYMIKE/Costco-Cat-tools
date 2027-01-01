"""Plain-English Telegram rendering for Same-Dev Bag Check.

Label-safe: no @ mentions and no clickable links. Sites are named without a URL.
"""
from .demos import DEMO_BLURB, DEMO_ORDER

NFA = "NFA. Read-only check. Not financial advice."
ICON = "\U0001F9EC"
MAX_OTHERS_SHOWN = 8
SAFE = "Read-only: it only looks at public on-chain data. No wallet connect, nothing is signed, and it never asks for keys or your wallet."

STATUS_ICON = {"alive": "\U0001F7E2", "low-liq": "\U0001F7E1", "rugged/dead": "\U0001F534", "unknown": "\u2753"}


def short_addr(value):
    value = str(value or "")
    if len(value) < 12:
        return value
    return "%s\u2026%s" % (value[:4], value[-4:])


def usd(v):
    if v is None:
        return "?"
    v = float(v)
    if v >= 1_000_000_000:
        return "$%.1fB" % (v / 1_000_000_000)
    if v >= 1_000_000:
        return "$%.1fM" % (v / 1_000_000)
    if v >= 1_000:
        return "$%.1fK" % (v / 1_000)
    return "$%.0f" % v


def sol(lamports):
    return "%.3f SOL" % (float(lamports or 0) / 1_000_000_000)


def usage():
    return "\n".join([
        ICON + " Same-Dev Bag Check: what else did this coin's dev launch?",
        "",
        "Paste a token and it finds the wallet that created it, then lists the other coins that same dev launched, "
        "with each one's market cap, liquidity and whether it is alive, low-liquidity, or dead/rugged. "
        "Paste a public wallet instead and it groups the coins that wallet holds by their dev.",
        "",
        "How to use:",
        "\u2022 /samedev <token mint / contract address>",
        "\u2022 A Solscan, DexScreener or Pump.fun link works too",
        "\u2022 /samedev <public wallet> \u2014 group that wallet's coins by dev",
        "\u2022 Try a demo: /samedev demo serialrug | demo clean | demo fresh | demo wallet",
        "",
        "Alias: /devbag. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Same-Dev Bag Check demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /samedev demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "Same-Dev Bag Check never needs it. Do not paste your seed phrase or private key anywhere, including here. "
        "If you already pasted it somewhere else, move your funds to a new wallet.",
        "",
        "Send only a token mint, a Solscan / DexScreener / Pump.fun link, or a public wallet address.",
    ])


def invalid(message):
    return ICON + " " + message + "\n\n" + NFA


def error(message):
    return ICON + " " + message + "\n\n" + NFA


def _coin_line(c, prefix="\u2022"):
    st = c.get("status") or "unknown"
    label = c.get("symbol") or "?"
    return "%s %s $%s \u2014 mcap %s \u00b7 liq %s \u00b7 %s\n   %s" % (
        prefix, STATUS_ICON.get(st, "\u2753"), label, usd(c.get("mcap")), usd(c.get("liquidity")), st, c.get("mint"))


def render_token(rep, demo=False):
    t = rep["token"]
    head = ICON + " Same-Dev Bag Check: $%s" % t["symbol"]
    if demo:
        head += " (DEMO, made-up data)"
    lines = [head, "Mint: " + rep["mint"], ""]
    if not rep.get("sources_ok"):
        lines += ["\u2753 Couldn't load creator data for this coin right now. Try again in a few minutes.", "", SAFE, "", NFA]
        return "\n".join(lines)
    lines += ["%s %s" % (rep["icon"], rep["verdict"]), ""]
    lines.append("This coin: mcap %s \u00b7 liquidity %s \u00b7 %s" % (
        usd(t.get("mcap")), usd(t.get("liquidity")), t.get("status")))
    lines.append("Creator / dev wallet: %s" % (rep["creator"] or "not found"))
    lines += ["", "Details:"]
    others = rep["others"]
    counts = {}
    for c in others:
        counts[c["status"]] = counts.get(c["status"], 0) + 1
    if rep.get("creator_list_available"):
        lines.append("\u2022 Other coins by this dev (RugCheck list): %d" % len(others))
    else:
        lines.append("\u2022 Other coins list: RugCheck did not provide one for this coin")
    if others:
        lines.append("   alive %d \u00b7 low-liq %d \u00b7 dead/rugged %d \u00b7 unknown %d" % (
            counts.get("alive", 0), counts.get("low-liq", 0), counts.get("rugged/dead", 0), counts.get("unknown", 0)))
    if rep.get("dev_mints") is not None:
        lines.append("\u2022 Coins launched by this dev, all time (Jupiter): %d%s" % (
            rep["dev_mints"], " \u00b7 graduated: %d" % rep["dev_migrations"] if isinstance(rep.get("dev_migrations"), (int, float)) else ""))
    lines.append("\u2022 Creator-history danger mark (RugCheck): %s" % ("YES" if rep.get("history_flag") else "no"))
    if rep.get("creator_pct") is not None:
        lines.append("\u2022 Dev wallet holds now: %s%% of supply" % rep["creator_pct"])
    if rep.get("launchpad"):
        lines.append("\u2022 Launchpad: %s" % rep["launchpad"])
    f = rep.get("funding") or {}
    if f.get("funder"):
        lines.append("\u2022 Funding wallet (first SOL sent to the dev): %s (%s)" % (f["funder"], sol(f.get("lamports"))))
        if rep.get("funder_coins"):
            lines.append("   Coins in the list above whose dev is that funding wallet: %d" % len(rep["funder_coins"]))
    elif f.get("checked"):
        lines.append("\u2022 Funding wallet: not identified (%s)" % (f.get("note") or "not found"))
    elif f.get("note"):
        # Review fix L1: the funding lookup was skipped (history incomplete or failed). Say so.
        lines.append("\u2022 Funding wallet: not checked (%s)" % f.get("note"))
    if others:
        lines += ["", "Other coins from the same dev (newest first):"]
        for c in others[:MAX_OTHERS_SHOWN]:
            lines.append(_coin_line(c))
        if len(others) > MAX_OTHERS_SHOWN:
            lines.append("\u2026 and %d more." % (len(others) - MAX_OTHERS_SHOWN))
    lines += ["", "Status key: alive = trading with liquidity \u00b7 low-liq = under $1K liquidity \u00b7 "
              "dead/rugged = under $5K market cap, under $100 liquidity, or marked rugged.",
              "A dev can also launch from other wallets, so \"no other coins\" is not proof.",
              "", SAFE, "", NFA]
    return "\n".join(lines)


def render_wallet(rep, demo=False):
    head = ICON + " Same-Dev Bag Check: wallet %s" % short_addr(rep["wallet"])
    if demo:
        head += " (DEMO, made-up data)"
    lines = [head, "", "%s %s" % (rep["icon"], rep["verdict"]), ""]
    lines.append("Coins held: %d%s" % (rep["held"], " (checked the first %d)" % rep["checked"] if rep["held"] > rep["checked"] else ""))
    if rep["shared"]:
        lines += ["", "Coins that share a dev:"]
        for dev, cs in rep["shared"][:4]:
            lines.append("Dev %s made %d of them:" % (dev, len(cs)))
            for c in cs[:6]:
                lines.append(_coin_line(c, "  \u2022"))
    if rep["singles"]:
        lines += ["", "Coins with their own dev: %d" % len(rep["singles"])]
        for dev, cs in rep["singles"][:5]:
            c = cs[0]
            lines.append("\u2022 $%s \u2014 dev %s \u00b7 %s" % (c["symbol"], short_addr(dev), c["status"]))
    if rep["unknown"]:
        lines += ["", "Dev not found for %d coin%s: %s" % (
            len(rep["unknown"]), "" if len(rep["unknown"]) == 1 else "s",
            ", ".join("$" + c["symbol"] for c in rep["unknown"][:6]))]
    lines += ["", SAFE, "", NFA]
    return "\n".join(lines)
