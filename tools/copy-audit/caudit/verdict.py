"""Faithful port of the Copy-Trader Wallet Audit web app src/lib/verdict.ts."""
from .format import format_pct, format_usd, format_usd_signed, format_win_rate
from .jsutil import js_round


def _find(flags, fid):
    for f in flags:
        if f["id"] == fid:
            return f
    return None


def _pct0(x):
    return "%d" % int(js_round(x * 100))


def build_verdict(audit, sim, meta):
    pnl = format_usd_signed(audit["headlinePnlUsd"])
    win = format_win_rate(audit["winRate"]["winRate"])
    best_share = audit["stripOut"]["pctOfProfitFromBest"]
    copier_median = sim["medianCopierReturnPct"]
    unbought = _find(audit["flags"], "sold_without_buy")
    snipes = _find(audit["flags"], "ultra_short_hold")

    if unbought and audit["headlinePnlUsd"] > 0 and audit["adjustedPnlUsd"] < audit["headlinePnlUsd"] * 0.45:
        return {
            "headline": "Looks like %s, but a lot of that came from selling tokens this wallet never bought." % pnl,
            "detail": "%d exits used transferred-in coins. If you ignore those sales, realized PnL drops to %s. Copying a transfer-and-dump wallet does not copy a real entry." % (
                unbought["count"], format_usd_signed(audit["adjustedPnlUsd"])),
        }

    unmatched = sum(1 for t in audit["trades"] if not t["basisKnown"])
    if unmatched > audit["winRate"]["closedCount"] and unmatched > 0:
        return {
            "headline": "This recent window shows %d sell%s whose matching buys are not in the scanned history." % (
                unmatched, "" if unmatched == 1 else "s"),
            "detail": "Public RPC only returns a recent slice. Those sells are not counted as profit, because the buy may simply be older than this window. Known-basis closed trades in this window: %d." % audit["winRate"]["closedCount"],
        }

    if best_share >= 0.8 and audit["stripOut"]["pnlWithoutBestUsd"] < 0 and audit["headlinePnlUsd"] >= 1 \
            and audit["winRate"]["closedCount"] >= 3:
        return {
            "headline": "Looks like %s, but %s%% of the profit came from one trade. Without it, the wallet is %s." % (
                pnl, _pct0(best_share), format_usd_signed(audit["stripOut"]["pnlWithoutBestUsd"])),
            "detail": "Win rate is %s across %d closed trades in this window. One lucky ticket can make a wallet look like a genius. Strip that trade out before you copy." % (
                win, audit["winRate"]["closedCount"]),
        }

    if snipes and copier_median < 0 and audit["winRate"]["winRate"] >= 0.9:
        return {
            "headline": "Looks like a %s win rate and %s, but copiers %s late lost money." % (
                win, pnl, "a couple of blocks" if sim["delaySeconds"] < 1 else "a few seconds"),
            "detail": "Median copied trade: %s. This wallet sells almost immediately. If you are even 1\u20132 blocks behind, you often become the exit liquidity." % format_pct(copier_median),
        }

    if copier_median >= 0 and audit["headlinePnlUsd"] > 0 and not unbought and best_share < 0.55:
        return {
            "headline": "This one looks copyable. Leader %s, and a delayed copy still has a median trade of %s." % (
                pnl, format_pct(copier_median)),
            "detail": "Holds are longer, entries repeat, and stripping the best trade still leaves %s. Fees and size still matter, but the pattern is not a one-block trap." % format_usd_signed(
                audit["stripOut"]["pnlWithoutBestUsd"]),
        }

    if audit["winRate"]["closedCount"] == 0 and unmatched > 0:
        return {
            "headline": "This recent window shows %d sell%s, but the matching buys are not in the scanned history." % (
                unmatched, "" if unmatched == 1 else "s"),
            "detail": "Public RPC only returns a recent slice. Those sells are not counted as profit, because the buy may simply be older than this window.",
        }

    if audit["winRate"]["closedCount"] == 0:
        return {
            "headline": "No closed trades showed up in this recent window.",
            "detail": "This scan only covers recent public history. Try a wider window, another wallet, or an educational preset."
            if meta["partialHistory"] else "There is nothing closed to replay yet.",
        }

    return {
        "headline": "Headline result: %s with a %s win rate. Check the strip-out and the copy delay before you trust it." % (pnl, win),
        "detail": "Without the best trade, PnL is %s. Median copied trade at the current delay: %s. %s" % (
            format_usd_signed(audit["stripOut"]["pnlWithoutBestUsd"]), format_pct(copier_median), meta["windowNote"]),
    }


def window_label(window):
    if window == "all":
        return "All recent"
    return window


def format_best_share(audit):
    if audit["stripOut"]["bestTradePnlUsd"] <= 0:
        return "No winning trade to strip"
    sym = audit["stripOut"]["bestTradeSymbol"]
    return "%s%% of profit from %s (%s)" % (_pct0(audit["stripOut"]["pctOfProfitFromBest"]),
                                           sym if sym is not None else "one trade",
                                           format_usd(audit["stripOut"]["bestTradePnlUsd"]))
