"""Position health analysis (port of approved v2 src/health.ts + src/copy.ts + src/positions.ts)."""
from . import mathx as M
from .vault import is_correlated_vault, token_symbol

NO_ACTIVE_BORROWS = "No active Jupiter Lend borrow positions found for this wallet"


def is_active_borrow_position(position):
    try:
        return int(str(position.get("borrow") or "0")) > 0
    except (ValueError, AttributeError):
        return False


def filter_active_borrow_positions(positions):
    return [p for p in positions if isinstance(p, dict) and is_active_borrow_position(p)]


def debt_usd_value(debt_ui, vault, oracle_ui, collateral_usd):
    if debt_ui <= 0:
        return 0.0
    priced = debt_ui * M.token_usd_price((vault.get("borrowToken") or {}).get("price"))
    if priced > 0:
        return priced
    if oracle_ui > 0:
        return debt_ui  # oracle already quotes collateral in debt units
    return collateral_usd


def build_plain_english_summary(i):
    put_in = "You put in %s %s (~%s) and borrowed %s %s (~%s)." % (
        M.format_amount(i["collateral_ui"]), i["collateral_symbol"], M.format_usd(i["collateral_usd"]),
        M.format_amount(i["debt_ui"]), i["debt_symbol"], M.format_usd(i["debt_usd"]))
    ratios = "Your loan is %s of your collateral, and liquidation starts at %s." % (
        M.format_pct(i["ltv_pct"]), M.format_pct(i["liquidation_threshold_pct"]))
    penalty = "If that happens, a %s penalty comes out of your collateral." % M.format_pct(i["liquidation_penalty_pct"])

    if i["debt_ui"] <= 0:
        return put_in + " Nothing is borrowed, so there is no liquidation risk on this loan."

    if i["verdict"]["band"] == "liquidatable":
        already_past = i["ltv_pct"] >= i["liquidation_threshold_pct"]
        status = ("This loan is already at or past the liquidation line." if already_past
                  else "Jupiter Lend marks this position as liquidated.")
        if i["correlated"]:
            return ("%s %s %s Because %s and %s move together, the risk is the collateral-to-debt ratio, "
                    "not a dollar-price drop. %s" % (put_in, ratios, status, i["collateral_symbol"], i["debt_symbol"], penalty))
        return "%s %s %s %s" % (put_in, ratios, status, penalty)

    drop_pct = max(0.0, i["drop_buffer"] * 100)
    if i["correlated"]:
        ratio_text = ("the vault ratio" if i["liquidation_oracle"] is None else
                      "about %s %s per %s" % (M.format_amount(i["liquidation_oracle"], 6), i["debt_symbol"], i["collateral_symbol"]))
        shared = "SOL" if i["debt_symbol"] == "SOL" else "the shared asset"
        return ("%s %s This is a correlated vault, so a dollar move in %s does not by itself push you toward liquidation. "
                "The %s-to-%s ratio would have to fall about %s (to %s) before liquidation. "
                "Borrow interest creeping up can also shrink that cushion. %s" % (
                    put_in, ratios, shared, i["collateral_symbol"], i["debt_symbol"], M.format_pct(drop_pct), ratio_text, penalty))
    price_text = "the liquidation price" if i["liquidation_price_usd"] is None else "~" + M.format_usd(i["liquidation_price_usd"])
    return "%s %s %s would have to fall about %s (to %s) before liquidation. %s" % (
        put_in, ratios, i["collateral_symbol"], M.format_pct(drop_pct), price_text, penalty)


def correlated_explainer(collateral_symbol, debt_symbol):
    return ("This vault is correlated: %s and %s are meant to stay in step. A dollar move in a shared asset usually "
            "moves both sides together, so the real risk is the collateral-to-debt ratio, for example a %s/%s peg slip, "
            "or the borrow interest rate creeping up." % (collateral_symbol, debt_symbol, collateral_symbol, debt_symbol))


