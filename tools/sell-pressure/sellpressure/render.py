"""Plain-English Telegram rendering for Sell Pressure Check.

Plain-English verdict first (clear for a 13-year-old), technical evidence below. Label-safe: no @ mentions and
no clickable links. Information only: never a buy or sell signal."""
import datetime

from .demos import DEMO_BLURB, DEMO_ORDER

NFA = "NFA. Read-only check of public data. Not financial advice, and not a buy or sell signal."
ICON = "\U0001F4C9"
SAFE = ("Read-only: it only looks at public trade data. No wallet connect, nothing is signed, "
        "and it never asks for keys or your wallet.")
LIMITS = ("How to read it: this looks at the most recent trades in the coin's main pool. \"Right now\" means the "
          "last hour when there were enough trades, otherwise the whole recent trade window. Bots, market makers "
          "and arbitrage wallets buy and sell all the time, so they are labelled \"bot\" and are not counted as "
          "holders dumping. One transaction split across several pools is counted once. \"Top holder\" means a "
          "wallet that is in the top holder list right now (pools excluded). Trades on other pools are not "
          "included. This is information only, never a buy or sell signal.")
ROLE = {"dev": "dev", "bot": "bot", "pool": "pool", "top holder": "top holder", "wallet": "wallet"}


def short_addr(value):
    value = str(value or "")
    if len(value) < 12:
        return value or "unknown"
    return "%s\u2026%s" % (value[:4], value[-4:])


