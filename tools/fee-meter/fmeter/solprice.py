"""SOL/USD price from DexScreener, ported from the approved Fee Meter web v2 src/lib/solPrice.ts.

pick_sol_price_usd is a faithful port (prefer chainId == "solana" pairs, then the most liquid SOL/USDC or SOL/USDT
pair). The fetch is hardened for the bot: https only, fixed host api.dexscreener.com, redirects refused, 7 s timeout
(v2 SOL_PRICE_FETCH_TIMEOUT_MS), response size cap, and a short cache so a busy group does not hammer DexScreener.
Any failure returns None and the caller uses the v2 fallback price (59.06).
"""
import json
import math
import threading
import time
import urllib.error
import urllib.request

SOL_MINT = "So11111111111111111111111111111111111111112"
FALLBACK_SOL_PRICE_USD = 59.06
DEXSCREENER_SOL_URL = "https://api.dexscreener.com/latest/dex/tokens/" + SOL_MINT
SOL_PRICE_FETCH_TIMEOUT_MS = 7000
MAX_BYTES = 2_000_000
CACHE_SECONDS = 60
ALLOWED_HOSTS = ("api.dexscreener.com",)

_cache = {"price": None, "at": 0.0}
_lock = threading.Lock()


def _js_number(value):
    """JavaScript Number(x) for DexScreener priceUsd strings."""
    if value is None:
        return 0.0  # Number(null) === 0, Number(undefined) is NaN; missing priceUsd is treated as invalid below
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if s == "":
        return 0.0
    try:
        return float(s)
    except ValueError:
        return math.nan


def _sym(tok):
    if not isinstance(tok, dict):
        return None
    s = tok.get("symbol")
    return s.upper() if isinstance(s, str) else None


def is_sol_quote_pair(pair):
    base = _sym(pair.get("baseToken"))
    quote = _sym(pair.get("quoteToken"))
    return base == "SOL" and quote in ("USDC", "USDT")


def best_price_from_pairs(pairs):
    best_price = None
    best_liquidity = -1
    for pair in pairs:
        if not isinstance(pair, dict) or not is_sol_quote_pair(pair):
            continue
        price = _js_number(pair.get("priceUsd")) if "priceUsd" in pair else math.nan
        liq_obj = pair.get("liquidity")
        liquidity = 0
        if isinstance(liq_obj, dict) and liq_obj.get("usd") is not None:
            liquidity = _js_number(liq_obj.get("usd"))
        if not math.isfinite(price) or price <= 0:
            continue
        if liquidity > best_liquidity:
            best_liquidity = liquidity
            best_price = price
    return best_price


def pick_sol_price_usd(payload):
    if not isinstance(payload, dict):
        return None
    pairs = payload.get("pairs")
    if not isinstance(pairs, list):
        pairs = []
    solana = [p for p in pairs if isinstance(p, dict) and isinstance(p.get("chainId"), str)
              and p.get("chainId").lower() == "solana"]
    if solana:
        sp = best_price_from_pairs(solana)
        if sp is not None:
            return sp
    return best_price_from_pairs(pairs)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "redirect refused", headers, fp)


def http_get_json(url, timeout=SOL_PRICE_FETCH_TIMEOUT_MS / 1000):
    """GET a JSON document. Returns (status, payload). Raises on network errors."""
    if not url.startswith("https://") or url.split("/")[2] not in ALLOWED_HOSTS:
        raise ValueError("host not allowed")
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, method="GET", headers={"Accept": "application/json",  # noqa: S310 (https + host allow-list checked above)
                                                             "User-Agent": "CostcoCatFeeMeter/1.0"})
    try:
        with opener.open(req, timeout=timeout) as resp:
            data = resp.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                return 502, None
            return resp.status, json.loads(data.decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, None


def fetch_sol_price_usd(transport=None, timeout_ms=SOL_PRICE_FETCH_TIMEOUT_MS, use_cache=True):
    """Return the live SOL price or None. transport(url, timeout_seconds) -> (status, payload) for tests."""
    now = time.time()
    if use_cache:
        with _lock:
            if _cache["price"] is not None and now - _cache["at"] < CACHE_SECONDS:
                return _cache["price"]
    price = None
    try:
        status, payload = (transport or http_get_json)(DEXSCREENER_SOL_URL, timeout_ms / 1000)
        if status == 200 and payload is not None:
            price = pick_sol_price_usd(payload)
    except Exception:
        price = None
    if price is not None and use_cache:
        with _lock:
            _cache["price"] = price
            _cache["at"] = time.time()
    return price
