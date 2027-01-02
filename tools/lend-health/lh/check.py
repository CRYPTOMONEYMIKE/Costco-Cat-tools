"""lend-health lookup: guard the input, read live Jupiter Lend positions, analyze health."""
from datetime import datetime, timezone

from . import net
from .guard import inspect_wallet_input
from .health import analyze_positions, NO_ACTIVE_BORROWS
from .mathx import format_as_of, worst_band


def check(raw, fetcher=None):
    """Return a result dict. Never raises for bad input or upstream failure."""
    inspected = inspect_wallet_input(raw)
    if not inspected["ok"]:
        return {"status": "bad_input", "reason": inspected["reason"], "refused_private": inspected["refused_private"]}
    wallet = inspected["wallet"]
    fetcher = fetcher or net.fetch_positions
    try:
        positions = fetcher(wallet)
    except Exception as e:  # upstream failure: report, never crash the bot
        return {"status": "upstream_error", "wallet": wallet, "error": type(e).__name__}
    if not isinstance(positions, list):
        return {"status": "upstream_error", "wallet": wallet, "error": "bad_shape"}
    healths = analyze_positions(positions)
    return {
        "status": "ok" if healths else "no_borrows",
        "wallet": wallet,
        "as_of": format_as_of(datetime.now(timezone.utc)),
        "positions": healths,
        "overall": worst_band(h["verdict"]["band"] for h in healths),
        "empty_message": NO_ACTIVE_BORROWS,
        "rows_returned": len(positions),
    }
