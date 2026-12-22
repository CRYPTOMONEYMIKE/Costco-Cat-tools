"""Phase 9B - Market Safety Board wiring for the Costco Cat Telegram bot.

Commands:
  /pegs            stablecoin peg health (DefiLlama)             - Kepler #2 market_safety_board package (reviewed)
  /funding [coin]  perp funding / crowd positioning (Hyperliquid) - Kepler #2 market_safety_board package (reviewed)
  /fees <CA>       pump.fun / PumpSwap creator-fee routing check  - Kepler #2 market_safety_board package (reviewed)
  /fees            (bare, no argument) stays on the Phase 8C SOL/ETH gas check - NOT handled here.

Safety rules enforced here:
  * Only complete results (ok=True and not partial) are cached, in memory only, for CACHE_TTL seconds.
    Errors, 429s, timeouts, malformed data and partial reads are never cached.
  * Seed phrases / private keys pasted after /fees <CA> get the standard Stop! warning and are never echoed.
  * Any unexpected exception becomes an honest yellow "unknown" message (never green, never a crash).
Read-only public data. Not financial advice.
"""
import re
import threading
import time

import market_safety_board as MSB
from market_safety_board import fees as _fees

CACHE_TTL = 90.0          # seconds; market data goes stale fast
MAX_ARG_CHARS = 400
_cache = {}
_lock = threading.Lock()

UNKNOWN_TAIL = "🟡 Status: UNKNOWN (couldn't finish the check)\n⏳ Please try again in a minute. Until then, treat this as unknown, not safe. 🙏"


def _cache_get(key):
    with _lock:
        e = _cache.get(key)
        if e and time.time() - e[0] < CACHE_TTL:
            return e[1]
        if e:
            _cache.pop(key, None)
    return None


def _cache_put(key, info):
    # Never cache failures or partial results.
    if not isinstance(info, dict) or info.get("ok") is not True or info.get("partial"):
        return
    with _lock:
        now = time.time()
        for k in [k for k, v in _cache.items() if now - v[0] >= CACHE_TTL]:
            _cache.pop(k, None)
        if len(_cache) > 300:
            _cache.clear()
        _cache[key] = (now, info)


def clear_cache():
    with _lock:
        _cache.clear()


def _clean_arg(arg):
    return str(arg or "").strip()[:MAX_ARG_CHARS + 1]


def pegs_info():
    hit = _cache_get("pegs")
    if hit is not None:
        return hit
    info = MSB.fetch_pegs()
    _cache_put("pegs", info)
    return info


def pegs_reply():
    try:
        return MSB.format_pegs(pegs_info())
    except Exception:
        return "💵 Stablecoin Peg Check 🔍\n" + UNKNOWN_TAIL


def funding_info(symbol=None):
    key = "funding:" + (symbol or "").upper()
    hit = _cache_get(key)
    if hit is not None:
        return hit
    info = MSB.fetch_funding(symbol=symbol)
    # unknown coin is a user input issue, not data: fine to not cache (cheap), so only cache ok results
    _cache_put(key, info)
    return info


def funding_reply(arg=""):
    try:
        a = _clean_arg(arg)
        sym = a.split()[0] if a else None
        if sym and _fees.looks_like_secret_input(a):
            import phase9a_tools
            return phase9a_tools.SECRET_WARNING
        return MSB.format_funding(funding_info(sym))
    except Exception:
        return "⚡ Funding Rate Check 📊\n" + UNKNOWN_TAIL


def is_fees_ca_request(arg):
    """True when /fees was given an argument -> Market Safety Board creator-fee check."""
    return bool(str(arg or "").strip())


def fees_ca_info(arg):
    a = _clean_arg(arg)
    if _fees.looks_like_secret_input(a):
        return {"ok": False, "status": "yellow", "error_kind": "secret_input", "ca": None,
                "display_ca": "(hidden)", "rpc": _fees.rpc_url_default(), "checked_at": _fees._now(),
                "partial": False}
    key = "fees:" + _fees.clean_ca(a)
    hit = _cache_get(key)
    if hit is not None:
        return hit
    info = _fees.fetch_fees(a)
    _cache_put(key, info)
    return info


def fees_ca_reply(arg):
    try:
        a = _clean_arg(arg)
        info = fees_ca_info(a)
        if info.get("error_kind") == "secret_input":
            import phase9a_tools
            return ("💸 Creator Fee Check 🔎\n🟡 Status: SECRET PASTED (not checked)\n\n"
                    + phase9a_tools.SECRET_WARNING + "\n/fees <CA> only needs the coin's PUBLIC contract address.")
        return _fees.format_fees(a, info=info)
    except Exception:
        return "💸 Creator Fee Check 🔎\n" + UNKNOWN_TAIL


def fees_reply(arg="", resolver=None):
    """Router used by safety_tools.fees_reply: bare /fees -> Phase 8C SOL/ETH gas; /fees <CA> -> creator fees."""
    if is_fees_ca_request(arg):
        return fees_ca_reply(arg)
    import phase8c_tools
    return phase8c_tools.fees_reply(arg, resolver)
