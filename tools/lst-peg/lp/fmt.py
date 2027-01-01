"""Plain-English Telegram/CLI output for LST Peg.

Kid-simple verdict on top, technical details below (the web app's "Technical Forensics" panel).
Label-safe: no @ mentions, no links. Addresses are public on-chain IDs and are shown in full so members can compare.
"""
from .catalog import CURATED_LSTS
from .exit_calc import compare_sell_vs_unstake

NFA = "Educational check only. Not financial advice. Not affiliated with Costco."
TITLE = "\U0001F4C8 LST PEG CHECK: is your staked SOL token worth what it should be?"

ICON = {"healthy": "\u2705", "slight-discount": "\U0001F7E1", "slight-premium": "\U0001F7E1",
        "depeg-warning": "\U0001F6A8", "rich-premium": "\U0001F535", "market-only": "\u2139\uFE0F",
        "needs-data": "\u2753"}


def sol(v, d=6):
    return "n/a" if v is None else "%.*f SOL" % (d, v)


def usd(v, d=2):
    if v is None:
        return "n/a"
    return ("-$%.*f" if v < 0 else "$%.*f") % (d, abs(v))


def pct(v, d=3):
    return "n/a" if v is None else "%s%.*f%%" % ("+" if v > 0 else "", d, v)


def usage():
    lines = [TITLE, "",
             "Type /lst with no ticker to see every big Solana liquid staking token (LST) at once, or add a ticker, "
             "mint, or stake pool address to check one.", "",
             "Examples:",
             "  /lst",
             "  /lst JitoSOL",
             "  /lst mSOL 10      (adds Sell Now vs Unstake for 10 tokens)",
             "",
             "Tickers: " + ", ".join(i["symbol"] for i in CURATED_LSTS),
             "Alias: /lstpeg. A Solscan link works too.",
             "Public ticker or address only. Never paste a seed phrase or private key.",
             "Read-only. No wallet connect.", "", NFA]
    return "\n".join(lines)


def _stale_line(row):
    if not row.get("stale"):
        return None
    behind = row.get("epochsBehind") or 0
    if behind <= 1:
        return ("\u23F3 Note: this pool's on-chain numbers were last updated in epoch %s (current epoch %s). Pools "
                "update once per epoch, so one epoch behind is common; fair value may be slightly behind."
                % (row["lastUpdateEpoch"], row["currentEpoch"]))
    return ("\u26A0\uFE0F Stale data: this pool was last updated in epoch %s, %d epochs behind the current epoch %s. "
            "Fair value may be out of date." % (row["lastUpdateEpoch"], behind, row["currentEpoch"]))


def render_overview(res):
    rows = res["rows"]
    lines = [TITLE, "", "All curated LSTs right now (market price vs on-chain fair value):", ""]
    for r in rows:
        v = r["verdict"]
        icon = ICON.get(v["kind"], "\u2753")
        if r["spread"]:
            lines.append("%s %s: %s | market %s | fair %s | %s" % (
                icon, r["symbol"], v["badge"], sol(r["marketSolPerLst"]), sol(r["fairSolPerLst"]),
                pct(r["spread"]["spreadPct"])))
        elif r["kind"] == "market-only":
            lines.append("%s %s: Market price only | market %s" % (icon, r["symbol"], sol(r["marketSolPerLst"])))
        else:
            lines.append("%s %s: %s" % (icon, r["symbol"], v["badge"]))
        if r.get("stale"):
            lines.append("    \u23F3 pool data last updated epoch %s (current %s)" % (r["lastUpdateEpoch"],
                                                                                  r["currentEpoch"]))
    lines += ["", "Spread = how far the market price is from what the token can redeem on-chain. Within +/-0.50% is "
              "normal. More than 1.50% below fair value is a Depeg Warning.",
              "Type /lst <ticker> for details, or /lst <ticker> <amount> for Sell Now vs Unstake.",
              "", "Checked: %s. Read-only check of public data. No wallet connect." % rows[0]["checkedAtUtc"], "", NFA]
    return "\n".join(lines)


