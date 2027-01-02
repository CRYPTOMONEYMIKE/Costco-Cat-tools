"""Plain-English Telegram rendering for Dev Cash-Out Trace.

Plain-English verdict first (clear for a 13-year-old), technical evidence below. Label-safe: no @ mentions and
no clickable links. Addresses are truncated. Information only: never a buy or sell signal."""
import time

from .demos import DEMO_BLURB, DEMO_ORDER

ICON = "\U0001F575\uFE0F"
NFA = "NFA. Read-only check of public data. Not financial advice, and not a buy or sell signal."
SAFE = ("Read-only: it only looks at public blockchain data. No wallet connect, nothing is signed, "
        "and it never asks for keys or your wallet.")
LIMITS = ("How to read it: this follows the coin's original creator wallet. It counts a sale only when the "
          "creator's coins went down and they got paid (SOL, wrapped SOL, USDC or USDT). Coins moved to another "
          "wallet are \"moved, not sold\". Creator fees and other incoming SOL are not counted as sales. "
          "The creator can also sell from a different wallet, and exchange labels are best-effort. On community "
          "takeover (CTO) coins, this reports the original creator only. History reads are limited, so very busy "
          "wallets may be only partly checked.")


def short_addr(value):
    value = str(value or "")
    if len(value) < 12:
        return value or "unknown"
    return "%s\u2026%s" % (value[:4], value[-4:])


def sol(v):
    if v is None:
        return "?"
    if abs(v) >= 100:
        return "{:,.0f} SOL".format(v)
    if abs(v) >= 1:
        return "%.2f SOL" % v
    return "%.3f SOL" % v


def amt(v):
    if v is None:
        return "?"
    a = abs(v)
    if a >= 1_000_000_000:
        return "%.2fB" % (v / 1_000_000_000)
    if a >= 1_000_000:
        return "%.2fM" % (v / 1_000_000)
    if a >= 1_000:
        return "%.1fK" % (v / 1_000)
    if a >= 1:
        return "%.0f" % v
    return "%.2f" % v


def pct(x):
    if x is None:
        return "?"
    return "%.0f%%" % (100.0 * x)


def _when(ts):
    try:
        return time.strftime("%b %d %H:%M UTC", time.gmtime(float(ts)))
    except (TypeError, ValueError, OverflowError):
        return "?"


