"""Plain-English output for stable-peg (CLI and Telegram).

Kid-simple summary on top, technical details below.
Label-safe for Telegram: no @ mentions, no links, dots shown as [.], control/odd characters escaped.
Mint addresses are shown in full so people can compare the exact token.
"""
import re
import unicodedata

NFA = "Educational check only. Not financial advice. Not affiliated with Costco."
LESSON = ('Lesson: "stable" means a coin TRIES to stay at $1, not that it always does. '
          "Stablecoins can slip below or above $1, and some have crashed. "
          "Also, many fake tokens copy a stablecoin's ticker, so check the exact mint address.")
TITLE = "\U0001F4B5 STABLECOIN PEG CHECK"

STATUS_ICON = {
    "on_peg": "\u2705", "slightly_below": "\U0001F7E1", "slightly_above": "\U0001F7E1",
    "off_below": "\u26A0\uFE0F", "off_above": "\u26A0\uFE0F",
    "depeg_below": "\U0001F6A8", "depeg_above": "\U0001F6A8", "yield": "\u2139\uFE0F", "unknown": "\u2753",
}


def safe_text(s, limit=60):
    """Make token names/symbols safe to show."""
    out = []
    for ch in str(s or "")[:limit]:
        cat = unicodedata.category(ch)
        if ch == "@":
            continue
        if ch == ".":
            out.append("[.]")
        elif ch.isascii() and (ch.isalnum() or ch in "-_$ ()'/&+"):
            out.append(ch)
        elif cat[0] in ("L", "N") and ch.isprintable():
            out.append("%s(U+%04X)" % (ch, ord(ch)))
        elif ch.isspace():
            out.append(" ")
        else:
            out.append("[U+%04X]" % ord(ch))
    txt = " ".join("".join(out).split()) or "?"
    # defang anything that could turn into a clickable link in Telegram
    txt = re.sub(r"(?i)http", "h_ttp", txt)
    txt = re.sub(r"(?i)www", "w_ww", txt)
    txt = re.sub(r"(?i)t\.me|t\[\.\]me", "t[_]me", txt)
    return txt


def money(p):
    if p is None:
        return "no price"
    if p >= 0.9:
        return "$%.4f" % p
    if p >= 0.01:
        return "$%.4f" % p
    return "$%.8f" % p


def big(n):
    if n is None:
        return "unknown"
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(n) >= div:
            return "$%.1f%s" % (n / div, suf)
    return "$%.0f" % n


def pct(x):
    return "%.2f%%" % abs(x)


def usage():
    return (TITLE + "\n\n"
            "See if a stablecoin on Solana is still worth $1, and spot fake tokens that copy its ticker.\n\n"
            "Examples:\n"
            "/peg USDC  (one stablecoin)\n"
            "/peg  (no name = all the main stablecoins at once)\n"
            "/peg EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v  (an exact token by mint address)\n\n"
            "Known: USDC, USDT, PYUSD, USDS, USDG, USD1, USDe, FDUSD, USDH, EURC, USDY\n"
            "Alias: /stablepeg\n\n" + NFA)


def verdict(c):
    """One-line kid-simple verdict for a coin dict that has status/price/deviation_pct."""
    sym = safe_text(c.get("symbol"), 20)
    st = c.get("status")
    price = c.get("price")
    dev = c.get("deviation_pct")
    peg = c.get("peg", "USD")
    unit = "\u20AC1" if peg == "EUR" else "$1"
    if st == "unknown" or price is None:
        return "\u2753 %s: no live price right now, so the peg can't be checked. Try again shortly." % sym
    if st == "yield":
        return ("\u2139\uFE0F %s is %s. This is a yield token: it is MEANT to slowly grow above $1, "
                "so being above $1 is normal for it." % (sym, money(price)))
    icon = STATUS_ICON.get(st, "")
    base = "%s is %s" % (sym, money(price))
    if peg == "EUR" and c.get("target_usd"):
        base += " (1 euro is about $%.4f right now)" % c["target_usd"]
    if st == "on_peg":
        return "%s %s, on peg, normal (within %s of %s)." % (icon, base, pct(dev), unit)
    direction = "below" if dev < 0 else "above"
    if st.startswith("slightly"):
        return "%s %s, a little %s %s (%s %s). Worth watching, not a panic." % (icon, base, direction, unit, pct(dev), direction)
    if st.startswith("off_"):
        return "%s Warning: %s, trading %s %s %s." % (icon, base, pct(dev), direction, unit)
    return "%s BIG WARNING: %s, %s %s %s. This looks like a depeg." % (icon, base, pct(dev), direction, unit)


