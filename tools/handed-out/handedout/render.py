"""Plain-English Telegram rendering for Handed-Out Supply Check.

Plain-English verdict first (clear for a 13-year-old), technical evidence below. Label-safe: no @ mentions and
no clickable links. Addresses are truncated. Information only: never a buy or sell signal."""
from datetime import datetime, timedelta, timezone

from .demos import DEMO_BLURB, DEMO_ORDER
from .scan import clean_text, short_addr_fallback

ICON = "\U0001F392"
NFA = "NFA. Read-only check of public data. Not financial advice, and not a buy or sell signal."
SAFE = ("Read-only: it only looks at public blockchain history. No wallet connect, nothing is signed, and it never "
        "asks for keys or your wallet.")
LIMITS = ("How to read it: \"handed out\" means coins were sent to a wallet, not bought by it. Airdrops and reward "
          "payouts are also \"sent, not bought\", so a hand-out is only called \"from the creator\" when the sender is "
          "the creator, the creator's fee account, or a wallet the creator funded. Pools, liquidity vaults, lockers "
          "and burn addresses are left out. Exchange wallets hold coins for many users, so they are labelled and "
          "never counted as side bags. Wallets that bought in the same launch block are buys, not hand-outs "
          "(/bundle looks at those). Busy wallets with very long histories are marked \"history too long\".")
PT = timezone(timedelta(hours=-7))


def short_addr(value):
    return short_addr_fallback(value)


def _pct(v):
    if v is None:
        return "?"
    if 0 < v < 0.1:
        return "under 0.1%"
    return "%.1f%%" % v


def _when(ts):
    if not ts:
        return ""
    try:
        return datetime.fromtimestamp(ts, PT).strftime("%b %d %Y %I:%M %p PT")
    except (OverflowError, OSError, ValueError):
        return ""


