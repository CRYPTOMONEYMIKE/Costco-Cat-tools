"""Plain-English output for Ape Checklist."""
ICON = "\U0001F4CB"  # clipboard emoji (display only)
NFA = "\u26A0\uFE0F NFA. A checklist, not a buy signal. Passing every line does not make a coin safe. Never share your seed phrase."
MARK = {"pass": "\u2705", "fail": "\u274C", "na": "\u2796", "unknown": "\u2754", "skip": "\u23ED\uFE0F"}  # nosec B105 - status icons, not a password
CREDIT = "Checklist idea: a trader's GMGN starter filters (@0xbenarrd)."


def usage(rules=None):
    from . import core as C
    R = C.validate_rules(rules)
    g = C._pct_label
    return ("\U0001F4CB Ape Checklist\n\nRun a pro trader's entry checklist on any Solana coin before you buy: LP locked, mint and "
            "freeze off, %s min+ old, $%s+ liquidity, $%s-$%s market cap, top 10 under %s%%, dev under %s%%, insiders under %s%%.\n\n"
            "Use: /apecheck <contract address or DexScreener / Pump.fun link>\n\n" % (
                g(R["min_age_minutes"]), C._money(R["min_liquidity_usd"]), C._money(R["min_mcap_usd"]), C._money(R["max_mcap_usd"]),
                g(R["max_top10_pct"]), g(R["max_dev_pct"]), g(R["max_insider_pct"])) + NFA)


def prompt():
    return ("\U0001F4CB Ape Checklist\n\nSend me the coin's contract address (CA) or a DexScreener / Pump.fun link. "
            "Tickers get copied, so paste the CA.")


def blocked():
    return ("\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. Never share it with "
            "anyone, not even a bot. If you pasted it anywhere online, move your funds to a new wallet.\n\n"
            "Ape Checklist only needs a coin's contract address.")


def invalid():
    return "\U0001F4CB That isn't a Solana contract address I can read. Paste the CA (or a DexScreener / Pump.fun link)."


def ticker():
    return "\U0001F4CB Tickers get copied all the time, so I only check contract addresses. Paste the coin's CA."


def render(r):
    probs = r.get("problems") or {}
    if not r.get("ok"):
        if probs:   # review #4: a busy service is not a bad address
            what = " and ".join("%s is %s" % (k, "rate-limiting me" if v == "rate-limited" else "not answering")
                                for k, v in sorted(probs.items()))
            return "\u23F3 %s right now, so I couldn't check this coin. Please try again in a minute. " % what + NFA
        return "\u2754 I couldn't find that coin on RugCheck or DexScreener. Check the address and try again. " + NFA
    rows = r["rows"]
    counted = [x for x in rows if x["status"] in ("pass", "fail")]
    unknown = [x for x in rows if x["status"] == "unknown"]
    passed = sum(1 for x in counted if x["status"] == "pass")
    fails = len(counted) - passed
    sym = ("$" + str(r.get("symbol"))[:16]) if r.get("symbol") else "This coin"
    if r.get("rugged"):
        head = "\U0001F534 %s: RugCheck marks it as RUGGED." % sym
    elif fails == 0 and counted and unknown:
        # review #4: never green while checks are missing
        head = "\U0001F7E1 %s: %d of %d available checks passed; %d couldn't be checked." % (sym, passed, len(counted), len(unknown))
    elif fails == 0 and counted:
        head = "\U0001F7E2 %s passes %d of %d checks." % (sym, passed, len(counted))
    elif fails <= 2:
        head = "\U0001F7E1 %s passes %d of %d checks." % (sym, passed, len(counted))
    else:
        head = "\U0001F534 %s passes only %d of %d checks." % (sym, passed, len(counted))
    lines = [head, ""]
    if probs:
        lines += ["\u23F3 " + " \u00B7 ".join("%s %s" % (k, "was rate-limited" if v == "rate-limited" else "didn't answer")
                                            for k, v in sorted(probs.items())) + ", so some lines couldn't be checked. Try again in a minute.", ""]
    for x in rows:
        lines.append("%s %s: %s" % (MARK[x["status"]], x["label"], x["detail"]))
    tip = {"age": "Too new: let the first wave of snipers do their thing.",
           "liq": "Thin liquidity: a small sell moves the price a lot.",
           "mint": "Mint on: the dev can print more coins.",
           "freeze": "Freeze on: the dev can block your sells.",
           "top10": "A few wallets hold a lot: they can dump on you.",
           "insiders": "Linked wallets hold a lot: likely bundled.",
           "dev": "The dev still holds a big bag."}
    tips = [tip[x["key"]] for x in rows if x["status"] == "fail" and x["key"] in tip]
    if tips:
        lines += [""] + ["\u2022 " + t for t in tips[:4]]
    lines += ["", "\U0001F50E Dig deeper: /samedev %s (dev's other coins) \u00B7 /bubbles %s (holder clusters)" % (r["mint"], r["mint"]),
              "", "Technical details:", "Mint: " + r["mint"],
              "Pool: %s, holders: %s" % (r.get("dex") or "?", r.get("holders") if r.get("holders") is not None else "?"),
              "Sources: RugCheck report + DexScreener. " + CREDIT, "", NFA]
    return "\n".join(lines)
