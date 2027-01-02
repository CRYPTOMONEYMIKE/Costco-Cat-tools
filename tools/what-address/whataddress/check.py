"""Top-level What Is This Address? request handling (shared by the CLI and the Telegram module)."""
from . import demos, render, scan
from .inputs import parse_input


def friendly_error(e):
    msg = str(e) or "The lookup failed."
    if "rate" in msg.lower() or "429" in msg:
        return "\u26AA COULD NOT CHECK. The public lookup services are rate-limiting requests. Wait a minute and try again."
    return "\u26AA COULD NOT CHECK. The public lookup services did not answer. Please try again in a minute."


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
    if kind == "evm":
        return render.evm(p["address"]), False
    if kind == "demo":
        return render.render_report(demos.demo_report(p["demo"]), demo=True), False
    try:
        if kind == "solname":
            rep = scan.scan_sol_name(p["name"], p["tld"], rpc_transport, get_transport)
        else:
            rep = scan.scan_address(p["address"], rpc_transport, get_transport)
    except Exception as e:  # noqa: BLE001 - network failures become a friendly message
        return render.error(friendly_error(e)), False
    return render.render_report(rep), False
