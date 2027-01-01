"""Plain-English Telegram rendering for LP Owner Check.

Plain-English verdict first (clear for a 13-year-old), technical evidence below. Label-safe: no @ mentions and
no clickable links. Addresses are truncated. Information only: never a buy or sell signal."""
import time

from .demos import DEMO_BLURB, DEMO_ORDER

NFA = "NFA. Read-only check of public data. Not financial advice, and not a buy or sell signal."
ICON = "\U0001F511"
SAFE = ("Read-only: it only looks at public pool and LP data. No wallet connect, nothing is signed, "
        "and it never asks for keys or your wallet.")
LIMITS = ("How to read it: LP tokens are the receipt for putting money into a pool. Whoever holds them can take "
          "that liquidity back out. Burned LP is gone forever, locked LP is held by a locker, and on PumpSwap the "
          "launchpad burns the LP. Position-based pools (Meteora DLMM / DAMM v2, Orca Whirlpool, Raydium CLMM) "
          "have no single LP token, so \"LP locked %\" does not apply to them and 0% there does not mean unlocked. "
          "Locked LP does not stop the team from selling its own coins. This is information only, never a buy or "
          "sell signal.")

STATUS_TEXT = {
    "launchpad": "locked by the launchpad (LP burned at migration)",
    "burned": "LP burned",
    "locked": "LP burned or locked",
    "partly": "partly locked",
    "one_wallet": "most LP held by one wallet",
    "unlocked_shared": "LP held by wallets, not locked",
    "unlocked_unknown": "LP not locked (holders not listed)",
    "program_held": "LP held by a program account, not shown as locked",
    "position": "position-based pool: LP lock does not apply the same way",
    "unknown": "LP data not available",
}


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


def pct(v):
    if v is None:
        return "?"
    return "%.1f%%" % v


def _date(ts):
    try:
        return time.strftime("%b %d, %Y", time.gmtime(float(ts)))
    except (TypeError, ValueError, OverflowError):
        return "?"


