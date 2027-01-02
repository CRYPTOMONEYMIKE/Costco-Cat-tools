"""Plain-English Telegram rendering for From-the-Peak Check.

Plain-English verdict first (clear for a 13-year-old), technical evidence below. Label-safe: no @ mentions and
no clickable links. Addresses are truncated. Times are shown in PT. Information only: never a buy or sell signal,
and never "cheap" or "will recover"."""

import re
from datetime import datetime
from zoneinfo import ZoneInfo

from .demos import DEMO_BLURB, DEMO_ORDER
from .scan import clean_text, short_addr_fallback

PT = ZoneInfo("America/Dawson_Creek")
ICON = "\U0001F3D4"
NFA = "NFA. Read-only check of public data. Not financial advice, and not a buy or sell signal."
SAFE = ("Read-only: it only looks at public price history. No wallet connect, nothing is signed, and it never asks "
        "for keys or your wallet.")
LIMITS = ("How to read it: a coin can be up today and still be far below its top. The peak is the highest candle "
          "price in the history checked, after ignoring one-candle spikes that jump more than 5x above both "
          "neighbours. \"Down from the peak\" only says how far the price fell. It does not say the coin is cheap "
          "or that it will go back up. Prices come from GeckoTerminal candles (USD) and are cross-checked with "
          "DexScreener.")


def short_addr(value):
    return short_addr_fallback(value)


def _pt(ts, with_time=True):
    if ts is None:
        return "?"
    d = datetime.fromtimestamp(float(ts), PT)
    if with_time:
        return d.strftime("%b %-d, %Y %-I:%M %p") + " PT"
    return d.strftime("%b %-d, %Y")


def _price(v):
    if v is None:
        return "?"
    if v >= 1000:
        return "$%s" % format(round(v, 2), ",")
    if v >= 1:
        return "$%.4f" % v
    if v >= 0.0001:
        return "$%.6f" % v
    if v >= 1e-12:
        txt = ("%.12f" % v).rstrip("0")
        # keep 3 significant digits
        m = re.match(r"0\.(0*)(\d+)", txt)
        if m:
            keep = len(m.group(1)) + 3
            txt = ("%.{}f".format(keep) % v).rstrip("0")
        return "$" + txt
    return "$%.2e" % v


def _usd(v):
    if v is None:
        return "?"
    if v >= 1_000_000_000:
        return "$%.2fB" % (v / 1_000_000_000)
    if v >= 1_000_000:
        return "$%.2fM" % (v / 1_000_000)
    if v >= 1000:
        return "$%.1fK" % (v / 1000)
    if v >= 1:
        return "$%.2f" % v
    if v == 0:
        return "$0"
    return "under $1"


def _pct(v):
    if v is None:
        return "?"
    p = v * 100
    if p >= 99.95:
        return "99.9%+"
    if 0 < p < 1:
        return "under 1%"
    return "%.0f%%" % p


