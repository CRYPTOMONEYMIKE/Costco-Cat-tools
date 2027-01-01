"""Faithful port of the Copy-Trader Wallet Audit web app src/lib/copyReplay.ts."""
from .format import median
from .price_path import SLOT_SECONDS, interpolate_price

COPY_DELAYS = [
    {"id": "1b", "label": "1 block", "seconds": SLOT_SECONDS},
    {"id": "2b", "label": "2 blocks", "seconds": SLOT_SECONDS * 2},
    {"id": "5s", "label": "5 seconds", "seconds": 5},
    {"id": "15s", "label": "15 seconds", "seconds": 15},
]


def delay_seconds_for(delay_id):
    for item in COPY_DELAYS:
        if item["id"] == delay_id:
            return item["seconds"]
    return SLOT_SECONDS


def apply_round_trip_fees(raw_return, fee_slippage_pct):
    fee = max(0, fee_slippage_pct) / 100
    entry_mult = 1 + fee
    exit_mult = 1 - fee
    return (1 + raw_return) * (exit_mult / entry_mult) - 1


def simulate_copy_trade(trade, delay_seconds, buy_size_usd, fee_slippage_pct):
    path = trade["pricePath"]
    entry = interpolate_price(path, 0)
    exit_ = interpolate_price(path, trade["holdSeconds"])
    leader_raw = exit_ / entry - 1 if entry > 0 else trade["returnPct"]
    copier_entry = interpolate_price(path, delay_seconds)
    copier_exit = interpolate_price(path, trade["holdSeconds"] + delay_seconds)
    copier_raw = copier_exit / copier_entry - 1 if copier_entry > 0 else 0
    leader_return = apply_round_trip_fees(leader_raw, fee_slippage_pct)
    copier_return = apply_round_trip_fees(copier_raw, fee_slippage_pct)
    return {
        "leaderReturnPct": leader_return,
        "copierReturnPct": copier_return,
        "leaderPnlUsd": buy_size_usd * leader_return,
        "copierPnlUsd": buy_size_usd * copier_return,
    }


def simulate_copy_replay(trades, delay_seconds, buy_size_usd, fee_slippage_pct):
    ordered = sorted(trades, key=lambda t: t["sellTime"])
    leader_curve = [0]
    copier_curve = [0]
    rows = []
    for trade in ordered:
        sim = simulate_copy_trade(trade, delay_seconds, buy_size_usd, fee_slippage_pct)
        leader_curve.append(leader_curve[-1] + sim["leaderPnlUsd"])
        copier_curve.append(copier_curve[-1] + sim["copierPnlUsd"])
        row = {"tradeId": trade["id"], "symbol": trade["symbol"]}
        row.update(sim)
        rows.append(row)
    return {
        "delaySeconds": delay_seconds,
        "buySizeUsd": buy_size_usd,
        "feeSlippagePct": fee_slippage_pct,
        "leaderCurve": leader_curve,
        "copierCurve": copier_curve,
        "leaderPnlUsd": leader_curve[-1],
        "copierPnlUsd": copier_curve[-1],
        "medianCopierReturnPct": median([r["copierReturnPct"] for r in rows]),
        "medianLeaderReturnPct": median([r["leaderReturnPct"] for r in rows]),
        "trades": rows,
    }
