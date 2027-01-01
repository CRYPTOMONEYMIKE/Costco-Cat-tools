"""Plain-English Telegram rendering for Supply Gap Check.

Plain-English verdict first (clear for a 13-year-old), numbers and technical details below.
Label-safe: no @ mentions and no clickable links. Addresses are truncated.
Descriptive only, NFA. Missing data is "could not check", never "safe"."""

from .demos import DEMO_BLURB, DEMO_ORDER
from .scan import clean_text, short_addr_fallback

ICON = "\U0001F4E6"
NFA = "NFA. Read-only check of public data. Not financial advice, and not a buy or sell signal."
SAFE = ("Read-only: it only looks at public supply numbers. No wallet connect, nothing is signed, and it never "
        "asks for keys or your wallet.")

VERDICT_WORDS = {
    "all": "\U0001F7E2 ALMOST ALL SUPPLY IS CIRCULATING",
    "some": "\U0001F7E1 SOME SUPPLY IS NOT CIRCULATING",
    "most": "\U0001F534 MOST SUPPLY IS NOT CIRCULATING",
    "unknown": "\u26AA COULD NOT CHECK",
}


def short_addr(value):
    return short_addr_fallback(value)


def usd(v):
    if v is None:
        return "?"
    if 999_995_000 <= v < 1_000_000_000:
        v = 1_000_000_000
    if v >= 1_000_000_000:
        return "$%.2fB" % (v / 1_000_000_000)
    if v >= 1_000_000:
        return "$%.2fM" % (v / 1_000_000)
    if v >= 10_000:
        return "$%.1fk" % (v / 1000)
    if v >= 1000:
        return "$%s" % format(int(round(v)), ",")
    if v >= 10:
        return "$%.0f" % v
    return "$%.2f" % v


def amount(v):
    if v is None:
        return "?"
    if 999_995_000 <= v < 1_000_000_000:
        v = 1_000_000_000
    if 999_995_000_000 <= v < 1_000_000_000_000:
        v = 1_000_000_000_000
    if v >= 1_000_000_000_000:
        return "%.2fT" % (v / 1_000_000_000_000)
    if v >= 1_000_000_000:
        return "%.2fB" % (v / 1_000_000_000)
    if v >= 1_000_000:
        return "%.2fM" % (v / 1_000_000)
    if v >= 1000:
        return "%s" % format(int(round(v)), ",")
    if v >= 1:
        return "%.2f" % v
    return "%.4g" % v


def pct_txt(p):
    if p is None:
        return "?"
    if 0 < p < 0.1:
        return "under 0.1%"
    if p < 10:
        return "%.1f%%" % p
    return "%.0f%%" % p