def _copy_lines(res):
    lines = []
    copies = res.get("copies")
    coin = res.get("coin") or {}
    if copies is None:
        return lines
    sym = safe_text(coin.get("symbol"), 20)
    lines.append("")
    if not copies:
        lines.append("\u2705 Copies: no other Solana token using the %s ticker showed up in the search." % sym)
        return lines
    total = res.get("copies_total", len(copies))
    lines.append("\U0001F50E Other Solana tokens using the %s ticker: %d found%s. They are NOT the real %s unless the mint matches:"
                 % (sym, total, " (showing %d)" % len(copies) if total > len(copies) else "", sym))
    for c in copies:
        tag = "verified" if c.get("verified") else "not verified"
        nm = safe_text(c.get("name"), 40)
        extra = " (a different known coin: %s)" % safe_text(c["known_other"], 40) if c.get("known_other") else ""
        lines.append("\u2022 %s, %s, price %s, liquidity %s%s\n   mint %s"
                     % (nm, tag, money(c.get("price")), big(c.get("liquidity")), extra, c.get("mint")))
    return lines


def render(res, technical=True):
    if res.get("kind") == "overview":
        return render_overview(res, technical)
    if not res.get("ok"):
        st = res.get("status")
        if st == "error":
            return TITLE + "\n\nCouldn't get live prices right now. Please try again shortly.\n\n" + NFA
        if res.get("kind") == "invalid":
            return (TITLE + "\n\nThat doesn't look like a stablecoin ticker or a token mint address.\n"
                    "Try /peg USDC, or just /peg to see all the main stablecoins.\n\n" + NFA)
        if res.get("kind") == "unknown_ticker":
            return (TITLE + "\n\nCouldn't find a Solana token with the ticker %s.\n"
                    "Known stablecoins: USDC, USDT, PYUSD, USDS, USDG, USD1, USDe, FDUSD, USDH, EURC, USDY.\n\n" % safe_text(res.get("symbol"), 20)
                    + NFA)
        if res.get("kind") == "mint":
            return (TITLE + "\n\nCouldn't find that token on Solana.\nMint checked: %s\n\n" % res.get("mint") + NFA)
        return usage()

    coin = res["coin"]
    sym = safe_text(coin.get("symbol"), 20)
    lines = [TITLE, "Coin: %s (%s)" % (sym, safe_text(coin.get("name"), 50)), ""]
    if res.get("copy_of") and res.get("price") is not None and (res["price"] < 0.5 or res["price"] > 1.5) \
            and coin.get("kind") != "yield":
        lines.append("\U0001F6A8 This token is priced at %s, nowhere near $1. It is a copycat token using the %s name, "
                     "not a real stablecoin." % (money(res["price"]), safe_text(res["copy_of"]["symbol"], 20)))
    else:
        lines.append(verdict(dict(coin, **{k: res.get(k) for k in ("status", "price", "deviation_pct", "target_usd")})))

    if res.get("copy_of"):
        co = res["copy_of"]
        lines.append("")
        lines.append("\U0001F6A8 HEADS UP: this token uses the %s ticker, but it is NOT the real %s." % (safe_text(co["symbol"], 20), safe_text(co["symbol"], 20)))
        lines.append("The real %s mint is: %s" % (safe_text(co["symbol"], 20), co["mint"]))
    elif not coin.get("known"):
        if coin.get("kind") == "stable":
            lines.append("Note: this token is tagged as a stablecoin by Jupiter, but it is not on our known list.")
        else:
            lines.append("Note: this is not a known stablecoin, and its price is not near $1. "
                         "If it is not meant to stay at $1, the comparison to $1 doesn't mean much.")
    if res.get("verified") is False and not res.get("copy_of"):
        lines.append("\u26A0\uFE0F Jupiter does not mark this token as verified.")

    if res.get("thin"):
        lines.append("\u2139\uFE0F Thin trading: only about %s of liquidity. A coin with little trading can LOOK off peg "
                     "just because there are few trades, so check more than one source." % big(res.get("liquidity")))
    for n in res.get("notes") or []:
        lines.append("Note: " + n)

    lines += _copy_lines(res)
    lines += ["", LESSON]
    if technical:
        lines += ["", "Technical details:"] + _tech(res)
    lines += ["", NFA]
    return "\n".join(lines)


