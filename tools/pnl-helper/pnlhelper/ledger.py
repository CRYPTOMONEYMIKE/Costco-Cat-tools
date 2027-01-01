"""Turn parsed Solana transactions into swap / transfer events and a FIFO cost-basis PnL estimate.

Everything is valued in SOL, taken from the SOL (or USDC/USDT, converted at today's SOL price) that actually moved
in the same transaction. That gives long-tail coins a real cost basis instead of the $0 basis some tax apps show.
Read-only math only; no network here."""
import datetime

WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
STABLES = {USDC: "USDC", USDT: "USDT"}
LAMPORTS = 1_000_000_000
DUST_SOL = 0.00001          # SOL moves smaller than this are treated as no payment
DUST_STABLE = 0.01          # stable-coin moves smaller than this are treated as no payment
TOKEN_EPS = 1e-12


def _keys(raw):
    out = []
    for item in raw if isinstance(raw, list) else []:
        if isinstance(item, str):
            out.append(item)
        elif isinstance(item, dict):
            out.append(str(item.get("pubkey") or ""))
        else:
            out.append("")
    return out


def _ui(bal):
    ui = bal.get("uiTokenAmount") if isinstance(bal, dict) else None
    if not isinstance(ui, dict):
        return 0.0
    s = ui.get("uiAmountString")
    if isinstance(s, str):
        try:
            return float(s)
        except ValueError:
            return 0.0
    v = ui.get("uiAmount")
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0


def _token_map(bals, owner):
    m = {}
    for bal in bals if isinstance(bals, list) else []:
        if not isinstance(bal, dict) or bal.get("owner") != owner or not bal.get("mint"):
            continue
        m[bal["mint"]] = m.get(bal["mint"], 0.0) + _ui(bal)
    return m


def _num(lst, i):
    try:
        v = lst[i]
    except (IndexError, TypeError, KeyError):
        return 0
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def parse_tx(signature, raw, wallet, fallback_time=None):
    """Extract the wallet's SOL / token changes from one getTransaction (jsonParsed) result."""
    if not isinstance(raw, dict):
        return None
    meta = raw.get("meta")
    tx = raw.get("transaction")
    msg = tx.get("message") if isinstance(tx, dict) else None
    if not isinstance(meta, dict) or not isinstance(msg, dict):
        return None
    keys = _keys(msg.get("accountKeys"))
    # Loaded address-table accounts (versioned tx) come after the static keys, writable first.
    loaded = meta.get("loadedAddresses")
    if isinstance(loaded, dict):
        keys += [str(k) for k in (loaded.get("writable") or [])] + [str(k) for k in (loaded.get("readonly") or [])]
    try:
        idx = keys.index(wallet)
    except ValueError:
        idx = -1
    fee = _num([meta.get("fee")], 0) / LAMPORTS
    fee_payer = idx == 0
    native = (_num(meta.get("postBalances"), idx) - _num(meta.get("preBalances"), idx)) / LAMPORTS if idx >= 0 else 0.0
    pre = _token_map(meta.get("preTokenBalances"), wallet)
    post = _token_map(meta.get("postTokenBalances"), wallet)
    deltas = {}
    for mint in list(pre) + [m for m in post if m not in pre]:
        d = post.get(mint, 0.0) - pre.get(mint, 0.0)
        if abs(d) > TOKEN_EPS:
            deltas[mint] = d
    bt = raw.get("blockTime")
    if not isinstance(bt, (int, float)):
        bt = fallback_time
    return {
        "signature": signature,
        "time": int(bt) if isinstance(bt, (int, float)) else None,
        "failed": meta.get("err") is not None,
        "in_accounts": idx >= 0,
        "fee_paid": fee if fee_payer else 0.0,
        "native_delta": native,
        "token_deltas": deltas,
    }


