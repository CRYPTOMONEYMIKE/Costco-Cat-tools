"""Run Fee Trail on user text: guard first (no network for secrets), then scan."""
from .demos import build_demo_report
from .guard import inspect_fee_trail_input
from .scan import scan_mint


def run_check(raw, client):
    g = inspect_fee_trail_input(raw)
    if not g["ok"]:
        return {"status": "secret" if g["refused_private"] else "invalid", "message": g["reason"]}
    if g["kind"] == "usage":
        return {"status": "usage"}
    if g["kind"] == "demo":
        if g["demo"] == "list":
            return {"status": "demo-list"}
        return {"status": "ok", "report": build_demo_report(g["demo"])}
    return scan_mint(client, g["mint"])
