"""Plain-English Telegram rendering for Holder Breadth Check.

Plain-English verdict first (clear for a 13-year-old), technical evidence below. Label-safe: no @ mentions and
no clickable links. Addresses are truncated. Information only: never a buy or sell signal."""

from .demos import DEMO_BLURB, DEMO_ORDER
from .scan import clean_text, short_addr_fallback

ICON = "\U0001F465"
NFA = "NFA. Read-only check of public data. Not financial advice, and not a buy or sell signal."
SAFE = ("Read-only: it only looks at public holder data. No wallet connect, nothing is signed, and it never asks "
        "for keys or your wallet.")
LIMITS = ("How to read it: pools, liquidity vaults, lockers and burn addresses are left out of the top-holder "
          "ranking, because they are not people. Exchange wallets are labelled and kept, since they hold coins for "
          "many users. Holder counts differ by source: RugCheck often counts more token accounts than GeckoTerminal "
          "or Jupiter, so the range is shown. \"Dust\" means a holding worth under about $5. A padded-looking count "
          "can come from a team airdropping tiny amounts, but that is only a possibility, not something this check "
          "can prove. Brand-new coins usually start with few holders, so they are never called padded.")


def short_addr(value):
    return short_addr_fallback(value)


def _n(v):
    try:
        return "{:,}".format(int(v))
    except (TypeError, ValueError):
        return "?"


def _pct(v):
    return "?" if v is None else "%.1f%%" % v


def _usd(v):
    if v is None:
        return "?"
    if v >= 1_000_000:
        return "$%.2fM" % (v / 1_000_000)
    if v >= 1000:
        return "$%.1fK" % (v / 1000)
    if v >= 1:
        return "$%.2f" % v
    return "$%.3g" % v


