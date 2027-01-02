"""Top-level Rent Reclaim request handling (shared by the CLI and the Telegram module)."""
from . import demos, net, render, scan
from .price import fetch_sol_usd


def short_wallet(w):
    return "%s\u2026%s" % (w[:4], w[-4:]) if len(w) >= 12 else w


def run(rest, rpc_transport=None, price_transport=None):
    """Return (text, secret_refused)."""
    p = scan.parse_input(rest)
    kind = p["kind"]
    if kind == "secret":
        return render.blocked(), True
    if kind == "empty":
        return render.usage(), False
    if kind == "demo_list":
        return render.demo_list(), False
    if kind == "demo_unknown":
        return render.demo_list(), False
    if kind == "url":
        return render.url_report(p["url"]), False
    if kind == "invalid":
        return render.invalid(p["message"]), False
    if kind == "demo":
        d = demos.DEMO_WALLETS[p["demo"]]
        price = fetch_sol_usd(price_transport or net.http_get_json)
        rep = demos.demo_report(p["demo"], price["usd"])
        return render.render_report(rep, "%s (demo)" % d["name"], price, d["solBalanceLamports"], d["name"],
                                    demo=True), False
    owner = p["wallet"]
    try:
        res = scan.live_scan(owner, rpc_transport, price_transport)
    except Exception as e:
        msg = str(e) or "The lookup failed."
        if "rate" in msg.lower() or "429" in msg:
            msg = "The public Solana lookup service is rate-limiting requests. Wait a minute and try again."
        else:
            msg = "The public Solana lookup service did not answer. Please try again in a minute."
        return render.error(msg), False
    rep, restricted = scan.split_close_authority(res["report"], owner)
    return render.render_report(rep, short_wallet(owner), res["price"], res["balanceLamports"], None,
                                res["token2022Error"], restricted), False
