"""Plain-English Telegram rendering for Paired-With Check.

Plain-English verdict first (clear for a 13-year-old), technical evidence below. Label-safe: no @ mentions and
no clickable links. Addresses are truncated. Information only: never a buy or sell signal."""

from .demos import DEMO_BLURB, DEMO_ORDER
from .scan import KNOWN_QUOTES, clean_text, short_addr_fallback, stable_note

ICON = "\U0001F501"
NFA = "NFA. Read-only check of public data. Not financial advice, and not a buy or sell signal."
SAFE = ("Read-only: it only looks at public pool data. No wallet connect, nothing is signed, and it never asks "
        "for keys or your wallet.")
LIMITS = ("How to read it: every trading pool pairs this coin with another token, the \"paired\" or \"quote\" token. "
          "Most coins are paired with SOL or USDC. If the main pool is paired with something else, selling pays that "
          "token first, and the pool is worth less if that token falls. Pools where this coin is only the paired "
          "token of another coin belong to /paircheck and are left out here. This is a snapshot, not a promise.")


def short_addr(value):
    return short_addr_fallback(value)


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
    return "under $0.01"


def _pct(v):
    if v is None:
        return "?"
    if 0 < v < 0.01:
        return "less than 1%"
    return "%.0f%%" % (v * 100)


def _count(v):
    return "?" if v is None else "{:,}".format(int(v))