def render_single(res):
    r = res["row"]
    v = r["verdict"]
    icon = ICON.get(v["kind"], "\u2753")
    lines = [TITLE, "", "%s %s (%s): %s" % (icon, r["symbol"], r["name"], v["badge"]), "", v["headline"],
             v["kidExplain"]]
    stale = _stale_line(r)
    if stale:
        lines += ["", stale]
    lines += ["", "Prices:",
              "  Market price: %s%s" % (sol(r["marketSolPerLst"]),
                                        (" (%s)" % usd(r["lstUsd"])) if r["lstUsd"] else ""),
              "  Fair (redeemable) value: %s" % (sol(r["fairSolPerLst"]) if r["fairSolPerLst"] else
                                                "not computed for this token")]
    if r["spread"]:
        lines.append("  Spread: %s (%s%.1f bps)" % (pct(r["spread"]["spreadPct"]),
                                                   "+" if r["spread"]["spreadBps"] > 0 else "",
                                                   r["spread"]["spreadBps"]))
    amount = res.get("amount")
    if amount and r["spread"] and r["fairSolPerLst"] and r["marketSolPerLst"]:
        c = compare_sell_vs_unstake(amount, r["marketSolPerLst"], r["fairSolPerLst"], r["solUsd"],
                                    r["withdrawalFeeFraction"])
        lines += ["", "Sell Now vs Unstake for %s %s:" % (("%g" % amount), r["symbol"]),
                  "  Sell now at market price: %s%s" % (sol(c["sellSol"]),
                                                       (" (%s)" % usd(c["sellUsd"])) if c["sellUsd"] else ""),
                  "  Unstake (fair value after withdrawal fee): %s%s" % (
                      sol(c["unstakeSol"]), (" (%s)" % usd(c["unstakeUsd"])) if c["unstakeUsd"] else ""),
                  "  Sell now minus unstake after fee: %s%s" % (
                      sol(c["sellMinusUnstakeSol"]),
                      (" (%s)" % usd(c["sellMinusUnstakeUsd"])) if c["sellMinusUnstakeUsd"] else ""),
                  "  Sell now minus gross fair value (before fee): %s" % sol(c["sellMinusFairSol"])]
        if not c["feeApplied"]:
            lines.append("  Withdrawal fee not decoded, so unstake is shown before any fee.")
        lines += ["  Sell now uses the market reference price, before DEX slippage or price impact.",
                  "  " + c["takeaway"]]
    elif amount:
        lines += ["", "Sell Now vs Unstake needs both a fair value and a market price, which are not both available "
                  "for this token right now."]
    lines += ["", "Details:", "  Mint: %s" % r["mint"]]
    if r["poolAddress"]:
        lines.append("  Stake pool: %s" % r["poolAddress"])
    if r["marinadeState"]:
        lines.append("  Marinade state: %s" % r["marinadeState"])
    if r["totalLamports"]:
        lines.append("  Pool total lamports: %s" % r["totalLamports"])
        lines.append("  Pool token supply: %s" % r["poolTokenSupply"])
    if r["marinadePriceRaw"]:
        lines.append("  Marinade msol_price (raw, / 2^32): %s" % r["marinadePriceRaw"])
    if r["lastUpdateEpoch"]:
        lines.append("  Epoch: pool %s, current %s" % (r["lastUpdateEpoch"], r["currentEpoch"]))
    elif r["currentEpoch"] is not None:
        lines.append("  Current epoch: %s" % r["currentEpoch"])
    if r["solUsd"]:
        lines.append("  SOL price: %s" % usd(r["solUsd"]))
    lines.append("  Fees: %s" % r["withdrawalFeeLabel"])
    lines.append("  Note: %s" % r["notes"])
    lines += ["", "Checked: %s. Read-only check of public data. No wallet connect." % r["checkedAtUtc"], "", NFA]
    return "\n".join(lines)


def render(res):
    if not res.get("ok"):
        icon = "\U0001F6AB" if res.get("verdict") == "secret-blocked" else "\u2753"
        title = {"secret-blocked": "Secret blocked", "rpc-unavailable": "Couldn't Check",
                 "not-found": "No account found", "not-lst": "Not an LST this check can read",
                 "no-data": "Needs More Data"}.get(res.get("verdict"), "Couldn't read that")
        return "\n".join([TITLE, "", icon + " " + title, "", res["reason"], "", NFA])
    text = render_overview(res) if res.get("mode") == "overview" else render_single(res)
    return text if len(text) <= 4000 else text[:3900] + "\n...\n" + NFA
