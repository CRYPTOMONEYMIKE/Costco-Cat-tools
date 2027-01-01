"""Plain-English Telegram rendering for the Holder Entry Map.

Label-safe: no @ mentions and no clickable links. Token symbols are cleaned to printable characters."""
import datetime

from .demos import DEMO_BLURB, DEMO_ORDER

NFA = "NFA. Read-only estimate from public data. Not financial advice."
ICON = "\U0001F5FA\uFE0F"
SAFE = ("Read-only: it only looks at public on-chain data. No wallet connect, nothing is signed, "
        "and it never asks for keys or your wallet.")
LIMITS = ("How to read it: entry time is the first transaction of the holder's token account. Entry price is only "
          "estimated when that first transaction was a buy paid in SOL or USDC/USDT; coins received by transfer have "
          "no price. Pools, lockers, burns and the dev wallet are left out. Very busy accounts may not be traced "
          "all the way back, and are marked.")

BUCKET_NAME = {"launch": "launch wave (first hour)", "early": "early (first day)", "mid": "mid-run",
               "late": "late buyer", "unknown": "unknown"}
BUCKET_SHORT = {"launch": "launch", "early": "early", "mid": "mid", "late": "late", "unknown": "?"}


def short_addr(value):
    value = str(value or "")
    if len(value) < 12:
        return value
    return "%s\u2026%s" % (value[:4], value[-4:])


def pct(v):
    if v is None:
        return "?"
    return "%.1f%%" % v


def price(v):
    if v is None:
        return "?"
    if v == 0:
        return "0"
    if abs(v) < 0.001:
        return ("%.12f" % v).rstrip("0").rstrip(".")
    if abs(v) < 1:
        return ("%.6f" % v).rstrip("0").rstrip(".")
    return "%.4f" % v


def stamp(ts):
    if not ts:
        return "?"
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def age_text(seconds):
    if seconds is None or seconds < 0:
        return "?"
    d = seconds / 86400.0
    if d >= 1:
        return "%.1f days" % d
    h = seconds / 3600.0
    if h >= 1:
        return "%.1f hours" % h
    return "%d min" % int(seconds / 60)


def after_launch(h, launch):
    if h.get("entry_time") is None or launch is None:
        return "?"
    s = h["entry_time"] - launch
    if s < 0:
        s = 0
    pre = "\u2264" if not h.get("reached_start") else ""
    return pre + age_text(s)


def usage():
    return "\n".join([
        ICON + " Holder Entry Map: when did the big holders get in?",
        "",
        "Paste a token mint and it looks at the top holders, skips pools, lockers, burns and the dev wallet, and "
        "estimates when each big holder got in: launch wave (first hour), early (first day), mid-run or late. "
        "When the first buy price can be read, it also shows who is in profit and who is underwater, and how much "
        "sell-overhang risk the early holders carry.",
        "",
        "How to use:",
        "\u2022 /entrymap <token mint>",
        "\u2022 A Solscan / DexScreener / Pump.fun / Birdeye link works too",
        "\u2022 Try a demo: /entrymap demo sniperheavy | demo organic | demo underwater",
        "",
        "Alias: /holderentry. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Holder Entry Map demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /entrymap demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "The Holder Entry Map never needs it. Do not paste your seed phrase or private key anywhere, including here. "
        "If you already pasted it somewhere else, move your funds to a new wallet.",
        "",
        "Send only a token mint or a Solscan / DexScreener / Pump.fun / Birdeye link.",
    ])


def invalid(message):
    return ICON + " " + message + "\n\n" + NFA


def error(message):
    return ICON + " " + message + "\n\n" + NFA


def not_token(addr, why):
    return (ICON + " %s looks like %s, not a token mint. Send the coin's token mint (contract address).\n\n"
            % (short_addr(addr), why) + NFA)


