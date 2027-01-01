"""Exit Ladder math: faithful Python port of the approved web v2 src/lib/math.ts.

Source: the Costco Cat Exit-Ladder Trade Planner web v2 that Kepler #2 APPROVED / GOOD TO PUBLISH on Dec 23 2026
(/workspace/tools/exit-ladder/web_src_v2). Keeps the v2 fixes: computeFeeDrag(0) -> cashOutlayUsd 0; percent-mode
2 * priority-fee floor for the $0-position note; targetMcap <= 0 rejected in mcap mode; headline risk % aligned
with position.maxLossUsd.

JavaScript number semantics are reproduced where they matter (Math.round half-up, toFixed, toLocaleString).
"""
import math as _m

DRAWDOWN_STEPS = [10, 20, 25, 30, 40, 50, 60, 70, 75, 80, 90, 95]
NAN = float("nan")
INF = float("inf")


def is_finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and _m.isfinite(v)


def js_round(x):
    """Math.round: nearest integer, halves toward +infinity."""
    return _m.floor(x + 0.5)


def clamp(value, lo, hi):
    if not is_finite(value):
        return lo
    return min(hi, max(lo, value))


def finite_or(value, fallback=0):
    return value if is_finite(value) else fallback


def rate_from_pct(pct):
    return clamp(finite_or(pct) / 100, 0, 0.95)


def priority_fee_usd(fees):
    return max(0, finite_or(fees.get("priorityFeeSol"))) * max(0, finite_or(fees.get("solPriceUsd")))


def retention(fees):
    return (1 - rate_from_pct(fees.get("botFeePct"))) * (1 - rate_from_pct(fees.get("slippagePct")))


def risk_budget_usd(inputs):
    bankroll = max(0, finite_or(inputs.get("bankrollUsd")))
    if inputs.get("riskMode") == "maxLoss":
        return clamp(finite_or(inputs.get("maxLossUsd")), 0, bankroll)
    return bankroll * clamp(finite_or(inputs.get("riskPct")), 0, 100) / 100


def stop_fraction(inputs):
    if inputs.get("stopMode") == "rugZero":
        return 1
    return clamp(finite_or(inputs.get("stopLossPct")) / 100, 0.01, 1)


def _pos(v):
    """JS truthiness + > 0 check: value && value > 0."""
    return is_finite(v) and v > 0


def compute_fee_drag(position_usd, fees):
    position = max(0, finite_or(position_usd))
    pri = priority_fee_usd(fees)
    keep = retention(fees)
    if position <= 0:
        return {
            "priorityFeeUsd": pri, "buyRetention": keep, "sellRetention": keep, "cashOutlayUsd": 0,
            "tokensMidValueUsd": 0, "immediateSellNetUsd": 0, "roundTripDragUsd": 0,
            "roundTripDragPctOfPosition": 0, "roundTripDragPctOfCash": 0,
        }
    cash_outlay = position + pri
    tokens_mid = position * keep
    immediate_sell_net = max(0, tokens_mid * keep - pri)
    drag = cash_outlay - immediate_sell_net
    pct_pos = (drag / position) * 100
    pct_cash = (drag / cash_outlay) * 100 if cash_outlay > 0 else 0
    return {
        "priorityFeeUsd": pri, "buyRetention": keep, "sellRetention": keep,
        "cashOutlayUsd": cash_outlay, "tokensMidValueUsd": tokens_mid,
        "immediateSellNetUsd": immediate_sell_net, "roundTripDragUsd": drag,
        "roundTripDragPctOfPosition": pct_pos if is_finite(pct_pos) else 0,
        "roundTripDragPctOfCash": pct_cash if is_finite(pct_cash) else 0,
    }


