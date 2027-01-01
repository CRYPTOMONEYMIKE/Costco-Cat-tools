"""Plain-English Telegram rendering for Pool Cash Check.

Plain-English verdict first (clear for a 13-year-old), technical evidence below. Label-safe: no @ mentions and
no clickable links. Addresses are truncated. Information only: never a buy or sell signal."""

from .demos import DEMO_BLURB, DEMO_ORDER
from .scan import clean_text, short_addr_fallback

ICON = "\U0001F4B5"
NFA = "NFA. Read-only check of public data. Not financial advice, and not a buy or sell signal."
SAFE = ("Read-only: it only looks at public pool data. No wallet connect, nothing is signed, and it never asks "
        "for keys or your wallet.")
LIMITS = ("How to read it: a chart's liquidity number usually counts both sides of the pool, the coin itself plus "
          "the money. The real cash is the SOL, USDC or other paired token sitting in the pool, because that is what "
          "sellers get paid in. In a normal pool the cash is about half of the liquidity number. Sites often disagree "
          "on liquidity, so this check trusts the pool's on-chain vault balances over any site. Cash in the pool can "
          "be pulled or sold into at any time, so it is a snapshot, not a promise.")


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
    if v >= 0.01:
        return "$%.2f" % v
    if v == 0:
        return "$0"
    return "under $0.01"


def _amt(v):
    if v is None:
        return "?"
    if v >= 1_000_000:
        return "%.2fM" % (v / 1_000_000)
    if v >= 1000:
        return "{:,.0f}".format(v)
    if v >= 1:
        return "%.2f" % v
    return "%.4g" % v


def _pct(v):
    return "?" if v is None else "%.0f%%" % (v * 100)


