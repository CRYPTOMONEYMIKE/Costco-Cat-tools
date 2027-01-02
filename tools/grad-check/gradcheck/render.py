"""Plain-English Telegram rendering for Graduation Health Check.

Plain-English verdict first (clear for a 13-year-old), technical evidence below. Label-safe: no @ mentions and
no clickable links."""
import datetime

from .demos import DEMO_BLURB, DEMO_ORDER

NFA = "NFA. Read-only check of public data. Not financial advice."
ICON = "\U0001F393"
SAFE = ("Read-only: it only looks at public coin data. No wallet connect, nothing is signed, "
        "and it never asks for keys or your wallet.")
LIMITS = ("How to read it: graduating means the coin filled its launchpad bonding curve and moved to a normal "
          "trading pool. Graduating is not a win by itself: many coins dump soon after. The price change is "
          "measured against this coin's OWN price right after it graduated. \"Bundle-style\" means the curve "
          "filled in under 90 seconds, which often means a few wallets bought it up together. For bundles, also "
          "check /bundle or /bubblexray. Older coins (graduated over 7 days ago) are judged on their liquidity now.")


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


def price(v):
    if v is None:
        return "?"
    if v >= 1:
        return "{:,.4f}".format(v)
    return ("%.10f" % v).rstrip("0")


def usd(v):
    if v is None:
        return "?"
    if abs(v) < 10:
        return "$%.2f" % v
    return "$" + "{:,.0f}".format(v)


def span_text(seconds):
    if seconds is None:
        return "?"
    seconds = int(seconds)
    if seconds < 120:
        return "%d seconds" % seconds
    if seconds < 5400:
        return "%d minutes" % round(seconds / 60)
    if seconds < 172800:
        return "%.1f hours" % (seconds / 3600)
    return "%.1f days" % (seconds / 86400)


