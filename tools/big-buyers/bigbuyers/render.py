"""Plain-English Telegram rendering for Big Buyers Check.

Plain-English verdict first (clear for a 13-year-old), the buyer breakdown and technical details below.
Label-safe: no @ mentions and no clickable links. Wallets and addresses are truncated.
Information only: never a buy or sell signal. Concentrated buying is described, not called a scam. Times in PT."""

from .demos import DEMO_BLURB, DEMO_ORDER
from .scan import FEW_BPB, FEW_TOP3, SOME_BPB, SOME_TOP3, clean_text, fmt_pt, short_addr_fallback

ICON = "\U0001F6D2"
NFA = "NFA. Read-only check of public data. Not financial advice, and not a buy or sell signal."
SAFE = ("Read-only: it only looks at public trades. No wallet connect, nothing is signed, and it never "
        "asks for keys or your wallet.")
LIMITS = ("How to read it: this looks at the coin's main pool's last trades (up to 300) and counts how many different "
          "wallets made the buys, how many buys each one made, and what share of the buy money came from the top 3 "
          "buying wallets. A big buy count can come from a few wallets buying over and over. Busy older coins can "
          "have bots or trading programs that split buys into many small ones, so this describes who bought; it does "
          "not accuse anyone. Pools and program accounts are left out.")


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


def _plural(n, one, many):
    return one if n == 1 else many


def share(v):
    if v is None:
        return "?"
    return "%.0f%%" % (v * 100.0)


def num(v):
    if v is None:
        return "?"
    return format(int(v), ",")


def ratio(v):
    if v is None:
        return "?"
    return "%.1f" % v


def span(seconds):
    seconds = float(seconds or 0)
    if seconds < 60:
        return "under 1 min" if seconds < 30 else "about 1 min"
    if seconds < 3600:
        return "about %d min" % round(seconds / 60)
    if seconds < 86400:
        return "about %.1f hours" % (seconds / 3600)
    return "about %.1f days" % (seconds / 86400)


def window_text(rep):
    if str(rep.get("basis", "")).startswith("gecko"):
        return "GeckoTerminal %s counts" % ("last hour" if rep["basis"] == "gecko_h1" else "last 6 hours")
    n = rep.get("raw_trades", 0)
    if rep.get("window_span_s") is None:
        return "last %d %s" % (n, "trade" if n == 1 else "trades")
    return "last %d %s, %s" % (n, "trade" if n == 1 else "trades", span(rep.get("window_span_s")))