def size_position(inputs):
    bankroll = max(0, finite_or(inputs.get("bankrollUsd")))
    budget = risk_budget_usd(inputs)
    stop = stop_fraction(inputs)
    pri = priority_fee_usd(inputs["fees"])
    keep = retention(inputs["fees"])
    notes = []

    position = 0.0
    if inputs.get("stopMode") == "rugZero":
        # A full rug means the sell never fills, so the whole cash outlay is lost.
        position = budget - pri
        notes.append("Rug-zero mode sizes the trade so a 100% wipe stays inside your max-loss budget, including the buy-side priority fee.")
    else:
        denom = 1 - keep * keep * (1 - stop)
        if denom > 0:
            position = (budget - 2 * pri) / denom
        notes.append("Stop-loss sizing assumes the stop fills and both the buy and the stop-sell pay bot fees, slippage, and a priority fee.")

    max_affordable = max(0, bankroll - pri)
    if position > max_affordable:
        position = max_affordable
        notes.append("Position was capped so the buy plus priority fee fits inside the bankroll.")
    position = max(0, position)

    cash_outlay = position + pri if position > 0 else 0
    max_loss = 0.0
    if position > 0:
        if inputs.get("stopMode") == "rugZero":
            max_loss = cash_outlay
        else:
            stop_sell_net = position * keep * (1 - stop) * keep - pri
            max_loss = cash_outlay - stop_sell_net

    pos_pct = (cash_outlay / bankroll) * 100 if bankroll > 0 else 0
    loss_pct = (max_loss / bankroll) * 100 if bankroll > 0 else 0
    warning = sizing_warning(pos_pct, loss_pct, inputs.get("stopMode"))

    entry_price = inputs.get("entryPriceUsd") if _pos(inputs.get("entryPriceUsd")) else None
    tokens_bought = (position * keep) / entry_price if entry_price else None

    if position <= 0 and bankroll > 0:
        fee_floor = pri if inputs.get("stopMode") == "rugZero" else 2 * pri
        if budget <= 0:
            notes.append("The risk budget is $0, so the planned position is $0.")
        elif budget <= fee_floor:
            notes.append("Priority fees already use up the risk budget, so the planned position is $0.")
        else:
            notes.append("The planned position is $0 after fees and the bankroll cap.")

    return {
        "riskBudgetUsd": budget, "stopFraction": stop, "positionUsd": position, "cashOutlayUsd": cash_outlay,
        "positionPctOfBankroll": pos_pct, "maxLossUsd": max_loss, "maxLossPctOfBankroll": loss_pct,
        "tokensBought": tokens_bought, "warningLevel": warning["level"], "warningTitle": warning["title"],
        "warningDetail": warning["detail"], "notes": notes,
    }


def sizing_warning(pos_pct, loss_pct, stop_mode):
    if pos_pct >= 25 or loss_pct >= 15:
        return {"level": "red", "title": "Over-sized position",
                "detail": "This plan puts %.1f%% of the bankroll into one trade. One bad exit can punch a hole that takes many wins to repair. Cut the size before you buy." % pos_pct}
    if pos_pct >= 10 or loss_pct >= 5:
        return {"level": "amber", "title": "Large slice of the bankroll",
                "detail": "This trade uses %.1f%% of the bankroll. That can be fine for a planned swing, and it is aggressive for a fresh launch." % pos_pct}
    if stop_mode == "rugZero":
        return {"level": "ok", "title": "Sized for a stop that may never fill",
                "detail": "Rug-zero mode treats the whole cash outlay as the max loss, because a thin memecoin can gap through any stop."}
    return {"level": "ok", "title": "Position size is inside a cautious band",
            "detail": "The planned cash outlay stays under 10% of the bankroll, and the max loss stays under 5%."}


def validate_ladder(rungs):
    errors = []
    allocated = 0.0
    if len(rungs) == 0:
        errors.append("Add at least one take-profit rung, or keep the whole bag as a moonbag on purpose.")
    for rung in rungs:
        label = rung.get("label") or "A rung"
        sp = rung.get("sellPct")
        mult = rung.get("multiplier")
        tm = rung.get("targetMcap")
        if not is_finite(sp) or sp < 0:
            errors.append("%s needs a sell percent of 0 or more." % label)
        if not is_finite(mult) or mult <= 0:
            errors.append("%s needs a target multiplier above 0." % label)
        if rung.get("targetMode") == "mcap" and (not is_finite(tm) or tm <= 0):
            errors.append("%s needs a target market cap above 0." % label)
        if is_finite(tm) and tm < 0:
            errors.append("%s needs a target market cap of 0 or more." % label)
        allocated += max(0, finite_or(sp))
    if allocated > 100 + 1e-9:
        errors.append("Take-profit sells add up to %.2f%%. They must not exceed 100%% of the bag." % allocated)
    return {"valid": len(errors) == 0, "allocatedPct": allocated, "moonbagPct": max(0, 100 - allocated), "errors": errors}


def resolve_multiplier(rung, entry_mcap):
    tm = rung.get("targetMcap")
    if rung.get("targetMode") == "mcap" and _pos(entry_mcap) and is_finite(tm) and tm > 0:
        return tm / entry_mcap
    return rung.get("multiplier")


