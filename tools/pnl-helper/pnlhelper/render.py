"""Plain-English Telegram rendering + CSV export for the Year-End PnL Helper.

Label-safe: no @ mentions and no clickable links. Token symbols are cleaned to letters/digits."""
import csv
import io

from . import ledger
from .demos import DEMO_BLURB, DEMO_ORDER

NFA = "NFA. Estimate only, not tax advice. Not financial advice."
ICON = "\U0001F4CA"
SAFE = ("Read-only: it only looks at public on-chain data. No wallet connect, nothing is signed, "
        "and it never asks for keys or your wallet.")
TAX_NOTE = ("What is estimated: swaps, SOL spent/received, fees and FIFO cost basis, all read from public transactions. "
            "USD uses today's SOL price, not the price on each trade day. What needs a tax pro: your real tax result, "
            "CAD conversion on each trade date, transfers between your own wallets, staking/airdrop income, NFTs, "
            "and anything on other chains or exchanges.")


def short_addr(value):
    value = str(value or "")
    if len(value) < 12:
        return value
    return "%s\u2026%s" % (value[:4], value[-4:])


def sym(rep, mint):
    s = (rep.get("symbols") or {}).get(mint)
    return "$" + s if s else short_addr(mint)


def _amt(v):
    a = abs(float(v or 0))
    if a == 0:
        return "0"
    if a < 0.001:
        return "%.6f" % a
    return "%.4f" % a


def sol(v, signed=False):
    v = float(v or 0)
    if signed:
        return "%s%s SOL" % ("+" if v > 0 else ("-" if v < 0 else ""), _amt(v))
    return "%s SOL" % _amt(v)


def usd(v, price, signed=False):
    if not price:
        return ""
    v = float(v or 0) * price
    if signed:
        return " (~%s$%s)" % ("+" if v > 0 else ("-" if v < 0 else ""), format(abs(v), ",.2f"))
    return " (~$%s)" % format(v, ",.2f")


def day(ts):
    return ledger.utc_stamp(ts)[:10] if ts else "?"


def usage():
    return "\n".join([
        ICON + " Year-End PnL / Cost-Basis Helper: how did this wallet's trades do this year?",
        "",
        "Paste a public wallet and it reads this year's public Solana swaps and transfers, then gives a plain-English "
        "estimate of realized wins and losses, the best and worst tokens, how many swaps happened and the fees paid. "
        "Cost basis comes from the SOL actually spent, so long-tail coins are not treated as $0 cost.",
        "",
        "How to use:",
        "\u2022 /taxpnl <public wallet address>",
        "\u2022 A Solscan or Solana Explorer account link works too",
        "\u2022 Add csv at the end to get a CSV file of the swaps: /taxpnl <wallet> csv",
        "\u2022 Try a demo: /taxpnl demo profit | demo loss | demo active",
        "",
        "Alias: /costbasis. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Year-End PnL Helper demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /taxpnl demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "The Year-End PnL Helper never needs it. Do not paste your seed phrase or private key anywhere, including here. "
        "If you already pasted it somewhere else, move your funds to a new wallet.",
        "",
        "Send only a public wallet address or a Solscan / Solana Explorer account link.",
    ])


def invalid(message):
    return ICON + " " + message + "\n\n" + NFA


def error(message):
    return ICON + " " + message + "\n\n" + NFA


def not_wallet(addr):
    return (ICON + " %s looks like a token mint, not a wallet. Send the public wallet address you trade from.\n\n" % short_addr(addr)
            + NFA)


