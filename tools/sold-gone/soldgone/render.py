"""Plain-English Telegram rendering for Sold-and-Gone Check.

Plain-English verdict first (clear for a 13-year-old), the biggest recent sellers and what they still hold below.
Label-safe: no @ mentions and no clickable links. Wallets and addresses are truncated.
Information only: never a buy or sell signal. Times in PT."""

from .demos import DEMO_BLURB, DEMO_ORDER
from .scan import clean_text, fmt_pt, short_addr_fallback

ICON = "\U0001F6AA"
NFA = "NFA. Read-only check of public data. Not financial advice, and not a buy or sell signal."
SAFE = ("Read-only: it only looks at public trades and balances. No wallet connect, nothing is signed, and it never "
        "asks for keys or your wallet.")
LIMITS = ("How to read it: this looks at the biggest net sellers in the coin's last trades (up to 300) and checks what "
          "each one still holds now. Wallets that sold out no longer show up in top-holder lists, so this can show "
          "selling that a top-holder view misses. Traders and bots that buy and sell over and over are labelled and "
          "not counted as leaving. A wallet can also move coins to another wallet instead of selling.")

STATUS = {
    "left": "\U0001F6AA LEFT (holds about 0)",
    "sold_part": "\U0001F4B0 SOLD PART (still holds some)",
    "bot": "\U0001F916 TRADER / BOT (buys and sells over and over)",
    "not_found": "\u2754 BALANCE NOT FOUND",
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


def tokens(v):
    if v is None:
        return "?"
    a = abs(v)
    if a >= 1_000_000_000:
        return "%.2fB" % (v / 1_000_000_000)
    if a >= 1_000_000:
        return "%.2fM" % (v / 1_000_000)
    if a >= 1_000:
        return "%.1fk" % (v / 1000)
    if a >= 10:
        return "%.0f" % v
    return "%.2f" % v


def pct(v, digits=2):
    if v is None:
        return "?"
    if 0 < v < 0.01:
        return "<0.01%"
    return ("%." + str(digits) + "f%%") % v


def span(seconds):
    seconds = int(seconds or 0)
    if seconds < 3600:
        return "%d min" % max(1, round(seconds / 60))
    if seconds < 86400:
        return "%.1f hours" % (seconds / 3600)
    return "%.1f days" % (seconds / 86400)


def usage():
    return "\n".join([
        ICON + " Sold-and-Gone Check: did the biggest recent sellers cash out and leave?",
        "",
        "Paste a coin's contract address, a pool address, a $TICKER, or a DexScreener / Solscan / Pump.fun link. "
        "It finds the biggest sellers in the coin's last trades and checks what each one still holds now, so you "
        "can see sellers who already left (they no longer show up in top-holder lists).",
        "",
        "How to use:",
        "\u2022 /soldgone <token mint / contract address>",
        "\u2022 A pool address, a $TICKER, or a DexScreener, Solscan or Pump.fun link works too",
        "\u2022 Try a demo: /soldgone demo still-hold | demo some-left | demo all-left | demo bots | demo thin",
        "",
        "Alias: /exitedsellers. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Sold-and-Gone Check demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /soldgone demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return ("\U0001F6D1 STOP. That looks like a seed phrase or private key. It was not checked, saved or shared. "
            "If this is your real seed phrase or private key, move your funds to a new wallet, because anyone who "
            "saw it could take them. " + ICON + " Sold-and-Gone Check only needs a coin's public contract address.\n\n"
            + NFA)


def invalid(message):
    return ICON + " " + message + "\n\n" + NFA


def error(message):
    return ICON + " Sold-and-Gone Check: " + message + "\n\n" + NFA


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
    return (ICON + " Sold-and-Gone Check: %s %s. Paste the coin's contract address (token mint).\n\n" % (a, what)
            + NFA)


def ticker_problem(ticker, kind, options):
    t = clean_text(ticker, 16)
    if kind == "lookup_failed":
        return (ICON + " Sold-and-Gone Check: I could not look up the ticker $%s right now. Paste the contract "
                "address instead.\n\n" % t + NFA)
    if kind == "not_found":
        return (ICON + " Sold-and-Gone Check: I could not find a Solana coin with the ticker $%s. Paste the "
                "contract address instead.\n\n" % t + NFA)
    lines = [ICON + " Sold-and-Gone Check: more than one coin uses the ticker $%s. Paste the exact contract "
             "address of the one you mean:" % t]
    for mint, sym, liq in options:
        lines.append("\u2022 %s (%s, liquidity %s)" % (short_addr(mint), clean_text(sym, 12), usd(liq)))
    lines += ["", NFA]
    return "\n".join(lines)


def _plural(n, one, many):
    return one if n == 1 else many


def verdict_lines(rep):
    v = rep.get("verdict")
    sym = clean_text(rep.get("symbol") or "?", 16)
    x, y = rep.get("left", 0), rep.get("counted", 0)
    z = rep.get("left_supply_pct")
    zs = pct(z) if z is not None else "an unknown share"
    if v == "still_hold":
        return ["\U0001F7E2 BIG SELLERS STILL HOLD. The biggest recent sellers of %s still hold most of their coins."
                % sym,
                "None of the %d biggest recent sellers %s sold out." % (y, _plural(y, "checked", "checked"))]
    if v == "some_left":
        return ["\U0001F7E1 SOME BIG SELLERS LEFT. %d of the %d biggest recent sellers of %s now %s nothing."
                % (x, y, sym, _plural(x, "holds", "hold")),
                "Together the ones who left sold about %s of the supply." % zs]
    if v == "all_left":
        return ["\U0001F534 BIG SELLERS SOLD OUT AND LEFT. Most of the biggest recent sellers of %s sold everything "
                "(%d of %d)." % (sym, x, y),
                "Together they sold about %s of the supply." % zs]
    if v == "bots":
        return ["\U0001F7E1 TRADERS / BOTS ARE THE BIG SELLERS. The biggest recent sellers of %s look like traders or "
                "bots that buy and sell over and over, so this check cannot tell if real holders left." % sym]
    reasons = rep.get("reasons") or []
    if v == "too_few":
        return ["\u26AA TOO FEW TRADES. There are not enough recent trades or big sellers of %s to tell if big "
                "sellers left." % sym]
    why = {
        "trades_unavailable": "The public trade list did not answer.",
        "no_pool": "I could not find a trading pool for this coin.",
        "balances_unavailable": "The public Solana servers did not return the sellers' balances.",
        "balances_not_found": "The sellers' current balances could not be found.",
    }.get(reasons[0] if reasons else "", "The public lookup services did not give enough data.")
    return ["\u26AA COULD NOT CHECK. " + why + " Please try again in a minute."]


def seller_line(i, s):
    parts = ["%d. %s \u2014 %s" % (i, short_addr(s["w"]), STATUS.get(s["status"], s["status"]))]
    tags = []
    if s.get("dev"):
        tags.append("DEV / creator")
    if s.get("top_holder_now"):
        tags.append("still a top holder")
    if tags:
        parts[0] += " [" + ", ".join(tags) + "]"
    detail = "sold %s (%s tokens)" % (usd(s["sold_usd"]), tokens(s["sold_amt"]))
    if s.get("bought_usd"):
        detail += ", bought %s" % usd(s["bought_usd"])
    detail += ", %d %s / %d %s" % (s["sells"], _plural(s["sells"], "sell", "sells"), s["buys"],
                                  _plural(s["buys"], "buy", "buys"))
    if s.get("balance") is not None:
        detail += ", holds now %s tokens" % tokens(s["balance"])
        if s.get("balance_pct_supply") is not None:
            detail += " (%s of supply)" % pct(s["balance_pct_supply"])
    if s.get("supply_sold_pct") is not None:
        detail += ", sold %s of supply" % pct(s["supply_sold_pct"])
    parts.append("   " + detail)
    notes = []
    if s.get("note"):
        notes.append(s["note"])
    if s.get("got_earlier") and s["status"] != "bot":
        notes.append("sold coins it got earlier (no buys in these trades)")
    if s.get("last_sell"):
        notes.append("last sell " + fmt_pt(s["last_sell"]))
    if notes:
        parts.append("   " + "; ".join(notes))
    return parts


def render_report(rep, demo=False):
    sym = clean_text(rep.get("symbol") or "?", 16)
    head = ICON + " Sold-and-Gone Check: " + sym
    if demo:
        head += " (DEMO, made-up data)"
    lines = [head, ""]
    lines += verdict_lines(rep)
    sellers = rep.get("sellers") or []
    if sellers:
        lines += ["", "Biggest recent net sellers (sold minus bought) and what they hold now:"]
        for i, s in enumerate(sellers, 1):
            lines += seller_line(i, s)
        extra = []
        if rep.get("bots"):
            extra.append("%d labelled trader / bot and not counted" % rep["bots"])
        if rep.get("not_found"):
            extra.append("%d with balance not found and not counted" % rep["not_found"])
        if extra:
            lines.append("Not counted: " + "; ".join(extra) + ".")
        if rep.get("got_earlier"):
            n = rep["got_earlier"]
            lines.append("%d of the sellers who left sold coins they got earlier (they did not buy in these trades)."
                         % n)
        if rep.get("dev_in_sellers"):
            lines.append("The dev / creator is among these sellers. Use /devcashout for the full dev trace.")
        if sellers and not rep.get("biggest_is_top_holder"):
            lines.append("The biggest recent seller is not a current top holder, so a top-holder view would miss it.")
    lines += ["", "Details:"]
    lines.append("\u2022 Coin: %s" % short_addr(rep.get("mint")))
    if rep.get("pasted_pair"):
        lines.append("\u2022 You pasted pool %s, so I checked its coin." % short_addr(rep["pasted_pair"]))
    if rep.get("ticker"):
        lines.append("\u2022 Ticker $%s matched to this coin with Jupiter." % clean_text(rep["ticker"], 16))
    if rep.get("pool"):
        lines.append("\u2022 Main pool: %s%s" % (short_addr(rep["pool"]),
                                               (" (" + clean_text(rep["pool_dex"], 20) + ")") if rep.get("pool_dex")
                                               else ""))
    if rep.get("grouped_txs"):
        lines.append("\u2022 Trades read: %d (grouped into %d transactions) from %s to %s (%s)"
                     % (rep.get("raw_trades", 0), rep["grouped_txs"], fmt_pt(rep.get("oldest_ts")),
                        fmt_pt(rep.get("newest_ts")), span(rep.get("window_span_s"))))
    if rep.get("net_sellers_total") is not None and sellers:
        lines.append("\u2022 Net sellers in these trades: %d (top %d checked)" % (rep["net_sellers_total"],
                                                                                 len(sellers)))
    if rep.get("supply"):
        lines.append("\u2022 Total supply: %s tokens" % tokens(rep["supply"]))
    if rep.get("holders"):
        lines.append("\u2022 Holders: %s" % format(int(rep["holders"]), ","))
    if rep.get("liquidity_usd"):
        lines.append("\u2022 Main pool liquidity: %s" % usd(rep["liquidity_usd"]))
    src = rep.get("sources") or {}
    names = [n for k, n in (("dexscreener", "DexScreener"), ("geckoterminal", "GeckoTerminal"), ("jupiter", "Jupiter"),
                            ("rugcheck", "RugCheck")) if src.get(k)]
    lines.append("\u2022 Sources: Solana RPC (seller balances)%s" % ((", " + ", ".join(names)) if names else ""))
    lines += ["", LIMITS, "", SAFE, "", NFA]
    return "\n".join(lines)
