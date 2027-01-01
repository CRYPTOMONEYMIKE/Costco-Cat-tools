"""Run Fee Meter for one /feemeter argument string.

Order: secret guard first (before any network call), then parsing, then the SOL price (typed, live DexScreener, or the
v2 fallback 59.06), then the approved v2 math and Telegram rendering.
"""
from . import render as R
from .parse import parse
from .solprice import FALLBACK_SOL_PRICE_USD, fetch_sol_price_usd


def run(rest, transport=None, fetch_price=True):
    """Return (text, secret_refused, details)."""
    parsed = parse(rest)
    if parsed["kind"] == "secret":
        return R.refusal_text(parsed["message"]), True, parsed
    if parsed["kind"] == "usage":
        return R.usage(), False, parsed
    if parsed["kind"] == "error":
        return R.error_text(parsed["message"]), False, parsed
    if parsed["solTyped"]:
        price, source = parsed["inputs"]["solPriceUsd"], "the SOL price you typed"
    else:
        live = fetch_sol_price_usd(transport=transport) if fetch_price else None
        if live:
            price, source = live, "live from DexScreener"
        else:
            price, source = FALLBACK_SOL_PRICE_USD, "fallback, live price unavailable"
    text, details = R.render_result(parsed, price, source)
    details["parsed"] = parsed
    details["solPriceUsd"] = price
    return text, False, details
