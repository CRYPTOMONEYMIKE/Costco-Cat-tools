"""Plain-English Telegram rendering for Coin Age Check.

Plain-English verdict first (clear for a 13-year-old), the dates and technical details below.
Label-safe: no @ mentions and no clickable links. Addresses are truncated.
Descriptive only: age is not safety. Never says old means safe or new means bad. Times in PT."""

from .demos import DEMO_BLURB, DEMO_ORDER
from .scan import clean_text, fmt_pt, plain_age, plain_gap, short_addr_fallback

ICON = "\U0001F382"
NFA = "NFA. Read-only check of public data. Not financial advice, and not a buy or sell signal."
SAFE = ("Read-only: it only looks at public dates. No wallet connect, nothing is signed, and it never "
        "asks for keys or your wallet.")
LIMITS = ("How to read it: the age comes from the coin's creation time on Jupiter, cross-checked with its oldest "
          "pool on GeckoTerminal and DexScreener and when RugCheck first saw it. If Jupiter's date is much later "
          "than the first pool (Jupiter lists some older coins late), the earliest pool time is used instead. "
          "Age is not safety: an old coin is not automatically safe, and a new coin is not automatically bad. "
          "It only tells you how much history the coin can have.")

VERDICT_WORDS = {
    "brand_new": "\U0001F195 BRAND NEW",
    "new": "\U0001F550 NEW",
    "recent": "\U0001F4C5 RECENT",
    "older": "\U0001F5D3\uFE0F OLDER COIN",
    "unknown": "\u26AA COULD NOT CHECK",
}


def short_addr(value):
    return short_addr_fallback(value)


def usd(v):
    if v is None:
        return "?"
    if v >= 1_000_000:
        return "$%.2fM" % (v / 1_000_000)
    if v >= 10_000:
        return "$%.1fk" % (v / 1000)
    if v >= 1000:
        return "$%s" % format(int(round(v)), ",")
    if v >= 10:
        return "$%.0f" % v
    return "$%.2f" % v


