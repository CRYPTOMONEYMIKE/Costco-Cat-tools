"""Offline demos for the Token-Account Hijack Check (made-up wallets and transactions, no network)."""
import hashlib

from . import scan

DEMO_ORDER = ["hijacked", "watch", "clean"]
DEMO_BLURB = {
    "hijacked": "a made-up wallet where one signed \"claim\" transaction handed 3 of its token accounts to a thief.",
    "watch": "a made-up wallet that still owns all its token accounts, but one of them lets someone else move the "
             "tokens (a delegate).",
    "clean": "a made-up normal wallet: it closed some empty token accounts itself to get rent back, and nothing "
             "was handed to anyone else.",
}
BASE_TIME = 1798200000  # Dec 25 2026
BASE_SLOT = 390_000_000

ALPH = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def _addr(tag):
    # Made-up demo addresses (real base58 shape, 32 bytes, not real wallets).
    n = int.from_bytes(hashlib.sha256(("hijack-demo-" + tag).encode()).digest(), "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = ALPH[r] + out
    return out


def demo_wallet(demo_id):
    return {"hijacked": _addr("H1"), "watch": _addr("W2"), "clean": _addr("K3")}[demo_id]


def _ev(n, secs, **kw):
    e = {"signature": "demo%02d" % n, "slot": BASE_SLOT + secs * 2, "time": BASE_TIME + secs, "failed": False,
         "set_owner": [], "set_close": [], "assign": [], "close": [], "moves": [], "created": [],
         "pre_amounts": {}, "post_amounts": {}, "mints": {}, "owners": {}}
    e.update(kw)
    return e


def demo_report(demo_id):
    w = demo_wallet(demo_id)
    thief = _addr("T7")
    other = _addr("D8")
    accts = [_addr("A1"), _addr("A2"), _addr("A3")]
    mints = [_addr("M1"), _addr("M2"), _addr("M3")]
    base = {"wallet_exists": True, "wallet_program_owner": scan.SYSTEM_PROGRAM, "wallet_has_data": False,
            "balance_lamports": 420_000_000, "closes": [], "states": {}, "new_owner_info": {}}
    if demo_id == "hijacked":
        ev = _ev(1, 0, set_owner=[{"account": a, "authority": w, "new": thief, "before_owner": w} for a in accts],
                 pre_amounts={accts[0]: 1250000.0, accts[1]: 480.5, accts[2]: 92.0},
                 mints=dict(zip(accts, mints, strict=True)))
        later = _ev(2, 45, moves=[{"account": accts[0], "owner_before": thief, "authority": thief}],
                    close=[{"account": accts[2], "by": thief, "destination": thief}])
        before = _ev(0, -86400)
        events = [before, ev, later]
        cur = dict(base, token_accounts_now=2, delegates=[], states={
            accts[0]: {"exists": True, "token_owner": thief, "amount": 0.0, "mint": mints[0]},
            accts[1]: {"exists": True, "token_owner": thief, "amount": 480.5, "mint": mints[1]},
            accts[2]: {"exists": False},
        }, new_owner_info={thief: {"exists": True, "program_owner": scan.SYSTEM_PROGRAM, "executable": False}})
    elif demo_id == "watch":
        events = [_ev(0, -3600), _ev(1, 0)]
        cur = dict(base, token_accounts_now=5, delegates=[
            {"account": accts[0], "mint": mints[0], "amount": 125000.0, "state": "initialized",
             "owner_is_wallet": True, "who": other}])
    else:
        events = [_ev(0, -7200),
                  _ev(1, 0, close=[{"account": accts[0], "by": w, "destination": w},
                                   {"account": accts[1], "by": w, "destination": w}])]
        cur = dict(base, token_accounts_now=6, delegates=[])
    rep = scan.analyze(w, events, cur, {
        "kind": "wallet", "signatures_seen": len(events), "failed_sigs": 0, "unreadable": 0, "timed_out": False,
        "incomplete": False, "missing_parts": [], "partial": False, "history_failed": False})
    rep["demo"] = demo_id
    return rep