def usage():
    return "\n".join([
        ICON + " Dev Cash-Out Trace: did the creator sell, and where did the SOL go?",
        "",
        "Paste a coin's contract address, a pool address, a $TICKER, or a DexScreener / Solscan / Pump.fun link. "
        "It checks whether the creator sold, how much SOL they took, and whether that SOL went to an exchange, "
        "a fresh wallet, or is still there.",
        "",
        "How to use:",
        "\u2022 /devcashout <token mint / contract address>",
        "\u2022 A pool address, a $TICKER, or a DexScreener, Solscan or Pump.fun link works too",
        "\u2022 Try a demo: /devcashout demo holding | demo partial | demo cashed-exchange | "
        "demo transferred-not-sold | demo unknown-creator",
        "",
        "Alias: /devcash. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Dev Cash-Out Trace demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /devcashout demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "Dev Cash-Out Trace never needs it. Do not paste your seed phrase or private key anywhere, "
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
              "pool_unresolved": "a pool whose coin I could not find", "quote": "SOL or a stablecoin, not a meme coin"}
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
            lines.append("\u2022 %s (%s)" % (short_addr(mint), str(sym).replace("@", "")[:16]))
        return "\n".join(lines) + "\n\n" + NFA
    if kind == "lookup_failed":
        return ICON + " The ticker lookup did not answer. Send the contract address instead.\n\n" + NFA
    return ICON + " I couldn't find a coin with the ticker $%s. Send the contract address instead.\n\n" % t + NFA


def _proceeds_text(a):
    bits = []
    if a.get("proceeds_sol"):
        bits.append("about " + sol(a["proceeds_sol"]))
    if a.get("proceeds_stable"):
        bits.append("about {:,.0f} USDC/USDT".format(a["proceeds_stable"]))
    if not bits and a.get("unseen_proceeds"):
        return "an amount I could not see"
    return " and ".join(bits) if bits else "an unknown amount"


def _where_text(flow):
    if not flow or flow.get("failed"):
        return ""
    ds = flow.get("destinations") or []
    if not ds:
        b = flow.get("balance_sol")
        if b is not None:
            return " I saw no big SOL transfers out of the creator wallet afterwards (it holds %s now)." % sol(b)
        return " I saw no big SOL transfers out of the creator wallet afterwards."
    top = ds[0]
    moved = flow.get("moved_share")
    if moved is not None and moved > 1.0:
        return " Afterwards the creator sent %s out of the wallet (more than the sale money, so some of it came " \
               "from elsewhere), mostly to %s %s." % (sol(flow.get("out_sol")), top.get("label"),
                                                     short_addr(top.get("address")))
    lead = " Afterwards the creator sent %s out" % sol(flow.get("out_sol"))
    if moved is not None and moved >= 0.5:
        lead = " Afterwards most of that money left the creator wallet: %s sent out" % sol(flow.get("out_sol"))
    return lead + ", mostly to %s %s." % (top.get("label"), short_addr(top.get("address")))


def verdict_lines(rep):
    v = rep.get("verdict")
    a = rep.get("analysis") or {}
    flow = rep.get("flow")
    if v == "unknown_creator":
        return ["\u26AA CREATOR UNKNOWN. I couldn't find who created this coin. Older coins often don't have a "
                "creator recorded. This is not an all-clear."]
    if v == "no_history":
        return ["\u26AA COULD NOT CHECK. I couldn't read enough of the creator's history for this coin. "
                "This is not an all-clear. Please try again in a minute."]
    if v == "never_held":
        extra = ""
        if a.get("incoming_sol"):
            extra = " The creator wallet did receive about %s that was not from selling (for example creator " \
                    "fees)." % sol(a["incoming_sol"])
        return ["\U0001F7E2 DEV HASN'T CASHED OUT. The creator never held or sold this coin in the history I "
                "checked." + extra]
    if v == "holding":
        if a.get("sells"):
            line = ("\U0001F7E2 DEV HASN'T CASHED OUT. The creator sold only a tiny part (%s of their coins) and "
                    "still holds %s." % (pct(a.get("sold_share")), amt(a.get("balance"))))
        elif a.get("moves") and (a.get("held_share") or 0) >= 0.5:
            line = ("\U0001F7E2 DEV HASN'T CASHED OUT. The creator did not sell. They moved %s coins to another "
                    "wallet but still hold most of their coins." % amt(a.get("moved_tokens")))
        elif a.get("moves"):
            line = ("\U0001F7E2 DEV HASN'T CASHED OUT. The creator did not sell this coin. They moved %s coins to "
                    "other wallets and now hold %s." % (amt(a.get("moved_tokens")), amt(a.get("balance"))))
        else:
            line = ("\U0001F7E2 DEV HASN'T CASHED OUT. The creator still holds their coins (%s) and I found no "
                    "sales." % amt(a.get("balance")))
        return [line]
    if v == "partial":
        return ["\U0001F7E1 DEV TOOK SOME PROFIT. The creator sold %s of the coins they had and took %s, and "
                "still holds %s coins.%s" % (pct(a.get("sold_share")), _proceeds_text(a), amt(a.get("balance")),
                                             _where_text(flow))]
    if v == "cashed_out":
        return ["\U0001F534 DEV CASHED OUT. The creator sold %s of the coins they had and took %s.%s" % (
            pct(a.get("sold_share")), _proceeds_text(a), _where_text(flow))]
    if v == "moved":
        hop = rep.get("hop") or {}
        line = ("\U0001F7E1 DEV MOVED COINS, NOT SOLD. The creator moved %s of their coins (%s) to another wallet "
                "instead of selling, so this is not a cash-out yet." % (pct(a.get("moved_share")),
                                                                        amt(a.get("moved_tokens"))))
        lines = [line]
        if hop:
            if hop.get("sold"):
                lines.append("One hop later: the wallet that got them (%s) later sold about %s coins for about %s."
                             % (short_addr(hop.get("address")), amt(hop.get("sold_tokens")),
                                sol(hop.get("proceeds_sol"))))
            elif hop.get("moved_on"):
                lines.append("One hop later: the wallet that got them (%s) moved coins on again."
                             % short_addr(hop.get("address")))
            else:
                lines.append("One hop later: I found no sale by the wallet that got them (%s) in the history I "
                             "checked." % short_addr(hop.get("address")))
        return lines
    return ["\u26AA COULD NOT CHECK. This is not an all-clear."]


KIND_TEXT = {"bought": "bought", "received": "received", "sold": "SOLD", "moved_out": "moved out (not sold)",
             "burned": "burned", "incoming_sol": "got SOL, not a sale (fees / refund)", "created": "created the coin",
             "other": "other", "failed": "failed"}


def _event_line(e):
    k = e.get("kind")
    bits = [_when(e.get("time")), KIND_TEXT.get(k, k)]
    if k in ("bought", "received", "sold", "moved_out", "burned"):
        bits.append("%s coins" % amt(abs(e.get("tokens") or 0.0)))
    if k == "sold":
        if e.get("sol"):
            bits.append("for " + sol(e["sol"]))
        if e.get("stable"):
            bits.append("for {:,.0f} USDC/USDT".format(e["stable"]))
        if e.get("proceeds_unseen"):
            bits.append("payment not visible in the creator's balances")
    if k == "bought" and e.get("paid_sol"):
        bits.append("paid " + sol(e["paid_sol"]))
    if k == "incoming_sol":
        bits.append(sol(e.get("sol")))
    if k == "moved_out" and e.get("recipients"):
        bits.append("to " + short_addr(e["recipients"][0]))
    if e.get("swap"):
        bits.append("via " + "/".join(e["swap"][:2]))
    return "   - " + "; ".join(bits)


def render_report(rep, demo=False):
    head = "%s Dev Cash-Out Trace: %s (%s)" % (ICON, rep.get("symbol") or "?", short_addr(rep.get("mint")))
    if demo:
        head += " (DEMO, made-up data)"
    lines = [head, ""]
    lines += verdict_lines(rep)
    v = rep.get("verdict")
    pick = rep.get("creator_pick") or {}
    lines += ["", "What was checked:"]
    if rep.get("creator"):
        src = ", ".join(pick.get("sources") or []) or "?"
        lines.append("\u2022 Creator wallet: %s (named by %s)" % (short_addr(rep["creator"]), src))
    if pick.get("vault"):
        lines.append("\u2022 RugCheck's creator field is a fee vault (%s), not the creator's own wallet, so it was "
                     "not traced." % short_addr(pick["vault"]))
    for o in pick.get("others") or []:
        lines.append("\u2022 Sources disagree on the creator: %s says %s. The wallet with more history for this "
                     "coin was traced." % (", ".join(o.get("sources") or []), short_addr(o.get("address"))))
    if v == "unknown_creator":
        lines += ["", LIMITS, "", SAFE, "", NFA]
        return "\n".join(lines)
    a = rep.get("analysis") or {}
    supply = rep.get("supply")
    if a:
        got = a.get("got") or 0.0
        share = (" (%s of supply)" % pct(got / supply)) if supply else ""
        lines.append("\u2022 Coins the creator got: %s%s" % (amt(got), share))
        lines.append("\u2022 Sold: %s coins in %d sale%s, for %s" % (
            amt(a.get("sold_tokens")), len(a.get("sells") or []), "" if len(a.get("sells") or []) == 1 else "s",
            _proceeds_text(a) if a.get("sells") else "nothing"))
        if a.get("spent_sol"):
            lines.append("\u2022 Spent buying this coin: about %s" % sol(a["spent_sol"]))
        if a.get("moved_tokens"):
            lines.append("\u2022 Moved to other wallets without selling: %s coins" % amt(a["moved_tokens"]))
        if a.get("burned_tokens"):
            lines.append("\u2022 Burned: %s coins" % amt(a["burned_tokens"]))
        lines.append("\u2022 Creator holds now: %s coins" % amt(a.get("balance")))
        if a.get("incoming_sol"):
            lines.append("\u2022 Other incoming SOL (not counted as sales, e.g. creator fees): about %s. "
                         "See /feetrail for creator fees." % sol(a["incoming_sol"]))
    if a.get("inferred") in ("sold", "moved"):
        lines.append("\u2022 History limit reached: coins that left the creator in transactions that were not read "
                     "are counted as %s, because that is how the creator was seen moving coins out."
                     % ("sold" if a["inferred"] == "sold" else "moved, not sold"))
    if rep.get("history_source") == "wallet":
        lines.append("\u2022 History read from the creator wallet itself (its token accounts showed no history): "
                     "%d transactions%s" % (rep.get("tx_checked") or 0,
                                            "" if rep.get("history_complete") else ", older ones not reached"))
    else:
        lines.append("\u2022 Creator token-account history: %d successful transactions read out of %d%s" % (
            rep.get("tx_checked") or 0, rep.get("tx_total_ok") or 0,
            "" if rep.get("history_complete") else " (history limit reached, so older or middle ones may be missed)"))
    evs = [e for e in rep.get("events") or [] if e.get("kind") not in ("other", "failed")]
    if evs:
        show = evs if len(evs) <= 10 else evs[:5] + evs[-5:]
        lines.append("\u2022 Creator transactions:")
        for i, e in enumerate(show):
            if len(evs) > 10 and i == 5:
                lines.append("   - \u2026 %d in between not listed \u2026" % (len(evs) - 10))
            lines.append(_event_line(e))
    flow = rep.get("flow")
    if flow and not flow.get("failed"):
        lines.append("\u2022 SOL leaving the creator wallet after the first sale: %d later transactions checked, "
                     "%s sent out%s" % (flow.get("checked") or 0, sol(flow.get("out_sol")),
                                        "" if flow.get("complete") else " (partial check)"))
        for d in flow.get("destinations") or []:
            lines.append("   - %s to %s (%s, %d transfer%s)" % (
                sol(d.get("sol")), short_addr(d.get("address")), d.get("label"), d.get("n") or 0,
                "" if d.get("n") == 1 else "s"))
        if flow.get("more_destinations"):
            lines.append("   - %d more smaller destinations not listed" % flow["more_destinations"])
        if flow.get("balance_sol") is not None:
            lines.append("\u2022 Creator wallet SOL balance now: %s" % sol(flow["balance_sol"]))
    pr = rep.get("price")
    if pr:
        lines.append("\u2022 Price when the biggest sale happened: %s (about %s of the highest price before it)%s" % (
            pr.get("label"), pct(pr.get("ratio")),
            (", and later fell about %s" % pct(pr["drop_after"])) if pr.get("drop_after") and pr["drop_after"] > 0.1
            else ""))
    if rep.get("ticker"):
        lines.append("\u2022 Ticker $%s matched this coin on Jupiter." % str(rep["ticker"]).replace("@", "")[:15])
    src = rep.get("sources") or {}
    missing = [n for k, n in (("rugcheck", "RugCheck"), ("jupiter", "Jupiter"), ("geckoterminal", "GeckoTerminal"))
               if not src.get(k)]
    if missing and not demo:
        lines.append("\u2022 Data sources that did not answer: %s." % ", ".join(missing))
    lines += ["", LIMITS, "", SAFE, "", NFA]
    return "\n".join(lines)