def usage():
    return "\n".join([
        ICON + " Coin Age Check: is this coin brand new, or has it been around?",
        "",
        "Paste a coin's contract address, a pool address, a $TICKER, or a DexScreener / Solscan / Pump.fun link. "
        "It tells you when the coin was created, how old it is in plain words, which launchpad it came from, "
        "when it graduated, and when its main pool opened.",
        "",
        "How to use:",
        "\u2022 /coinage <token mint / contract address>",
        "\u2022 A pool address, a $TICKER, or a DexScreener, Solscan or Pump.fun link works too",
        "\u2022 Try a demo: /coinage demo minutes | demo hours | demo days | demo old | demo graduated | demo no-date",
        "",
        "Alias: /howold. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Coin Age Check demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /coinage demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return ("\U0001F6D1 STOP. That looks like a seed phrase or private key. It was not checked, saved or shared. "
            "If this is your real seed phrase or private key, move your funds to a new wallet, because anyone who "
            "saw it could take them. " + ICON + " Coin Age Check only needs a coin's public contract address.\n\n"
            + NFA)


def invalid(message):
    return ICON + " " + message + "\n\n" + NFA


def error(message):
    return ICON + " Coin Age Check: " + message + "\n\n" + NFA


def not_token(addr, kind):
    a = short_addr(addr)
    what = {
        "wallet": "looks like a wallet, not a coin",
        "token_account": "looks like a token account, not a coin",  # noqa: S105  # nosec B105 - message text
        "program": "looks like a program, not a coin",
        "pool_unresolved": "looks like a pool, but I could not find which coin it trades",
        "missing": "was not found on Solana",
        "quote": "is SOL or a dollar stablecoin, which this check is not meant for",
    }.get(kind, "is not a coin I can check")
    return (ICON + " Coin Age Check: %s %s. Paste the coin's contract address (token mint).\n\n" % (a, what)
            + NFA)


def ticker_problem(ticker, kind, options):
    t = clean_text(ticker, 16)
    if kind == "lookup_failed":
        return (ICON + " Coin Age Check: I could not look up the ticker $%s right now. Paste the contract "
                "address instead.\n\n" % t + NFA)
    if kind == "not_found":
        return (ICON + " Coin Age Check: I could not find a Solana coin with the ticker $%s. Paste the "
                "contract address instead.\n\n" % t + NFA)
    lines = [ICON + " Coin Age Check: more than one coin uses the ticker $%s. Paste the exact contract "
             "address of the one you mean:" % t]
    for mint, sym, liq in options:
        lines.append("\u2022 %s (%s, liquidity %s)" % (short_addr(mint), clean_text(sym, 12), usd(liq)))
    lines += ["", NFA]
    return "\n".join(lines)


def _sym(rep):
    return clean_text(rep.get("symbol") or "this coin", 16)


def verdict_lines(rep):
    v = rep.get("verdict")
    sym = _sym(rep)
    if v == "unknown" or rep.get("created") is None:
        return ["\u26AA COULD NOT CHECK. I could not find a creation date or a pool date for %s, so I can't say "
                "how old it is. Please try again in a minute." % sym]
    age = plain_age(rep.get("age_s"))
    head = {
        "brand_new": "%s. %s is %s old. There is very little history yet." % (VERDICT_WORDS[v], sym, age),
        "new": "%s. %s is %s old (under 1 day)." % (VERDICT_WORDS[v], sym, age),
        "recent": "%s. %s is %s old (a few days to a few weeks)." % (VERDICT_WORDS[v], sym, age),
        "older": "%s. %s is %s old (more than a month)." % (VERDICT_WORDS[v], sym, age),
    }[v]
    lines = [head]
    if rep.get("basis") == "pool_age":
        lines.append("Jupiter has no creation date for this coin, so this is the age of its oldest pool.")
    elif rep.get("basis") == "earliest_pool":
        lines.append("This age uses the coin's earliest pool, because Jupiter's own date for it is later "
                     "(Jupiter listed it after it was already trading).")
    elif rep.get("basis") == "rugcheck_detected":
        lines.append("No creation date or pool date was found, so this is when RugCheck first saw the coin. "
                     "It could be older.")
    bits = []
    if rep.get("launchpad"):
        bits.append("Launched on %s" % clean_text(rep["launchpad"], 30))
    if rep.get("grad_after_s") is not None:
        bits.append("graduated %s after launch" % plain_gap(rep["grad_after_s"]))
    if bits:
        lines.append(". ".join(b[0].upper() + b[1:] for b in bits) + ".")
    if rep.get("main_newer") is True and rep.get("main_created") is not None:
        lines.append("Its main pool is newer than the coin: it opened %s, %s after the coin was created. "
                     "The coin moved to a new pool." % (fmt_pt(rep["main_created"]),
                                                        plain_gap(rep["main_created"] - rep["created"])))
    elif rep.get("main_on_curve"):
        lines.append("It is still trading on its launchpad curve pool.")
    lines.append("Age is not safety: old does not mean safe, and new does not mean bad.")
    return lines


def render_report(rep, demo=False):
    sym = _sym(rep)
    title = ICON + " Coin Age Check: " + sym
    if demo:
        title += " (DEMO, made-up data)"
    lines = [title, ""]
    lines += verdict_lines(rep)
    if rep.get("ticker"):
        lines += ["", "Ticker $%s matched contract %s. Always check the full contract address, because many coins "
                  "share a ticker." % (clean_text(rep["ticker"], 16), short_addr(rep.get("mint")))]
    if rep.get("pasted_pair"):
        lines += ["", "You pasted pool %s. This is the coin that pool trades: %s."
                  % (short_addr(rep["pasted_pair"]), short_addr(rep.get("mint")))]

    if rep.get("created") is not None:
        lines += ["", "Dates (PT):"]
        basis = {
            "jupiter_created": "Jupiter creation time",
            "earliest_pool": "earliest pool time",
            "pool_age": "oldest pool time (pool age)",
            "rugcheck_detected": "RugCheck first saw it",
        }.get(rep.get("basis"), "creation time")
        lines.append("\u2022 Coin created: %s (%s old), from the %s"
                     % (fmt_pt(rep["created"]), plain_age(rep.get("age_s")), basis))
        if rep.get("launchpad"):
            lines.append("\u2022 Launchpad: %s" % clean_text(rep["launchpad"], 30))
        if rep.get("graduated") is not None:
            g = "\u2022 Graduated from its launchpad: %s" % fmt_pt(rep["graduated"])
            if rep.get("grad_after_s") is not None:
                g += " (%s after creation)" % plain_gap(rep["grad_after_s"])
            elif rep.get("grad_note") == "graduation_before_creation":
                g += " (listed before the creation time used here)"
            lines.append(g)
        elif rep.get("launchpad"):
            lines.append("\u2022 Graduation: none recorded (still on the launchpad, or not a launchpad coin "
                         "that graduates)")
        if rep.get("main_pool"):
            m = "\u2022 Main pool: %s" % short_addr(rep["main_pool"])
            if rep.get("main_dex"):
                m += " (%s)" % clean_text(rep["main_dex"], 24)
            if rep.get("main_created") is not None:
                m += ", opened %s" % fmt_pt(rep["main_created"])
                if rep.get("main_newer") is True:
                    m += " (newer than the coin)"
                elif rep.get("main_newer") is False:
                    m += " (about the same time as the coin)"
            if rep.get("main_liq"):
                m += ", liquidity %s" % usd(rep["main_liq"])
            lines.append(m)

        lines += ["", "Details:"]
        lines.append("\u2022 Contract: %s" % short_addr(rep.get("mint")))
        for c in rep.get("checks") or []:
            lines.append("\u2022 %s: %s" % (c["label"], fmt_pt(c["ts"])))
        if rep.get("pools_seen"):
            n = rep["pools_seen"]
            lines.append("\u2022 Pools seen for this coin: %d" % n)
        if rep.get("holders"):
            lines.append("\u2022 Holders: %s" % format(int(rep["holders"]), ","))
        lines.append("\u2022 Tiers: under 1 hour = brand new; under 1 day = new; under 30 days = recent; "
                     "30 days or more = older coin")
    src = rep.get("sources") or {}
    names = [n for k, n in (("jupiter", "Jupiter"), ("rugcheck", "RugCheck"), ("geckoterminal", "GeckoTerminal"),
                            ("dexscreener", "DexScreener")) if src.get(k)]
    lines.append("\u2022 Sources: Solana RPC (address check)%s" % ((", " + ", ".join(names)) if names else ""))
    lines += ["", LIMITS, "", SAFE, "", NFA]
    return "\n".join(lines)
