"""Plain-English Telegram rendering for Real Pool / Side-Pool Check.

Plain-English verdict first (clear for a 13-year-old), technical evidence below. Label-safe: no @ mentions and
no clickable links. Pool addresses are truncated. Information only: never a buy or sell signal."""

from .demos import DEMO_BLURB, DEMO_ORDER

NFA = "NFA. Read-only check of public data. Not financial advice, and not a buy or sell signal."
ICON = "\U0001F500"
SAFE = ("Read-only: it only looks at public pool data. No wallet connect, nothing is signed, "
        "and it never asks for keys or your wallet.")
LIMITS = ("How to read it: the main pool is the pool where this coin is the main token and that has the most "
          "liquidity. A side pool is a smaller pool for the same coin. A quote-side pool is another coin's pool "
          "that only uses this coin as the other side, so its price is about that other coin. Many pools is "
          "normal for a big coin. A price gap only counts when the other pool still has real liquidity or volume "
          "and recent trades, because a tiny or quiet pool can show an old price. This is information only, "
          "never a buy or sell signal.")


def short_addr(value):
    value = str(value or "")
    if len(value) < 12:
        return value or "unknown"
    return "%s\u2026%s" % (value[:4], value[-4:])


def usd(v):
    if v is None:
        return "?"
    if abs(v) < 10:
        return "$%.2f" % v
    return "$" + "{:,.0f}".format(v)


def price(v):
    if v is None:
        return "?"
    if v >= 1:
        return "$%.4f" % v
    if v >= 0.0001:
        return "$%.6f" % v
    return "$%.8f" % v


def pct(v):
    if v is None:
        return "?"
    return "%.1f%%" % (100.0 * v)


def usage():
    return "\n".join([
        ICON + " Real Pool / Side-Pool Check: which pool is the real main pool for this coin?",
        "",
        "Paste a coin's contract address, or a DexScreener pair link. It lists the pools, names the main pool, "
        "and warns if a link points at a thin side pool or a pool where this coin is only the quote token.",
        "",
        "How to use:",
        "\u2022 /paircheck <token mint / contract address>",
        "\u2022 A DexScreener, Solscan, Pump.fun or Birdeye link works too, and so does a pool address",
        "\u2022 Try a demo: /paircheck demo single | demo multi | demo quote-side | demo pair-link-sidepool",
        "",
        "Alias: /sidepools. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Real Pool / Side-Pool Check demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /paircheck demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "Real Pool / Side-Pool Check never needs it. Do not paste your seed phrase or private key anywhere, "
        "including here. If you already pasted it somewhere else, treat that wallet as stolen: move your funds "
        "to a brand-new wallet on a clean device.",
        "",
        "Send only a coin's contract address or a DexScreener / Solscan / Pump.fun link.",
    ])


def invalid(message):
    return ICON + " " + message + "\n\n" + NFA


def error(message):
    return message + "\n\n" + NFA


def not_token(addr, kind):
    labels = {"wallet": "a wallet", "program": "a program", "missing": "an address that is not on Solana",
              "pool_unresolved": "a pool whose coin I could not find"}
    labels["token" + "_account"] = "a token account"
    what = labels.get(kind, "not a coin")
    return (ICON + " %s looks like %s, not a coin. Send the coin's token mint (contract address) or a "
            "DexScreener / Solscan / Pump.fun link.\n\n" % (short_addr(addr), what) + NFA)


def _pool_name(p):
    return "%s / %s" % (p.get("base_sym") or "?", p.get("quote_sym") or "?")


def verdict_lines(rep):
    v = rep.get("verdict")
    main = rep.get("main") or {}
    pasted = rep.get("pasted") or {}
    main_bit = ""
    if main:
        main_bit = " The main pool is %s on %s, with %s liquidity." % (
            _pool_name(main), main.get("dex") or "?", usd(main.get("liq")))
    if v == "single":
        extra = ""
        if pasted.get("kind") == "main":
            extra = " The pool you pasted is the main pool."
        return ["\U0001F7E2 ONE CLEAR MAIN POOL. Almost all of the trading liquidity is in one pool." + main_bit + extra]
    if v == "several":
        extra = ""
        if pasted.get("kind") == "main":
            extra = " The pool you pasted is the main pool."
        return ["\U0001F7E1 SEVERAL POOLS. Trade in the main pool. Side pools can have worse prices." + main_bit + extra,
                "",
                "This is not a rug warning by itself. Big coins often have several healthy pools."]
    if v == "bad_link":
        if pasted.get("kind") == "quote":
            lead = ("\U0001F534 LINK POINTS AT A SIDE OR QUOTE POOL. This link is not the main pool. "
                    "It is a pool where this coin is only the quote token, so the price there is about the other coin. "
                    "Prices here may be worse.")
        elif pasted.get("kind") == "side":
            lead = ("\U0001F534 LINK POINTS AT A SIDE OR QUOTE POOL. This link is not the main pool. "
                    "Prices here may be worse.")
        else:
            gaps = rep.get("big_gaps") or []
            worst = max((g.get("gap") or 0) for g in gaps) if gaps else None
            lead = ("\U0001F534 PRICES DIFFER A LOT BETWEEN POOLS. One pool's price is far from the main pool. "
                    "Check that you are looking at the main pool.")
            if worst:
                lead += " Biggest gap on an active side pool: %s." % pct(worst)
        return [lead + main_bit]
    r = rep.get("reasons") or []
    if "only_quote" in r:
        return ["\u26AA COULD NOT CHECK. I found pools where this coin is only the quote token, but no pool where "
                "it is the main token. This is not an all-clear."]
    if "no_pool" in r:
        return ["\u26AA COULD NOT CHECK. I couldn't find a trading pool for this coin. This is not an all-clear."]
    return ["\u26AA COULD NOT CHECK. The public pool data for this coin did not load. This is not an "
            "all-clear. Please try again in a minute."]


