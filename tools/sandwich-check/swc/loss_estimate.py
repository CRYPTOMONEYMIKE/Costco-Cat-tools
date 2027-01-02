"""Loss estimate and display formatting (port of approved sandwich-check web v2 src/lib/lossEstimate.ts).

Keeps the v2 fixes: USDC-only hero shows no leading "0 SOL", multi-hit hero sums SOL and USD across all hits, and
sub-cent USD amounts keep up to 6 decimals (e.g. $0.0004).
"""
import math

from .jsnum import to_fixed


def estimate_mev_loss(bot_profit_sol, sol_usd_price=None):
    estimated_sol = max(0, bot_profit_sol) if isinstance(bot_profit_sol, (int, float)) and math.isfinite(
        bot_profit_sol) else 0
    price = sol_usd_price
    estimated_usd = (estimated_sol * price if isinstance(price, (int, float)) and not isinstance(price, bool)
                     and math.isfinite(price) and price > 0 else None)
    return {
        "label": "Estimated MEV loss",
        "estimatedSol": estimated_sol,
        "estimatedUsd": estimated_usd,
        "note": "Estimated from the bot's profit on the front-run and back-run. This is not an exact wallet debit.",
    }


def format_sol(amount):
    if not isinstance(amount, (int, float)) or not math.isfinite(amount):
        return "0"
    if amount == 0:
        return "0"
    digits = 4 if amount >= 1 else (6 if amount >= 0.001 else 9)
    s = to_fixed(amount, digits)
    # JS: .replace(/\.?0+$/, "")
    import re
    return re.sub(r"\.?0+$", "", s)


def format_usd(amount):
    if not isinstance(amount, (int, float)) or not math.isfinite(amount):
        return "$0.00"
    a = abs(amount)
    if 0 < a < 0.01:
        import re
        trimmed = re.sub(r"\.$", "", re.sub(r"0+$", "", to_fixed(a, 6)))
        return ("-" if amount < 0 else "") + "$" + trimmed
    # en-US currency, maximumFractionDigits 2 (minimum 2 for currency style)
    s = "{:,.2f}".format(a)
    return ("-" if amount < 0 else "") + "$" + s


def format_hero_loss(hits):
    total_sol = 0
    for h in hits:
        total_sol += h.get("estimatedLossSol") or 0
    usd_parts = [h.get("estimatedLossUsd") for h in hits
                 if isinstance(h.get("estimatedLossUsd"), (int, float)) and not isinstance(h.get("estimatedLossUsd"), bool)
                 and math.isfinite(h.get("estimatedLossUsd"))]
    total_usd = sum(usd_parts) if usd_parts else None
    if total_sol == 0 and total_usd is not None:
        amount = format_usd(total_usd)
    else:
        amount = format_sol(total_sol) + " SOL"
        if total_usd is not None:
            amount += " \u00b7 " + format_usd(total_usd)
    detail = ("Total across %d sandwiches. Estimated from each bot's profit. This is not an exact wallet debit."
              % len(hits)) if len(hits) > 1 else \
        "Estimated from the bot's profit. This is not an exact wallet debit."
    return {"amount": amount, "detail": detail}