def usage():
    return "\n".join([
        ICON + " Handed-Out Supply Check: did the big holders buy their coins, or did the creator hand them out?",
        "",
        "\"The dev holds 0%\" can look safe while the team sent supply to other wallets it controls. "
        "Paste a coin's contract address and this check looks at how each big holder first got the coin.",
        "",
        "How to use:",
        "\u2022 /handedout <token mint / contract address>",
        "\u2022 A pool address, a $TICKER, or a DexScreener, Solscan or Pump.fun link works too",
        "\u2022 Try a demo: /handedout demo all-bought | demo some-handed | demo dev-side-bags | "
        "demo fee-account-sender | demo history-too-long",
        "",
        "Alias: /devside. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Handed-Out Supply Check demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /handedout demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "Handed-Out Supply Check never needs it. Do not paste your seed phrase or private key anywhere, "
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


def _plural(n, one, many):
    return "%d %s" % (n, one if n == 1 else many)


LINK_WORDS = {
    "creator": "sent by the creator",
    "fee": "sent by the creator's fee account",
    "linked": "sent by a wallet linked to the creator",
    "other": "sent by another wallet, not bought",
}


def verdict_lines(rep):
    v = rep.get("verdict")
    dev = rep.get("dev_linked") or []
    oth = rep.get("other_handed") or []
    cpct = rep.get("creator_pct")
    if v == "all_bought":
        return ["\U0001F7E2 BIG HOLDERS BOUGHT THEIR COINS.",
                "The big holders paid for their coins. No sign the creator handed supply to side wallets."]
    if v == "dev_side_bags":
        fee_only = all(h.get("link") == "fee" for h in dev)
        who = "the creator's fee account" if fee_only else "the creator (or a wallet the creator funded)"
        return ["\U0001F534 CREATOR HANDED SUPPLY TO SIDE WALLETS.",
                "Wallets that got coins from %s now hold %s of the supply, while the creator wallet itself shows %s."
                % (who, _pct(rep.get("dev_linked_pct")), _pct(cpct))]
    if v == "some_handed":
        n = len(dev) + len(oth)
        pct = (rep.get("dev_linked_pct") or 0.0) + (rep.get("other_handed_pct") or 0.0)
        if dev:
            extra = (" %s also got coins sent from other wallets." % _plural(len(oth), "more big holder",
                                                                             "more big holders")) if oth else ""
            return ["\U0001F7E1 SOME COINS WERE HANDED OUT.",
                    "%s got coins from the creator or a linked wallet, not by buying. Together they hold %s.%s"
                    % (_plural(len(dev), "big holder", "big holders"), _pct(rep.get("dev_linked_pct")), extra)]
        return ["\U0001F7E1 SOME COINS WERE HANDED OUT.",
                "%s got coins sent to them, not bought. Together they hold %s. The senders do not link to the "
                "creator." % (_plural(n, "big holder", "big holders"), _pct(pct))]
    if v == "creator_unknown":
        return ["\u26AA CREATOR UNKNOWN.",
                "I couldn't find the creator wallet for this coin. The big holders I could check paid for their "
                "coins, but I can't compare them with the creator."]
    return ["\u26AA COULD NOT CHECK.",
            "I couldn't read enough of the big holders' history to say whether their coins were bought or handed "
            "out. Please try again later."]


def _holder_line(h):
    who = short_addr(h.get("owner"))
    tags = []
    if h.get("is_creator"):
        tags.append("creator wallet")
    elif h.get("status") != "ok":
        tags.append({"too_long": "history too long", "timeout": "ran out of time", "unreadable": "history unreadable",
                     "no_history": "no history found", "unclear": "first arrival unclear",
                     "creator": "creator wallet"}.get(h.get("status"), "not checked"))
    elif h.get("link"):
        tags.append(LINK_WORDS.get(h["link"], h["link"]))
        if h.get("link_via"):
            tags.append(h["link_via"])
    elif h.get("how") == "bought":
        tags.append("bought")
    else:
        tags.append(h.get("how") or "checked")
    if h.get("exchange"):
        tags.append("exchange wallet: %s, not counted" % ((h.get("label") or {}).get("name") or "exchange"))
    if h.get("later_partial"):
        tags.append("later history only partly read")
    return "   - %s %s: %s" % (who, _pct(h.get("pct")), "; ".join(tags))


def render_report(rep, demo=False):
    title = ICON + " Handed-Out Supply Check"
    if demo:
        title += " (DEMO, made-up data)"
    nm = rep.get("name") or "Unknown coin"
    sym = rep.get("symbol")
    head = "%s%s \u00b7 %s" % (clean_text(nm, 40), (" ($%s)" % clean_text(sym, 16)) if sym else "",
                               short_addr(rep.get("mint")))
    lines = [title, head, ""]
    lines += verdict_lines(rep)
    lines += ["", "Details:"]
    creators = rep.get("creators") or []
    fees = rep.get("fee_accounts") or []
    srcs = rep.get("creator_sources") or {}
    if creators:
        for c in creators[:3]:
            lines.append("\u2022 Creator wallet: %s (named by %s)" % (short_addr(c), ", ".join(srcs.get(c) or []) or "?"))
    else:
        lines.append("\u2022 Creator wallet: not found")
    for f in fees[:3]:
        lines.append("\u2022 Creator fee-sharing account: %s (named by %s; not the dev, followed only as a linked "
                     "sender)" % (short_addr(f), ", ".join(srcs.get(f) or []) or "?"))
    lines.append("\u2022 Creator wallet's own share now: %s" % _pct(rep.get("creator_pct")))
    lines.append("\u2022 Checked %d of %d big holders (pools, vaults, lockers and burns left out)." % (
        rep.get("n_checked") or 0, rep.get("n_listed") or 0))
    if rep.get("n_real", 0) > (rep.get("n_listed") or 0):
        lines.append("\u2022 Only the %d biggest real holders were checked." % (rep.get("n_listed") or 0))
    holders = rep.get("holders") or []
    if holders:
        lines.append("\u2022 Big holders:")
        order = sorted(holders, key=lambda h: (not h.get("is_creator"), -(h.get("pct") or 0)))
        for h in order[:17]:
            lines.append(_holder_line(h))
    dev = rep.get("dev_linked") or []
    oth = rep.get("other_handed") or []
    if dev:
        lines.append("\u2022 From the creator or a linked wallet: %s across %s." % (
            _pct(rep.get("dev_linked_pct")), _plural(len(dev), "holder", "holders")))
    if oth:
        lines.append("\u2022 Sent by other wallets (not linked to the creator): %s across %s." % (
            _pct(rep.get("other_handed_pct")), _plural(len(oth), "holder", "holders")))
    ex = rep.get("exchange_handed") or []
    if ex:
        lines.append("\u2022 Exchange wallets that got coins sent: %d (not counted as side bags)." % len(ex))
    if rep.get("n_too_long"):
        lines.append("\u2022 History too long for %d holder(s): their first transaction was not reached in 2,000 "
                     "transactions." % rep["n_too_long"])
    cs = rep.get("creator_scan") or {}
    if cs:
        lines.append("\u2022 Creator token history: read %d transaction(s)%s; %d receiver(s) of creator transfers." % (
            cs.get("txs_read") or 0, "" if cs.get("complete", True) else " (partial)", rep.get("creator_receivers") or 0))
    skipped = rep.get("skipped") or []
    if skipped:
        names = []
        for s in skipped[:6]:
            names.append("%s %s (%s)" % (short_addr(s.get("owner") or s.get("token_account")), _pct(s.get("pct")),
                                         clean_text(s.get("skip") or "", 50)))
        lines.append("\u2022 Left out: " + "; ".join(names))
        if any("locker" in str(s.get("skip") or "").lower() for s in skipped):
            lines.append("\u2022 Locked team tokens are not side bags. Use /unlockwatch to see unlocks.")
    if rep.get("ticker"):
        lines.append("\u2022 Ticker $%s matched this coin on Jupiter." % clean_text(rep["ticker"], 15))
    if rep.get("pasted_pair"):
        lines.append("\u2022 You pasted a pool address; checked its coin %s." % short_addr(rep.get("mint")))
    times = [h.get("time") for h in holders if h.get("time")]
    if times:
        lines.append("\u2022 Earliest first arrival seen: %s" % _when(min(times)))
    src = rep.get("sources") or {}
    missing = [n for k, n in (("rugcheck", "RugCheck"), ("jupiter", "Jupiter"), ("geckoterminal", "GeckoTerminal"),
                              ("dexscreener", "DexScreener")) if k in src and not src.get(k)]
    if missing and not demo:
        lines.append("\u2022 Data sources that did not answer: %s." % ", ".join(missing))
    lines += ["", LIMITS, "", SAFE, "", NFA]
    return "\n".join(lines)
