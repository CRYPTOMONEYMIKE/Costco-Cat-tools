"""Top-level Holder Entry Map request handling (shared by the CLI and the Telegram module)."""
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
        return render.render_report(demos.demo_report(p["demo"]), demo=True), False
    addr, hint = p["address"], p.get("hint")
    try:
        if hint == "dexpair":
            addr = scan.resolve_dex_pair(addr, get_transport)
        what = "mint" if hint == "token" else scan.account_kind(addr, rpc_transport)
        if what.startswith("token_account:"):
            return render.not_token(addr, "a token account"), False
        if what != "mint":
            return render.not_token(addr, "a wallet"), False
        rep = scan.analyze_token(addr, rpc_transport, get_transport)
    except Exception as e:  # noqa: BLE001 - network failures become a friendly message
        return render.error(friendly_error(e)), False
    return render.render_report(rep), False