def _ago(seconds):
    if seconds is None:
        return "?"
    seconds = max(0, seconds)
    if seconds < 3600:
        return "%d min ago" % int(seconds // 60)
    if seconds < 86400:
        return "%d h ago" % int(seconds // 3600)
    return "%d days ago" % int(seconds // 86400)


def _days(d):
    if d is None:
        return "?"
    if d < 1:
        return "%d hours" % max(1, int(round(d * 24)))
    return "%d days" % int(round(d))


def usage():
    return "\n".join([
        ICON + " From-the-Peak Check: how far is this coin from its highest price?",
        "",
        "Paste a coin's contract address, a pool address, a $TICKER, or a DexScreener / Solscan / Pump.fun link. "
        "It finds the coin's peak price and when it happened, how far down the price is now, and whether the coin "
        "still trades or is almost dead.",
        "",
        "How to use:",
        "\u2022 /frompeak <token mint / contract address>",
        "\u2022 A pool address, a $TICKER, or a DexScreener, Solscan or Pump.fun link works too",
        "\u2022 Try a demo: /frompeak demo near-peak | demo below | demo collapsed | demo dead | "
        "demo spike-ignored | demo too-new",
        "",
        "Alias: /peakcheck. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " From-the-Peak Check demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /frompeak demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "From-the-Peak Check never needs it. Do not paste your seed phrase or private key anywhere, "
        "including here. If you already pasted it somewhere else, treat that wallet as stolen: move your funds "
        "to a brand-new wallet on a clean device.",
        "",
        "Send only a coin's contract address, a pool address, or a DexScreener / Solscan / Pump.fun link.",
    ])


def invalid(message):
    return ICON + " " + message + "\n\n" + NFA


def error(message):
    return message + "\n\n" + NFA


def not_token(addr, kind):
    labels = {"wallet": "a wallet", "program": "a program", "missing": "an address that is not on Solana",
              "pool_unresolved": "a pool whose coin I could not find", "quote": "a stablecoin, not a coin to check"}
    labels["token" + "_account"] = "a token account"
    what = labels.get(kind, "not a coin")
    return (ICON + " %s looks like %s, not a coin. Send the coin's token mint (contract address), a pool address, "
            "or a DexScreener / Solscan / Pump.fun link.\n\n" % (short_addr(addr), what) + NFA)


def ticker_problem(ticker, kind, options=None):
    t = str(ticker or "").replace("@", "")[:15]
    if kind == "ambiguous":
        lines = [ICON + " More than one coin uses the ticker $%s, so I can't tell which one you mean. "
                 "Send the contract address instead." % t]
        for mint, sym, _liq in options or []:
            lines.append("\u2022 %s (%s)" % (short_addr(mint), clean_text(sym, 16)))
        return "\n".join(lines) + "\n\n" + NFA
    if kind == "lookup_failed":
        return ICON + " The ticker lookup did not answer. Send the contract address instead.\n\n" + NFA
    return ICON + " I couldn't find a coin with the ticker $%s. Send the contract address instead.\n\n" % t + NFA


def _coin(rep):
    sym = rep.get("symbol")
    name = rep.get("name")
    if sym and name and name.lower() != sym.lower():
        return "%s (%s)" % (clean_text(name, 40), clean_text(sym, 16))
    return clean_text(sym or name or "", 40) or short_addr(rep.get("mint"))


def _window(hist):
    if hist.get("reached_start") is False:
        return "in the last %s" % _days(hist.get("history_days"))
    return ""


def verdict_lines(rep):
    v = rep.get("verdict")
    hist = rep.get("hist") or {}
    coin = _coin(rep)
    win = _window(hist)
    peak_when = _pt(hist.get("peak_ts"))
    dd = hist.get("drawdown")
    if v == "near":
        head = "\U0001F7E2 NEAR ITS PEAK. %s is within 30%% of its highest price." % coin
        if hist.get("above_peak"):
            body = "The latest price is at or above the highest candle found."
        elif dd is not None and dd < 0.01:
            body = "It is right at its peak of %s." % _price(hist.get("peak"))
        else:
            body = "It is down %s from its peak of %s on %s." % (_pct(dd), _price(hist.get("peak")), peak_when)
    elif v == "below":
        head = "\U0001F7E1 WELL BELOW ITS PEAK. %s is down %s from its peak on %s." % (coin, _pct(dd), peak_when)
        body = "That is a big drop from the top, but the coin has not collapsed."
    elif v == "collapsed":
        head = "\U0001F534 COLLAPSED FROM ITS PEAK. %s is down %s from its peak on %s." % (coin, _pct(dd), peak_when)
        if rep.get("dead"):
            head = head[:-1] + ", and trading is almost dead."
            body = "Very little is trading now, so the price you see may not be one you could actually sell at."
        else:
            body = "It still trades, but it is far below where it once was."
    elif v == "too_new":
        head = "\u26AA TOO NEW. %s has only a few price candles so far, so there is no real peak to compare yet." % coin
        body = "Check again after it has traded for a few hours."
    else:
        head = "\u26AA COULD NOT CHECK. I couldn't get the price history for %s right now." % coin
        if rep.get("reason") == "no_pool":
            head = "\u26AA COULD NOT CHECK. I couldn't find a trading pool for %s." % coin
        body = "Try again in a minute, or check the contract address."
    lines = [head, body]
    if win and v in ("near", "below", "collapsed"):
        lines.append("Note: this is the peak %s. Older history was not available, so an earlier, higher peak is "
                     "possible." % win)
    return lines


def render_report(rep, demo=False):
    hist = rep.get("hist") or {}
    pool = rep.get("pool") or {}
    lines = []
    if demo:
        lines += ["DEMO (made-up data, no network lookup)", ""]
    lines.append(ICON + " From-the-Peak Check: " + _coin(rep))
    lines.append("")
    lines += verdict_lines(rep)
    lines += ["", "Details:"]
    lines.append("\u2022 Coin: %s" % short_addr(rep.get("mint")))
    if pool:
        q = (" / " + pool["quote_symbol"]) if pool.get("quote_symbol") else ""
        lines.append("\u2022 Main pool: %s (%s%s)%s" % (short_addr(pool.get("address")), pool.get("dex") or "?", q,
                                                    ", bonding curve" if pool.get("curve") else ""))
    if hist.get("peak") is not None:
        lines.append("\u2022 Peak price: %s on %s (%s candles)" % (_price(hist["peak"]), _pt(hist.get("peak_ts")),
                                                                 hist.get("peak_src") or "?"))
    if hist.get("now") is not None:
        lines.append("\u2022 Price now: %s (%s)" % (_price(hist["now"]), hist.get("now_src") or "?"))
    if hist.get("ds_price") is not None and hist.get("latest_close") is not None:
        lines.append("\u2022 DexScreener price: %s" % _price(hist["ds_price"]))
    if hist.get("price_mismatch"):
        lines.append("\u2022 Heads up: the latest candle close and the DexScreener price are %s apart."
                     % _pct(hist["price_mismatch"]))
    if hist.get("drawdown") is not None and rep.get("verdict") not in ("too_new",):
        lines.append("\u2022 Down from peak: %s" % _pct(hist["drawdown"]))
    if rep.get("chg24") is not None:
        lines.append("\u2022 Price change over 24h (DexScreener): %+.1f%%" % rep["chg24"])
    if hist.get("earliest_ts") is not None:
        lines.append("\u2022 History checked: from %s (%s hourly candles, %s 5-minute candles, %s daily candles)" % (
            _pt(hist["earliest_ts"]), hist.get("hourly_count", 0), hist.get("minute_count", 0),
            hist.get("daily_count", 0)))
    if hist.get("pool_created"):
        lines.append("\u2022 Pool started: %s" % _pt(hist["pool_created"]))
    if hist.get("reached_start") is True:
        lines.append("\u2022 The history goes back to the start of the pool.")
    elif hist.get("reached_start") is False:
        lines.append("\u2022 The history does not go back to the start of the pool, so the peak shown is the peak "
                     "in the last %s." % _days(hist.get("history_days")))
    spikes = hist.get("spikes") or []
    if spikes:
        s = spikes[0]
        lines.append("\u2022 Single-candle spike ignored: %s candle%s jumped far above both neighbours (highest %s "
                     "on %s), so %s not counted as the peak." % (len(spikes), "" if len(spikes) == 1 else "s",
                                                                _price(s.get("high")), _pt(s.get("ts")),
                                                                "it was" if len(spikes) == 1 else "they were"))
    if rep.get("vol24") is not None:
        lines.append("\u2022 Trading volume, last 24h: %s (%s)" % (_usd(rep["vol24"]), rep.get("vol_src") or "?"))
    if rep.get("txns24") is not None:
        lines.append("\u2022 Trades, last 24h: %s" % format(rep["txns24"], ","))
    if hist.get("last_trade_ts") is not None:
        lt = min(hist["last_trade_ts"], rep.get("now_ts") or hist["last_trade_ts"])
        lines.append("\u2022 Last trade seen: %s (%s)" % (_pt(lt), _ago((rep.get("now_ts") or 0) - lt)))
    if rep.get("liq_usd") is not None:
        lines.append("\u2022 Pool liquidity now: %s (%s)" % (_usd(rep["liq_usd"]), rep.get("liq_src") or "?"))
    if rep.get("dead") and rep.get("verdict") != "collapsed":
        why = {"volume": "24h volume is tiny", "last_trade": "the last trade is old",
               "liquidity": "the pool has very little liquidity"}
        lines.append("\u2022 Life signs are weak: %s." % ", ".join(why[r] for r in rep.get("dead_reasons") or []))
    if rep.get("mcap"):
        lines.append("\u2022 Market cap now: about %s" % _usd(rep["mcap"]))
    if rep.get("ticker"):
        lines.append("\u2022 Ticker $%s matched this coin on Jupiter." % clean_text(rep["ticker"], 15))
    if rep.get("pasted_pair"):
        lines.append("\u2022 You pasted a pool address; checked its coin %s." % short_addr(rep.get("mint")))
    src = rep.get("sources") or {}
    missing = [n for k, n in (("dexscreener", "DexScreener"), ("rugcheck", "RugCheck"), ("jupiter", "Jupiter"),
                              ("geckoterminal", "GeckoTerminal")) if k in src and not src.get(k)]
    if missing and not demo:
        lines.append("\u2022 Data sources that did not answer: %s." % ", ".join(missing))
    lines += ["", LIMITS, "", SAFE, "", NFA]
    return "\n".join(lines)