def usage():
    return "\n".join([
        ICON + " Graduation Health Check: did this launchpad coin graduate, how fast, and did it hold up after?",
        "",
        "Paste a coin's contract address. It tells you if the coin is still on its bonding curve, or if it "
        "graduated, how fast the curve filled, and whether the price held up or dumped after graduation.",
        "",
        "How to use:",
        "\u2022 /gradcheck <token mint / contract address>",
        "\u2022 A DexScreener, Solscan, Pump.fun or Birdeye link works too, and so does a pool address",
        "\u2022 Try a demo: /gradcheck demo curve | demo just-graduated | demo holding | demo dumped | demo not-launchpad",
        "",
        "Alias: /aftergrad. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Graduation Health Check demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /gradcheck demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "Graduation Health Check never needs it. Do not paste your seed phrase or private key anywhere, including "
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


def _lp(rep):
    return rep.get("launchpad") or "its launchpad"


def verdict_lines(rep):
    v = rep["verdict"]
    if v == "curve":
        p = rep.get("curve_pct")
        how = ("It is %s of the way to graduating." % pct(p, signed=False)) if p is not None else \
            "I couldn't read exactly how far along it is."
        return ["\U0001F535 STILL ON THE CURVE. This coin hasn't graduated yet. " + how +
                " Most coins never graduate."]
    if v == "just_graduated":
        ch = rep.get("change_pct")
        tail = (" Since then the price is %s." % pct(ch)) if ch is not None else ""
        return ["\U0001F7E2 JUST GRADUATED. This coin graduated %s ago and has not crashed so far.%s "
                "It is too early to say it will hold: many coins dump in the first hours after graduation." % (
                    span_text(rep.get("since_grad_s")), tail)]
    if v == "holding":
        if rep.get("old"):
            return ["\U0001F7E2 GRADUATED AND HOLDING UP. This coin graduated %s ago, and its trading pool still "
                    "has %s of liquidity, so it is still actively traded." % (
                        span_text(rep.get("since_grad_s")) if rep.get("since_grad_s") is not None else "a while",
                        usd(rep.get("liquidity_usd")))]
        ch = rep.get("change_pct")
        tail = (" The price is %s compared with right after graduation." % pct(ch)) if ch is not None else ""
        return ["\U0001F7E2 GRADUATED AND HOLDING UP. Liquidity is still there and the price has not collapsed "
                "since graduation." + tail]
    if v == "cooling":
        bits = []
        if rep.get("change_pct") is not None and not rep.get("old"):
            bits.append("the price is %s compared with right after graduation" % pct(rep["change_pct"]))
        if rep.get("liquidity_usd") is not None:
            bits.append("the main pool has %s of liquidity" % usd(rep["liquidity_usd"]))
        why = ("; ".join(bits) + ".") if bits else ""
        if why:
            why = " " + why[0].upper() + why[1:]
        return ["\U0001F7E1 GRADUATED, COOLING OFF. This coin graduated, but it is losing steam." + why,
                "",
                "Be careful: cooling coins can keep falling. Check /lpwatch and /exit before you plan anything."]
    if v == "dumped":
        reasons = rep.get("reasons") or []
        bits = []
        if rep.get("change_pct") is not None and not rep.get("old") and rep["change_pct"] < 0:
            bits.append("the price is %s compared with right after graduation" % pct(rep["change_pct"]))
        if "dead" in reasons or "old_dead" in reasons:
            bits.append("the main pool has only %s of liquidity left" % usd(rep.get("liquidity_usd")))
        if "bundle" in reasons or rep.get("bundle_style"):
            bits.append("the curve filled in %s (bundle-style)" % (("under 1 second") if rep.get("fill_s") < 1 else ("only " + span_text(rep.get("fill_s")))))
        why = ("; ".join(bits) + ".") if bits else ""
        if why:
            why = " " + why[0].upper() + why[1:]
        return ["\U0001F534 GRADUATED AND DUMPED. This coin graduated and then crashed." + why +
                " Most coins that graduate this way crash soon after.",
                "",
                "Be careful: a crashed coin can be very hard to sell."]
    if v == "not_launchpad":
        return ["\u26AA NOT A LAUNCHPAD COIN. I couldn't find a launchpad (like pump.fun) for this coin, so "
                "\"graduation\" does not apply to it. Use /lpwatch or /scan to check its pool instead."]
    if "unconfirmed_graduation" in (rep.get("reasons") or []):
        return ["⚪ COULD NOT CHECK. This coin trades in a PumpSwap pool, but no public source records it "
                "graduating from pump.fun. It may be a pool made outside pump.fun. This is not an all-clear. "
                "Check /lpwatch or /scan."]
    return ["\u26AA COULD NOT CHECK. The public data for this coin was not enough to tell. This is not an "
            "all-clear. Please try again in a minute."]


def render_report(rep, demo=False):
    head = "%s Graduation Health Check: %s (%s)" % (ICON, rep.get("symbol") or "?", short_addr(rep["mint"]))
    if demo:
        head += " (DEMO, made-up data)"
    lines = [head, ""]
    lines += verdict_lines(rep)
    lines += ["", "What was checked:"]
    dead_liq = rep.get("liquidity_usd") is not None and rep["liquidity_usd"] < 1000
    lines.append("\u2022 Launchpad: %s" % (rep.get("launchpad") or "none found"))
    stage = {"curve": "still on the bonding curve", "not_launchpad": "not a launchpad coin",
             "unknown": "unknown"}.get(rep["verdict"], "graduated")
    if "unconfirmed_graduation" in (rep.get("reasons") or []):
        stage = "graduation not confirmed"
    lines.append("\u2022 Stage: %s" % stage)
    if rep["verdict"] == "curve":
        if rep.get("curve_pct") is not None:
            lines.append("\u2022 Bonding curve progress: %s" % pct(rep["curve_pct"], signed=False))
        if rep.get("created"):
            lines.append("\u2022 Created: %s (%s ago)" % (stamp(rep["created"]), span_text(rep.get("age_s"))))
    if rep.get("graduated"):
        if rep.get("created"):
            lines.append("\u2022 Created: %s" % stamp(rep["created"]))
        if rep.get("completed_at"):
            lines.append("\u2022 Graduated: %s (%s ago)" % (stamp(rep["completed_at"]),
                                                           span_text(rep.get("since_grad_s"))))
        if rep.get("fill_s") is not None:
            b = ""
            if rep.get("launchpad") == "pump.fun":
                b = " (bundle-style: under 90 seconds)" if rep.get("bundle_style") else " (not bundle-style)"
            if rep["fill_s"] < 1:
                lines.append("• Time to fill the curve: under 1 second (created and graduated in the same second)")
            else:
                lines.append("\u2022 Time to fill the curve: %s%s" % (span_text(rep["fill_s"]), b))
        gp = rep.get("grad_ohlcv") or {}
        if rep.get("change_pct") is not None and not dead_liq:
            lines.append("\u2022 Price right after graduation: $" + price(gp.get("grad_price")) + "; now: $" +
                         price(rep.get("price_now")) + " (%s)" % pct(rep["change_pct"]))
        elif rep.get("completed_at") and not rep.get("old") and not dead_liq:
            lines.append("\u2022 Price right after graduation: could not be read from the pool's price history.")
        if rep.get("peak_change_pct") is not None and not rep.get("old") and not dead_liq:
            lines.append("\u2022 Highest price since graduation: %s vs graduation" % pct(rep["peak_change_pct"]))
        if rep.get("change_30m_pct") is not None and not rep.get("old") and not dead_liq:
            lines.append("\u2022 Price 30 minutes after graduation: %s vs graduation" % pct(rep["change_30m_pct"]))
        if rep.get("migrated"):
            lines.append("\u2022 Migrated pool: %s" % short_addr(rep["migrated"]))
        if rep.get("old"):
            lines.append("\u2022 Older coin (graduated over 7 days ago): judged on liquidity now, not on the "
                         "price since graduation.")
    if rep.get("mcap") is not None and not (dead_liq and rep.get("graduated")):
        lines.append("\u2022 Market cap now: %s" % usd(rep["mcap"]))
    if rep.get("liquidity_usd") is not None:
        lines.append("\u2022 Main pool liquidity now: %s" % usd(rep["liquidity_usd"]))
    if rep.get("holders") is not None:
        lines.append("\u2022 Holders: %s" % "{:,}".format(int(rep["holders"])))
    if rep.get("lp_locked_pct") is not None and rep.get("graduated"):
        lines.append("\u2022 LP locked / burned in the main pool (RugCheck): %.1f%%" % rep["lp_locked_pct"])
    if rep.get("dev_pct") is not None:
        lines.append("\u2022 Dev holding: %.2f%%" % rep["dev_pct"])
    if rep.get("launchpad") and rep.get("launchpad") != "pump.fun":
        lines.append("\u2022 Note: %s has its own graduation rules, so the pump.fun bundle-style check is not "
                     "applied." % rep["launchpad"])
    if dead_liq and rep.get("graduated"):
        lines.append("• Market cap is not shown: with almost no liquidity, the listed price (and market cap) can be "
                     "set by tiny trades and is not meaningful.")
    src = rep.get("sources") or {}
    missing = [n for k, n in (("geckoterminal", "GeckoTerminal"), ("dexscreener", "DexScreener"),
                              ("jupiter", "Jupiter"), ("rugcheck", "RugCheck")) if not src.get(k)]
    if missing and not demo:
        lines.append("\u2022 Data sources that did not answer: %s." % ", ".join(missing))
    lines += ["", LIMITS, "", SAFE, "", NFA]
    return "\n".join(lines)