def usage():
    return "\n".join([
        ICON + " Big Buyers Check: did lots of different wallets make the recent buys, or did a few wallets do "
        "most of the buying?",
        "",
        "Paste a coin's contract address, a pool address, a $TICKER, or a DexScreener / Solscan / Pump.fun link. "
        "It looks at the coin's last trades and shows how many different wallets made the buys, how many buys each "
        "buyer made, and what share of the buy money came from the top 3 buying wallets.",
        "",
        "How to use:",
        "\u2022 /bigbuyers <token mint / contract address>",
        "\u2022 A pool address, a $TICKER, or a DexScreener, Solscan or Pump.fun link works too",
        "\u2022 Try a demo: /bigbuyers demo many | demo some | demo few | demo thin",
        "",
        "Alias: /buyercheck. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Big Buyers Check demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /bigbuyers demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return ("\U0001F6D1 STOP. That looks like a seed phrase or private key. It was not checked, saved or shared. "
            "If this is your real seed phrase or private key, move your funds to a new wallet, because anyone who "
            "saw it could take them. " + ICON + " Big Buyers Check only needs a coin's public contract address.\n\n"
            + NFA)


def invalid(message):
    return ICON + " " + message + "\n\n" + NFA


def error(message):
    return ICON + " Big Buyers Check: " + message + "\n\n" + NFA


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
    return (ICON + " Big Buyers Check: %s %s. Paste the coin's contract address (token mint).\n\n" % (a, what)
            + NFA)


def ticker_problem(ticker, kind, options):
    t = clean_text(ticker, 16)
    if kind == "lookup_failed":
        return (ICON + " Big Buyers Check: I could not look up the ticker $%s right now. Paste the contract "
                "address instead.\n\n" % t + NFA)
    if kind == "not_found":
        return (ICON + " Big Buyers Check: I could not find a Solana coin with the ticker $%s. Paste the "
                "contract address instead.\n\n" % t + NFA)
    lines = [ICON + " Big Buyers Check: more than one coin uses the ticker $%s. Paste the exact contract "
             "address of the one you mean:" % t]
    for mint, sym, liq in options:
        lines.append("\u2022 %s (%s, liquidity %s)" % (short_addr(mint), clean_text(sym, 12), usd(liq)))
    lines += ["", NFA]
    return "\n".join(lines)


def verdict_lines(rep):
    v = rep.get("verdict")
    sym = clean_text(rep.get("symbol") or "?", 16)
    win = window_text(rep)
    buys, buyers = rep.get("buys") or 0, rep.get("buying_wallets") or 0
    gecko_only = str(rep.get("basis", "")).startswith("gecko")
    if v in ("many", "some", "few"):
        if gecko_only:
            counts = "%s buys came from %s %s (%s buys per buyer, %s)." % (
                num(buys), num(buyers), _plural(buyers, "buyer", "buyers"), ratio(rep.get("buys_per_buyer")), win)
        else:
            counts = ("%s buys came from %s different buying %s (%s buys per buyer), and the top 3 buying wallets "
                      "made %s of the buy money (%s)."
                      % (num(buys), num(buyers), _plural(buyers, "wallet", "wallets"),
                         ratio(rep.get("buys_per_buyer")), share(rep.get("top3_share")), win))
        if v == "many":
            return ["\U0001F7E2 MANY DIFFERENT BUYERS. Recent buys of %s came from lots of different wallets." % sym,
                    counts]
        if v == "some":
            return ["\U0001F7E1 SOME BUYING IS CONCENTRATED. A few wallets made a large share of the recent buys "
                    "of %s." % sym, counts]
        return ["\U0001F534 A FEW WALLETS ARE DOING MOST OF THE BUYING. The buy count of %s looks big, but only %s "
                "%s made the buys%s." % (sym, num(buyers), _plural(buyers, "wallet", "wallets"),
                                         "" if gecko_only else ", and the top 3 made %s of the buy money"
                                         % share(rep.get("top3_share"))),
                counts]
    if v == "too_few":
        return ["\u26AA TOO FEW TRADES. There are not enough recent buys of %s to tell how many different wallets "
                "are buying." % sym]
    reasons = rep.get("reasons") or []
    why = {
        "trades_unavailable": "The public trade list did not answer.",
        "no_pool": "I could not find a trading pool for this coin.",
    }.get(reasons[0] if reasons else "", "The public lookup services did not give enough data.")
    return ["\u26AA COULD NOT CHECK. " + why + " Please try again in a minute."]


def buyer_line(i, r, buy_usd):
    head = "%d. %s \u2014 bought %s in %d %s (%s of buy money)" % (
        i, short_addr(r["w"]), usd(r["buy_usd"]), r["buys"], _plural(r["buys"], "buy", "buys"),
        share(r["buy_usd"] / buy_usd if buy_usd else None))
    tags = []
    if r.get("repeat"):
        tags.append("buys over and over")
    if r.get("dev"):
        tags.append("DEV / creator")
    if r.get("top_holder_now"):
        tags.append("top holder now")
    if tags:
        head += " [" + ", ".join(tags) + "]"
    detail = "average buy %s, sold %d %s in this window" % (
        usd(r["avg_buy_usd"]), r["sells"], _plural(r["sells"], "time", "times"))
    return [head, "   " + detail]


def _gecko_line(label, g):
    if not g:
        return None
    b = "%s buys from %s buyers" % (num(g.get("buys")), num(g.get("buyers")) if g.get("buyers") else "?")
    s = "%s sells from %s sellers" % (num(g.get("sells")), num(g.get("sellers")) if g.get("sellers") is not None
                                     else "?")
    extra = " (%s buys per buyer)" % ratio(g["buys_per_buyer"]) if g.get("buys_per_buyer") else ""
    return "\u2022 GeckoTerminal %s: %s%s; %s" % (label, b, extra, s)


def render_report(rep, demo=False):
    sym = clean_text(rep.get("symbol") or "?", 16)
    head = ICON + " Big Buyers Check: " + sym
    if demo:
        head += " (DEMO, made-up data)"
    lines = [head, ""]
    lines += verdict_lines(rep)
    counted = rep.get("verdict") in ("many", "some", "few")
    gecko_only = str(rep.get("basis", "")).startswith("gecko")
    if counted and not gecko_only:
        lines += ["", "Who made the buys (%s):" % window_text(rep)]
        lines.append("\u2022 Buying wallets: %s, making %s %s"
                     % (num(rep["buying_wallets"]), num(rep["buys"]), _plural(rep["buys"], "buy", "buys")))
        lines.append("\u2022 Buys per buying wallet: %s" % ratio(rep.get("buys_per_buyer")))
        lines.append("\u2022 Top buying wallet: %s of the buy money" % share(rep.get("top1_share")))
        lines.append("\u2022 Top 3 buying wallets: %s of the buy money (total buy money %s)"
                     % (share(rep.get("top3_share")), usd(rep.get("buy_volume_usd"))))
        lines.append("\u2022 Wallets that bought only once: %s; wallets that bought 5 or more times: %s"
                     % (num(rep.get("one_buy_buyers")), num(rep.get("repeat_buyers"))))
        top = rep.get("buyers_list") or []
        if top:
            lines += ["", "Biggest buying wallets:"]
            for i, r in enumerate(top[:5], 1):
                lines += buyer_line(i, r, rep.get("buy_volume_usd"))
    if counted and gecko_only:
        lines += ["", "The trade list did not answer, so this uses GeckoTerminal's buyer counts only. "
                  "The top 3 buying wallets' share cannot be worked out without the trade list."]
    cross = [_gecko_line("last hour", rep.get("gecko_h1")), _gecko_line("last 6 hours", rep.get("gecko_h6"))]
    j = rep.get("jup_1h")
    if j:
        cross.append("\u2022 Jupiter last hour: %s buys, %s traders, %s organic buyers"
                     % (num(j.get("buys")), num(j.get("traders")), num(j.get("organic_buyers"))))
    cross = [c for c in cross if c]
    if cross:
        lines += ["", "Cross-check:"] + cross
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
    if rep.get("grouped_txs") and rep.get("oldest_ts") is not None:
        lines.append("\u2022 Window: %s, grouped into %d transactions, from %s to %s"
                     % (window_text(rep), rep["grouped_txs"], fmt_pt(rep.get("oldest_ts")),
                        fmt_pt(rep.get("newest_ts"))))
    if rep.get("excluded_accounts") is not None and not gecko_only:
        lines.append("\u2022 Pools and program accounts left out: %d" % rep.get("excluded_accounts", 0))
    if counted:
        lines.append("\u2022 Tiers: top 3 share %s or more, or %s+ buys per buyer = a few wallets; top 3 share %s "
                     "or more, or %s+ buys per buyer = some concentration; otherwise many different buyers"
                     % (share(FEW_TOP3), ratio(FEW_BPB), share(SOME_TOP3), ratio(SOME_BPB)))
    if rep.get("holders"):
        lines.append("\u2022 Holders: %s" % format(int(rep["holders"]), ","))
    if rep.get("liquidity_usd"):
        lines.append("\u2022 Main pool liquidity: %s" % usd(rep["liquidity_usd"]))
    src = rep.get("sources") or {}
    names = [n for k, n in (("dexscreener", "DexScreener"), ("geckoterminal", "GeckoTerminal"), ("jupiter", "Jupiter"),
                            ("rugcheck", "RugCheck")) if src.get(k)]
    lines.append("\u2022 Sources: Solana RPC (address check)%s" % ((", " + ", ".join(names)) if names else ""))
    lines += ["", LIMITS, "", SAFE, "", NFA]
    return "\n".join(lines)