def usage():
    return "\n".join([
        ICON + " LP Owner Check: who can pull this coin's liquidity?",
        "",
        "Paste a coin's contract address, a pool address, a $TICKER, or a DexScreener / Solscan / Pump.fun link. "
        "It shows who holds each pool's LP tokens: burned, locked, held by the launchpad, or sitting in a wallet "
        "that could pull it.",
        "",
        "How to use:",
        "\u2022 /lpowners <token mint / contract address>",
        "\u2022 A pool address, a $TICKER, or a DexScreener, Solscan or Pump.fun link works too",
        "\u2022 Try a demo: /lpowners demo burned | demo locked | demo pumpswap | demo unlocked-dev | demo dlmm | demo mixed",
        "",
        "Alias: /wholp. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " LP Owner Check demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /lpowners demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "LP Owner Check never needs it. Do not paste your seed phrase or private key anywhere, "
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
              "pool_unresolved": "a pool whose coin I could not find"}
    labels["token" + "_account"] = "a token account"
    what = labels.get(kind, "not a coin")
    return (ICON + " %s looks like %s, not a coin. Send the coin's token mint (contract address), a pool address, "
            "or a DexScreener / Solscan / Pump.fun link.\n\n" % (short_addr(addr), what) + NFA)


def ticker_problem(ticker, kind, options=None):
    t = str(ticker or "").replace("@", "")[:15]
    if kind == "ambiguous":
        lines = [ICON + " More than one coin uses the ticker $%s, so I can't tell which one you mean. "
                 "Send the contract address instead." % t]
        for mint, sym, liq in options or []:
            lines.append("\u2022 %s (%s), liquidity %s" % (short_addr(mint), str(sym).replace("@", "")[:16], usd(liq)))
        return "\n".join(lines) + "\n\n" + NFA
    if kind == "lookup_failed":
        return ICON + " The ticker lookup did not answer. Send the contract address instead.\n\n" + NFA
    return ICON + " I couldn't find a coin with the ticker $%s. Send the contract address instead.\n\n" % t + NFA


def _counted(rep):
    return rep.get("counted") or []


def verdict_lines(rep):
    v = rep.get("verdict")
    counted = _counted(rep)
    judged = [p for p in counted if p.get("status") not in ("position", "unknown")]
    pull = rep.get("pullable_pct")
    if v == "safe":
        kinds = {p.get("status") for p in judged}
        if kinds == {"launchpad"}:
            how = "The liquidity is locked by the launchpad (the LP was burned when the coin moved to PumpSwap)."
        elif "launchpad" in kinds:
            how = "The liquidity is burned, locked, or held by the launchpad."
        else:
            how = "The liquidity is burned or locked."
        lines = ["\U0001F7E2 LP CAN'T BE PULLED. " + how + " Nobody can pull it out."]
        side = rep.get("side_unlocked") or []
        if side:
            s = side[0]
            lines.append("Note: a small side pool (%s, %s) has unlocked LP, but it holds only a tiny share of the "
                         "liquidity." % (s.get("type_name"), usd(s.get("liq"))))
        return lines
    if v == "partly":
        if "unlock_soon" in (rep.get("reasons") or []):
            return ["\U0001F7E1 PARTLY PULLABLE. The LP is locked, but a lock ends soon (%s). After that, the "
                    "liquidity could be pulled." % _date(rep.get("unlock_soon"))]
        return ["\U0001F7E1 PARTLY PULLABLE. Some liquidity is locked, but about %s of the liquidity in pools with "
                "LP tokens sits where holders could pull it." % pct(pull)]
    if v == "one_wallet":
        who = "one normal wallet"
        if rep.get("one_wallet_creator"):
            who = "one normal wallet, and it is the coin's creator"
        return ["\U0001F534 ONE WALLET CAN PULL IT. Most of the LP is held by %s. That wallet could pull the "
                "liquidity out." % who]
    if v == "position":
        lines = ["\u26AA NOT APPLICABLE: POSITION-BASED POOLS. This coin's liquidity sits in position-based pools "
                 "(like Meteora DLMM, DAMM v2, Orca Whirlpool or Raydium CLMM). They have no single LP token, so "
                 "\"LP locked\" does not apply the same way. A 0% locked number on these pools does NOT mean the "
                 "liquidity is unlocked.",
                 "",
                 "Each liquidity provider can remove their own position. To see if liquidity was pulled, use "
                 "/lpwatch."]
        lp_pools = [p for p in counted if p.get("status") not in ("position", "unknown")]
        pull = [p for p in lp_pools if (p.get("safe_pct") or 0.0) < 50.0]
        if pull:
            s = max(pull, key=lambda p: p.get("liq") or 0.0)
            lines.append("Note: a smaller pool with LP tokens (%s, %s) has LP that is not locked. It holds only a "
                         "small share of the liquidity." % (s.get("type_name"), usd(s.get("liq"))))
        unk = [p for p in counted if p.get("status") == "unknown"]
        if unk:
            lines.append("Note: %d pool%s had no LP lock data, so %s not judged." % (
                len(unk), "" if len(unk) == 1 else "s", "it was" if len(unk) == 1 else "they were"))
        return lines
    r = rep.get("reasons") or []
    if "no_rugcheck" in r:
        return ["\u26AA COULD NOT CHECK. The LP lock data (RugCheck) did not load. This is not an all-clear. "
                "Please try again in a minute."]
    if "no_pool" in r:
        return ["\u26AA COULD NOT CHECK. I couldn't find a trading pool for this coin. This is not an all-clear."]
    if "dust_only" in r:
        return ["\u26AA COULD NOT CHECK. The pools I found have almost no liquidity. This is not an all-clear."]
    return ["\u26AA COULD NOT CHECK. The LP data for this coin's pools was not available. This is not an all-clear."]


def _holder_bits(p):
    hs = [h for h in (p.get("holders") or []) if h.get("pct", 0) >= 0.01]
    out = []
    for h in hs[:3]:
        if h["kind"] == "burn":
            who = "burn address"
        elif h.get("creator"):
            who = "creator wallet %s" % short_addr(h["owner"])
        elif h["kind"] == "locker":
            who = "locker %s" % short_addr(h["owner"])
        elif h["kind"] == "program":
            who = "%s %s" % (h.get("name") or "program account", short_addr(h["owner"]))
        else:
            who = "wallet %s" % short_addr(h["owner"])
        out.append("%s %s" % (who, pct(h["pct"])))
    return out


def _pool_line(p):
    bits = ["%s %s" % (short_addr(p.get("pair")), p.get("type_name") or "pool"), "liq %s" % usd(p.get("liq"))]
    st = p.get("status")
    if st == "position":
        bits.append(STATUS_TEXT["position"])
        if p.get("lp_locked_pct") is not None:
            bits.append("RugCheck shows %s locked, which does not apply here" % pct(p.get("lp_locked_pct")))
    else:
        bits.append(STATUS_TEXT.get(st, st or "?"))
        if p.get("lp_locked_pct") is not None and p.get("kind") != "launchpad":
            bits.append("LP burned/locked %s" % pct(p.get("lp_locked_pct")))
        hb = _holder_bits(p)
        if hb and st not in ("launchpad",):
            bits.append("LP holders: " + ", ".join(hb))
        dates = p.get("unlock_dates") or []
        if dates:
            bits.append("lock ends %s" % _date(min(dates)))
        elif p.get("lockers") and st in ("locked", "partly", "burned"):
            bits.append("lock has no end date")
    return "   - " + "; ".join(bits)


def render_report(rep, demo=False):
    head = "%s LP Owner Check: %s (%s)" % (ICON, rep.get("symbol") or "?", short_addr(rep.get("mint")))
    if demo:
        head += " (DEMO, made-up data)"
    lines = [head, ""]
    lines += verdict_lines(rep)
    counted = _counted(rep)
    lines += ["", "What was checked:"]
    lines.append("\u2022 Pools checked: %d%s" % (len(counted), (
        " (%d tiny pool%s left out)" % (rep.get("dust_count"), "" if rep.get("dust_count") == 1 else "s"))
        if rep.get("dust_count") else ""))
    if rep.get("total_liq"):
        lines.append("\u2022 Liquidity in checked pools: %s" % usd(rep.get("total_liq")))
    if rep.get("judged_liq") and rep.get("pullable_pct") is not None and rep.get("verdict") != "position":
        lines.append("\u2022 Pools with LP tokens or launchpad LP: %s liquidity, about %s of it pullable" % (
            usd(rep.get("judged_liq")), pct(rep.get("pullable_pct"))))
    if rep.get("position_liq"):
        lines.append("\u2022 Position-based pools: %s liquidity (LP lock does not apply the same way; "
                     "not counted as unlocked)" % usd(rep.get("position_liq")))
    if counted:
        lines.append("\u2022 Pools:")
        for p in counted[:8]:
            lines.append(_pool_line(p))
        if len(counted) > 8:
            lines.append("   - %d more smaller pool%s not listed" % (len(counted) - 8, "" if len(counted) - 8 == 1 else "s"))
    pasted = rep.get("pasted")
    if pasted:
        st = pasted.get("status")
        lines.append("\u2022 Pool you pasted: %s (%s): %s" % (
            short_addr(pasted.get("pair")), pasted.get("type_name") or "pool",
            STATUS_TEXT.get(st, "not in the pool list I could read")))
    if rep.get("ticker"):
        lines.append("\u2022 Ticker $%s matched this coin on Jupiter." % str(rep["ticker"]).replace("@", "")[:15])
    src = rep.get("sources") or {}
    missing = [n for k, n in (("rugcheck", "RugCheck"), ("dexscreener", "DexScreener")) if not src.get(k)]
    if missing and not demo:
        lines.append("\u2022 Data sources that did not answer: %s." % ", ".join(missing))
    lines += ["", LIMITS, "", SAFE, "", NFA]
    return "\n".join(lines)
