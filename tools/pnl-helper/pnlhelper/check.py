"""Top-level Year-End PnL Helper request handling (shared by the CLI and the Telegram module)."""
from . import demos, render, scan
from .inputs import parse_input

TOKEN_PROGRAMS = {"TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"}


def friendly_error(e):
    msg = str(e) or "The lookup failed."
    if "rate" in msg.lower() or "429" in msg:
        return "The public Solana lookup service is rate-limiting requests. Wait a minute and try again."
    return "The public Solana lookup service did not answer. Please try again in a minute."


def is_token_mint(addr, rpc_transport=None):
    """True if the address is a token mint (people sometimes paste a coin instead of their wallet)."""
    from . import net
    try:
        res = net.try_endpoints("getAccountInfo", [addr, {"encoding": "jsonParsed"}], rpc_transport)
    except Exception:  # noqa: BLE001 - if this check fails, continue with the wallet scan
        return False
    val = res.get("value") if isinstance(res, dict) else None
    if not isinstance(val, dict) or val.get("owner") not in TOKEN_PROGRAMS:
        return False
    data = val.get("data")
    return isinstance(data, dict) and (data.get("parsed") or {}).get("type") == "mint"


def run(rest, rpc_transport=None, get_transport=None):
    """Return (text, secret_refused, csv_text_or_None, csv_name_or_None)."""
    p = parse_input(rest)
    kind = p["kind"]
    want_csv = bool(p.get("csv"))
    if kind == "secret":
        return render.blocked(), True, None, None
    if kind == "empty":
        return render.usage(), False, None, None
    if kind in ("demo_list", "demo_unknown"):
        return render.demo_list(), False, None, None
    if kind == "invalid":
        return render.invalid(p["message"]), False, None, None
    if kind == "demo":
        rep = demos.demo_report(p["demo"])
        c = render.csv_text(rep) if want_csv else None
        return render.render_report(rep, demo=True), False, c, ("pnl-demo-%s.csv" % p["demo"]) if c else None
    addr = p["address"]
    try:
        if is_token_mint(addr, rpc_transport):
            return render.not_wallet(addr), False, None, None
        rep = scan.scan_wallet(addr, rpc_transport, get_transport)
    except Exception as e:  # noqa: BLE001 - network failures become a friendly message
        return render.error(friendly_error(e)), False, None, None
    c = render.csv_text(rep) if want_csv else None
    name = ("pnl-%s-%d.csv" % (addr[:6], rep["year"])) if c else None
    return render.render_report(rep), False, c, name
