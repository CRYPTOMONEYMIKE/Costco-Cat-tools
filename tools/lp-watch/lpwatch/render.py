"""Plain-English Telegram rendering for Liquidity Drain Watch.

Plain-English verdict first (clear for a 13-year-old, and clear about whether liquidity was PULLED or just fell
because the price dropped), technical evidence below. Label-safe: no @ mentions and no clickable links."""
import datetime

from .demos import DEMO_BLURB, DEMO_ORDER

NFA = "NFA. Read-only check of public data. Not financial advice."
ICON = "\U0001F4A7"
SAFE = ("Read-only: it only looks at public pool data. No wallet connect, nothing is signed, "
        "and it never asks for keys or your wallet.")
LIMITS = ("How to read it: a pool holds two sides, the coin and SOL (or USDC). When people SELL, they put coins in "
          "and take SOL out, so the price drops and the pool's dollar value falls, but nobody removed liquidity. "
          "When someone PULLS liquidity, they take out BOTH sides at once. This check looks at how the pool's own "
          "balances changed in its recent transactions to tell these apart. PumpSwap \"WithdrawV2\" lines from "
          "trading routers, protocol or creator fee sweeps, and fee collections are not counted as pulls. On "
          "concentrated pools (Meteora DLMM, Orca, Raydium CLMM) liquidity providers often move liquidity around; "
          "liquidity put back afterwards is subtracted. \"LP locked\" is a snapshot and is shown separately: a pool "
          "can show locked LP and still have had liquidity removed earlier.")


def short_addr(value):
    value = str(value or "")
    if len(value) < 12:
        return value or "unknown"
    return "%s\u2026%s" % (value[:4], value[-4:])


