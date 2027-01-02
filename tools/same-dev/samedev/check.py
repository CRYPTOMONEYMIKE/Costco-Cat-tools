"""Top-level Same-Dev Bag Check request handling (shared by the CLI and the Telegram module)."""
from . import demos, render, scan
from .inputs import parse_input


def friendly_error(e):
    msg = str(e) or "The lookup failed."
    if "rate" in msg.lower() or "429" in msg:
        return "The public Solana lookup service is rate-limiting requests. Wait a minute and try again."
    return "The public Solana lookup service did not answer. Please try again in a minute."


def run(rest, rpc_transport=None, get_transport=None):
    """Return (text, secret_refused)."""
    p = parse_input(rest)
    kind = p["kind"]
    if kind == "secret":
        return render.blocked(), True
    if kind == "empty":
        return render.usage(), False
    if kind in ("demo_list", "demo_unknown"):
        return render.demo_list(), False
    if kind == "invalid":
        return render.invalid(p["message"]), False
    if kind == "demo":
        rep = demos.demo_report(p["demo"])
        if rep["kind"] == "wallet":
            return render.render_wallet(rep, demo=True), False
        return render.render_token(rep, demo=True), False
    addr, hint = p["address"], p.get("hint")
    try:
        if hint == "dexpair":
            addr = scan.resolve_dex_pair(addr, get_transport)
            hint = None
        if hint == "token":
            what = "mint"
        else:
            what = scan.account_kind(addr, rpc_transport)
        if what == "mint":
            rep = scan.analyze_token(addr, rpc_transport, get_transport)
            return render.render_token(rep), False
        rep = scan.analyze_wallet(addr, rpc_transport, get_transport)
        return render.render_wallet(rep), False
    except Exception as e:  # noqa: BLE001 - network failures become a friendly message
        return render.error(friendly_error(e)), False