def usage():
    return "\n".join([
        ICON + " Paired-With Check: what is this coin paired with, and is that token safe?",
        "",
        "Paste a coin's contract address, a pool address, a $TICKER, or a DexScreener / Solscan / Pump.fun link. "
        "It finds the coin's main pool, shows which token it trades against (SOL, USDC, or something else), checks "
        "that token, and shows what you get first when you sell.",
        "",
        "How to use:",
        "\u2022 /pairedwith <token mint / contract address>",
        "\u2022 A pool address, a $TICKER, or a DexScreener, Solscan or Pump.fun link works too",
        "\u2022 Try a demo: /pairedwith demo sol | demo usdc | demo major-quote | demo risky-quote | demo mixed",
        "",
        "Alias: /quotepair. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Paired-With Check demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /pairedwith demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "Paired-With Check never needs it. Do not paste your seed phrase or private key anywhere, "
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


def _kind_word(info):
    """Short description of a paired token: tokenized stock / liquid staking token / stablecoin / token."""
    if not info:
        return "token"
    if info.get("stock"):
        return "tokenized stock"
    if info.get("lst"):
        return "liquid staking token"
    if info.get("stable_tag"):
        return "stablecoin"
    return "token"


def _payout_phrase(rep):
    route = rep.get("route")
    main = rep.get("main") or {}
    qsym = main.get("quote_symbol") or "the paired token"
    if route and route.get("first_out"):
        fo = route["first_out"]
        fs = route.get("first_symbol") or short_addr(fo)
        if fo in KNOWN_QUOTES and fo == "So11111111111111111111111111111111111111112":
            return " A test sell on Jupiter pays out SOL directly."
        mids = [m for m in (route.get("mid_symbols") or []) if m]
        if len(mids) > 1:
            return " A test sell on Jupiter pays %s first, then it is swapped through %s to SOL." % (
                fs, " and ".join(mids[1:]))
        return " A test sell on Jupiter pays %s first, then it is swapped to SOL." % fs
    if main.get("kind") != "normal":
        return " When you sell in the main pool, you get %s first." % qsym
    return ""


def verdict_lines(rep):
    v = rep.get("verdict")
    main = rep.get("main") or {}
    qsym = main.get("quote_symbol") or "another token"
    info = main.get("quote_info") or {}
    share = main.get("share")
    share_txt = (" That pool holds %s of this coin's liquidity." % _pct(share)) if share is not None else ""
    if v == "could_not_check":
        if rep.get("reason") == "quote_side_only":
            return ["\u26AA COULD NOT CHECK. I found only pools where this coin is the paired token for other coins, "
                    "not a pool of its own. Use /paircheck to look at those pools. This is not an all-clear."]
        return ["\u26AA COULD NOT CHECK. I could not find a trading pool for this coin. This is not an "
                "all-clear. Try again in a minute."]
    if v == "normal":
        q = "USDC" if qsym == "USDC" else ("USDT" if qsym == "USDT" else "SOL")
        extra = ""
        if main.get("curve") and q == "SOL":
            extra = " It is still on its bonding curve, which is paired with SOL."
        return ["\U0001F7E2 PAIRED WITH SOL / USDC. This coin trades against %s. Normal.%s%s" % (q, extra,
                                                                                              _payout_phrase(rep)
                                                                                              if q != "SOL" else "")]
    if v == "mixed":
        sides = [e for e in rep.get("meaningful_sides") or [] if not e.get("normal")]
        names = ", ".join(e.get("quote_symbol") or "?" for e in sides[:3])
        tot = sum(e.get("share") or 0.0 for e in sides)
        risky = any(e.get("kind") == "risky" for e in sides)
        tail = " Some of those paired tokens are small or unverified." if risky else ""
        nq = "USDC" if qsym == "USDC" else ("USDT" if qsym == "USDT" else "SOL")
        return ["\U0001F7E1 MAIN POOL PAIRED WITH %s, BUT SIDE POOLS USE OTHER TOKENS. The main pool trades against "
                "%s, which is normal, but side pools paired with %s hold %s of this coin's liquidity.%s"
                % (nq, nq, names, _pct(tot), tail)]
    if v == "major":
        kind = _kind_word(info)
        desc = "a large verified token" if kind == "token" else "a large verified %s" % kind
        stock = " Use /stock to check a tokenized stock." if info.get("stock") else ""
        sell = _payout_phrase(rep) or " When you sell in the main pool, you get %s first." % qsym
        return ["\U0001F7E1 PAIRED WITH ANOTHER TOKEN. The main pool is paired with %s, %s.%s%s%s"
                % (qsym, desc, share_txt, sell, stock)]
    if v == "risky":
        why = "small or unverified"
        if info.get("rugged"):
            why = "flagged as rugged"
        elif info.get("verified"):
            why = "verified but small"
        return ["\U0001F534 PAIRED WITH A RISKY TOKEN. The main pool is paired with %s, a %s token. If that token "
                "crashes or is rugged, this pool's value can collapse.%s%s" % (qsym, why, share_txt,
                                                                              _payout_phrase(rep))]
    return ["\U0001F7E1 PAIRED WITH ANOTHER TOKEN. The main pool is paired with %s, not SOL or USDC, but I could "
            "not check that token itself right now.%s%s" % (qsym, share_txt, _payout_phrase(rep))]


def _quote_lines(sym, mint, info, kind):
    lines = []
    if not info or not info.get("answered"):
        lines.append("\u2022 Paired token %s (%s): details could not be loaded right now." % (sym, short_addr(mint)))
        return lines
    bits = []
    bits.append("verified on Jupiter" if info.get("verified") else "not verified on Jupiter")
    if info.get("liquidity") is not None:
        bits.append("its own liquidity about %s" % _usd(info["liquidity"]))
    if info.get("holders") is not None:
        bits.append("%s holders" % _count(info["holders"]))
    if info.get("mcap") is not None:
        bits.append("market cap about %s" % _usd(info["mcap"]))
    kindname = _kind_word(info)
    label = "" if kindname == "token" else ", a %s" % kindname
    lines.append("\u2022 Paired token %s (%s)%s: %s." % (sym, short_addr(mint), label, ", ".join(bits)))
    if info.get("rugged"):
        lines.append("\u2022 RugCheck flags %s as rugged." % sym)
    risks = [r for r in info.get("risks") or [] if r]
    if risks:
        note = ""
        if any("Mint Authority" in r for r in risks) and (info.get("known_major") or info.get("stock")
                                                          or info.get("lst") or info.get("verified")):
            note = " (normal for bridged tokens, tokenized stocks and staking tokens, where the issuer mints them)"
        lines.append("\u2022 RugCheck notes on %s: %s%s." % (sym, "; ".join(risks[:4]), note))
    sn = stable_note(info)
    if sn == "price unknown":
        lines.append("\u2022 %s looks like a stablecoin, but its price could not be read. /peg checks stablecoins."
                     % sym)
    elif sn is not None:
        off = abs(sn - 1.0)
        lines.append("\u2022 %s price: $%.4f, %s $1.%s" % (
            sym, sn, "close to" if off <= 0.02 else "away from",
            "" if off <= 0.02 else " It is not holding its $1 peg." if sn < 0.9 or sn > 1.1 else ""))
        if sn < 0.9 or sn > 1.1:
            lines.append("\u2022 /peg checks stablecoins.")
    if info.get("stock"):
        lines.append("\u2022 %s is a tokenized stock. /stock checks tokenized stocks." % sym)
    if info.get("lst"):
        lines.append("\u2022 %s is a liquid staking token. /lst checks staking tokens." % sym)
    lines.append("\u2022 Paired-token rating: %s." % {"major": "large and verified (caution, not danger)",
                                                     "risky": "small or unverified (risky)",
                                                     "unknown": "could not rate"}.get(kind, kind))
    return lines


def render_report(rep, demo=False):
    title = ICON + " Paired-With Check"
    if demo:
        title += " \u2014 DEMO (made-up data)"
    main = rep.get("main") or {}
    coin = rep.get("symbol") or rep.get("name") or short_addr(rep.get("mint"))
    lines = [title, "", "Coin: %s (%s)" % (clean_text(coin, 16), short_addr(rep.get("mint"))), ""]
    lines += verdict_lines(rep)
    lines += ["", "Details:"]
    if main:
        share = main.get("share")
        lines.append("\u2022 Main pool: %s %s, paired with %s%s. Liquidity %s%s." % (
            short_addr(main.get("address")), main.get("dex") or "", main.get("quote_symbol") or "?",
            "" if main.get("quote_mint") in KNOWN_QUOTES or not main.get("quote_mint")
            else " (%s)" % short_addr(main.get("quote_mint")),
            ("unknown" if main.get("liq_usd") is None else "about " + _usd(main.get("liq_usd"))),
            (", %s of this coin's liquidity" % _pct(share)) if share is not None else ""))
        lines.append("\u2022 Pools where this coin is the main token: %d. Total liquidity %s." % (
            rep.get("pool_count") or 0,
            "unknown" if rep.get("total_liq") is None else "about " + _usd(rep.get("total_liq"))))
        if rep.get("normal_share") is not None and main.get("kind") != "normal":
            lines.append("\u2022 Share of liquidity in pools paired with SOL, USDC or USDT: %s." % _pct(
                rep["normal_share"]))
        if main.get("kind") != "normal" and main.get("quote_mint"):
            lines += _quote_lines(main.get("quote_symbol") or "?", main["quote_mint"], main.get("quote_info"),
                                  main.get("kind"))
    route = rep.get("route")
    if route and route.get("hops"):
        steps = []
        coin_sym = clean_text(rep.get("symbol") or "coin", 16)
        steps.append(coin_sym)
        mids = route.get("mid_symbols") or []
        for i, h in enumerate(route["hops"]):
            out = "SOL" if h.get("out") == "So11111111111111111111111111111111111111112" else (
                mids[i] if i < len(mids) else short_addr(h.get("out")))
            steps.append("%s (%s)" % (out, h.get("label")))
        lines.append("\u2022 Sell route on Jupiter (about $20 test sell): " + " \u2192 ".join(steps)
                     + ("" if route.get("ends_sol") else " (did not reach SOL)"))
    elif main and not demo:
        lines.append("\u2022 Sell route on Jupiter: no route found right now.")
    sides = rep.get("sides") or []
    odd = [e for e in sides if not e.get("normal")]
    shown = [e for e in odd if e.get("share") is not None and e.get("share") > 0.10]
    normal_sides = [e for e in sides if e.get("normal") and e.get("share") is not None and e.get("share") > 0.10]
    if shown:
        lines.append("\u2022 Side pools paired with other tokens (over 10% of liquidity):")
        for e in shown[:5]:
            lines.append("   \u2013 %s: %d pool%s, about %s (%s of liquidity), rated %s" % (
                e.get("quote_symbol") or "?", e.get("pools") or 0, "" if e.get("pools") == 1 else "s",
                _usd(e.get("liq_usd")), _pct(e.get("share")),
                {"normal": "normal", "major": "large verified token", "risky": "small or unverified",
                 "unknown": "not checked"}.get(e.get("kind"), e.get("kind"))))
            if e.get("kind") in ("risky", "major") and not e.get("normal") and main.get("kind") == "normal":
                qi = e.get("quote_info")
                if qi and qi.get("stock"):
                    lines.append("     %s is a tokenized stock. /stock checks tokenized stocks." % e["quote_symbol"])
                sn = stable_note(qi) if qi else None
                if isinstance(sn, float):
                    lines.append("     %s price: $%.4f%s" % (e["quote_symbol"], sn,
                                                            "" if abs(sn - 1) <= 0.02 else " (not holding $1)"))
    for e in normal_sides:
        lines.append("\u2022 Side pools paired with %s: %d pool%s, about %s (%s of liquidity)." % (
            e.get("quote_symbol") or "?", e.get("pools") or 0, "" if e.get("pools") == 1 else "s",
            _usd(e.get("liq_usd")), _pct(e.get("share"))))
    small = [e for e in odd if e not in shown]
    if small:
        lines.append("\u2022 %d other paired token%s in tiny side pools (10%% or less of liquidity) not listed." % (
            len(small), "" if len(small) == 1 else "s"))
    if rep.get("quote_side_pools"):
        lines.append("\u2022 Left out: %d pool%s where this coin is only the paired token for another coin "
                     "(/paircheck covers those)." % (rep["quote_side_pools"],
                                                     "" if rep["quote_side_pools"] == 1 else "s"))
    if rep.get("pasted_pair"):
        if rep.get("pasted_quote_side"):
            lines.append("\u2022 You pasted a pool where this coin is only the paired token; checked this coin's "
                         "own pools instead.")
        else:
            lines.append("\u2022 You pasted a pool address; checked its coin %s." % short_addr(rep.get("mint")))
    if rep.get("ticker"):
        lines.append("\u2022 Ticker $%s matched this coin on Jupiter." % clean_text(rep["ticker"], 15))
    src = rep.get("sources") or {}
    missing = [n for k, n in (("dexscreener", "DexScreener"), ("rugcheck", "RugCheck"), ("jupiter", "Jupiter"),
                              ("geckoterminal", "GeckoTerminal")) if k in src and not src.get(k)]
    if missing and not demo:
        lines.append("\u2022 Data sources that did not answer: %s." % ", ".join(missing))
    lines += ["", LIMITS, "", SAFE, "", NFA]
    return "\n".join(lines)
