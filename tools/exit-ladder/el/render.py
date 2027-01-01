"""Telegram text for Exit Ladder. Plain text, label-safe (no @ mentions, no links)."""
from .math import plan_trade, sell_pct_to_recover_cash, trim_num, is_finite
from .scenarios import LADDER_PRESETS, SCENARIOS

NFA = "Planning tool only. Not financial advice. Not affiliated with Costco Wholesale."
ICON = "\U0001FA9C"
LEVEL_ICON = {"ok": "\u2705", "amber": "\U0001F7E0", "red": "\U0001F534"}


def _clean(s):
    return str(s).replace("@", "").replace("http://", "").replace("https://", "")


def usd(v, digits=None):
    if v is None or not is_finite(v):
        return "\u2014"
    a = abs(v)
    places = digits if digits is not None else (2 if a >= 0.01 or a == 0 else 6)
    s = "{:,.{d}f}".format(a, d=places)
    return ("-$" if v < 0 else "$") + s


def compact_usd(v):
    if v is None or not is_finite(v):
        return "\u2014"
    a = abs(v)
    sign = "-" if v < 0 else ""
    if a >= 1e9:
        return "%s$%.2fB" % (sign, a / 1e9)
    if a >= 1e6:
        return "%s$%.2fM" % (sign, a / 1e6)
    if a >= 1e4:
        return "%s$%.1fk" % (sign, a / 1e3)
    return usd(v)


def price(v):
    if v is None or not is_finite(v):
        return "\u2014"
    if v >= 1:
        return usd(v, 4)
    if v >= 0.0001:
        return usd(v, 6)
    return "$%.3e" % v


def tokens(v):
    if v is None or not is_finite(v):
        return "\u2014"
    if v >= 1e6:
        return "%.2fM" % (v / 1e6)
    if v >= 1e3:
        return "%.2fk" % (v / 1e3)
    if v >= 1:
        return "%.2f" % v
    return "%.4g" % v


def mult(v):
    if v is None or not is_finite(v):
        return "\u2014"
    return "%sx" % trim_num(v) if abs(v - round(v, 2)) < 1e-12 else "%.2fx" % v


def pct(v, d=1):
    if v is None or not is_finite(v):
        return "\u2014" if v is None or v != v else "never"
    return "%.*f%%" % (d, v)


def usage():
    lines = [
        ICON + " Exit Ladder \u2014 plan your position size and take-profit ladder before you buy.",
        "",
        "How to use:",
        "\u2022 /exitladder 2000 3 \u2014 $2,000 bankroll, risk 3%, assumes the stop may never fill (rug)",
        "\u2022 /exitladder 2000 3 stop=25 \u2014 same, with a 25% stop-loss",
        "\u2022 /exitladder 2000 $60 rug scalper \u2014 risk a $60 max loss, Conservative Scalper ladder",
        "\u2022 /exitladder 1000 2 2x:50 5x:25 10x:15 \u2014 your own rungs (sell 50% at 2x, ...)",
        "\u2022 Ladders: initial (50% at 2x, 25% at 5x, 15% at 10x, 10% moonbag) \u00b7 scalper \u00b7 degen",
        "\u2022 Options: fee=1 slip=2 pri=0.001 sol=150 mcap=150000 price=0.00015",
        "",
        "Examples (type one):",
    ]
    for s in SCENARIOS:
        lines.append("\u2022 /exitladder %s \u2014 %s: %s" % (s["id"], s["name"], s["blurb"]))
    lines += ["", "Alias: /ladder. Works offline from your numbers; no wallet, no keys, never share your seed phrase.", "", NFA]
    return "\n".join(lines)


def error(message):
    return ICON + " " + _clean(message) + "\n\n" + usage()


def secret(message):
    return "\U0001F6D1 " + message + "\n\n" + NFA


def _ladder_name(inputs):
    pid = inputs.get("ladderPreset")
    if pid in LADDER_PRESETS:
        return LADDER_PRESETS[pid]["name"]
    return "Custom ladder"