def _tech(res):
    coin = res["coin"]
    t = ["- Mint: %s" % res.get("mint")]
    if res.get("price") is not None:
        t.append("- Price: $%.6f (source: %s)" % (res["price"], res.get("price_source") or "?"))
    if res.get("target_usd") is not None:
        t.append("- Peg target: $%.6f%s" % (res["target_usd"], " (1 EUR)" if coin.get("peg") == "EUR" else ""))
    if res.get("deviation_pct") is not None:
        t.append("- Deviation from peg: %+.3f%%" % res["deviation_pct"])
    if res.get("liquidity") is not None:
        t.append("- Jupiter liquidity: %s" % big(res["liquidity"]))
    if res.get("change24h") is not None:
        t.append("- 24h price change: %+.3f%%" % res["change24h"])
    li = res.get("llama")
    if li:
        if li.get("price") is not None:
            t.append("- DefiLlama cross-check price: $%.6f" % li["price"])
        if li.get("mechanism"):
            t.append("- Backing type (DefiLlama): %s" % safe_text(li["mechanism"], 30))
        if li.get("solana_supply") is not None:
            t.append("- On Solana (DefiLlama): about %s" % big(li["solana_supply"]))
    t.append("- Status bands: within 0.5% = on peg; 0.5-1% = a little off; 1-3% = warning; over 3% = depeg.")
    for e in res.get("errors") or []:
        t.append("- Data note: %s" % safe_text(e, 120))
    t.append("- Sources: Jupiter public price + token search, DefiLlama stablecoins" +
             (", ECB euro rate via Frankfurter" if coin.get("peg") == "EUR" else "") + " (free, read-only).")
    return t


def render_overview(res, technical=True):
    if not res.get("ok"):
        return TITLE + "\n\nCouldn't get live prices right now. Please try again shortly.\n\n" + NFA
    lines = [TITLE + " (all main stablecoins)", ""]
    warn = []
    for c in res.get("coins") or []:
        lines.append(verdict(c))
        if c.get("thin"):
            lines.append("   \u2139\uFE0F thin trading (about %s liquidity), so its price can look off." % big(c.get("liquidity")))
        if c.get("status", "").startswith(("off_", "depeg_")):
            warn.append(c.get("symbol"))
    lines.append("")
    if warn:
        lines.append("\u26A0\uFE0F Watch: %s." % ", ".join(safe_text(w, 20) for w in warn))
    else:
        lines.append("\u2705 No major stablecoin on this list is more than 1% away from its peg right now."
                     if all((c.get("status") in ("on_peg", "yield", "unknown")) for c in res.get("coins") or [])
                     else "Some coins are a little off peg (under 1%). That is usually normal.")
    lines.append("Tip: type /peg USDC (or any ticker) to see copies that use the same ticker.")
    lines += ["", LESSON]
    if technical:
        t = []
        for c in res.get("coins") or []:
            li = c.get("llama") or {}
            t.append("- %s mint %s | price %s (%s) | DefiLlama %s" % (
                c["symbol"], c["mint"],
                ("$%.6f" % c["price"]) if c.get("price") is not None else "n/a",
                c.get("price_source") or "-",
                ("$%.6f" % li["price"]) if li.get("price") is not None else "n/a"))
        if res.get("eur_usd"):
            t.append("- EUR/USD reference rate: %.4f" % res["eur_usd"])
        t.append("- Status bands: within 0.5% = on peg; 0.5-1% = a little off; 1-3% = warning; over 3% = depeg.")
        for e in res.get("errors") or []:
            t.append("- Data note: %s" % safe_text(e, 120))
        t.append("- Sources: Jupiter public prices, DefiLlama stablecoins, ECB euro rate via Frankfurter (free, read-only).")
        lines += ["", "Technical details:"] + t
    lines += ["", NFA]
    return "\n".join(lines)
