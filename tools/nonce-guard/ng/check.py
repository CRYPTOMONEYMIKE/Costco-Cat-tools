"""Run Nonce Guard on user text: Secret Guard first (no network for secrets), then demos or a live scan."""
from .demos import DEMO_ALIASES, load_demo
from .scan import scan_wallet
from .secret_guard import guard_wallet_input


def run_check(raw, client_factory):
    text = str(raw or "").strip()
    if not text:
        return {"status": "usage"}
    # Secret Guard sees the FULL text before anything is shortened or sent anywhere.
    g = guard_wallet_input(text[:20000])
    if not g["ok"]:
        if g["kind"] != "invalid":
            return {"status": "secret", "kind": g["kind"], "message": g["message"]}
        low = text.lower()
        if low in ("demo", "demos", "example", "examples"):
            return {"status": "demo-list"}
        parts = low.split()
        if len(parts) == 2 and parts[0] in ("demo", "example"):
            demo = DEMO_ALIASES.get(parts[1])
            return {"status": "ok", "result": load_demo(demo)} if demo else {"status": "demo-list"}
        return {"status": "invalid", "message": g["message"]}
    result = scan_wallet(g["address"], client_factory())
    if not result.get("ok"):
        return {"status": "error", "message": result.get("message"), "result": result}
    return {"status": "ok", "result": result}
