import hashlib

"""Offline demos for the Sweeper-Bot Detector (made-up wallets and transactions, no network)."""
from . import scan

DEMO_ORDER = ["compromised", "watch", "clean"]
DEMO_BLURB = {
    "compromised": "a made-up wallet where SOL keeps arriving and is swept out seconds later to the same wallet, "
                   "leaving it near empty.",
    "watch": "a made-up wallet with one quick forward of incoming SOL and a token account that still has a delegate.",
    "clean": "a made-up normal wallet: SOL comes in, stays for hours or days, and spending goes to different places.",
}
BASE_TIME = 1798200000  # Dec 25 2026
BASE_SLOT = 390_000_000


ALPH = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def _addr(tag):
    # Made-up demo addresses (real base58 shape, 32 bytes, not real wallets).
    n = int.from_bytes(hashlib.sha256(("sweeper-demo-" + tag).encode()).digest(), "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = ALPH[r] + out
    return out


def demo_wallet(demo_id):
    return {"compromised": _addr("C1"), "watch": _addr("W2"), "clean": _addr("K3")}[demo_id]


def _tx(wallet, n, secs, pre, post, fee_payer=None, sol_from=None, sol_to=None, token_deltas=None, tok_to=None):
    fp = fee_payer or wallet
    return {
        "signature": "demo%02d" % n, "slot": BASE_SLOT + secs * 2, "time": BASE_TIME + secs,
        "failed": False, "fee_payer": fp, "wallet_signed": True,
        "pre_lamports": pre, "post_lamports": post,
        "sol_flow": post - pre + (5000 if fp == wallet else 0),
        "sol_to": dict(sol_to or {}), "sol_from": dict(sol_from or {}), "changes": {},
        "token_deltas": dict(token_deltas or {}), "tok_to": dict(tok_to or {}), "tok_from": {},
        "programs": [], "dex_like": bool(token_deltas),
    }


def _demo_txs(demo_id):
    w = demo_wallet(demo_id)
    a, b, c = _addr("A4"), _addr("B5"), _addr("C6")
    thief = _addr("T7")
    S = 1_000_000_000
    if demo_id == "compromised":
        txs, bal, t = [], 900_000, 0
        for i, amt in enumerate((1.2, 0.5, 2.0, 0.8)):
            src = (a, b, c, a)[i]
            lam = int(amt * S)
            txs.append(_tx(w, 2 * i, t, bal, bal + lam, sol_from={src: lam}))
            after = 890_880
            txs.append(_tx(w, 2 * i + 1, t + 4 + i, bal + lam, after, sol_to={thief: bal + lam - after - 5000}))
            bal = after
            t += 3600 * (i + 2)
        return txs, bal, []
    if demo_id == "watch":
        txs = [
            _tx(w, 0, 0, int(0.4 * S), int(1.4 * S), sol_from={a: S}),
            _tx(w, 1, 30, int(1.4 * S), int(0.45 * S), sol_to={b: int(0.95 * S)}),
            _tx(w, 2, 90000, int(0.45 * S), int(0.9 * S), sol_from={c: int(0.45 * S)}),
        ]
        flags = [{"account": _addr("D8"), "mint": _addr("M9"), "amount": 125000.0, "kind": "delegate", "who": _addr("G1")}]
        return txs, int(0.9 * S), flags
    txs = [
        _tx(w, 0, 0, int(2.0 * S), int(3.5 * S), sol_from={a: int(1.5 * S)}),
        _tx(w, 1, 5 * 3600, int(3.5 * S), int(3.0 * S), sol_to={b: int(0.5 * S)}),
        _tx(w, 2, 30 * 3600, int(3.0 * S), int(3.8 * S), sol_from={c: int(0.8 * S)}),
        _tx(w, 3, 52 * 3600, int(3.8 * S), int(2.6 * S), sol_to={a: int(1.2 * S)}),
        _tx(w, 4, 70 * 3600, int(2.6 * S), int(2.6 * S) - int(0.3 * S), token_deltas={_addr("M9"): 5000.0}),
    ]
    return txs, int(2.3 * S), []


def demo_report(demo_id):
    txs, bal, flags = _demo_txs(demo_id)
    rep = scan.analyze(demo_wallet(demo_id), txs, bal, flags, {
        "kind": "wallet", "account_owner": scan.SYSTEM_PROGRAM, "account_missing": False,
        "signatures_seen": len(txs), "failed_sigs": 0, "unreadable": 0, "timed_out": False, "partial": False,
        "history_exhausted": True,
    })
    rep["demo"] = demo_id
    return rep
