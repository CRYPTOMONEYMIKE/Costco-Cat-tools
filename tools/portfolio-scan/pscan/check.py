"""Top-level Portfolio Rug-Exposure Scan request handling (shared by the CLI and the Telegram module)."""
from . import inputs, net, render
from .errors import ScanHttpError
from .presets import scan_demo_preset
from .scan import scan_live_wallet


def friendly_error(e):
    msg = str(e) or ""
    status = getattr(e, "status", None)
    if status == 429 or "rate" in msg.lower():
        return "The public lookup services are rate-limiting requests right now. Wait a minute and try again."
    if "valid public Solana wallet" in msg:
        return "That is not a valid public Solana wallet address."
    return "The public Solana lookup service did not answer. Please try again in a minute."


def run(rest, rpc_transport=None, dex_transport=None, rug_transport=None):
    """Return (text, secret_refused)."""
    p = inputs.parse_input(rest)
    kind = p["kind"]
    if kind == "secret":
        return render.blocked(), True
    if kind == "empty":
        return render.usage(), False
    if kind in ("demo_list", "demo_unknown"):
        return render.demo_list(), False
    if kind == "invalid":
        return render.invalid(), False
    if kind == "demo":
        return render.render_result(scan_demo_preset(p["demo"]), demo=True), False
    wallet = p["wallet"]
    try:
        res = scan_live_wallet(wallet, net.make_rpc_holdings(rpc_transport), net.make_dex_lookup(dex_transport),
                               net.make_rug_lookup(rug_transport))
    except (ScanHttpError, ValueError, OSError) as e:
        return render.error(friendly_error(e)), False
    except Exception as e:  # never leak internals or the input
        return render.error(friendly_error(e)), False
    return render.render_result(res), False
