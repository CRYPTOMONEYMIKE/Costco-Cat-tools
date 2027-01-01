"""Offline demos for the Year-End PnL Helper (made-up wallets and trades, no network)."""
from . import ledger

DEMO_ORDER = ["profit", "loss", "active"]
DEMO_BLURB = {
    "profit": "a made-up wallet that ended the year up, with a few winning sells.",
    "loss": "a made-up wallet that ended the year down, with losing sells and fees.",
    "active": "a made-up busy wallet with more history than the scan window, plus sells whose buys are older than the scan.",
}
DEMO_SOL_USD = 120.0
YEAR_START = 1767254400  # Jan 1 2026 00:00 Pacific


def _mint(tag):
    # Made-up demo mints (valid base58 shape, not real coins).
    return ((tag.replace("0", "Z") * 44)[:40]) + "demo"


def demo_wallet(demo_id):
    return {"profit": "DemoProfitWa11et111111111111111111111111111",
            "loss": "DemoLossWa11et11111111111111111111111111111",
            "active": "DemoActiveWa11et111111111111111111111111111"}[demo_id]


def _ev(day, kind, mint, amount, sol, fee=0.000005, sig=None):
    t = YEAR_START + day * 86400 + 3600 * 18
    return {"signature": sig or ("demo%03d" % day + kind), "time": t, "fee_sol": fee, "kind": kind,
            "mint": mint, "amount": float(amount), "sol": float(sol)}


def _events(demo_id):
    A, B, C, D = _mint("A1"), _mint("B2"), _mint("C3"), _mint("D4")
    if demo_id == "profit":
        return [
            _ev(20, "buy", A, 1_000_000, 2.0), _ev(35, "sell", A, 1_000_000, 5.5),
            _ev(60, "buy", B, 500_000, 1.5), _ev(90, "sell", B, 250_000, 1.9),
            _ev(120, "buy", C, 2_000_000, 3.0), _ev(150, "sell", C, 1_000_000, 1.1),
            _ev(200, "buy", B, 300_000, 0.8),
            _ev(210, "transfer_in", D, 50_000, 0),
        ], {A: "MOONCAT", B: "BONKJR", C: "SOLDOG", D: "GIFT"}
    if demo_id == "loss":
        return [
            _ev(15, "buy", A, 800_000, 4.0), _ev(25, "sell", A, 800_000, 1.2),
            _ev(70, "buy", B, 100_000, 2.5), _ev(80, "sell", B, 100_000, 0.6),
            _ev(140, "buy", C, 50_000, 1.0), _ev(160, "sell", C, 25_000, 0.7),
            _ev(170, "failed", None, 0, 0, fee=0.0002),
            _ev(190, "buy", C, 40_000, 0.9),
        ], {A: "RUGME", B: "HYPEX", C: "PUMPKIN"}
    evs = []
    day = 300
    for i in range(12):
        evs.append(_ev(day + i, "buy", A if i % 2 == 0 else B, 100_000, 0.5 + 0.05 * i))
        evs.append(_ev(day + i, "sell", A if i % 2 == 0 else B, 100_000, 0.4 + 0.08 * i, sig="demosell%02d" % i))
    # sells of a coin that arrived by transfer / was bought before the scan window: unknown cost basis
    evs.append(_ev(330, "transfer_in", C, 900_000, 0))
    evs.append(_ev(331, "sell", C, 400_000, 1.3))
    evs.append(_ev(332, "sell", D, 10_000, 0.7))
    return evs, {A: "TRADER1", B: "TRADER2", C: "AIRDROP", D: "OLDCOIN"}


def demo_report(demo_id):
    events, symbols = _events(demo_id)
    totals = ledger.build_pnl(events, YEAR_START)
    active = demo_id == "active"
    times = [e["time"] for e in events]
    return {
        "wallet": demo_wallet(demo_id), "year": 2026, "year_start": YEAR_START, "sol_usd": DEMO_SOL_USD,
        "events": events, "totals": totals, "symbols": symbols,
        "signatures_seen": 2400 if active else len(events), "year_txs": 2400 if active else len(events),
        "year_txs_read": 120 if active else len(events), "pre_year_read": 0, "failed_sigs": 0, "unreadable": 0,
        "timed_out": False, "reached_year_start": not active, "history_exhausted": not active,
        "covered_from": min(times), "partial": active, "max_tx": 120, "newest": max(times), "demo": demo_id,
    }
