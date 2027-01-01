"""Top-level Bought or Gifted Check request handling (shared by the CLI and the Telegram module)."""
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
    if kind == "pair_check":
        try:
            mint_kind, _ = scan.account_kind(p["mint"], rpc_transport)
        except Exception:  # noqa: BLE001 - cannot confirm, so refuse like a secret
            return render.blocked(), True
        if mint_kind != "mint":
            return render.blocked(), True
        kind = "address"
    if kind == "empty":
        return render.usage(), False
    if kind in ("demo_list", "demo_unknown"):
        return render.demo_list(), False
    if kind == "invalid":
        return render.invalid(p["message"]), False
    if kind == "demo":
        return render.render_report(demos.demo_report(p["demo"]), demo=True), False
    addr = p["address"]
    try:
        rep = scan.scan_wallet(addr, p.get("mint"), rpc_transport, get_transport)
    except scan.NotWallet as e:
        return render.not_wallet(addr, e.kind), False
    except Exception as e:  # noqa: BLE001 - network failures become a friendly message
        return render.error(friendly_error(e)), False
    return render.render_report(rep), False
