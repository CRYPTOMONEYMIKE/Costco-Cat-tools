"""Faithful port of the Tokenomics Lab web app src/lib/math.ts."""
import math

WHALE_CIRCULATING_FRACTION = 0.05
INSIDER_TOTAL_FRACTION = 0.2
UNLOCK_MONTHS = 12

INF = math.inf


def js_max(*vals):
    """Math.max: NaN if any argument is NaN."""
    if any(isinstance(v, float) and math.isnan(v) for v in vals):
        return math.nan
    return max(vals)


def js_min(*vals):
    """Math.min: NaN if any argument is NaN."""
    if any(isinstance(v, float) and math.isnan(v) for v in vals):
        return math.nan
    return min(vals)


def _finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _num(v):
    """Inputs arrive as JSON numbers; None marks a missing/undefined value (treated as non-finite)."""
    if v is None or isinstance(v, bool) or not isinstance(v, (int, float)):
        return math.nan
    return v


def clamp(value, lo, hi):
    if not _finite(value):
        return lo
    return js_min(hi, js_max(lo, value))


def finite_or_zero(value):
    return value if _finite(value) else 0


def draft_inputs(raw):
    g = lambda k: _num(raw.get(k))  # noqa: E731
    return {
        "circulatingSupply": js_max(0, finite_or_zero(g("circulatingSupply"))),
        "totalSupply": js_max(0, finite_or_zero(g("totalSupply"))),
        "price": js_max(0, finite_or_zero(g("price"))),
        "poolLiquidityUsd": js_max(0, finite_or_zero(g("poolLiquidityUsd"))),
        "top10HolderPct": clamp(finite_or_zero(g("top10HolderPct")), 0, 100),
        "monthlyUnlockPct": clamp(finite_or_zero(g("monthlyUnlockPct")), 0, 100),
        "nextCliffPct": clamp(finite_or_zero(g("nextCliffPct")), 0, 100),
        "positionUsd": js_max(0, finite_or_zero(g("positionUsd"))),
    }


def sanitize_inputs(raw):
    drafted = draft_inputs(raw)
    circulating = (clamp(drafted["circulatingSupply"], 0, drafted["totalSupply"])
                   if drafted["totalSupply"] > 0 else drafted["circulatingSupply"])
    out = dict(drafted)
    out["circulatingSupply"] = circulating
    return out


def clamp_circulating_to_total(raw):
    drafted = draft_inputs(raw)
    if drafted["totalSupply"] > 0 and drafted["circulatingSupply"] > drafted["totalSupply"]:
        out = dict(drafted)
        out["circulatingSupply"] = drafted["totalSupply"]
        return out
    return drafted


def market_cap_from_price(circulating_supply, price):
    return js_max(0, circulating_supply) * js_max(0, price)


def price_from_market_cap(circulating_supply, market_cap):
    if not (circulating_supply > 0) or not math.isfinite(market_cap) or market_cap < 0:
        return 0
    return market_cap / circulating_supply


def compute_valuation(raw):
    inputs = sanitize_inputs(raw)
    market_cap = market_cap_from_price(inputs["circulatingSupply"], inputs["price"])
    fdv = inputs["totalSupply"] * inputs["price"]
    float_ratio = inputs["circulatingSupply"] / inputs["totalSupply"] if inputs["totalSupply"] > 0 else 0
    overhang_ratio = 1 - float_ratio if inputs["totalSupply"] > 0 else 0
    overhang_multiplier = (inputs["totalSupply"] / inputs["circulatingSupply"]
                           if inputs["circulatingSupply"] > 0 else INF)
    lp_to_mcap = inputs["poolLiquidityUsd"] / market_cap if market_cap > 0 else 0
    return {
        "circulatingSupply": inputs["circulatingSupply"],
        "totalSupply": inputs["totalSupply"],
        "price": inputs["price"],
        "marketCap": market_cap,
        "fdv": fdv,
        "floatRatio": float_ratio,
        "overhangRatio": overhang_ratio,
        "overhangMultiplier": overhang_multiplier,
        "lpToMcap": lp_to_mcap,
        "lockedSupply": js_max(0, inputs["totalSupply"] - inputs["circulatingSupply"]),
    }


