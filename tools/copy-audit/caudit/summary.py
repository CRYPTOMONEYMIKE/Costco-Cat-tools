"""Faithful port of the Copy-Trader Wallet Audit web app src/lib/summary.ts (plain-text summary)."""
from .format import format_pct, format_usd_signed, format_win_rate, utc_stamp
from .jsutil import js_round

NFA_LINE = "NFA \u00b7 Research aid only. Not affiliated with Costco Wholesale."


def build_plain_summary(meta, audit, sim, verdict):
    return "\n".join([
        "Costco Cat Copy-Trader Wallet Audit",
        "Wallet: %s (%s)" % (meta["label"], meta["address"]),
        "Audited %s" % utc_stamp(meta["scannedAt"]),
        meta["windowNote"],
        "",
        verdict,
        "",
        "Window: %s" % audit["window"],
        "Realized PnL: %s" % format_usd_signed(audit["headlinePnlUsd"]),
        "Win rate: %s (%d/%d)" % (format_win_rate(audit["winRate"]["winRate"]), audit["winRate"]["wins"],
                                 audit["winRate"]["closedCount"]),
        "PnL without best trade: %s" % format_usd_signed(audit["stripOut"]["pnlWithoutBestUsd"]),
        "Best trade share: %d%%" % int(js_round(audit["stripOut"]["pctOfProfitFromBest"] * 100)),
        "Flags: %s" % ("; ".join(f["title"] for f in audit["flags"]) or "none"),
        "Copy delay: %ss \u00b7 buy size %s \u00b7 fees+slippage %s%%" % (
            _num(sim["delaySeconds"]), format_usd_signed(sim["buySizeUsd"]).replace("+", "", 1), _num(sim["feeSlippagePct"])),
        "Leader replay PnL: %s" % format_usd_signed(sim["leaderPnlUsd"]),
        "Your simulated copy PnL: %s" % format_usd_signed(sim["copierPnlUsd"]),
        "Median copied trade: %s" % format_pct(sim["medianCopierReturnPct"]),
        "",
        NFA_LINE,
    ])


def _num(x):
    from .jsutil import js_number_to_string
    return js_number_to_string(x)
