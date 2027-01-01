"""Faithful port of the Copy-Trader Wallet Audit web app src/lib/pnl.ts."""
from .price_path import path_for_hold


def window_seconds(window):
    if window == "7d":
        return 7 * 86400
    if window == "30d":
        return 30 * 86400
    if window == "90d":
        return 90 * 86400
    return None


def filter_trades_by_window(trades, window, now_sec):
    span = window_seconds(window)
    if span is None:
        return list(trades)
    cutoff = now_sec - span
    return [t for t in trades if t["sellTime"] >= cutoff]


def reconstruct_closed_trades(events):
    by_mint = {}
    ordered = sorted(events, key=lambda e: (e["blockTime"], e["slot"]))
    for event in ordered:
        by_mint.setdefault(event["mint"], []).append(event)

    closed = []
    for mint, mint_events in by_mint.items():
        lots = []
        trade_index = 0
        for event in mint_events:
            side = event["side"]
            if side in ("buy", "transfer_in"):
                lots.append({
                    "qty": event["tokenAmount"],
                    "costUsd": event["quoteUsd"] if side == "buy" else 0,
                    "time": event["blockTime"],
                    "slot": event["slot"],
                    "bought": side == "buy",
                    "marketCapUsd": event.get("marketCapUsd"),
                    "liquidityUsd": event.get("liquidityUsd"),
                })
                continue
            if side == "transfer_out":
                remaining = event["tokenAmount"]
                while remaining > 1e-12 and len(lots) > 0:
                    lot = lots[0]
                    take = min(lot["qty"], remaining)
                    frac = 0 if lot["qty"] == 0 else take / lot["qty"]
                    lot["qty"] -= take
                    lot["costUsd"] -= lot["costUsd"] * frac
                    remaining -= take
                    if lot["qty"] <= 1e-12:
                        lots.pop(0)
                continue
            if side != "sell":
                continue

            remaining = event["tokenAmount"]
            cost_usd = 0
            bought_qty = 0
            transferred_qty = 0
            unmatched_qty = 0
            earliest_time = event["blockTime"]
            earliest_slot = event["slot"]
            market_cap = event.get("marketCapUsd")
            liquidity = event.get("liquidityUsd")

            while remaining > 1e-12 and len(lots) > 0:
                lot = lots[0]
                take = min(lot["qty"], remaining)
                frac = 0 if lot["qty"] == 0 else take / lot["qty"]
                cost_usd += lot["costUsd"] * frac
                if lot["bought"]:
                    bought_qty += take
                else:
                    transferred_qty += take
                earliest_time = min(earliest_time, lot["time"])
                earliest_slot = min(earliest_slot, lot["slot"])
                if market_cap is None:
                    market_cap = lot["marketCapUsd"]
                if liquidity is None:
                    liquidity = lot["liquidityUsd"]
                lot["qty"] -= take
                lot["costUsd"] -= lot["costUsd"] * frac
                remaining -= take
                if lot["qty"] <= 1e-12:
                    lots.pop(0)

            if remaining > 1e-12:
                unmatched_qty += remaining
                remaining = 0

            filled = bought_qty + transferred_qty + unmatched_qty
            if filled <= 1e-12:
                continue
            proceeds_usd = event["quoteUsd"] * (filled / event["tokenAmount"])
            basis_known = unmatched_qty <= 1e-12
            pnl_usd = proceeds_usd - cost_usd if basis_known else 0
            if not basis_known:
                return_pct = 0
            elif cost_usd > 0:
                return_pct = pnl_usd / cost_usd
            else:
                return_pct = 1 if proceeds_usd > 0 else 0
            hold_seconds = max(0, event["blockTime"] - earliest_time)
            hold_blocks = max(0, event["slot"] - earliest_slot)
            entry = cost_usd / filled if filled > 0 and cost_usd > 0 else event["priceUsd"]
            exit_ = proceeds_usd / filled if filled > 0 else event["priceUsd"]
            trade_index += 1
            trade = {
                "id": "%s-%d-%s" % (mint, trade_index, event["id"]),
                "mint": mint,
                "symbol": event["symbol"],
                "buyTime": earliest_time,
                "sellTime": event["blockTime"],
                "buySlot": earliest_slot,
                "sellSlot": event["slot"],
                "holdSeconds": hold_seconds,
                "holdBlocks": hold_blocks,
                "tokenAmount": filled,
                "costUsd": cost_usd,
                "proceedsUsd": proceeds_usd,
                "pnlUsd": pnl_usd,
                "returnPct": return_pct,
                "bought": basis_known and transferred_qty <= 1e-12 and cost_usd > 0,
                "transferredIn": transferred_qty > 1e-12,
                "basisKnown": basis_known,
            }
            if market_cap is not None:
                trade["marketCapUsd"] = market_cap
            if liquidity is not None:
                trade["liquidityUsd"] = liquidity
            trade["pricePath"] = path_for_hold(max(entry, 1e-12), max(exit_, 1e-12), hold_seconds, hold_blocks)
            closed.append(trade)

    return sorted(closed, key=lambda t: (t["sellTime"], t["buyTime"]))


def known_basis_trades(trades):
    return [t for t in trades if t["basisKnown"]]


def realized_pnl(trades):
    total = 0
    for t in known_basis_trades(trades):
        total += t["pnlUsd"]
    return total


def win_rate(trades):
    known = known_basis_trades(trades)
    wins = sum(1 for t in known if t["pnlUsd"] > 0)
    losses = sum(1 for t in known if t["pnlUsd"] < 0)
    return {
        "closedCount": len(known),
        "wins": wins,
        "losses": losses,
        "winRate": 0 if len(known) == 0 else wins / len(known),
        "realizedPnlUsd": realized_pnl(known),
    }


def strip_best_trade(trades):
    total = realized_pnl(trades)
    if len(trades) == 0:
        return {
            "totalPnlUsd": 0,
            "bestTradePnlUsd": 0,
            "bestTradeId": None,
            "bestTradeSymbol": None,
            "pnlWithoutBestUsd": 0,
            "pctOfProfitFromBest": 0,
        }
    best = trades[0]
    for trade in trades:
        if trade["pnlUsd"] > best["pnlUsd"]:
            best = trade
    gross = 0
    for t in trades:
        if t["pnlUsd"] > 0:
            gross += t["pnlUsd"]
    denom = total if total > 0 else gross
    pct = best["pnlUsd"] / denom if denom > 0 and best["pnlUsd"] > 0 else 0
    return {
        "totalPnlUsd": total,
        "bestTradePnlUsd": best["pnlUsd"],
        "bestTradeId": best["id"],
        "bestTradeSymbol": best["symbol"],
        "pnlWithoutBestUsd": total - best["pnlUsd"],
        "pctOfProfitFromBest": pct,
    }


def adjusted_pnl_excluding_unbought(trades):
    total = 0
    for t in trades:
        if t["basisKnown"] and not t["transferredIn"]:
            total += t["pnlUsd"]
    return total


def build_audit(trades, window, now_sec, flags):
    windowed = filter_trades_by_window(trades, window, now_sec)
    return {
        "window": window,
        "trades": windowed,
        "winRate": win_rate(windowed),
        "stripOut": strip_best_trade(windowed),
        "flags": flags,
        "adjustedPnlUsd": adjusted_pnl_excluding_unbought(windowed),
        "headlinePnlUsd": realized_pnl(windowed),
    }