def stamp(ts):
    if not ts:
        return "?"
    return datetime.datetime.fromtimestamp(int(ts), datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def pct(v, signed=True):
    if v is None:
        return "?"
    return ("%+.1f%%" if signed else "%.1f%%") % v


def amt(v, digits=4):
    if v is None:
        return "?"
    if abs(v) >= 1_000_000:
        return "{:,.0f}".format(v)
    if abs(v) >= 1000:
        return "{:,.1f}".format(v)
    out = ("{:,.%df}" % digits).format(v)
    return out.rstrip("0").rstrip(".") if "." in out else out


def fmt_usd(v):
    if v is None:
        return "?"
    if v < 10:
        return "{:,.2f}".format(v)
    return "{:,.0f}".format(v)


def span_text(seconds):
    if seconds is None:
        return "?"
    seconds = int(seconds)
    if seconds < 90:
        return "%d seconds" % seconds
    if seconds < 5400:
        return "%d minutes" % round(seconds / 60)
    if seconds < 172800:
        return "%.1f hours" % (seconds / 3600)
    return "%.1f days" % (seconds / 86400)


def usage():
    return "\n".join([
        ICON + " Liquidity Drain Watch: is this coin's liquidity being pulled, or did it just fall with the price?",
        "",
        "Paste a coin's contract address and it checks the coin's main pool. It tells you if someone took liquidity "
        "OUT of the pool (a rug warning sign), or if the liquidity only went down because people sold and the price "
        "dropped.",
        "",
        "How to use:",
        "\u2022 /lpwatch <token mint / contract address>",
        "\u2022 A DexScreener, Solscan, Pump.fun or Birdeye link works too, and so does a pool address",
        "\u2022 Try a demo: /lpwatch demo steady | demo price-drop | demo pulled | demo dead-pool",
        "",
        "Alias: /pooldrain. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Liquidity Drain Watch demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /lpwatch demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "Liquidity Drain Watch never needs it. Do not paste your seed phrase or private key anywhere, including "
        "here. If you already pasted it somewhere else, treat that wallet as stolen: move your funds to a "
        "brand-new wallet on a clean device.",
        "",
        "Send only a coin's contract address or a DexScreener / Solscan / Pump.fun link.",
    ])


def invalid(message):
    return ICON + " " + message + "\n\n" + NFA


def error(message):
    return ICON + " " + message + "\n\n" + NFA


def not_token(addr, kind):
    labels = {"wallet": "a wallet", "program": "a program", "missing": "an address that is not on Solana",
              "pool_unresolved": "a pool whose coin I could not find"}
    labels["token" + "_account"] = "a token account"
    what = labels.get(kind, "not a coin")
    return (ICON + " %s looks like %s, not a coin. Send the coin's token mint (contract address) or a "
            "DexScreener / Solscan / Pump.fun link.\n\n" % (short_addr(addr), what) + NFA)


def no_pool(addr):
    return (ICON + " COULD NOT CHECK. I couldn't find a pool for %s in the public pool data (RugCheck). "
            "It may be a very new coin, a stablecoin or SOL itself, or the data service may be busy. "
            "Try again in a minute.\n\n" % short_addr(addr) + NFA)


def _q(rep):
    return rep.get("quote_kind") or "SOL"


def _drop_bits(rep):
    bits = []
    if rep.get("quote_change") is not None:
        bits.append("the %s in the pool went from %s to %s (%s) in the transactions checked" % (
            _q(rep), amt(rep.get("quote_start")), amt(rep.get("quote_now")), pct(rep["quote_change"])))
    jw = rep.get("jup_drop_window")
    if jw:
        bits.append("Jupiter shows liquidity %s over %s" % (pct(rep["jup"][jw]["liquidity"]), jw))
    return bits


def verdict_lines(rep):
    v = rep["verdict"]
    q = _q(rep)
    if v == "pulled":
        rems = rep.get("removals") or []
        if rems:
            big = max(rems, key=lambda e: e.get("share") or 0)
            what = ("someone removed about %s of the pool's liquidity in %d withdrawal%s (the biggest took %s %s "
                    "and coins out at the same time, at %s)" % (
                        pct(rep["net_share"] * 100, signed=False), len(rems), "" if len(rems) == 1 else "s",
                        amt(abs(big.get("dq") or 0)), q, stamp(big.get("time"))))
        else:
            what = ("both sides of the pool (the %s and the coins) went down a lot together, which is what happens "
                    "when liquidity is taken out" % q)
        return ["\U0001F534 LIQUIDITY PULLED. " + what[0].upper() + what[1:] + ". This is a rug warning sign: "
                "when liquidity leaves, selling gets hard or impossible.",
                "",
                "Be careful: check who did it below, and do not buy just because the price looks cheap."]
    if v == "dead":
        why = " after heavy selling" if rep.get("cause") == "sells" else ""
        return ["\u26AB DEAD POOL. The pool is almost empty%s: only about %s %s is left on the %s side. "
                "Selling this coin may be very hard or impossible. No liquidity withdrawal was found in the "
                "transactions checked." % (why, amt(rep.get("quote_now")), q, q)]
    if v == "dropping":
        bits = _drop_bits(rep)
        head = "\U0001F7E1 LIQUIDITY DROPPING. "
        if rep.get("cause") == "sells":
            why = ("This looks like SELLING, not a pull: the %s in the pool went down while the coins in the pool "
                   "went up (%s), which is what happens when people sell. No liquidity withdrawal was found." % (
                       q, pct(rep.get("base_change"))))
        elif rep.get("cause") == "fees":
            why = ("A protocol or creator fee sweep took a big share of this small pool. That is not an LP "
                   "withdrawal, but it did lower the liquidity. No liquidity withdrawal was found.")
        elif rep.get("removals"):
            why = ("Some liquidity was removed (about %s of the pool) but less than the %d%% pull level, and it "
                   "was not put back." % (pct(rep["net_share"] * 100, signed=False), 20))
        else:
            why = ("Liquidity is down over the last hours, but no liquidity withdrawal was found in the recent "
                   "pool transactions checked. A drop like this usually comes from selling or the price falling.")
        joined = "; ".join(bits)
        if joined:
            joined = joined[0].upper() + joined[1:] + ". "
        lines = [head + joined + why,
                 "",
                 "Selling is harder when liquidity is lower. Check /exit before you plan a sale."]
        return lines
    if v == "unknown":
        return ["\u26AA COULD NOT CHECK. The pool's recent transactions could not be read, so this is not an "
                "all-clear. Please try again in a minute."]
    extra = ""
    if rep.get("removals") and rep.get("recovered"):
        extra = " Liquidity was moved out and put back (normal LP rebalancing)."
    if rep.get("almost_empty"):
        extra += " Note: the pool is small, so prices can move a lot on small trades."
    return ["\U0001F7E2 LIQUIDITY STEADY. The pool's money is about the same as before, and no liquidity "
            "withdrawal was found." + extra]


def render_report(rep, demo=False):
    mk = rep["market"]
    head = "%s Liquidity Drain Watch: %s (%s)" % (ICON, rep.get("symbol") or "?", short_addr(rep["mint"]))
    if demo:
        head += " (DEMO, made-up data)"
    lines = [head, ""]
    lines += verdict_lines(rep)
    q = _q(rep)
    lines += ["", "What was checked:"]
    lines.append("\u2022 Main pool: %s %s%s" % (mk.get("dex") or "?", short_addr(mk.get("pool")),
                                               " (%d other pool%s found)" % (rep["other_pools"],
                                                                             "" if rep["other_pools"] == 1 else "s")
                                               if rep.get("other_pools") else ""))
    usd = rep.get("quote_usd_now")
    lines.append("\u2022 %s in the pool now: %s%s" % (q, amt(rep.get("quote_now")),
                                                    " (about $%s)" % fmt_usd(usd) if usd is not None else ""))
    if rep.get("window_start"):
        lines.append("\u2022 Pool transactions read: %d, covering %s (%s to %s)%s" % (
            rep.get("txs_read", 0), span_text((rep.get("window_end") or 0) - (rep.get("window_start") or 0)),
            stamp(rep.get("window_start")), stamp(rep.get("window_end")),
            "; busy pool, only the newest part" if rep.get("partial") else ""))
    else:
        lines.append("\u2022 Pool transactions read: %d" % rep.get("txs_read", 0))
    if rep.get("quote_start"):
        lines.append("\u2022 %s in the pool: %s at the start of that window \u2192 %s now (%s); coins in the pool: %s" % (
            q, amt(rep.get("quote_start")), amt(rep.get("quote_now")), pct(rep.get("quote_change")),
            pct(rep.get("base_change"))))
    lines.append("\u2022 Trades in that window: %d sell%s, %d buy%s" % (rep.get("sells", 0), "" if rep.get("sells", 0) == 1 else "s", rep.get("buys", 0), "" if rep.get("buys", 0) == 1 else "s"))

    lines += ["", "Technical evidence:"]
    rems = rep.get("removals") or []
    if rems:
        lines.append("Liquidity removals (both sides left the pool, or a remove-liquidity instruction):")
        for e in rems[:5]:
            lines.append("\u2022 %s: %s %s and %s coins out (%s of the pool), by %s [%s]" % (
                stamp(e.get("time")), amt(abs(e.get("dq") or 0)), q, amt(abs(e.get("db") or 0)),
                pct((e.get("share") or 0) * 100, signed=False), short_addr(e.get("signer")),
                ", ".join(n for n in e.get("names") or [] if n not in ("TransferChecked", "Transfer"))[:80] or "no name"))
        if len(rems) > 5:
            lines.append("\u2022 \u2026 and %d more" % (len(rems) - 5))
        if rep.get("added_after_q"):
            lines.append("\u2022 Liquidity added back after the removal: %s %s." % (amt(rep["added_after_q"]), q))
    else:
        lines.append("\u2022 No liquidity removal found in the pool transactions read.")
    for e in (rep.get("fee_drains") or [])[:3]:
        lines.append("\u2022 Fee sweep at %s took %s %s (%s of the pool). Fee sweeps are not LP withdrawals." % (
            stamp(e.get("time")), amt(abs(e.get("dq") or 0)), q, pct((e.get("share") or 0) * 100, signed=False)))
    if rep.get("fees"):
        lines.append("\u2022 Small fee collections / sweeps ignored: %d." % len(rep["fees"]))
    jl = []
    for k in ("1h", "6h", "24h"):
        j = (rep.get("jup") or {}).get(k) or {}
        if j.get("liquidity") is not None or j.get("price") is not None:
            jl.append("%s liquidity %s, price %s" % (k, pct(j.get("liquidity")), pct(j.get("price"))))
    if jl:
        lines.append("\u2022 Jupiter (USD liquidity, which falls when the price falls): " + "; ".join(jl))
    if rep.get("lp_locked_pct") is not None:
        lines.append("\u2022 LP locked / burned (RugCheck snapshot): %s%%" % amt(rep["lp_locked_pct"], 1))
    if mk.get("dex") in ("Meteora DLMM", "Orca Whirlpool", "Raydium CLMM"):
        lines.append("\u2022 Concentrated-liquidity pool: providers move liquidity between price ranges, and a "
                     "position going out of range is not a pull.")
    if mk.get("dex") in ("pump.fun curve", "Meteora DBC curve", "Raydium LaunchLab"):
        lines.append("\u2022 This coin is still on its launchpad curve. Nobody can pull a curve's liquidity; it "
                     "moves to a real pool when the coin graduates.")
    if rep.get("unreadable"):
        lines.append("\u2022 Transactions that could not be read: %d." % rep["unreadable"])
    lines += ["", LIMITS, "", SAFE, "", NFA]
    return "\n".join(lines)
