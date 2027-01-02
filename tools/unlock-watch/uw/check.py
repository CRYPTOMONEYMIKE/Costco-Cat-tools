"""Run Unlock Watch on user text: Secret Guard first (no network for secrets), then demos or a live check."""
from .analyze import analyze_mint
from .examples import DEMOS
from .secret_guard import guard_mint_input


def run_check(raw, transport=None, now_sec=None):
    text = str(raw or "").strip()
    if not text:
        return {"status": "usage"}
    # Secret Guard sees the FULL text before anything is shortened or sent anywhere.
    g = guard_mint_input(text[:20000])
    if not g["ok"] and g["kind"] != "invalid":
        return {"status": "blocked", "message": g["message"]}
    low = text.lower()
    if low in ("demo", "demos", "example", "examples"):
        return {"status": "demo-list"}
    parts = low.split()
    if len(parts) == 2 and parts[0] in ("demo", "example"):
        fn = DEMOS.get(parts[1])
        return fn() if fn else {"status": "demo-list"}
    return analyze_mint(text, transport=transport, now_sec=now_sec)