def classify(p, sol_usd):
    """Classify one parsed tx. Returns a list of events (usually 0 or 1; token-to-token swaps give 2)."""
    if p is None:
        return []
    base = {"signature": p["signature"], "time": p["time"], "fee_sol": p["fee_paid"]}
    if p["failed"]:
        return [dict(base, kind="failed", mint=None, amount=0.0, sol=0.0)]
    deltas = dict(p["token_deltas"])
    wsol = deltas.pop(WSOL, 0.0)
    stable = sum(deltas.pop(m, 0.0) for m in list(STABLES) if m in deltas)
    # SOL spent/received, with the network fee added back so the fee is not counted as part of the trade price.
    sol_flow = p["native_delta"] + p["fee_paid"] + wsol
    if abs(stable) >= DUST_STABLE and sol_usd:
        sol_flow += stable / sol_usd
    toks = [(m, d) for m, d in deltas.items() if abs(d) > TOKEN_EPS]
    ups = [(m, d) for m, d in toks if d > 0]
    downs = [(m, d) for m, d in toks if d < 0]
    paid = sol_flow < -DUST_SOL
    got = sol_flow > DUST_SOL
    if len(ups) == 1 and not downs:
        m, d = ups[0]
        if paid:
            return [dict(base, kind="buy", mint=m, amount=d, sol=-sol_flow)]
        return [dict(base, kind="transfer_in", mint=m, amount=d, sol=0.0)]
    if len(downs) == 1 and not ups:
        m, d = downs[0]
        if got:
            return [dict(base, kind="sell", mint=m, amount=-d, sol=sol_flow)]
        return [dict(base, kind="transfer_out", mint=m, amount=-d, sol=0.0)]
    if len(ups) == 1 and len(downs) == 1 and not paid and not got:
        (mi, di), (mo, do) = ups[0], downs[0]
        return [dict(base, kind="swap_out", mint=mo, amount=-do, sol=0.0, other=mi),
                dict(base, kind="swap_in", mint=mi, amount=di, sol=0.0, other=mo, fee_sol=0.0)]
    if not toks and abs(wsol) <= TOKEN_EPS and abs(stable) < DUST_STABLE:
        if p["native_delta"] < 0 or p["fee_paid"]:
            return [dict(base, kind="sol_out" if p["native_delta"] + p["fee_paid"] < -DUST_SOL else "fee_only",
                         mint=None, amount=0.0, sol=p["native_delta"])]
        if p["native_delta"] > 0:
            return [dict(base, kind="sol_in", mint=None, amount=0.0, sol=p["native_delta"])]
        return []
    return [dict(base, kind="other", mint=None, amount=0.0, sol=sol_flow,
                 mints=[m for m, _ in toks])]


def _take_lots(lots, qty):
    """FIFO: remove qty from lots. Returns (known_qty, known_cost_sol, unknown_qty)."""
    known_qty = known_cost = unknown_qty = 0.0
    left = qty
    while left > TOKEN_EPS and lots:
        lot = lots[0]
        take = min(left, lot["qty"])
        if lot["cost_per"] is None:
            unknown_qty += take
        else:
            known_qty += take
            known_cost += take * lot["cost_per"]
        lot["qty"] -= take
        left -= take
        if lot["qty"] <= TOKEN_EPS:
            lots.pop(0)
    if left > TOKEN_EPS:
        # More sold than the scan ever saw bought: bought before the scan window (or missing history).
        unknown_qty += left
    return known_qty, known_cost, unknown_qty


