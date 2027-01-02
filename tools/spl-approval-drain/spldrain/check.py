"""Top-level SPL Approval & Drain Checker request handling (shared by the CLI and the Telegram module)."""
from . import demos, render, scan
from .inputs import parse_input
from .net import RpcError


def friendly_error(e):
    msg = str(e) or "The lookup failed."
    if "rate" in msg.lower() or "429" in msg:
        return "COULD NOT CHECK. The public Solana lookup services are rate-limiting requests. Wait a minute and try again."
    return "COULD NOT CHECK. The public Solana lookup services did not answer. Please try again in a minute."


def run(rest, transport=None):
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
        return render.render_report(demos.demo_report(p["demo"]), demo=True), False
    try:
        rep = scan.scan_wallet(p["address"], transport)
    except scan.NotWallet as e:
        return render.not_wallet(e.kind), False
    except RpcError as e:
        return render.error(friendly_error(e)), False
    except Exception as e:  # noqa: BLE001 - network failures become a friendly message
        return render.error(friendly_error(e)), False
    return render.render_report(rep), False
