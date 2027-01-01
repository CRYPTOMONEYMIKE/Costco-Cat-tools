"""Run Sandwich Check on user text: Secret Guard first (no network for secrets), then demos or a live scan."""
from .demos import run_demo
from .scan import scan_pool, scan_transaction, scan_wallet
from .secret_guard import guard_input

DEMO_WORDS = {"sandwich": "sandwich", "sandwiched": "sandwich", "hit": "sandwich", "clean": "clean",
              "partial": "partial", "unchecked": "partial", "incomplete": "partial"}


def run_check(raw, transport=None, gecko=None):
    text = str(raw or "").strip()
    # Secret Guard sees the FULL text before anything is shortened or sent anywhere.
    g = guard_input(text[:20000])
    if not g["ok"]:
        if g["kind"] == "empty":
            return {"status": "usage"}
        if g["kind"] == "invalid":
            low = " ".join(text.lower().split())
            parts = low.split()
            if low in ("demo", "demos", "example", "examples"):
                return {"status": "demo-list"}
            if len(parts) == 2 and parts[0] in ("demo", "example"):
                d = DEMO_WORDS.get(parts[1])
                return {"status": "report", "report": run_demo(d)} if d else {"status": "demo-list"}
            return {"status": "invalid", "message": g["message"]}
        return {"status": "blocked", "message": g["message"]}
    mode, value = g["mode"], g["value"]
    if mode == "transaction":
        report = scan_transaction(value, transport, gecko)
    elif mode == "pool":
        report = scan_pool(value, transport, gecko)
    else:
        report = scan_wallet(value, transport, gecko)
    return {"status": "report", "report": report, "mode": mode}
