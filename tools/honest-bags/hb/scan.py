"""Wallet scan for honest-bags: guard input, read balances, price coins, quote sells, label exits.

Port of the Kepler #2 approved web v2 scan.ts. Each scan keeps all of its state in local variables, so two
scans running at the same time (or a newer request) can never overwrite each other's results
(v1 must-fix #1 race condition: there is no shared result/progress state here).
A failed wallet read raises WalletReadError and is reported as "Couldn't read this wallet right now";
it is never shown as an empty $0 wallet.
"""
import time

from . import net
from .guard import inspect_wallet_input
from .mathx import (is_cash_mint, label_for_holding, raw_to_ui, select_quote_targets, split_junk, summarize,
                    JUNK_USD_THRESHOLD)
from .net import SOL_MINT, WalletReadError

SCAN_DEADLINE_S = 75  # overall budget; quotes not finished by then count as failed (incomplete), never as $0


class Source:
    """Bundle of data functions so tests can swap in saved samples."""

    def __init__(self, sol_price=None, balance=None, token_accounts=None, token_prices=None, sell_quote=None):
        self.sol_price = sol_price or net.fetch_sol_price
        self.balance = balance or net.fetch_sol_balance
        self.token_accounts = token_accounts or net.fetch_token_accounts
        self.token_prices = token_prices or net.fetch_token_prices
        self.sell_quote = sell_quote or net.fetch_sell_quote


def _holding(mint, symbol, name, raw, decimals, program, paper, exit_usd, impact, state, label):
    return {"mint": mint, "symbol": symbol, "name": name, "amountRaw": raw, "decimals": decimals,
            "uiAmount": raw_to_ui(raw, decimals), "tokenProgram": program, "paperUsd": paper, "exitUsd": exit_usd,
            "priceImpactPct": impact, "quoteState": state, "label": label, "routeLabels": [], "isJunk": False,
            "quoted": False}


def scan_wallet(raw_input, source=None, deadline_s=SCAN_DEADLINE_S, clock=time.monotonic):
    """Return a result dict. status: ok | bad_input | read_error | price_error."""
    g = inspect_wallet_input(raw_input)
    if not g["ok"]:
        return {"status": "bad_input", "reason": g["reason"], "refused_private": g["refused_private"],
                "usage": g.get("usage", False)}
    wallet = g["wallet"]
    src = source or Source()
    started = clock()
    try:
        sol_usd = src.sol_price()
    except Exception as e:  # upstream failure
        return {"status": "price_error", "wallet": wallet, "error": type(e).__name__}
    try:
        lamports = src.balance(wallet)
        accounts = src.token_accounts(wallet)
    except Exception as e:
        return {"status": "read_error", "wallet": wallet, "error": type(e).__name__}

    merged = net.merge_token_accounts(accounts)
    try:
        prices = src.token_prices([a["mint"] for a in merged], sol_usd)
    except Exception:
        prices = {}

    sol_ui = raw_to_ui(lamports, 9)
    holdings = [_holding(SOL_MINT, "SOL", "Solana", lamports, 9, "native", sol_ui * sol_usd, sol_ui * sol_usd, 0,
                         "cash", "Cash")]
    for a in merged:
        p = prices.get(a["mint"]) or {}
        cash = is_cash_mint(a["mint"], a["tokenProgram"])
        usd = p.get("usd")
        if usd is None and cash:
            usd = sol_usd if a["mint"] == SOL_MINT else 1.0
        ui = raw_to_ui(a["amountRaw"], a["decimals"])
        paper = ui * usd if usd is not None else None
        symbol = p.get("symbol") or (a["mint"][:4] + "...")
        if a["mint"] == SOL_MINT:
            symbol = "SOL (wrapped)"  # wrapped SOL token account, shown apart from the native SOL balance
        holdings.append(_holding(
            a["mint"], symbol, p.get("name") or "Unknown token",
            a["amountRaw"], a["decimals"], a["tokenProgram"], paper, paper if cash else None, 0 if cash else None,
            "cash" if cash else "skipped", "Cash" if cash else ("Unpriced" if paper is None else "Quote failed")))

    main, junk = split_junk(holdings)
    targets, capped = select_quote_targets(main)
    tkeys = {(t["tokenProgram"], t["mint"]) for t in targets}
    for h in main:
        if h["label"] == "Cash":
            continue
        h["quoted"] = (h["tokenProgram"], h["mint"]) in tkeys

    timed_out = False
    for t in targets:
        h = next((r for r in main if r["mint"] == t["mint"] and r["tokenProgram"] == t["tokenProgram"]), None)
        if h is None:
            continue
        if clock() - started > deadline_s:
            q = {"state": "failed"}
            timed_out = True
        else:
            try:
                q = src.sell_quote(h["mint"], h["amountRaw"])
            except Exception:
                q = {"state": "failed"}
        if q.get("state") == "ok":
            h["quoteState"] = "ok"
            h["exitUsd"] = raw_to_ui(q["outAmount"], 9) * sol_usd
            h["priceImpactPct"] = q.get("priceImpactPct")
            h["routeLabels"] = q.get("routeLabels") or []
        elif q.get("state") == "no_route":
            h["quoteState"] = "no_route"
            h["exitUsd"] = 0.0
            h["priceImpactPct"] = 100
        else:
            h["quoteState"] = "failed"
            h["exitUsd"] = None
            h["priceImpactPct"] = None
        h["label"] = label_for_holding(False, h["paperUsd"], h["quoteState"], h["priceImpactPct"], h["exitUsd"])

    for h in junk:
        h["isJunk"] = True
        h["quoted"] = False
        h["quoteState"] = "skipped"
        h["exitUsd"] = None
        if h["paperUsd"] is None or h["paperUsd"] < JUNK_USD_THRESHOLD:
            h["label"] = "Unpriced"

    return {"status": "ok", "wallet": wallet, "solUsd": sol_usd, "solLamports": lamports, "holdings": main,
            "junk": junk, "summary": summarize(main, capped), "timedOut": timed_out,
            "tokenAccounts": len(merged)}


__all__ = ["scan_wallet", "Source", "WalletReadError"]