def build_ladder(inputs, position):
    check = validate_ladder(inputs["rungs"])
    if not check["valid"] or position["positionUsd"] <= 0:
        errors = list(check["errors"])
        if position["positionUsd"] <= 0:
            errors.append("Set a bankroll and risk budget so there is a position to ladder.")
        return {"valid": check["valid"] and position["positionUsd"] > 0, "allocatedPct": check["allocatedPct"],
                "moonbagPct": check["moonbagPct"], "errors": errors, "rungs": [], "houseMoneyRungId": None,
                "houseMoneyMultiplier": None, "classicInitialOutRungId": None, "totalNetIfLadderCompletesUsd": 0}

    keep = retention(inputs["fees"])
    pri = priority_fee_usd(inputs["fees"])
    entry_price = inputs.get("entryPriceUsd") if _pos(inputs.get("entryPriceUsd")) else None
    entry_mcap = inputs.get("entryMcapUsd") if _pos(inputs.get("entryMcapUsd")) else None
    tokens_bought = position["tokensBought"]
    cash_outlay = position["cashOutlayUsd"]

    remaining_pct = 100.0
    cum_net = 0.0
    cum_gross = 0.0
    house_id = None
    house_mult = None
    classic_id = None
    rungs = []
    for index, rung in enumerate(inputs["rungs"]):
        mult = resolve_multiplier(rung, entry_mcap)
        sell_pct = max(0, rung["sellPct"])
        sold = sell_pct / 100
        remaining_pct = max(0, remaining_pct - sell_pct)

        gross = position["positionUsd"] * keep * sold * mult
        sell_costs = gross * (1 - keep) + pri
        net = max(0, gross * keep - pri)
        fees_slip = gross - net
        cost_basis = cash_outlay * sold
        net_profit = net - cost_basis

        cum_net += net
        cum_gross += position["positionUsd"] * sold * mult

        is_house = house_id is None and cum_net + 1e-9 >= cash_outlay
        if is_house:
            house_id = rung["id"]
            house_mult = mult
        is_classic = classic_id is None and cum_gross + 1e-9 >= position["positionUsd"]
        if is_classic:
            classic_id = rung["id"]

        rem = remaining_pct / 100
        moon_mid = position["positionUsd"] * keep * rem * mult
        moon_net = max(0, moon_mid * keep - pri) if rem > 0 else 0

        rungs.append({
            "id": rung["id"], "label": rung.get("label") or "Rung %d" % (index + 1), "multiplier": mult,
            "targetPriceUsd": entry_price * mult if entry_price else None,
            "targetMcapUsd": entry_mcap * mult if entry_mcap else (rung.get("targetMcap") if rung.get("targetMode") == "mcap" else None),
            "sellPct": sell_pct,
            "tokensSold": None if tokens_bought is None else tokens_bought * sold,
            "grossProceedsUsd": gross,
            "feesAndSlippageUsd": fees_slip if sell_costs > 0 else max(fees_slip, 0),  # same as web v2 Math.max(x, sellCosts > 0 ? x : 0)
            "netProceedsUsd": net, "costBasisUsd": cost_basis, "netProfitUsd": net_profit,
            "cumulativeNetUsd": cum_net, "cumulativeGrossUsd": cum_gross, "remainingPct": remaining_pct,
            "remainingTokens": None if tokens_bought is None else tokens_bought * rem,
            "moonbagMidValueUsd": moon_mid, "moonbagNetIfSoldUsd": moon_net,
            "isHouseMoney": is_house, "isClassicInitialOut": is_classic,
        })

    return {"valid": True, "allocatedPct": check["allocatedPct"], "moonbagPct": check["moonbagPct"], "errors": [],
            "rungs": rungs, "houseMoneyRungId": house_id, "houseMoneyMultiplier": house_mult,
            "classicInitialOutRungId": classic_id, "totalNetIfLadderCompletesUsd": cum_net}


def sell_pct_to_recover_cash(inputs, position, multiplier):
    if position["positionUsd"] <= 0 or not (multiplier > 0):
        return None
    keep = retention(inputs["fees"])
    pri = priority_fee_usd(inputs["fees"])
    net_full = position["positionUsd"] * keep * multiplier * keep
    if net_full <= 0:
        return None
    needed = ((position["cashOutlayUsd"] + pri) / net_full) * 100
    if not is_finite(needed) or needed <= 0:
        return None
    return needed


def recovery_gain_pct(drop_pct):
    drop = finite_or(drop_pct) / 100
    if drop <= 0:
        return 0
    if drop >= 1:
        return INF
    return (drop / (1 - drop)) * 100


def drawdown_table(steps=None):
    steps = DRAWDOWN_STEPS if steps is None else steps
    return [{"dropPct": d, "remainingPct": max(0, 100 - d), "gainToRecoverPct": recovery_gain_pct(d)} for d in steps]


