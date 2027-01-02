"""Sell now vs unstake calculator (port of lst-peg web v1 src/lib/exitCalc.ts).

Kepler #2 optional note 6: the web "Difference vs fair value" compared against gross fair value BEFORE the withdrawal
fee. The Telegram port keeps that number but labels it clearly, and adds the difference against the unstake value
AFTER the withdrawal fee, which is what waiting to unstake actually pays.
"""
import math


def compare_sell_vs_unstake(amount, market_sol_per_lst, fair_sol_per_lst, sol_usd, withdrawal_fee_fraction):
    if not (amount > 0) or not math.isfinite(amount):
        raise ValueError("Enter how many tokens you hold as a number greater than zero.")
    fee_fraction = 0 if withdrawal_fee_fraction is None else withdrawal_fee_fraction
    fee_applied = withdrawal_fee_fraction is not None
    sell_sol = amount * market_sol_per_lst
    fair_sol_gross = amount * fair_sol_per_lst
    unstake_sol = fair_sol_gross * (1 - fee_fraction)
    sell_minus_fair_sol = sell_sol - fair_sol_gross
    sell_minus_unstake_sol = sell_sol - unstake_sol
    spread_pct = ((market_sol_per_lst - fair_sol_per_lst) / fair_sol_per_lst) * 100

    if spread_pct < -1.5:
        takeaway = ("Instant swap is faster, but it sells into the discount. If you can wait about 2-3 days, "
                    "unstaking aims at the on-chain value instead of locking in the depeg.")
    elif spread_pct < -0.5:
        takeaway = ("Selling now is convenient and only a little below fair value. Waiting to unstake is usually "
                    "better if you do not need the SOL today.")
    elif spread_pct <= 0.5:
        takeaway = ("Sell now and unstake are close. Instant swap makes sense if you need SOL today. Unstaking is "
                    "fine if you can wait one epoch.")
    else:
        takeaway = ("The market is paying a premium. An instant swap can capture that extra SOL. Unstaking would "
                    "give you the plain redeemable value after the wait.")
    usd = sol_usd if (sol_usd and math.isfinite(sol_usd)) else None
    return {
        "amount": amount,
        "sellSol": sell_sol, "sellUsd": sell_sol * usd if usd else None,
        "fairSolGross": fair_sol_gross,
        "unstakeSol": unstake_sol, "unstakeUsd": unstake_sol * usd if usd else None,
        "sellMinusFairSol": sell_minus_fair_sol,
        "sellMinusFairUsd": sell_minus_fair_sol * usd if usd else None,
        "sellMinusUnstakeSol": sell_minus_unstake_sol,
        "sellMinusUnstakeUsd": sell_minus_unstake_sol * usd if usd else None,
        "feeApplied": fee_applied, "feeFraction": fee_fraction, "takeaway": takeaway,
    }