def build_pnl(events, year_start):
    """FIFO cost basis over events (any order; sorted oldest first here).

    Realized PnL counts only sells at or after year_start. Buys before year_start still set the cost basis."""
    evs = sorted(events, key=lambda e: (e.get("time") or 0))
    lots = {}
    tokens = {}
    totals = {"realized_sol": 0.0, "wins_sol": 0.0, "losses_sol": 0.0, "sells": 0, "buys": 0,
              "winning_sells": 0, "losing_sells": 0, "swaps": 0, "fees_sol": 0.0, "failed_txs": 0,
              "unknown_basis_sells": 0, "unknown_basis_proceeds_sol": 0.0, "coin_for_coin_swaps": 0,
              "transfers_in": 0, "transfers_out": 0, "other": 0, "pre_year_events": 0}

    def tok(m):
        if m not in tokens:
            tokens[m] = {"mint": m, "realized_sol": 0.0, "buys": 0, "sells": 0, "bought_sol": 0.0, "sold_sol": 0.0,
                         "unknown_basis_sells": 0, "unknown_proceeds_sol": 0.0}
        return tokens[m]

    pending_swap = {}
    for e in evs:
        t = e.get("time") or 0
        in_year = t >= year_start
        k = e["kind"]
        if in_year:
            totals["fees_sol"] += e.get("fee_sol") or 0.0
        else:
            totals["pre_year_events"] += 1
        m = e.get("mint")
        if k == "failed":
            if in_year:
                totals["failed_txs"] += 1
            continue
        if k == "buy":
            lots.setdefault(m, []).append({"qty": e["amount"], "cost_per": e["sol"] / e["amount"] if e["amount"] else None})
            if in_year:
                totals["buys"] += 1
                totals["swaps"] += 1
                tk = tok(m)
                tk["buys"] += 1
                tk["bought_sol"] += e["sol"]
        elif k == "sell":
            kq, kc, uq = _take_lots(lots.setdefault(m, []), e["amount"])
            if in_year:
                totals["sells"] += 1
                totals["swaps"] += 1
                tk = tok(m)
                tk["sells"] += 1
                tk["sold_sol"] += e["sol"]
                proceeds_known = e["sol"] * (kq / e["amount"]) if e["amount"] else 0.0
                pnl = proceeds_known - kc
                if kq > TOKEN_EPS:
                    totals["realized_sol"] += pnl
                    tk["realized_sol"] += pnl
                    if pnl >= 0:
                        totals["wins_sol"] += pnl
                        totals["winning_sells"] += 1
                    else:
                        totals["losses_sol"] += pnl
                        totals["losing_sells"] += 1
                if uq > TOKEN_EPS:
                    totals["unknown_basis_sells"] += 1
                    part = e["sol"] * (uq / e["amount"]) if e["amount"] else 0.0
                    totals["unknown_basis_proceeds_sol"] += part
                    tk["unknown_basis_sells"] += 1
                    tk["unknown_proceeds_sol"] += part
        elif k == "transfer_in":
            lots.setdefault(m, []).append({"qty": e["amount"], "cost_per": None})
            if in_year:
                totals["transfers_in"] += 1
        elif k == "transfer_out":
            _take_lots(lots.setdefault(m, []), e["amount"])
            if in_year:
                totals["transfers_out"] += 1
        elif k == "swap_out":
            kq, kc, uq = _take_lots(lots.setdefault(m, []), e["amount"])
            pending_swap[e["signature"]] = (kc, uq > TOKEN_EPS or kq <= TOKEN_EPS)
            if in_year:
                totals["coin_for_coin_swaps"] += 1
                totals["swaps"] += 1
        elif k == "swap_in":
            kc, unknown = pending_swap.pop(e["signature"], (0.0, True))
            lots.setdefault(m, []).append({"qty": e["amount"], "cost_per": None if unknown or not e["amount"]
                                           else kc / e["amount"]})
        elif k == "other":
            if in_year:
                totals["other"] += 1
    open_pos = []
    for m, ls in lots.items():
        qty = sum(l["qty"] for l in ls)
        if qty <= TOKEN_EPS:
            continue
        known = [l for l in ls if l["cost_per"] is not None]
        open_pos.append({"mint": m, "qty": qty, "known_qty": sum(l["qty"] for l in known),
                         "cost_sol": sum(l["qty"] * l["cost_per"] for l in known)})
    ranked = sorted(tokens.values(), key=lambda x: x["realized_sol"])
    totals["top_winners"] = [t for t in reversed(ranked) if t["realized_sol"] > 0][:3]
    totals["top_losers"] = [t for t in ranked if t["realized_sol"] < 0][:3]
    totals["tokens"] = tokens
    totals["open_positions"] = sorted(open_pos, key=lambda x: -x["cost_sol"])
    return totals


def utc_stamp(ts):
    if not isinstance(ts, (int, float)):
        return ""
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