def pool_from_inputs(raw):
    inputs = sanitize_inputs(raw)
    quote_reserve = inputs["poolLiquidityUsd"] / 2
    spot_price = inputs["price"]
    token_reserve = quote_reserve / spot_price if spot_price > 0 else 0
    return {
        "tokenReserve": token_reserve,
        "quoteReserve": quote_reserve,
        "spotPrice": spot_price,
        "k": token_reserve * quote_reserve,
    }


def sell_tokens(pool, tokens_in):
    amount = js_max(0, finite_or_zero(_num(tokens_in)))
    sell_usd_at_spot = amount * js_max(0, pool["spotPrice"])
    empty_pool = (not (pool["quoteReserve"] > 0) or not (pool["tokenReserve"] > 0)
                  or not (pool["spotPrice"] > 0))
    if empty_pool:
        return {
            "tokensIn": amount,
            "quoteOut": 0,
            "effectivePrice": 0,
            "priceImpactPct": 100 if amount > 0 else 0,
            "newSpotPrice": 0,
            "canExit": False,
            "sellUsdAtSpot": sell_usd_at_spot,
        }
    if amount == 0:
        return {
            "tokensIn": 0,
            "quoteOut": 0,
            "effectivePrice": pool["spotPrice"],
            "priceImpactPct": 0,
            "newSpotPrice": pool["spotPrice"],
            "canExit": True,
            "sellUsdAtSpot": 0,
        }
    quote_out = (pool["quoteReserve"] * amount) / (pool["tokenReserve"] + amount)
    effective_price = quote_out / amount
    price_impact_pct = (1 - effective_price / pool["spotPrice"]) * 100
    new_quote = pool["quoteReserve"] - quote_out
    new_tokens = pool["tokenReserve"] + amount
    new_spot_price = new_quote / new_tokens if new_tokens > 0 else 0
    return {
        "tokensIn": amount,
        "quoteOut": quote_out,
        "effectivePrice": effective_price,
        "priceImpactPct": price_impact_pct,
        "newSpotPrice": new_spot_price,
        "canExit": True,
        "sellUsdAtSpot": sell_usd_at_spot,
    }


def sell_usd_notional(pool, usd_notional):
    usd = js_max(0, finite_or_zero(_num(usd_notional)))
    if not (pool["spotPrice"] > 0) or not (pool["tokenReserve"] > 0) or not (pool["quoteReserve"] > 0):
        return {
            "tokensIn": 0,
            "quoteOut": 0,
            "effectivePrice": 0,
            "priceImpactPct": 100 if usd > 0 else 0,
            "newSpotPrice": 0,
            "canExit": False,
            "sellUsdAtSpot": usd,
        }
    return sell_tokens(pool, usd / pool["spotPrice"])


def unlock_timeline(raw, months=UNLOCK_MONTHS):
    inputs = sanitize_inputs(raw)
    total = inputs["totalSupply"]
    circulating = inputs["circulatingSupply"]
    market_cap = market_cap_from_price(circulating, inputs["price"])
    monthly_tokens = (inputs["monthlyUnlockPct"] / 100) * total
    cliff_tokens = (inputs["nextCliffPct"] / 100) * total
    points = [{
        "month": 0,
        "circulating": circulating,
        "locked": js_max(0, total - circulating),
        "unlockedThisMonth": 0,
        "priceToHoldMcap": market_cap / circulating if circulating > 0 else 0,
        "floatRatio": circulating / total if total > 0 else 0,
    }]
    month = 1
    while month <= months:
        locked = js_max(0, total - circulating)
        unlock = monthly_tokens
        if month == 1:
            unlock += cliff_tokens
        unlock = js_min(unlock, locked)
        circulating += unlock
        points.append({
            "month": month,
            "circulating": circulating,
            "locked": js_max(0, total - circulating),
            "unlockedThisMonth": unlock,
            "priceToHoldMcap": market_cap / circulating if circulating > 0 else 0,
            "floatRatio": circulating / total if total > 0 else 0,
        })
        month += 1
    return points