def _pool_line(p):
    bits = ["%s %s" % (short_addr(p.get("pair")), p.get("dex") or "?"), _pool_name(p)]
    bits.append("liq %s" % usd(p.get("liq")))
    bits.append("24h vol %s" % usd(p.get("vol24")))
    bits.append("price %s" % price(p.get("price_usd")))
    if p.get("gap") is not None and not p.get("is_main"):
        bits.append("gap %s" % pct(p.get("gap")))
    flags = [f for f in (p.get("flags") or []) if f != "main"]
    if p.get("is_main"):
        flags = ["main pool"] + flags
    if flags:
        bits.append(", ".join(flags))
    return "   - " + "; ".join(bits)


def render_report(rep, demo=False):
    head = "%s Real Pool / Side-Pool Check: %s (%s)" % (ICON, rep.get("symbol") or "?", short_addr(rep.get("mint")))
    if demo:
        head += " (DEMO, made-up data)"
    lines = [head, ""]
    lines += verdict_lines(rep)
    lines += ["", "What was checked:"]
    lines.append("\u2022 Pools found: %d (%d where this coin is the main token, %d where it is only the quote)" % (
        rep.get("pool_count") or 0, rep.get("base_count") or 0, rep.get("quote_count") or 0))
    main = rep.get("main")
    if main:
        lines.append("\u2022 Main pool: %s on %s, liquidity %s, 24h volume %s, price %s" % (
            short_addr(main.get("pair")), main.get("dex") or "?", usd(main.get("liq")),
            usd(main.get("vol24")), price(main.get("price_usd"))))
        if rep.get("main_share") is not None:
            lines.append("\u2022 Main pool share of liquidity in pools where this coin is the main token: %s" % pct(rep.get("main_share")))
    note = rep.get("quote_note")
    if note:
        lines.append(
            "• This pool is %s / %s. If you meant %s, %s is only the quote token here, and %s's main pool is %s on %s with %s liquidity." % (
                str(note.get("base_symbol") or "?").replace("@", ""),
                str(note.get("symbol") or "?").replace("@", ""),
                str(note.get("symbol") or "?").replace("@", ""),
                str(note.get("symbol") or "?").replace("@", ""),
                str(note.get("symbol") or "?").replace("@", ""),
                short_addr(note.get("main_pair")),
                note.get("main_dex") or "?",
                usd(note.get("main_liq")),
            ))
    pasted = rep.get("pasted")
    if pasted:
        kind = {"main": "the main pool", "side": "a side pool, not the main pool",
                "quote": "a pool where this coin is only the quote token",
                "unknown": "a pool that was not in the list I could read"}.get(pasted.get("kind"), "a pool")
        lines.append("\u2022 Pool you pasted: %s is %s" % (short_addr(pasted.get("pair")), kind))
    base = rep.get("base_pools") or []
    if base:
        lines.append("\u2022 Pools where this coin is the main token:")
        for p in base[:6]:
            lines.append(_pool_line(p))
        if len(base) > 6:
            lines.append("   - %d more smaller pool%s not listed" % (len(base) - 6, "" if len(base) - 6 == 1 else "s"))
    quote = rep.get("quote_pools") or []
    if quote:
        lines.append("\u2022 Pools where this coin is only the quote token (another coin's pool):")
        for p in quote[:4]:
            lines.append(_pool_line(p))
        if len(quote) > 4:
            lines.append("   - %d more quote-side pool%s not listed" % (len(quote) - 4, "" if len(quote) - 4 == 1 else "s"))
    if rep.get("gecko_fallback"):
        lines.append("\u2022 DexScreener had no pool list, so GeckoTerminal was used.")
    src = rep.get("sources") or {}
    missing = [n for k, n in (("dexscreener", "DexScreener"), ("geckoterminal", "GeckoTerminal")) if not src.get(k)]
    if missing and not demo:
        lines.append("\u2022 Data sources that did not answer: %s." % ", ".join(missing))
    lines += ["", LIMITS, "", SAFE, "", NFA]
    return "\n".join(lines)