def usage():
    return "\n".join([
        ICON + " Supply Gap Check: how much of this coin is not out in the market yet?",
        "",
        "Paste a coin's contract address, a pool address, a $TICKER, or a DexScreener / Solscan / Pump.fun link. "
        "Market cap only counts the coins that are circulating. If a big part of the supply is held back "
        "(team, investors, treasury), it can come onto the market later and push the price down.",
        "",
        "How to use:",
        "\u2022 /supplygap <token mint / contract address>",
        "\u2022 A pool address, a $TICKER, or a DexScreener, Solscan or Pump.fun link works too",
        "\u2022 Try a demo: /supplygap demo all | demo some | demo most | demo missing",
        "",
        "Alias: /notcirculating. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Supply Gap Check demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /supplygap demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return ("\U0001F6D1 STOP. That looks like a seed phrase or private key. It was not checked, saved or shared. "
            "If this is your real seed phrase or private key, move your funds to a new wallet, because anyone who "
            "saw it could take them. " + ICON + " Supply Gap Check only needs a coin's public contract address.\n\n"
            + NFA)


def invalid(message):
    return ICON + " " + message + "\n\n" + NFA


def error(message):
    return ICON + " Supply Gap Check: " + message + "\n\n" + NFA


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
    return (ICON + " Supply Gap Check: %s %s. Paste the coin's contract address (token mint).\n\n" % (a, what)
            + NFA)


def ticker_problem(ticker, kind, options):
    t = clean_text(ticker, 16)
    if kind == "lookup_failed":
        return (ICON + " Supply Gap Check: I could not look up the ticker $%s right now. Paste the contract "
                "address instead.\n\n" % t + NFA)
    if kind == "not_found":
        return (ICON + " Supply Gap Check: I could not find a Solana coin with the ticker $%s. Paste the "
                "contract address instead.\n\n" % t + NFA)
    lines = [ICON + " Supply Gap Check: more than one coin uses the ticker $%s. Paste the exact contract "
             "address of the one you mean:" % t]
    for mint, sym, liq in options:
        lines.append("\u2022 %s (%s, liquidity %s)" % (short_addr(mint), clean_text(sym, 12), usd(liq)))
    lines += ["", NFA]
    return "\n".join(lines)


def _sym(rep):
    return rep.get("symbol") or short_addr(rep.get("mint"))


def verdict_lines(rep):
    v = rep.get("verdict")
    sym = _sym(rep)
    pct = rep.get("pct")
    if v == "all":
        if pct is not None and pct < 0.1:
            return [VERDICT_WORDS["all"] + ". Almost all of %s is circulating." % sym]
        return [VERDICT_WORDS["all"] + ". Only about %s of %s is not circulating yet." % (pct_txt(pct), sym)]
    if v == "some":
        return [VERDICT_WORDS["some"] + ". About %s of %s is not in circulation yet." % (pct_txt(pct), sym),
                "Market cap counts only the coins trading now. If the rest comes onto the market later, "
                "it can push the price down."]
    if v == "most":
        return [VERDICT_WORDS["most"] + ". About %s of %s is not in circulation yet." % (pct_txt(pct), sym),
                "Market cap counts only the coins trading now. If the rest comes onto the market later, "
                "it can push the price down."]
    return [VERDICT_WORDS["unknown"] + ". I could not find how much of %s is circulating, so this is unknown, "
            "not safe." % sym]


def render_report(rep, demo=False):
    sym = _sym(rep)
    head = ICON + " Supply Gap Check \u00B7 %s" % sym
    if demo:
        head += " (demo, made-up data)"
    lines = [head, ""] + verdict_lines(rep) + [""]
    lines.append("\u2022 Circulating: %s%s" % (amount(rep.get("circ")),
                                               " (estimated from DexScreener)" if rep.get("circ_basis") == "dexscreener" else ""))
    lines.append("\u2022 Total supply: %s%s" % (amount(rep.get("total")),
                                                " (from Jupiter)" if rep.get("total_basis") in ("jupiter", "jupiter_mismatch") else ""))
    if rep.get("not_circ") is not None:
        lines.append("\u2022 Not circulating: about %s (%s of total)" % (amount(rep.get("not_circ")), pct_txt(rep.get("pct"))))
    if rep.get("mcap") is not None or rep.get("fdv") is not None:
        fdv_part = usd(rep.get("fdv"))
        if rep.get("fdv_ratio") and rep.get("fdv_ratio") >= 1.05:
            fdv_part += ", about %.1fx the market cap" % rep["fdv_ratio"]
        lines.append("\u2022 Market cap: %s \u00B7 FDV (if all coins counted): %s" % (usd(rep.get("mcap")), fdv_part))
    if rep.get("supply_mismatch"):
        lines.append("\u2022 Note: on-chain supply is %s but Jupiter lists %s total. The numbers above use %s, so "
                     "treat them with care; a green verdict is never shown while the two disagree." % (
                         amount(rep.get("chain_supply")), amount(rep.get("jup_total")),
                         "Jupiter's own numbers" if rep.get("total_basis") == "jupiter_mismatch" else "the on-chain supply"))
    if "dex_mcap_equals_fdv" in (rep.get("notes") or []) and rep.get("circ") is None:
        lines.append("\u2022 Note: DexScreener shows the same market cap and FDV, which usually means it has no separate "
                     "circulating number, so I can't use it.")
    if "rpc_failed" in (rep.get("notes") or []):
        lines.append("\u2022 Note: Solana's public servers didn't answer, so the total supply comes from Jupiter.")
    if "circ_above_total" in (rep.get("notes") or []):
        lines.append("\u2022 Note: Jupiter's circulating supply is bigger than the total supply, so the gap "
                     "could not be worked out.")
    if rep.get("launchpad"):
        lines.append("\u2022 Launchpad: %s" % rep["launchpad"])
    lines.append("\u2022 Contract: %s" % short_addr(rep.get("mint")))
    lines += ["",
              "How to read it: circulating supply is Jupiter's estimate (or DexScreener's market cap vs FDV when "
              "Jupiter has none), so read it as \"about\". Burned coins are already gone from the total supply. "
              "Bridged or wrapped coins can show odd numbers. Under 5% not circulating = green, 5% to 30% = yellow, "
              "over 30% = red.",
              "Next: /unlockwatch <CA> shows locked tokens and unlock dates.",
              "",
              NFA]
    return "\n".join(lines)