def render_report(rep, demo=False):
    t = rep["totals"]
    price = rep.get("sol_usd")
    head = ICON + " Year-End PnL Helper: wallet %s \u00b7 %d so far" % (short_addr(rep["wallet"]), rep["year"])
    if demo:
        head += " (DEMO, made-up data)"
    lines = [head, ""]
    r = t["realized_sol"]
    if t["sells"] == 0 and t["buys"] == 0:
        lines.append("No token swaps found in the scanned history for %d." % rep["year"])
    elif r > 0:
        lines.append("\U0001F7E2 Estimated realized result: %s%s (up)" % (sol(r, True), usd(r, price, True)))
    elif r < 0:
        lines.append("\U0001F534 Estimated realized result: %s%s (down)" % (sol(r, True), usd(r, price, True)))
    else:
        lines.append("\u26AA Estimated realized result: %s%s" % (sol(r, True), usd(r, price, True)))
    lines.append("")
    lines.append("Realized wins: %s from %d winning sell%s" % (sol(t["wins_sol"], True), t["winning_sells"],
                                                             "" if t["winning_sells"] == 1 else "s"))
    lines.append("Realized losses: %s from %d losing sell%s" % (sol(t["losses_sol"], True), t["losing_sells"],
                                                              "" if t["losing_sells"] == 1 else "s"))
    lines.append("Swaps: %d (%d buys, %d sells%s)" % (
        t["swaps"], t["buys"], t["sells"],
        ", %d token-for-token" % t["coin_for_coin_swaps"] if t["coin_for_coin_swaps"] else ""))
    lines.append("Network fees paid: %s%s%s" % (sol(t["fees_sol"]), usd(t["fees_sol"], price),
                                               " (%d failed tx)" % t["failed_txs"] if t["failed_txs"] else ""))
    if t["top_winners"]:
        lines += ["", "Top winners:"]
        for x in t["top_winners"]:
            lines.append("\u2022 %s %s%s" % (sym(rep, x["mint"]), sol(x["realized_sol"], True), usd(x["realized_sol"], price, True)))
    if t["top_losers"]:
        lines += ["", "Top losers:"]
        for x in t["top_losers"]:
            lines.append("\u2022 %s %s%s" % (sym(rep, x["mint"]), sol(x["realized_sol"], True), usd(x["realized_sol"], price, True)))
    if t["unknown_basis_sells"]:
        lines += ["", "\u26A0\uFE0F %d sell%s sold coins whose buy was not found in the scanned history (bought earlier, or "
                  "received by transfer). Proceeds %s are NOT counted as profit, because the cost is unknown. "
                  "A tax app that shows $0 cost would wrongly count all of it as profit." % (
                      t["unknown_basis_sells"], "" if t["unknown_basis_sells"] == 1 else "s",
                      sol(t["unknown_basis_proceeds_sol"]))]
    if t["transfers_in"] or t["transfers_out"]:
        lines.append("Transfers (not swaps): %d in, %d out. Transfers are not counted as buys or sells." % (
            t["transfers_in"], t["transfers_out"]))
    if t["other"]:
        lines.append("Other transactions with several token changes: %d (not counted in PnL)." % t["other"])
    opens = [o for o in t["open_positions"] if o["known_qty"] > 0][:3]
    if opens:
        lines += ["", "Still held from buys in the scan (cost basis, not sold yet):"]
        for o in opens:
            lines.append("\u2022 %s cost %s" % (sym(rep, o["mint"]), sol(o["cost_sol"])))
    lines += ["", "Scan window:"]
    lines.append("\u2022 Transactions read: %d of %d this year%s" % (
        rep["year_txs_read"], rep["year_txs"], "" if rep.get("reached_year_start") else " (the wallet has even more history before that)"))
    if rep.get("covered_from"):
        lines.append("\u2022 Covered: %s to %s (UTC)" % (day(rep["covered_from"]), day(rep.get("newest"))))
    if rep.get("pre_year_read"):
        lines.append("\u2022 Older transactions read to set cost basis: %d" % rep["pre_year_read"])
    if rep.get("partial"):
        lines.append("\u26A0\uFE0F This wallet has more history than the scan window, so this is a PARTIAL estimate of the "
                     "most recent trades only. Earlier %d trades are not included." % rep["year"])
    else:
        lines.append("\u2022 The scan reached back to Jan 1 %d, or to the wallet's first transaction." % rep["year"])
    if rep.get("unreadable"):
        lines.append("\u2022 Transactions that could not be read: %d" % rep["unreadable"])
    if price:
        lines.append("\u2022 SOL price used for USD: $%s (today)" % format(price, ",.2f"))
    lines += ["", TAX_NOTE, "", SAFE, "", NFA]
    return "\n".join(lines)


CSV_HEADER = ["time_utc", "signature", "type", "token", "mint", "token_amount", "sol_amount", "fee_sol_paid", "in_tax_year"]


def _safe_cell(v):
    s = "" if v is None else str(v)
    if s[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def csv_text(rep):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_HEADER)
    for e in sorted(rep["events"], key=lambda e: (e.get("time") or 0)):
        m = e.get("mint")
        row = [ledger.utc_stamp(e.get("time")), e.get("signature"), e.get("kind"),
               (rep.get("symbols") or {}).get(m, "") if m else "", m or "",
               ("%.9f" % e["amount"]).rstrip("0").rstrip(".") if e.get("amount") else "0",
               "%.9f" % (e.get("sol") or 0), "%.9f" % (e.get("fee_sol") or 0),
               "yes" if (e.get("time") or 0) >= rep["year_start"] else "no"]
        safe = [_safe_cell(x) for x in row]
        # Numeric columns are plain numbers; a leading minus is a negative amount, not a spreadsheet formula.
        for i in (5, 6, 7):
            safe[i] = row[i]
        w.writerow(safe)
    return buf.getvalue()
