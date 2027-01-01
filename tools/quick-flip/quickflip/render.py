"""Plain-English Telegram rendering for Quick-Flip Check.

Plain-English verdict first (clear for a 13-year-old), the wallet breakdown and technical details below.
Label-safe: no @ mentions and no clickable links. Wallets and addresses are truncated.
Information only: never a buy or sell signal. Flipping is described, not called good or bad. Times in PT."""

from .demos import DEMO_BLURB, DEMO_ORDER
from .scan import clean_text, fmt_pt, short_addr_fallback

ICON = "\U0001F501"
NFA = "NFA. Read-only check of public data. Not financial advice, and not a buy or sell signal."
SAFE = ("Read-only: it only looks at public trades. No wallet connect, nothing is signed, and it never "
        "asks for keys or your wallet.")
LIMITS = ("How to read it: this looks at the coin's main pool's last trades (up to 300). A flipper is a wallet that "
          "bought and sold again inside that window. Bots and market makers (many trades both ways, buying and "
          "selling similar amounts) are counted separately. A very short window can miss flips that happen later, "
          "and a long window on a quiet coin covers many hours. Quick flipping is not called good or bad here; "
          "it only says who is trading.")

KIND = {
    "flipper": "\U0001F501 FLIPPER (bought and sold in this window)",
    "bot": "\U0001F916 BOT / MARKET MAKER (many trades both ways)",
    "only_bought": "\U0001F7E2 ONLY BOUGHT",
    "only_sold": "\U0001F6AA ONLY SOLD",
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


def _plural(n, one, many):
    return one if n == 1 else many


def share(v):
    if v is None:
        return "?"
    return "%.0f%%" % (v * 100.0)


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
    n = rep.get("raw_trades", 0)
    return "last %d %s, %s" % (n, "trade" if n == 1 else "trades", span(rep.get("window_span_s")))


def usage():
    return "\n".join([
        ICON + " Quick-Flip Check: is the recent trading mostly people holding, or wallets buying and selling again "
        "quickly?",
        "",
        "Paste a coin's contract address, a pool address, a $TICKER, or a DexScreener / Solscan / Pump.fun link. "
        "It looks at the coin's last trades and shows what share of the trading came from wallets that bought and "
        "sold again in that time, and how many wallets only bought.",
        "",
        "How to use:",
        "\u2022 /quickflip <token mint / contract address>",
        "\u2022 A pool address, a $TICKER, or a DexScreener, Solscan or Pump.fun link works too",
        "\u2022 Try a demo: /quickflip demo holding | demo mixed | demo flipping | demo bots | demo thin",
        "",
        "Alias: /flipcheck. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Quick-Flip Check demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /quickflip demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return ("\U0001F6D1 STOP. That looks like a seed phrase or private key. It was not checked, saved or shared. "
            "If this is your real seed phrase or private key, move your funds to a new wallet, because anyone who "
            "saw it could take them. " + ICON + " Quick-Flip Check only needs a coin's public contract address.\n\n"
            + NFA)


def invalid(message):
    return ICON + " " + message + "\n\n" + NFA


def error(message):
    return ICON + " Quick-Flip Check: " + message + "\n\n" + NFA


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
    return (ICON + " Quick-Flip Check: %s %s. Paste the coin's contract address (token mint).\n\n" % (a, what)
            + NFA)


def ticker_problem(ticker, kind, options):
    t = clean_text(ticker, 16)
    if kind == "lookup_failed":
        return (ICON + " Quick-Flip Check: I could not look up the ticker $%s right now. Paste the contract "
                "address instead.\n\n" % t + NFA)
    if kind == "not_found":
        return (ICON + " Quick-Flip Check: I could not find a Solana coin with the ticker $%s. Paste the "
                "contract address instead.\n\n" % t + NFA)
    lines = [ICON + " Quick-Flip Check: more than one coin uses the ticker $%s. Paste the exact contract "
             "address of the one you mean:" % t]
    for mint, sym, liq in options:
        lines.append("\u2022 %s (%s, liquidity %s)" % (short_addr(mint), clean_text(sym, 12), usd(liq)))
    lines += ["", NFA]
    return "\n".join(lines)


def verdict_lines(rep):
    v = rep.get("verdict")
    sym = clean_text(rep.get("symbol") or "?", 16)
    win = window_text(rep)
    fs = share(rep.get("flip_share"))
    if v == "holding":
        return ["\U0001F7E2 MOSTLY HOLDING. Most recent buyers of %s have not sold yet in this window." % sym,
                "Only %s of the trading came from wallets that bought and sold again (%s)." % (fs, win)]
    if v == "mixed":
        return ["\U0001F7E1 MIXED. Some wallets bought and sold %s again quickly." % sym,
                "%s of the trading came from wallets that bought and sold again (%s)." % (fs, win)]
    if v == "flipping":
        return ["\U0001F534 MOSTLY QUICK FLIPPING. Most of the recent trading in %s is wallets buying and selling "
                "again. Few are staying in." % sym,
                "%s of the trading came from wallets that bought and sold again (%s)." % (fs, win)]
    if v == "selling":
        return ["\U0001F7E1 MOSTLY SELLING. Few wallets bought and sold %s again in this window, but most of the "
                "trading is wallets only selling." % sym,
                "Wallets that only sold made %s of the trading; wallets that bought and sold again made %s (%s)."
                % (share(rep.get("only_sold_share")), fs, win)]
    if v == "bots":
        return ["\U0001F916 BOTS / MARKET MAKERS DO MOST OF THE TRADING. Most of the recent trading in %s is bots or "
                "market makers buying and selling over and over, not people flipping and leaving." % sym,
                "Bots / market makers made %s of the trading; other wallets that bought and sold again made %s (%s)."
                % (share(rep.get("bot_share")), fs, win)]
    if v == "too_few":
        return ["\u26AA TOO FEW TRADES. There are not enough recent trades of %s to tell if wallets are holding or "
                "quick flipping." % sym]
    reasons = rep.get("reasons") or []
    why = {
        "trades_unavailable": "The public trade list did not answer.",
        "no_pool": "I could not find a trading pool for this coin.",
    }.get(reasons[0] if reasons else "", "The public lookup services did not give enough data.")
    return ["\u26AA COULD NOT CHECK. " + why + " Please try again in a minute."]


def wallet_line(i, r):
    head = "%d. %s \u2014 %s" % (i, short_addr(r["w"]), KIND.get(r["kind"], r["kind"]))
    tags = []
    if r.get("dev"):
        tags.append("DEV / creator")
    if r.get("top_holder_now"):
        tags.append("top holder now")
    if tags:
        head += " [" + ", ".join(tags) + "]"
    detail = "bought %s (%d), sold %s (%d), average trade %s" % (
        usd(r["buy_usd"]), r["buys"], usd(r["sell_usd"]), r["sells"], usd(r["avg_trade_usd"]))
    return [head, "   " + detail]


def render_report(rep, demo=False):
    sym = clean_text(rep.get("symbol") or "?", 16)
    head = ICON + " Quick-Flip Check: " + sym
    if demo:
        head += " (DEMO, made-up data)"
    lines = [head, ""]
    lines += verdict_lines(rep)
    counted = rep.get("verdict") in ("holding", "mixed", "flipping", "bots", "selling")
    if counted:
        lines += ["", "Who did the trading (%s):" % window_text(rep)]
        lines.append("\u2022 \U0001F501 Flippers (bought and sold again, not bots): %d %s, %s of volume (%s)"
                     % (rep["flippers"], _plural(rep["flippers"], "wallet", "wallets"), share(rep["flip_share"]), usd(rep["flip_volume_usd"])))
        lines.append("\u2022 \U0001F916 Bots / market makers (many trades both ways): %d %s, %s of volume (%s)%s"
                     % (rep["bots"], _plural(rep["bots"], "wallet", "wallets"), share(rep["bot_share"]), usd(rep["bot_volume_usd"]),
                        ", mostly small trades" if rep.get("bots_small_sizes") else ""))
        lines.append("\u2022 \U0001F7E2 Only bought in this window: %d %s, %s of volume (%s)"
                     % (rep["only_bought"], _plural(rep["only_bought"], "wallet", "wallets"), share(rep["only_bought_share"]), usd(rep["only_bought_volume_usd"])))
        lines.append("\u2022 \U0001F6AA Only sold in this window: %d %s, %s of volume (%s)"
                     % (rep["only_sold"], _plural(rep["only_sold"], "wallet", "wallets"), share(rep["only_sold_share"]), usd(rep["only_sold_volume_usd"])))
        lines.append("\u2022 All wallets that bought and sold again, bots included: %s of volume"
                     % share(rep["two_sided_share"]))
        if rep.get("short_window"):
            lines.append("\u26A0\uFE0F This window is very short, so some wallets may flip after it ends. "
                         "The flip share here can be lower than over a longer time.")
        top = (rep.get("top_flippers") or []) + (rep.get("top_bots") or [])
        if top:
            lines += ["", "Biggest two-sided wallets:"]
            for i, r in enumerate(top[:6], 1):
                lines += wallet_line(i, r)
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
        lines.append("\u2022 Window: %s, grouped into %d transactions, from %s to %s"
                     % (window_text(rep), rep["grouped_txs"], fmt_pt(rep.get("oldest_ts")),
                        fmt_pt(rep.get("newest_ts"))))
    if rep.get("wallets_total") is not None:
        lines.append("\u2022 Trading wallets counted: %d (pools and program accounts left out: %d)"
                     % (rep["wallets_total"], rep.get("excluded_accounts", 0)))
    if counted:
        lines.append("\u2022 Total volume counted: %s (buys %s, sells %s)"
                     % (usd(rep["total_volume_usd"]), usd(rep["buy_volume_usd"]), usd(rep["sell_volume_usd"])))
        if rep.get("median_trade_usd") is not None:
            lines.append("\u2022 Median trade size: %s" % usd(rep["median_trade_usd"]))
        lines.append("\u2022 Tiers: flip share 20% or less = mostly holding; 50% or more = mostly quick flipping; "
                     "bots 50% or more = bots / market makers")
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