def _pnl_text(h):
    if h.get("how") == "transfer":
        return "got coins by transfer (no buy price)"
    if h.get("how") == "swap_other":
        return "paid with another coin (no SOL price)"
    if h.get("how") == "busy":
        return "busy account, entry price not read"
    if h.get("multiple") is None:
        return "entry price unknown"
    x = h["multiple"]
    word = {"profit": "in profit", "loss": "underwater", "flat": "about even"}.get(h.get("pnl"), "")
    if x >= 1:
        return "%.1fx, %s" % (x, word)
    return "%.2fx, %s" % (x, word)


def render_report(rep, demo=False):
    sym = rep.get("symbol") or "?"
    head = ICON + " Holder Entry Map: $%s %s" % (sym, short_addr(rep["mint"]))
    if demo:
        head += " (DEMO, made-up data)"
    lines = [head, "", "%s %s" % (rep["icon"], rep["verdict"]), ""]
    st = rep.get("stats") or {}
    if st:
        lines.append("Big-holder supply checked: %s of supply across %d wallets" % (pct(st["analyzed_pct"]), st["count"]))
        lines.append("Got in early (launch wave or first day): %.0f%% of that" % st["early_share"])
        lines.append("\u2022 Launch wave (first hour): %.0f%%" % st["launch_share"])
        lines.append("\u2022 Late buyers: %.0f%%" % st["late_share"])
        if st.get("profit_share") is not None:
            lines.append("In profit now (of holders with a buy price): %.0f%% \u00b7 underwater: %.0f%%" % (
                st["profit_share"], st["loss_share"]))
        else:
            lines.append("Buy prices could not be read, so profit/loss is unknown.")
        if st.get("early_profit_share"):
            lines.append("Early holders sitting on profit: %.0f%% of checked supply (sell overhang)" % st["early_profit_share"])
    lines += ["", "Holder entries:"]
    launch = rep.get("launch")
    for i, h in enumerate(rep["holders"], 1):
        tag = " insider" if h.get("insider") else ""
        lines.append("%d. %s \u00b7 %s \u00b7 %s \u00b7 got in %s after launch \u00b7 %s%s" % (
            i, short_addr(h.get("owner") or h["address"]), pct(h.get("pct")),
            BUCKET_SHORT.get(h.get("bucket"), "?"), after_launch(h, launch), _pnl_text(h), tag))
    if not rep["holders"]:
        lines.append("No wallet holders found in the top holder list.")
    if rep.get("skipped"):
        lines += ["", "Left out (not normal wallets):"]
        for s in rep["skipped"][:6]:
            lines.append("\u2022 %s \u00b7 %s \u00b7 %s" % (short_addr(s.get("owner") or s["address"]), pct(s.get("pct")),
                                                          s.get("skip")))
    lines += ["", "Coin details:"]
    lines.append("\u2022 Launch seen: %s%s" % (stamp(launch), (" (%s ago)" % age_text(rep["now"] - launch)) if launch else ""))
    if rep.get("price_usd") is not None:
        lines.append("\u2022 Price now: $%s (%s SOL)" % (price(rep["price_usd"]), price(rep.get("price_sol"))))
    if rep.get("market_cap"):
        lines.append("\u2022 Market cap: $%s" % format(rep["market_cap"], ",.0f"))
    if rep.get("liquidity_usd") is not None:
        lines.append("\u2022 Pool liquidity: $%s" % format(rep["liquidity_usd"], ",.0f"))
    if rep.get("total_holders"):
        lines.append("\u2022 Holders: %s" % format(int(rep["total_holders"]), ","))
    lines.append("\u2022 Holder list source: %s (%d top accounts listed, %d normal wallets)" % (
        rep.get("source"), rep.get("top_listed", 0), rep.get("wallet_holders", 0)))
    busy = [h for h in rep["holders"] if not h.get("reached_start")]
    if busy:
        lines.append("\u2022 %d holder account%s too busy to trace back to the first transaction; their entry is on or "
                     "before the time shown." % (len(busy), " is" if len(busy) == 1 else "s are"))
    lines += ["", LIMITS, "", SAFE, "", NFA]
    return "\n".join(lines)
