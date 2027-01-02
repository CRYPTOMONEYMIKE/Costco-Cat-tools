"""Offline demos for Bought or Gifted Check (made-up wallets and coins, no network)."""
import hashlib

from . import scan

DEMO_ORDER = ["bought", "gifted", "devgift", "spam", "partial"]
DEMO_BLURB = {
    "bought": "a made-up wallet that paid for most of the coins it holds.",
    "gifted": "a made-up wallet where a few coins were sent for free by other wallets, not bought.",
    "devgift": "a made-up wallet that was sent a coin by the coin's own creator (a marketing plant).",
    "spam": "a made-up wallet whose only coins are worthless junk tokens that were sent to it for free.",
    "partial": "a made-up very busy wallet where some coin histories are too long to reach the first transaction.",
}
BASE_TIME = 1798200000  # Dec 25 2026
ALPH = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def _addr(tag):
    # Made-up demo addresses (real base58 shape, 32 bytes, not real wallets).
    n = int.from_bytes(hashlib.sha256(("gift-demo-" + tag).encode()).digest(), "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = ALPH[r] + out
    return out


def _arrival(n, how, sender=None, swap=None, paid=-250_000_000):
    return {"signature": "demo%02d" % n, "time": BASE_TIME - 86400 * (n + 1), "failed": False,
            "fee_payer": sender or "wallet", "wallet_signed": how == "bought", "sol_flow": paid if how == "bought" else 0,
            "created_cost": 0, "mint_delta": 1000.0, "wsol_delta": 0.0, "stable_delta": 0.0, "other_out": [],
            "swap_programs": [swap] if swap else [], "minted": False, "senders": [sender] if sender else [],
            "n_recipients": 0}


def _coin(n, sym, how, usd, sender=None, dev_link=None, spam=False, status="ok", swap=None, sold=False):
    return {"mint": _addr("mint-%s-%d" % (sym, n)), "amount": 1000.0 * (n + 1), "usd": usd, "symbol": sym,
            "liquidity": 25000.0 if not spam else 0.0, "status": status, "requested": False, "held_now": True,
            "spam": spam, "how": how if status == "ok" else None,
            "sender": sender, "dev_link": dev_link, "sigs": 4 + n, "sold_later": sold, "moved_later": False,
            "later_total": 2, "why": None, "arrival": _arrival(n, how, sender, swap) if status == "ok" else None}


def demo_report(demo_id):
    w = _addr("wallet-" + demo_id)
    dev = _addr("creator")
    other = _addr("sender")
    if demo_id == "bought":
        coins = [_coin(0, "BONKU", "bought", 820.0, swap="Jupiter"), _coin(1, "WIFX", "bought", 410.0, swap="Raydium AMM"),
                 _coin(2, "POPC", "bought", 95.0, swap="pump.fun", sold=True),
                 _coin(3, "AIRD", "gifted", 0.0, sender=other, spam=True)]
    elif demo_id == "gifted":
        coins = [_coin(0, "BONKU", "bought", 640.0, swap="Jupiter"),
                 _coin(1, "GIFT1", "gifted", 150.0, sender=other), _coin(2, "GIFT2", "gifted", 60.0, sender=dev),
                 _coin(3, "POPC", "bought", 40.0, swap="PumpSwap")]
    elif demo_id == "devgift":
        coins = [_coin(0, "PLANT", "gifted", 300.0, sender=dev, dev_link="sender"),
                 _coin(1, "BONKU", "bought", 520.0, swap="Jupiter"), _coin(2, "WIFX", "bought", 120.0, swap="Meteora DLMM")]
    elif demo_id == "spam":
        coins = [_coin(1, "CLAIM", "gifted", 0.0, sender=other, spam=True),
                 _coin(2, "VISIT", "gifted", 0.0, sender=dev, spam=True)]
    else:
        coins = [_coin(0, "BONKU", "bought", 900.0, swap="Jupiter"), _coin(1, "WIFX", "bought", 200.0, swap="Orca Whirlpool"),
                 _coin(2, "BUSY1", None, 150.0, status="too_long"), _coin(3, "BUSY2", None, 80.0, status="too_long")]
    for c in coins:
        if c["dev_link"]:
            c["creators"] = [dev]
    rep = scan.summarize(w, None, coins, {"kind": "wallet", "lamports": 1_500_000_000, "held_total": len(coins),
                                          "skipped": 0, "requested_missing": False})
    rep["demo"] = demo_id
    rep["elapsed_s"] = 0.0
    return rep