def rugs_until_drawdown(bankroll_usd, loss_per_rug_usd, drop_pct):
    bankroll = max(0, finite_or(bankroll_usd))
    loss = max(0, finite_or(loss_per_rug_usd))
    if bankroll <= 0:
        return 0
    if loss <= 0:
        return INF
    allowed = bankroll * clamp(finite_or(drop_pct), 0, 100) / 100
    return _m.floor(allowed / loss + 1e-9)


def rug_survival(bankroll_usd, loss_per_full_rug_usd):
    bankroll = max(0, finite_or(bankroll_usd))
    loss = max(0, finite_or(loss_per_full_rug_usd))
    after = max(0, bankroll - loss)
    return {"lossPerFullRugUsd": loss, "rugsBeforeDrop25": rugs_until_drawdown(bankroll, loss, 25),
            "rugsBeforeDrop50": rugs_until_drawdown(bankroll, loss, 50),
            "rugsBeforeDrop75": rugs_until_drawdown(bankroll, loss, 75),
            "bankrollAfterOneRugUsd": after,
            "bankrollAfterOneRugPct": (after / bankroll) * 100 if bankroll > 0 else 0}


def _js_fixed(x, digits):
    """Number.prototype.toFixed for a non-negative finite x (round half away from zero on the exact value)."""
    from decimal import Decimal, ROUND_HALF_UP
    q = Decimal(1).scaleb(-digits)
    return str(Decimal(x).quantize(q, rounding=ROUND_HALF_UP))


def format_plain_usd(value):
    a = abs(value)
    digits = 0 if (is_finite(value) and float(value).is_integer()) or a >= 100 else (2 if a >= 1 else 4)
    # JS toLocaleString rounds half away from zero (Python format() rounds half to even).
    from decimal import Decimal, ROUND_HALF_UP
    a = float(Decimal(a).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP))
    formatted = "{:,.{d}f}".format(a, d=digits)
    return "%s$%s" % ("-" if value < 0 else "", formatted)


def trim_num(value):
    if not is_finite(value):
        return "\u2014"
    rounded = js_round(value * 100) / 100
    if float(rounded).is_integer():
        return str(int(rounded)) if abs(rounded) < 1e21 else repr(rounded)
    s = _js_fixed(abs(rounded), 2)
    if s.endswith("0"):
        s = s[:-1]
    if s.endswith("."):
        s = s[:-1]
    return ("-" if rounded < 0 else "") + s


def build_headline(inputs, position, ladder):
    bankroll = format_plain_usd(inputs.get("bankrollUsd"))
    risk_usd = position["maxLossUsd"]
    b = inputs.get("bankrollUsd")
    risk_pct = (risk_usd / b) * 100 if is_finite(b) and b > 0 else 0
    risk_label = trim_num(risk_pct) + "%"
    loss_label = format_plain_usd(risk_usd)
    symbol = (inputs.get("tokenSymbol") or "").strip() or "this token"

    action = "Set a take-profit ladder so you know where cash comes back."
    if ladder["houseMoneyMultiplier"]:
        moon = " so the rest is a stress-free moonbag" if ladder["moonbagPct"] > 0 else " so the rest of the plan is profit"
        action = "pull your initial out at %sx%s" % (trim_num(ladder["houseMoneyMultiplier"]), moon)
    elif ladder["valid"] and position["positionUsd"] > 0:
        action = "this ladder never fully returns your cash after fees \u2014 raise a rung or sell a bigger first slice"

    headline = "Risking %s of your %s bankroll (%s max loss) \u2014 %s" % (risk_label, bankroll, loss_label, action)
    if inputs.get("stopMode") == "rugZero":
        stop_text = "Stops are treated as unable to fill, so the max loss is the whole cash outlay."
    else:
        stop_text = "The stop is %s%% below entry, and the size is solved so a filled stop stays inside the max-loss budget after fees." % trim_num(inputs.get("stopLossPct"))
    subhead = "%s: position %s (%s%% of bankroll). %s" % (symbol, format_plain_usd(position["positionUsd"]), trim_num(position["positionPctOfBankroll"]), stop_text)
    return {"headline": headline, "subhead": subhead}


def plan_trade(inputs):
    position = size_position(inputs)
    fees = compute_fee_drag(position["positionUsd"], inputs["fees"])
    ladder = build_ladder(inputs, position)
    survival = rug_survival(inputs.get("bankrollUsd"), position["cashOutlayUsd"])
    h = build_headline(inputs, position, ladder)
    return {"inputs": inputs, "fees": fees, "position": position, "ladder": ladder,
            "drawdowns": drawdown_table(), "survival": survival, "headline": h["headline"], "subhead": h["subhead"]}