def render_plan(inputs, title="Your plan"):
    plan = plan_trade(inputs)
    pos, fees, lad, surv = plan["position"], plan["fees"], plan["ladder"], plan["survival"]
    f = inputs["fees"]
    lines = [ICON + " Exit Ladder \u2014 " + _clean(title), "", plan["headline"], plan["subhead"], ""]

    risk = ("%s%% of bankroll" % trim_num(inputs["riskPct"])) if inputs["riskMode"] == "percent" else ("%s max loss" % usd(inputs["maxLossUsd"]))
    stop = "rug-zero (stop may never fill)" if inputs["stopMode"] == "rugZero" else ("%s%% stop-loss" % trim_num(inputs["stopLossPct"]))
    lines.append("Inputs: bankroll %s \u00b7 risk %s \u00b7 %s" % (usd(inputs["bankrollUsd"]), risk, stop))
    lines.append("Fees: bot %s%% \u00b7 slippage %s%% \u00b7 priority %s SOL at %s"
                 % (trim_num(f["botFeePct"]), trim_num(f["slippagePct"]), ("%.6f" % f["priorityFeeSol"]).rstrip("0").rstrip(".") or "0", usd(f["solPriceUsd"])))
    if inputs.get("entryMcapUsd"):
        lines.append("Entry market cap: %s%s" % (compact_usd(inputs["entryMcapUsd"]),
                                                 (" \u00b7 entry price %s" % price(inputs["entryPriceUsd"])) if inputs.get("entryPriceUsd") else ""))
    lines.append("")
    lines.append("%s %s: %s" % (LEVEL_ICON.get(pos["warningLevel"], ""), pos["warningTitle"], pos["warningDetail"]))
    lines.append("")
    lines.append("Position size: %s (cash outlay %s = %s%% of bankroll)"
                 % (usd(pos["positionUsd"]), usd(pos["cashOutlayUsd"]), trim_num(pos["positionPctOfBankroll"])))
    lines.append("Max loss if it goes wrong: %s (%s%% of bankroll) \u00b7 risk budget %s"
                 % (usd(pos["maxLossUsd"]), trim_num(pos["maxLossPctOfBankroll"]), usd(pos["riskBudgetUsd"])))
    if pos["tokensBought"] is not None:
        lines.append("Tokens bought (after buy fees): ~%s" % tokens(pos["tokensBought"]))
    for n in pos["notes"]:
        lines.append("\u2022 " + n)
    lines.append("")
    lines.append("Round-trip fee drag: %s (%s%% of position) \u00b7 selling right away nets %s"
                 % (usd(fees["roundTripDragUsd"]), trim_num(fees["roundTripDragPctOfPosition"]), usd(fees["immediateSellNetUsd"])))
    lines.append("")
    lines.append("Take-profit ladder \u2014 %s (sells %s%%, moonbag %s%%)"
                 % (_ladder_name(inputs), trim_num(lad["allocatedPct"]), trim_num(lad["moonbagPct"])))
    if not lad["valid"] or not lad["rungs"]:
        for e in lad["errors"]:
            lines.append("\u2022 " + e)
    for i, r in enumerate(lad["rungs"], 1):
        tgt = ""
        if r["targetMcapUsd"]:
            tgt = " \u00b7 mcap %s" % compact_usd(r["targetMcapUsd"])
        if r["targetPriceUsd"]:
            tgt += " \u00b7 price %s" % price(r["targetPriceUsd"])
        marks = ""
        if r["isHouseMoney"]:
            marks += " \U0001F3E0 house money"
        lines.append("%d. %s: sell %s%% at %s%s \u2192 net %s \u00b7 cash back so far %s \u00b7 left %s%%%s"
                     % (i, _clean(r["label"]), trim_num(r["sellPct"]), mult(r["multiplier"]), tgt,
                        usd(r["netProceedsUsd"]), usd(r["cumulativeNetUsd"]), trim_num(r["remainingPct"]), marks))
    if lad["rungs"]:
        lines.append("If every rung fills: %s net back." % usd(lad["totalNetIfLadderCompletesUsd"]))
        if lad["houseMoneyMultiplier"]:
            need = sell_pct_to_recover_cash(inputs, pos, 2)
            if need is not None:
                lines.append("To get all your cash back at 2x you would need to sell %s%% of the bag (after fees)."
                             % trim_num(min(need, 999)))
        else:
            lines.append("This ladder never fully returns your cash after fees.")
    lines.append("")
    lines.append("Rug survival: one full rug loses %s \u2192 bankroll %s (%s%% left). Full rugs before a 25%% / 50%% / 75%% bankroll drop: %s / %s / %s"
                 % (usd(surv["lossPerFullRugUsd"]), usd(surv["bankrollAfterOneRugUsd"]), trim_num(surv["bankrollAfterOneRugPct"]),
                    _count(surv["rugsBeforeDrop25"]), _count(surv["rugsBeforeDrop50"]), _count(surv["rugsBeforeDrop75"])))
    dd = [row for row in plan["drawdowns"] if row["dropPct"] in (25, 50, 75, 90)]
    lines.append("Drawdown recovery: " + " \u00b7 ".join("-%s%% needs +%s%%" % (trim_num(r["dropPct"]), trim_num(r["gainToRecoverPct"])) for r in dd))
    lines.append("")
    lines.append("More: /exitladder (how to use) \u00b7 examples: /exitladder micro \u00b7 swing \u00b7 fomo")
    lines.append(NFA)
    return "\n".join(lines)


def _count(v):
    if v == float("inf"):
        return "\u221e"
    return str(int(v))
