"""Top-level Supply Gap Check request handling (shared by the CLI and the Telegram module)."""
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
    if kind == "demo":
        return render.render_report(demos.demo_report(p["demo"]), demo=True), False
    try:
        if kind == "ticker":
            rep = scan.scan_token(None, "token", rpc_transport, get_transport, ticker=p["ticker"])
        else:
            rep = scan.scan_token(p["address"], p.get("hint"), rpc_transport, get_transport)
    except scan.TickerProblem as e:
        return render.ticker_problem(e.ticker, e.kind, e.options), False
    except scan.NotToken as e:
        # fix check L3: a ticker has no address; show the ticker, not "unknown"
        label = p.get("address") or ("$" + p["ticker"] if p.get("ticker") else None)
        return render.not_token(label, e.kind), False
    except Exception as e:  # noqa: BLE001 - network failures become a friendly message
        return render.error(friendly_error(e)), False
    return render.render_report(rep), False