def slippage_curve(pool, max_usd, steps=48):
    cap = js_max(0, finite_or_zero(_num(max_usd)))
    count = js_max(1, math.floor(steps))
    points = []
    for i in range(0, count + 1):
        sell_usd = (cap * i) / count
        sell = sell_usd_notional(pool, sell_usd)
        points.append({
            "sellUsd": sell_usd,
            "impactPct": sell["priceImpactPct"],
            "quoteOut": sell["quoteOut"],
        })
    return points


def score_risk(raw, valuation, you, insiders):
    inputs = sanitize_inputs(raw)
    score = 0
    fr = valuation["floatRatio"]
    if fr < 0.15:
        score += 28
    elif fr < 0.3:
        score += 18
    elif fr < 0.5:
        score += 8

    lp = valuation["lpToMcap"]
    if lp < 0.02:
        score += 26
    elif lp < 0.05:
        score += 16
    elif lp < 0.1:
        score += 8

    yi = you["priceImpactPct"]
    if yi >= 25:
        score += 22
    elif yi >= 10:
        score += 14
    elif yi >= 3:
        score += 6

    t10 = inputs["top10HolderPct"]
    if t10 >= 70:
        score += 16
    elif t10 >= 45:
        score += 10
    elif t10 >= 30:
        score += 4

    if inputs["nextCliffPct"] >= 10 or inputs["monthlyUnlockPct"] >= 5:
        score += 12
    elif inputs["nextCliffPct"] >= 4 or inputs["monthlyUnlockPct"] >= 2:
        score += 6

    if insiders["priceImpactPct"] >= 40:
        score += 8

    if not (inputs["poolLiquidityUsd"] > 0) or not (inputs["price"] > 0):
        score = js_max(score, 90)

    risk_score = clamp(score, 0, 100)
    risk_level = "healthy"
    if risk_score >= 75:
        risk_level = "extreme"
    elif risk_score >= 50:
        risk_level = "high"
    elif risk_score >= 25:
        risk_level = "caution"
    return {"riskScore": risk_score, "riskLevel": risk_level}


def analyze(raw):
    inputs = sanitize_inputs(raw)
    valuation = compute_valuation(inputs)
    pool = pool_from_inputs(inputs)
    you = sell_usd_notional(pool, inputs["positionUsd"])
    whale_tokens = inputs["circulatingSupply"] * WHALE_CIRCULATING_FRACTION
    insider_tokens = inputs["totalSupply"] * INSIDER_TOTAL_FRACTION
    whale = sell_tokens(pool, whale_tokens)
    insiders = sell_tokens(pool, insider_tokens)
    scenarios = [
        {"id": "you", "label": "You sell your position", "tokensSold": you["tokensIn"], "sell": you},
        {"id": "whale", "label": "A 5% whale sells", "tokensSold": whale_tokens, "sell": whale},
        {"id": "insiders", "label": "Insiders dump 20% of supply", "tokensSold": insider_tokens, "sell": insiders},
    ]
    unlocks = unlock_timeline(inputs)
    curve_max = js_max(
        inputs["positionUsd"] * 4,
        whale["sellUsdAtSpot"],
        js_min(insiders["sellUsdAtSpot"], js_max(inputs["poolLiquidityUsd"] * 2, inputs["positionUsd"], 1)),
        1,
    )
    curve = slippage_curve(pool, curve_max)
    risk = score_risk(inputs, valuation, you, insiders)
    return {
        "inputs": inputs,
        "valuation": valuation,
        "pool": pool,
        "you": you,
        "whale": whale,
        "insiders": insiders,
        "scenarios": scenarios,
        "unlocks": unlocks,
        "curve": curve,
        "riskLevel": risk["riskLevel"],
        "riskScore": risk["riskScore"],
    }