def usage():
    return "\n".join([
        ICON + " Pool Cash Check: how much real cash is inside this coin's pool?",
        "",
        "Paste a coin's contract address, a pool address, a $TICKER, or a DexScreener / Solscan / Pump.fun link. "
        "It reads the pool's vaults and shows the real SOL, USDC or other paired token inside, compared with the "
        "liquidity number on the charts.",
        "",
        "How to use:",
        "\u2022 /poolcash <token mint / contract address>",
        "\u2022 A pool address, a $TICKER, or a DexScreener, Solscan or Pump.fun link works too",
        "\u2022 Try a demo: /poolcash demo healthy | demo thin | demo drained | demo site-mismatch | demo curve | "
        "demo quote-other",
        "",
        "Alias: /cashinside. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Pool Cash Check demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /poolcash demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "Pool Cash Check never needs it. Do not paste your seed phrase or private key anywhere, "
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


def _cash_name(main):
    sym = main.get("quote_symbol")
    if main.get("quote_mint") == "So11111111111111111111111111111111111111112" or sym == "SOL":
        return "SOL"
    return sym or "paired token"


def _liq_phrase(rep):
    liq = rep.get("ds_main_liq")
    if liq is None:
        liq = (rep.get("main") or {}).get("liq_usd")
    if liq is None:
        return ""
    return " The %s liquidity number counts the coins too." % _usd(liq)


def verdict_lines(rep):
    v = rep.get("verdict")
    main = rep.get("main") or {}
    cash = _cash_name(main)
    q = main.get("quote_usd")
    if v == "curve":
        extra = ""
        if main.get("quote_usd") is not None and (main.get("quote_amount") or 0) > 0:
            extra = " The curve account holds about %s SOL (%s) right now." % (_amt(main.get("quote_amount")),
                                                                              _usd(q))
        return ["\u26AA STILL ON THE BONDING CURVE. This coin has not moved to a normal trading pool yet, so there "
                "is no pool vault to read.%s Use /gradcheck to see how far along the curve it is." % extra]
    if v == "could_not_check":
        if not main:
            return ["\u26AA COULD NOT CHECK. I could not find a trading pool for this coin. This is not an "
                    "all-clear. Try again in a minute."]
        return ["\u26AA COULD NOT CHECK. The pool's vaults could not be read right now. This is not an all-clear. "
                "Try again in a minute."]
    if v == "no_cash":
        amt = _usd(q)
        amt = amt if amt.startswith("under") else "about " + amt
        return ["\U0001F534 ALMOST NO CASH. The pool holds only %s of real %s. Selling could return very "
                "little." % (amt, cash)]
    if v == "thin":
        if rep.get("thin_reason") == "site" and rep.get("site_off"):
            names = ", ".join(sorted({s[0].split(" (")[0] for s in rep["site_off"]}))
            return ["\U0001F7E1 LIQUIDITY NUMBERS DON'T MATCH. About %s of real %s sits in this pool, but the "
                    "liquidity number on %s is far off from what the pool vaults actually hold.%s"
                    % (_usd(q), cash, names, _liq_phrase(rep))]
        share = rep.get("cash_share")
        extra = ""
        if share is not None and share < 0.30 and not main.get("concentrated"):
            extra = " Only %s of what is in the pool is cash; the rest is the coin itself." % _pct(share)
        return ["\U0001F7E1 THIN CASH. Only about %s of real %s is in the pool. Bigger sells will move the price "
                "a lot.%s" % (_usd(q), cash, extra)]
    return ["\U0001F7E2 REAL CASH IN THE POOL. About %s of real %s sits in this pool.%s" % (
        _usd(q), cash, _liq_phrase(rep))]


def render_report(rep, demo=False):
    title = ICON + " Pool Cash Check"
    if demo:
        title += " \u2014 DEMO (made-up data)"
    main = rep.get("main") or {}
    lines = [title, "%s ($%s) \u00b7 %s" % (rep.get("name") or "?", rep.get("symbol") or "?",
                                           short_addr(rep.get("mint"))), ""]
    lines += verdict_lines(rep)
    lines += ["", "Details:"]
    if main:
        lines.append("\u2022 Main pool: %s %s%s" % (short_addr(main.get("address")), main.get("dex") or "?",
                                                  " (from %s)" % main["source"] if main.get("source") else ""))
    cash = _cash_name(main)
    if main.get("read") and not main.get("curve"):
        lines.append("\u2022 Cash side (vault): %s %s \u2248 %s" % (_amt(main.get("quote_amount")), cash,
                                                                   _usd(main.get("quote_usd"))))
        lines.append("\u2022 Coin side (vault): %s %s \u2248 %s" % (
            _amt(main.get("coin_amount")), rep.get("symbol") or "coins", _usd(main.get("coin_usd"))))
        if rep.get("vault_total_usd") is not None:
            lines.append("\u2022 Vault total (both sides): about %s" % _usd(rep["vault_total_usd"]))
        if rep.get("cash_share") is not None:
            lines.append("\u2022 Cash share of the pool: %s" % _pct(rep["cash_share"]))
        how = {"pool-owned": "token accounts owned by the pool", "rugcheck": "vaults listed by RugCheck"}
        if main.get("how") in how:
            lines.append("\u2022 Vaults read from: %s" % how[main["how"]])
    if main.get("curve") and main.get("quote_amount") is not None:
        lines.append("\u2022 Bonding curve SOL (above rent): %s SOL \u2248 %s" % (_amt(main.get("quote_amount")),
                                                                                 _usd(main.get("quote_usd"))))
    if main.get("concentrated"):
        lines.append("\u2022 Concentrated pool (%s): not all of this cash is near the current price, so a sale "
                     "may get less than the vault total suggests." % (main.get("dex") or "CLMM/DLMM"))
    if main.get("quote_mint") and cash not in ("SOL", "USDC", "USDT") and not main.get("curve"):
        lines.append("\u2022 This pool is paired with %s, not SOL or USDC. Selling pays out %s, which a swap "
                     "then routes on to SOL." % (cash, cash))
    shown = [("DexScreener main pool", rep.get("ds_main_liq")), ("DexScreener all pools", rep.get("ds_all_liq")),
             ("RugCheck total", rep.get("rc_liq")), ("Jupiter", rep.get("jup_liq"))]
    txt = ["%s %s" % (n, _usd(v)) for n, v in shown if v is not None]
    if txt:
        lines.append("\u2022 Liquidity shown by sites: " + " \u00b7 ".join(txt))
    for name, val, ref, direction in rep.get("site_off") or []:
        lines.append("\u2022 %s says %s, but the vaults hold about %s. That site's number looks %s." % (
            name, _usd(val), _usd(ref), "too high" if direction == "high" else "too low"))
    if rep.get("pool_count", 0) > 1 and rep.get("all_quote_usd") is not None:
        unread = sum(1 for s in rep.get("side") or [] if s.get("quote_usd") is None)
        note = " (%d side pool%s could not be read)" % (unread, "" if unread == 1 else "s") if unread else ""
        if rep.get("all_pools_read"):
            lines.append("\u2022 Cash across all %d pools: about %s" % (rep["pool_count"], _usd(rep["all_quote_usd"])))
        else:
            read_n = 1 + sum(1 for x in rep.get("side") or [] if x.get("quote_usd") is not None)
            lines.append("\u2022 Cash in the %d biggest of %d pools: about %s%s" % (read_n, rep["pool_count"],
                                                                            _usd(rep["all_quote_usd"]), note))
            lines.append("\u2022 Site totals (all pools) are only flagged here if they are far lower than the main "
                         "pool's vaults alone, because only the biggest pools' vaults were read.")
    if rep.get("cash_vs_mcap") is not None and rep.get("mcap"):
        lines.append("\u2022 Market cap: about %s. The cash in the main pool is %s of the market cap." % (
            _usd(rep["mcap"]), ("about " + _pct(rep["cash_vs_mcap"])) if rep["cash_vs_mcap"] >= 0.01 else "less than 1%"))
    if rep.get("sol_price"):
        lines.append("\u2022 SOL price used: %s" % _usd(rep["sol_price"]))
    if rep.get("ticker"):
        lines.append("\u2022 Ticker $%s matched this coin on Jupiter." % clean_text(rep["ticker"], 15))
    if rep.get("fallback_from"):
        lines.append("• The biggest pool (%s) could not be read, so the next biggest pool is shown." % short_addr(
            rep["fallback_from"]))
    if rep.get("pasted_pair"):
        lines.append("\u2022 You pasted a pool address; checked its coin %s." % short_addr(rep.get("mint")))
    src = rep.get("sources") or {}
    missing = [n for k, n in (("dexscreener", "DexScreener"), ("rugcheck", "RugCheck"), ("jupiter", "Jupiter"),
                              ("geckoterminal", "GeckoTerminal")) if k in src and not src.get(k)]
    if missing and not demo:
        lines.append("\u2022 Data sources that did not answer: %s." % ", ".join(missing))
    lines += ["", LIMITS, "", SAFE, "", NFA]
    return "\n".join(lines)
