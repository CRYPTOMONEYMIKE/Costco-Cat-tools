"""Top-level Excess Rent Finder request handling (shared by the CLI and the Telegram module)."""
from . import demos, render, scan


def short_wallet(w):
    return "%s\u2026%s" % (w[:4], w[-4:]) if len(w) >= 12 else w


def friendly_error(e):
    msg = str(e) or "The lookup failed."
    if "rate" in msg.lower() or "429" in msg:
        return "The public Solana lookup service is rate-limiting requests. Wait a minute and try again."
    return "The public Solana lookup service did not answer. Please try again in a minute."


def run(rest, rpc_transport=None, price_transport=None):
    """Return (text, secret_refused)."""
    p = scan.parse_input(rest)
    kind = p["kind"]
    if kind == "secret":
        return render.blocked(), True
    if kind == "empty":
        return render.usage(), False
    if kind in ("demo_list", "demo_unknown"):
        return render.demo_list(), False
    if kind == "url":
        return render.url_report(p["url"]), False
    if kind == "invalid":
        return render.invalid(p["message"]), False
    if kind == "demo":
        if p["demo"] == "scamlink":
            return render.demo_link_report(), False
        d = demos.DEMO_WALLETS[p["demo"]]
        rep = demos.demo_report(p["demo"])
        return render.render_report(rep, "%s (demo)" % d["name"], None, d["name"], demo=True), False
    owner = p["wallet"]
    try:
        res = scan.live_scan(owner, rpc_transport, price_transport)
    except Exception as e:  # noqa: BLE001 - network failures become a friendly message
        return render.error(friendly_error(e)), False
    return render.render_report(res["report"], short_wallet(owner), res["price"], None,
                                res["token2022Error"]), False