def stamp(ts):
    if not ts:
        return "?"
    return datetime.datetime.fromtimestamp(int(ts), datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def ago(now, ts):
    if not ts or not now:
        return "?"
    s = max(0, int(now - ts))
    if s < 90:
        return "%d s ago" % s
    if s < 5400:
        return "%d min ago" % round(s / 60)
    if s < 172800:
        return "%.1f h ago" % (s / 3600)
    return "%.1f days ago" % (s / 86400)


def span_text(seconds):
    if seconds is None:
        return "?"
    seconds = int(seconds)
    if seconds < 120:
        return "%d second%s" % (seconds, "" if seconds == 1 else "s")
    if seconds < 5400:
        return "%d minutes" % round(seconds / 60)
    if seconds < 172800:
        return "%.1f hours" % (seconds / 3600)
    return "%.1f days" % (seconds / 86400)


def usd(v):
    if v is None:
        return "?"
    if abs(v) < 10:
        return "$%.2f" % v
    return "$" + "{:,.0f}".format(v)


def pct_of(part, whole):
    if not whole:
        return "?"
    return "%.0f%%" % (100.0 * part / whole)


def usage():
    return "\n".join([
        ICON + " Sell Pressure Check: who is selling this coin right now, and are the big wallets dumping?",
        "",
        "Paste a coin's contract address. It looks at the most recent trades and shows buys vs sells, the "
        "biggest sells, and whether the dev, top holders, or one wallet selling over and over are dumping.",
        "",
        "How to use:",
        "\u2022 /sellpressure <token mint / contract address>",
        "\u2022 A DexScreener, Solscan, Pump.fun or Birdeye link works too, and so does a pool address",
        "\u2022 Try a demo: /sellpressure demo buyers | demo mixed | demo dev-dump | demo thin",
        "",
        "Alias: /bigsells. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Sell Pressure Check demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /sellpressure demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "Sell Pressure Check never needs it. Do not paste your seed phrase or private key anywhere, including "
        "here. If you already pasted it somewhere else, treat that wallet as stolen: move your funds to a "
        "brand-new wallet on a clean device.",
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


def _win_label(rep):
    if rep.get("win_name") == "1h":
        return "the last hour"
    return "the last %s of trades" % span_text(rep.get("win_span_s"))


def verdict_lines(rep):
    v = rep.get("verdict")
    win = rep.get("win") or {}
    b, s = win.get("buy_usd") or 0.0, win.get("sell_usd") or 0.0
    flow = "In %s: buys %s vs sells %s." % (_win_label(rep), usd(b), usd(s))
    if v == "buyers":
        lead = "\U0001F7E2 BUYERS IN CHARGE. "
        if b > s:
            lead += "Buys are bigger than sells right now. "
        else:
            lead += "Sells are not clearly bigger than buys right now, and no big wallet is dumping. "
        return [lead + flow]
    if v == "selling":
        bits = []
        r = rep.get("reasons") or []
        if "short_sells_bigger" in r and "sells_bigger" not in r:
            w15 = rep.get("w15") or {}
            bits.append("in the last 15 minutes sells were %s vs buys %s" % (usd(w15.get("sell_usd")), usd(w15.get("buy_usd"))))
        if "large_sells" in r:
            bits.append("a few large sells happened")
        why = (" " + "; ".join(bits).capitalize() + ".") if bits else ""
        return ["\U0001F7E1 SELLING PICKING UP. Sells are getting bigger than buys, but I did not see the dev or "
                "top holders dumping. " + flow + why,
                "",
                "Be careful: selling can keep growing. This is information only."]
    if v == "dumping":
        r = rep.get("reasons") or []
        bits = []
        if "dev" in r:
            bits.append("the dev sold %s (%s of all sells)" % (usd(rep.get("dev_sell_usd")), pct_of(rep.get("dev_sell_usd") or 0, s)))
        if "top_holders" in r:
            bits.append("%d top holder wallet%s sold %s (%s of all sells)" % (
                rep.get("top_sellers") or 0, "" if rep.get("top_sellers") == 1 else "s",
                usd(rep.get("top_sell_usd")), pct_of(rep.get("top_sell_usd") or 0, s)))
        for lad in (rep.get("ladders") or [])[:1]:
            if lad.get("role") != "dev" or "dev" not in r:
                bits.append("wallet %s sold %d times in a row (%s)" % (short_addr(lad["w"]), lad["run"], usd(lad["usd"])))
        for o in (rep.get("one_wallet") or [])[:1]:
            if not any(o["w"] == lad["w"] for lad in rep.get("ladders") or []) and o.get("role") not in ("dev",) \
                    and not (o.get("role") == "top holder" and "top_holders" in r):
                bits.append("one wallet (%s) made %s of all sells" % (short_addr(o["w"]), pct_of(o["usd"], s)))
        why = ("; ".join(bits) + ".") if bits else ""
        if why:
            why = " " + why[0].upper() + why[1:]
        return ["\U0001F534 BIG WALLETS DUMPING. Big holders are selling. Be careful." + why,
                "",
                flow]
    if v == "too_few":
        n = (rep.get("wall") or {}).get("n") or 0
        if n == 0:
            return ["\u26AA TOO FEW TRADES. I couldn't find recent trades for this coin's pool, so I can't tell "
                    "who is selling. This is not an all-clear."]
        return ["\u26AA TOO FEW TRADES. Only %d recent trade%s found, which is too few to tell who is selling. "
                "This is not an all-clear." % (n, "" if n == 1 else "s")]
    r = rep.get("reasons") or []
    if "no_pool" in r:
        return ["\u26AA COULD NOT CHECK. I couldn't find a trading pool for this coin. This is not an all-clear."]
    return ["\u26AA COULD NOT CHECK. The public trade data for this coin did not load. This is not an "
            "all-clear. Please try again in a minute."]


def _flow_line(label, w):
    w = w or {}
    return "\u2022 %s: %d %s %s vs %d %s %s (%d trade%s)" % (
        label, w.get("buys") or 0, "buy" if (w.get("buys") or 0) == 1 else "buys", usd(w.get("buy_usd")),
        w.get("sells") or 0, "sell" if (w.get("sells") or 0) == 1 else "sells", usd(w.get("sell_usd")),
        w.get("n") or 0, "" if (w.get("n") or 0) == 1 else "s")


def render_report(rep, demo=False):
    head = "%s Sell Pressure Check: %s (%s)" % (ICON, rep.get("symbol") or "?", short_addr(rep["mint"]))
    if demo:
        head += " (DEMO, made-up data)"
    lines = [head, ""]
    lines += verdict_lines(rep)
    if rep.get("quiet") and rep.get("verdict") in ("buyers", "selling", "dumping"):
        lines += ["", "Note: the newest trade is from %s, so this coin is quiet. The numbers below are from its "
                  "last trades." % ago(rep.get("now"), rep.get("newest_ts"))]
    lines += ["", "What was checked:"]
    if rep.get("pool"):
        pool = "\u2022 Pool checked: %s" % short_addr(rep["pool"])
        if rep.get("pool_dex"):
            pool += " (%s)" % str(rep["pool_dex"]).replace("@", "")
        if rep.get("on_curve"):
            pool += ", the bonding-curve pool"
        if (rep.get("pools_seen") or 0) > 1:
            pool += "; %d other pool%s not included" % (rep["pools_seen"] - 1, "" if rep["pools_seen"] == 2 else "s")
        lines.append(pool)
    if rep.get("grouped_txs"):
        lines.append("\u2022 Trades read: %d (grouped into %d transactions%s), from %s to %s" % (
            rep.get("raw_trades") or 0, rep.get("grouped_txs") or 0,
            (", %d split across pools" % rep["merged_legs"]) if rep.get("merged_legs") else "",
            stamp(rep.get("oldest_ts")), stamp(rep.get("newest_ts"))))
    if rep.get("w15") is not None:
        lines.append(_flow_line("Last 15 minutes", rep.get("w15")))
        lines.append(_flow_line("Last hour", rep.get("w1h")))
        lines.append(_flow_line("Whole window (%s)" % span_text(rep.get("window_span_s")), rep.get("wall")))
    j = rep.get("jup_1h")
    if j and (j.get("buy") is not None or j.get("sell") is not None):
        lines.append("\u2022 Jupiter last hour, all pools (cross-check): buys %s vs sells %s" % (usd(j.get("buy")), usd(j.get("sell"))))
    if rep.get("largest_sells"):
        lines.append("\u2022 Biggest sells in %s:" % _win_label(rep))
        for x in rep["largest_sells"]:
            lines.append("   - %s by %s (%s), %s" % (usd(x["usd"]), short_addr(x["w"]), ROLE.get(x["role"], x["role"]),
                                                    ago(rep.get("now"), x["ts"])))
    if rep.get("dev_known"):
        if rep.get("dev_sells"):
            lines.append("\u2022 Dev: sold %d time%s, %s sold vs %s bought" % (
                rep["dev_sells"], "" if rep["dev_sells"] == 1 else "s", usd(rep.get("dev_sell_usd")), usd(rep.get("dev_buy_usd"))))
        else:
            lines.append("\u2022 Dev: no sells seen in this window")
    else:
        lines.append("\u2022 Dev: creator wallet unknown, so dev sells could not be labelled")
    if rep.get("top_sellers"):
        lines.append("\u2022 Top holders that sold: %d, total %s" % (rep["top_sellers"], usd(rep.get("top_sell_usd"))))
    elif rep.get("verdict") not in ("unknown",):
        lines.append("\u2022 Top holders that sold: none seen in this window")
    for lad in rep.get("ladders") or []:
        lines.append("\u2022 Sold several times in a row: %s (%s), %d sells in a row, %s" % (
            short_addr(lad["w"]), ROLE.get(lad["role"], lad["role"]), lad["run"], usd(lad["usd"])))
    for o in rep.get("one_wallet") or []:
        lines.append("\u2022 One wallet made a large share of sells: %s (%s), %s in %d sell%s" % (
            short_addr(o["w"]), ROLE.get(o["role"], o["role"]), usd(o["usd"]), o["n"], "" if o["n"] == 1 else "s"))
    if rep.get("bots"):
        lines.append("\u2022 Bots / market makers labelled: %d (made %s of sell volume; not counted as holders dumping)" % (
            rep["bots"], "%.0f%%" % (100.0 * (rep.get("bot_sell_share") or 0))))
    if rep.get("liquidity_usd"):
        lines.append("\u2022 Main pool liquidity: %s" % usd(rep["liquidity_usd"]))
    if rep.get("holders") is not None:
        try:
            lines.append("\u2022 Holders: %s" % "{:,}".format(int(rep["holders"])))
        except (TypeError, ValueError):
            pass
    src = rep.get("sources") or {}
    missing = [n for k, n in (("geckoterminal", "GeckoTerminal"), ("dexscreener", "DexScreener"),
                              ("jupiter", "Jupiter"), ("rugcheck", "RugCheck")) if not src.get(k)]
    if missing and not demo:
        lines.append("\u2022 Data sources that did not answer: %s." % ", ".join(missing))
    lines += ["", LIMITS, "", SAFE, "", NFA]
    return "\n".join(lines)
