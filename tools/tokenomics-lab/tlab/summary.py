"""Faithful port of the Tokenomics Lab web app src/lib/summary.ts."""
from .format import (format_pct, format_price, format_ratio, format_tokens, format_usd, format_usd_exact)

RISK_LABEL = {
    "healthy": "Looks relatively healthy",
    "caution": "Some warning signs",
    "high": "High risk for late buyers",
    "extreme": "Exit liquidity looks like the product",
}


def float_sentence(analysis):
    float_pct = analysis["valuation"]["floatRatio"] * 100
    overhang_pct = analysis["valuation"]["overhangRatio"] * 100
    if analysis["valuation"]["totalSupply"] <= 0:
        return "Total supply is zero, so float and FDV cannot be measured."
    if analysis["valuation"]["floatRatio"] >= 0.999:
        return "All of the supply is already circulating \u2014 there is no unlock overhang left."
    prefix = "" if float_pct >= 50 else "Only "
    return ("%s%s of supply is circulating \u2014 %s overhang waiting to unlock."
            % (prefix, format_pct(float_pct, 0), format_pct(overhang_pct, 0)))


def kid_summary(analysis, preset_name):
    valuation = analysis["valuation"]
    you = analysis["you"]
    whale = analysis["whale"]
    insiders = analysis["insiders"]
    inputs = analysis["inputs"]
    headline = RISK_LABEL[analysis["riskLevel"]]
    parts = []
    parts.append("%s: market cap is %s while FDV is %s." % (preset_name, format_usd(valuation["marketCap"]),
                                                           format_usd(valuation["fdv"])))
    parts.append(float_sentence(analysis))

    if not (inputs["poolLiquidityUsd"] > 0):
        parts.append("The pool has no liquidity, so a sell cannot get cash out.")
    elif you["priceImpactPct"] >= 10:
        parts.append("If you sell %s, the pool pays about %s \u2014 that is %s worse than the chart price."
                     % (format_usd(inputs["positionUsd"]), format_usd_exact(you["quoteOut"]),
                        format_pct(you["priceImpactPct"])))
    else:
        parts.append("A %s sell looks manageable here: you would get about %s after %s price impact."
                     % (format_usd(inputs["positionUsd"]), format_usd_exact(you["quoteOut"]),
                        format_pct(you["priceImpactPct"])))

    if whale["priceImpactPct"] >= 15:
        parts.append("A whale selling 5%% of circulating supply would smash the price by about %s."
                     % format_pct(whale["priceImpactPct"]))

    if inputs["top10HolderPct"] >= 45:
        parts.append("The top 10 wallets hold %s. If insiders dump 20%% of supply, impact is about %s."
                     % (format_pct(inputs["top10HolderPct"], 0), format_pct(insiders["priceImpactPct"])))

    last = analysis["unlocks"][-1] if analysis["unlocks"] else None
    if last and last["circulating"] > valuation["circulatingSupply"] and valuation["price"] > 0:
        parts.append("If unlocks keep coming, price would need to fall toward %s just to keep market cap flat "
                     "in 12 months." % format_price(last["priceToHoldMcap"]))

    tips = [
        "Market cap uses only coins that can trade today. FDV pretends every coin is already out.",
        "A constant-product pool (x \u00b7 y = k) pays less per coin as your sell gets bigger.",
        "Unlocks add new coins. If demand stays the same, price has to drop to hold market cap still.",
    ]
    return {"headline": headline, "body": " ".join(parts), "tips": tips}


def technical_lines(analysis):
    valuation = analysis["valuation"]
    pool = analysis["pool"]
    you = analysis["you"]
    inputs = analysis["inputs"]
    return [
        "Market cap = circulating \u00d7 price = %s \u00d7 %s = %s" % (
            format_tokens(valuation["circulatingSupply"]), format_price(valuation["price"]),
            format_usd_exact(valuation["marketCap"])),
        "FDV = total supply \u00d7 price = %s \u00d7 %s = %s" % (
            format_tokens(valuation["totalSupply"]), format_price(valuation["price"]),
            format_usd_exact(valuation["fdv"])),
        "Float ratio = circulating / total = %s" % format_pct(valuation["floatRatio"] * 100, 2),
        "Overhang multiplier (FDV / market cap) = %s" % format_ratio(valuation["overhangMultiplier"]),
        "LP-to-market-cap = %s / %s = %s" % (
            format_usd_exact(inputs["poolLiquidityUsd"]), format_usd_exact(valuation["marketCap"]),
            format_pct(valuation["lpToMcap"] * 100, 2)),
        "Pool split 50/50: token reserve x = %s, quote reserve y = %s" % (
            format_tokens(pool["tokenReserve"]), format_usd_exact(pool["quoteReserve"])),
        "k = x \u00b7 y = %s" % to_exponential_6(pool["k"]),
        "Your sell: tokens in = %s, quote out = y \u2212 k / (x + tokens in) = %s" % (
            format_tokens(you["tokensIn"]), format_usd_exact(you["quoteOut"])),
        "Effective exit price = quote out / tokens in = %s" % format_price(you["effectivePrice"]),
        "Price impact = 1 \u2212 effective / spot = %s" % format_pct(you["priceImpactPct"], 2),
        "Educational model uses a fee-free constant-product AMM. Real pools also charge swap fees.",
    ]


def to_exponential_6(x):
    from .jsnum import to_exponential
    return to_exponential(x, 6)


def plain_text_summary(analysis, preset, stamp):
    kid = kid_summary(analysis, preset["name"])
    valuation = analysis["valuation"]
    you = analysis["you"]
    whale = analysis["whale"]
    insiders = analysis["insiders"]
    inputs = analysis["inputs"]
    return "\n".join([
        "Costco Cat Tokenomics Lab",
        stamp,
        "Scenario: %s" % preset["name"],
        "Verdict: %s (score %s/100)" % (kid["headline"], _js_num(analysis["riskScore"])),
        kid["body"],
        "",
        "Price: %s" % format_price(inputs["price"]),
        "Circulating / total: %s / %s" % (format_tokens(inputs["circulatingSupply"]),
                                         format_tokens(inputs["totalSupply"])),
        "Market cap: %s" % format_usd_exact(valuation["marketCap"]),
        "FDV: %s" % format_usd_exact(valuation["fdv"]),
        "Float: %s" % format_pct(valuation["floatRatio"] * 100, 2),
        "Pool liquidity: %s" % format_usd_exact(inputs["poolLiquidityUsd"]),
        "LP / market cap: %s" % format_pct(valuation["lpToMcap"] * 100, 2),
        "Top-10 holders: %s" % format_pct(inputs["top10HolderPct"], 1),
        "Monthly unlock: %s \u00b7 next cliff: %s" % (format_pct(inputs["monthlyUnlockPct"], 2),
                                                     format_pct(inputs["nextCliffPct"], 2)),
        "Your sell %s \u2192 receive %s (impact %s)" % (format_usd_exact(inputs["positionUsd"]),
                                                      format_usd_exact(you["quoteOut"]),
                                                      format_pct(you["priceImpactPct"], 2)),
        "5%% whale impact: %s \u00b7 receive %s" % (format_pct(whale["priceImpactPct"], 2),
                                                  format_usd_exact(whale["quoteOut"])),
        "Insider 20%% dump impact: %s \u00b7 receive %s" % (format_pct(insiders["priceImpactPct"], 2),
                                                         format_usd_exact(insiders["quoteOut"])),
        "",
        "NFA \u00b7 Research aid only. Not affiliated with Costco Wholesale.",
    ])


def _js_num(x):
    from .jsnum import js_number_to_string
    return js_number_to_string(x)