def _age(s):
    if s is None:
        return "unknown"
    if s < 3600:
        return "%d minutes" % max(1, int(s // 60))
    if s < 86400:
        h = int(s // 3600)
        return "%d hour%s" % (h, "" if h == 1 else "s")
    d = int(s // 86400)
    if d < 60:
        return "%d day%s" % (d, "" if d == 1 else "s")
    if d < 730:
        return "%d months" % int(d // 30)
    return "%.1f years" % (d / 365.0)


def usage():
    return "\n".join([
        ICON + " Holder Breadth Check: is the holder count a real crowd, or dust?",
        "",
        "Paste a coin's contract address, a pool address, a $TICKER, or a DexScreener / Solscan / Pump.fun link. "
        "It compares the holder count with how the supply is spread (top 10, 11-20, 21-40, everyone else) and "
        "how many of the biggest holders are just dust.",
        "",
        "How to use:",
        "\u2022 /holderbreadth <token mint / contract address>",
        "\u2022 A pool address, a $TICKER, or a DexScreener, Solscan or Pump.fun link works too",
        "\u2022 Try a demo: /holderbreadth demo spread | demo topheavy | demo dust | demo disagree",
        "",
        "Alias: /dustholders. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Holder Breadth Check demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /holderbreadth demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "Holder Breadth Check never needs it. Do not paste your seed phrase or private key anywhere, "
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


def _count_phrase(rep):
    hs = rep.get("holder_summary") or {}
    if hs.get("headline") is None:
        return "The holder count is unknown"
    if hs.get("disagree"):
        return "Holder counts range from %s to %s depending on the source" % (_n(hs["low"]), _n(hs["high"]))
    return "About %s holders" % _n(hs["headline"])


def verdict_lines(rep):
    v = rep.get("verdict")
    t10 = rep.get("conc_top10")
    age = rep.get("age_s")
    new_note = ""
    if rep.get("brand_new"):
        new_note = " This coin is only %s old, and brand-new coins usually start out like this." % _age(age)
    if v == "could_not_check":
        return ["\u26AA COULD NOT CHECK. The public holder data did not answer for this coin. "
                "This is not an all-clear. Try again in a minute."]
    if v == "real_crowd":
        return ["\U0001F7E2 REAL CROWD. %s, and the supply is spread out: the 10 biggest real holders own %s."
                % (_count_phrase(rep), _pct(t10))]
    if v == "padded":
        why = []
        rest = (rep.get("dist") or {}).get("rest")
        if rest is not None and rest <= 10:
            why.append("everyone outside the top 40 shares only %s of the supply" % _pct(rest))
        if rep.get("avg_rest_usd") is not None and rep["avg_rest_usd"] < 5:
            why.append("those smaller holders own about %s each on average" % _usd(rep["avg_rest_usd"]))
        if rep.get("dust_share") is not None and rep["dust_share"] >= 0.5:
            why.append("%d of the %d biggest real holders are worth under $5" % (rep["dust_listed"],
                                                                                  rep["valued_listed"]))
        if t10 is not None and t10 >= 70 and not why:
            why.append("the 10 biggest real holders own %s" % _pct(t10))
        tail = ("; ".join(why) + ".") if why else "the top wallets hold nearly everything."
        return ["\U0001F534 HOLDER COUNT LOOKS PADDED. %s, but most hold almost nothing, or the top wallets hold "
                "nearly everything: %s The big number does not mean a big crowd of real holders."
                % (_count_phrase(rep), tail[:1].upper() + tail[1:])]
    if v == "top_heavy":
        return ["\U0001F7E1 TOP-HEAVY. %s, but a few wallets hold most of the supply: the 10 biggest real holders "
                "own %s.%s" % (_count_phrase(rep), _pct(t10), new_note)]
    if v == "few_holders":
        return ["\U0001F7E1 FEW HOLDERS SO FAR. %s, so there is no big crowd yet.%s"
                % (_count_phrase(rep), new_note)]
    return ["\U0001F7E1 SOMEWHAT SPREAD OUT. %s. The 10 biggest real holders own %s, which is in between spread "
            "out and top-heavy.%s" % (_count_phrase(rep), _pct(t10), new_note)]


def _label_txt(h):
    lab = h.get("label") or {}
    if not lab:
        return ""
    name = clean_text(lab.get("name") or "", 30)
    if h.get("excluded"):
        return " \u2014 %s (not a person, left out)" % name
    if h.get("exchange"):
        return " \u2014 %s exchange wallet (holds coins for many users)" % name
    if str(lab.get("type") or "").upper() == "CREATOR":
        return " \u2014 creator"
    return " \u2014 %s" % name


def render_report(rep, demo=False):
    title = ICON + " Holder Breadth Check"
    if demo:
        title += " \u2014 DEMO (made-up data)"
    lines = [title, "%s ($%s) \u00b7 %s" % (rep.get("name") or "?", rep.get("symbol") or "?",
                                          short_addr(rep.get("mint"))), ""]
    lines += verdict_lines(rep)
    if rep.get("verdict") == "could_not_check":
        lines += ["", SAFE, "", NFA]
        return "\n".join(lines)
    lines += ["", "Details:"]
    counts = rep.get("counts") or {}
    if counts:
        parts = ["%s %s" % (k, _n(counts[k])) for k in ("GeckoTerminal", "Jupiter", "RugCheck") if k in counts]
        hs = rep.get("holder_summary") or {}
        extra = ""
        if hs.get("disagree"):
            extra = " \u2014 sources disagree, so treat the count as a range"
        elif "RugCheck" in counts and hs.get("headline") and counts["RugCheck"] >= 1.8 * hs["headline"]:
            extra = " — RugCheck counts token accounts, which is usually higher"
        lines.append("\u2022 Holder count: %s%s" % (" \u00b7 ".join(parts), extra))
    else:
        lines.append("\u2022 Holder count: not available")
    d = rep.get("dist")
    if d:
        lines.append("\u2022 Supply spread (GeckoTerminal, includes pools): top 10 %s \u00b7 11-20 %s \u00b7 "
                     "21-40 %s \u00b7 everyone else %s" % (_pct(d.get("top_10")), _pct(d.get("11_20")),
                                                          _pct(d.get("21_40")), _pct(d.get("rest"))))
    else:
        lines.append("\u2022 Supply spread: GeckoTerminal distribution not available")
    if rep.get("top10_real_pct") is not None:
        lines.append("\u2022 Top real holders (RugCheck, pools/lockers/burns left out): top %d own %s \u00b7 "
                     "biggest one %s" % (min(10, rep.get("real_listed") or 0), _pct(rep["top10_real_pct"]),
                                         _pct(rep.get("top1_real_pct"))))
    excl = rep.get("excluded_holders") or []
    if excl:
        names = ", ".join("%s %s" % (clean_text((h.get("label") or {}).get("name") or "pool", 28), _pct(h["pct"]))
                          for h in excl[:4])
        lines.append("\u2022 Left out of the ranking: %d account%s holding %s (%s)" % (
            len(excl), "" if len(excl) == 1 else "s", _pct(rep.get("excluded_pct")), names))
    if rep.get("valued_listed"):
        lines.append("\u2022 Dust among the biggest real holders: %d of %d worth under $5 (price %s from %s)" % (
            rep.get("dust_listed") or 0, rep["valued_listed"], _usd(rep.get("price")) if rep.get("price") else "?",
            rep.get("price_src") or "?"))
    elif rep.get("price") is None:
        lines.append("\u2022 Dust: no price available, so dollar values were not checked")
    if rep.get("curve_held"):
        lines.append("\u2022 Note: pools / the launch curve hold %s of the supply, so most coins are not in holders' "
                     "wallets yet. Small holder values are normal in that case." % _pct(rep.get("excluded_pct")))
    if rep.get("rest_holders") and (rep.get("dist") or {}).get("rest") is not None:
        avg = rep.get("avg_rest_usd")
        lines.append("\u2022 Everyone outside the top 40: about %s holders share %s of the supply%s" % (
            _n(rep["rest_holders"]), _pct(rep["dist"]["rest"]),
            (", about %s each on average" % _usd(avg)) if avg is not None else ""))
    for ex in rep.get("exchanges") or []:
        lines.append("\u2022 Known exchange wallet in the top holders: %s holds %s (it holds coins for many users)"
                     % (clean_text(ex.get("name") or "exchange", 20), _pct(ex.get("pct"))))
    real = rep.get("real_holders") or []
    if real:
        lines.append("\u2022 Biggest real holders:")
        rank = 0
        shown = 0
        for h in (rep.get("top") or []):
            if h.get("excluded"):
                if shown < 8:
                    lines.append("   - %s %s%s" % (short_addr(h.get("owner") or h.get("address")), _pct(h["pct"]),
                                                   _label_txt(h)))
                continue
            rank += 1
            if shown >= 8:
                break
            usd = (" \u00b7 " + _usd(h["usd"])) if h.get("usd") is not None else ""
            dust = " (dust)" if h.get("usd") is not None and h["usd"] < 5 else ""
            lines.append("   %d. %s %s%s%s%s" % (rank, short_addr(h.get("owner") or h.get("address")), _pct(h["pct"]),
                                                usd, dust, _label_txt(h)))
            shown += 1
    lines.append("\u2022 Coin age: %s" % _age(rep.get("age_s")))
    if rep.get("mcap"):
        lines.append("\u2022 Market cap: about %s" % _usd(rep["mcap"]))
    if rep.get("organic_label") or rep.get("organic") is not None:
        sc = ("%.0f" % rep["organic"]) if rep.get("organic") is not None else "?"
        lines.append("\u2022 Jupiter organic score (side note only): %s%s" % (
            sc, (" (%s)" % rep["organic_label"]) if rep.get("organic_label") else ""))
    if rep.get("ticker"):
        lines.append("\u2022 Ticker $%s matched this coin on Jupiter." % clean_text(rep["ticker"], 15))
    if rep.get("pasted_pair"):
        lines.append("\u2022 You pasted a pool address; checked its coin %s." % short_addr(rep.get("mint")))
    src = rep.get("sources") or {}
    missing = [n for k, n in (("rugcheck", "RugCheck"), ("jupiter", "Jupiter"), ("geckoterminal", "GeckoTerminal"),
                              ("dexscreener", "DexScreener")) if k in src and not src.get(k)]
    if missing and not demo:
        lines.append("\u2022 Data sources that did not answer: %s." % ", ".join(missing))
    lines += ["", LIMITS, "", SAFE, "", NFA]
    return "\n".join(lines)