def analyze_amounts(vault, collateral_ui, debt_ui, is_liquidated=False):
    correlated = is_correlated_vault(vault)
    oracle_ui = M.vault_oracle_ui(vault)
    collateral_symbol = token_symbol(vault.get("supplyToken"))
    debt_symbol = token_symbol(vault.get("borrowToken"))
    collateral_usd = collateral_ui * M.token_usd_price((vault.get("supplyToken") or {}).get("price"))
    debt_usd = debt_usd_value(debt_ui, vault, oracle_ui, collateral_usd)
    lt_ratio = M.param_to_ratio(vault.get("liquidationThreshold"))
    ltv = M.loan_to_value(collateral_ui, debt_ui, oracle_ui)
    liq_oracle = M.liquidation_oracle_price(collateral_ui, debt_ui, lt_ratio)
    debt_price = M.token_usd_price((vault.get("borrowToken") or {}).get("price"))
    if liq_oracle is None:
        liq_price_usd = None
    else:
        liq_price_usd = liq_oracle * debt_price if debt_price > 0 else liq_oracle
    verdict = M.classify_health(ltv, lt_ratio, bool(is_liquidated))
    summary = build_plain_english_summary({
        "collateral_ui": collateral_ui, "debt_ui": debt_ui, "collateral_usd": collateral_usd, "debt_usd": debt_usd,
        "collateral_symbol": collateral_symbol, "debt_symbol": debt_symbol,
        "ltv_pct": ltv * 100, "liquidation_threshold_pct": M.param_to_percent(vault.get("liquidationThreshold")),
        "drop_buffer": verdict["drop_buffer"], "liquidation_price_usd": liq_price_usd, "liquidation_oracle": liq_oracle,
        "liquidation_penalty_pct": M.bps_to_percent(vault.get("liquidationPenalty")), "correlated": correlated,
        "verdict": verdict,
    })
    return {
        "vault": vault, "correlated": correlated, "collateral_ui": collateral_ui, "debt_ui": debt_ui,
        "collateral_usd": collateral_usd, "debt_usd": debt_usd, "oracle_ui": oracle_ui,
        "ltv": ltv, "ltv_pct": ltv * 100,
        "collateral_factor_pct": M.param_to_percent(vault.get("collateralFactor")),
        "liquidation_threshold_pct": M.param_to_percent(vault.get("liquidationThreshold")),
        "liquidation_penalty_pct": M.bps_to_percent(vault.get("liquidationPenalty")),
        "liquidation_oracle": liq_oracle, "liquidation_price_usd": liq_price_usd,
        "drop_buffer": verdict["drop_buffer"], "verdict": verdict, "summary": summary,
        "stress": M.build_stress_table(ltv, lt_ratio, correlated),
    }


def analyze_position(position):
    vault = position.get("vault") or {}
    collateral_ui = M.raw_to_ui(position.get("supply"), (vault.get("supplyToken") or {}).get("decimals", 0))
    debt_raw = M.total_debt_raw(position.get("borrow"), position.get("dustBorrow"))
    debt_ui = M.raw_to_ui(str(debt_raw), (vault.get("borrowToken") or {}).get("decimals", 0))
    out = analyze_amounts(vault, collateral_ui, debt_ui, bool(position.get("isLiquidated")))
    out["position"] = position
    out["collateral_symbol"] = token_symbol(vault.get("supplyToken"))
    out["debt_symbol"] = token_symbol(vault.get("borrowToken"))
    return out


SORT_RANK = {"liquidatable": 0, "danger": 1, "watch": 2, "safe": 3}


def analyze_positions(positions):
    active = filter_active_borrow_positions(positions or [])
    healths = [analyze_position(p) for p in active if isinstance(p.get("vault"), dict)]
    healths.sort(key=lambda h: (SORT_RANK[h["verdict"]["band"]], -h["ltv_pct"] if h["ltv_pct"] == h["ltv_pct"] else 0))
    return healths
