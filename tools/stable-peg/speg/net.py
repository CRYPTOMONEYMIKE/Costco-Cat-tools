"""Read-only HTTP JSON client for stable-peg.

Safety:
- Only fixed, allow-listed public hosts are contacted (never a URL built from user input beyond a
  strictly validated ticker / mint placed in a query string), over https only, redirects refused.
- Every request has a strict timeout and a whole-body deadline; responses are size-capped.
- No API keys, no paid services.
- Short in-memory cache so repeated checks don't hammer the free endpoints.
"""
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

JUP_HOST = "lite-api.jup.ag"
LLAMA_HOST = "stablecoins.llama.fi"
FX_HOST = "api.frankfurter.dev"
ALLOWED_HOSTS = {JUP_HOST, LLAMA_HOST, FX_HOST}
TIMEOUT = 8            # seconds per request
TOTAL_DEADLINE = 20    # seconds for the whole response body
MAX_BYTES = 4_000_000
CACHE_SECONDS = 60
UA = "CostcoCat-stable-peg/1.0"

MINT_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
TICKER_RE = re.compile(r"^[A-Za-z0-9$._\-]{1,20}$")

_cache = {}
_lock = threading.Lock()


class NetError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise NetError("redirect refused")


_opener = urllib.request.build_opener(_NoRedirect)


def _check_url(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_HOSTS or p.username or p.password or p.port:
        raise NetError("endpoint not allowed")


def get_json(url, timeout=TIMEOUT):
    """GET an allow-listed https URL and parse JSON. Raises NetError on any failure."""
    _check_url(url)
    now = time.monotonic()
    with _lock:
        hit = _cache.get(url)
        if hit and now - hit[0] < CACHE_SECONDS:
            return hit[1]
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"}, method="GET")  # noqa: S310
    try:
        started = time.monotonic()
        with _opener.open(req, timeout=timeout) as r:  # nosec B310 - https + allow-listed host checked above
            if getattr(r, "status", 200) != 200:
                raise NetError("HTTP %s" % getattr(r, "status", "?"))
            chunks, size = [], 0
            reader = getattr(r, "read1", r.read)
            while True:
                if time.monotonic() - started > TOTAL_DEADLINE:
                    raise NetError("response too slow")
                part = reader(65536)
                if not part:
                    break
                size += len(part)
                if size > MAX_BYTES:
                    raise NetError("response too large")
                chunks.append(part)
        data = json.loads(b"".join(chunks).decode("utf-8"))
    except NetError:
        raise
    except (urllib.error.URLError, OSError, ValueError, UnicodeDecodeError) as e:
        raise NetError("%s: %s" % (type(e).__name__, str(e)[:120])) from e
    with _lock:
        if len(_cache) > 500:
            _cache.clear()
        _cache[url] = (time.monotonic(), data)
    return data


def clear_cache():
    with _lock:
        _cache.clear()


def jup_prices(mints):
    """Jupiter price v3 for up to 50 mints. Returns {mint: {"usdPrice": float, "liquidity": float|None}}."""
    mints = [m for m in mints if MINT_RE.match(m or "")][:50]
    if not mints:
        return {}
    url = "https://%s/price/v3?ids=%s" % (JUP_HOST, ",".join(mints))
    data = get_json(url)
    if not isinstance(data, dict):
        raise NetError("unexpected Jupiter price response")
    out = {}
    for m in mints:
        v = data.get(m)
        if isinstance(v, dict):
            out[m] = {"usdPrice": _num(v.get("usdPrice")), "liquidity": _num(v.get("liquidity")),
                      "priceChange24h": _num(v.get("priceChange24h"))}
    return out


def jup_search(query):
    """Jupiter token search. Returns a list of token dicts (possibly empty)."""
    q = str(query or "").strip()
    if not (TICKER_RE.match(q) or MINT_RE.match(q)):
        raise NetError("bad search query")
    url = "https://%s/tokens/v2/search?query=%s" % (JUP_HOST, urllib.parse.quote(q, safe=""))
    data = get_json(url)
    if not isinstance(data, list):
        raise NetError("unexpected Jupiter search response")
    return [t for t in data if isinstance(t, dict)]


def llama_stables():
    """DefiLlama stablecoin list with prices. Returns {id: asset dict}."""
    data = get_json("https://%s/stablecoins?includePrices=true" % LLAMA_HOST)
    assets = data.get("peggedAssets") if isinstance(data, dict) else None
    if not isinstance(assets, list):
        raise NetError("unexpected DefiLlama response")
    return {str(a.get("id")): a for a in assets if isinstance(a, dict)}


def eur_usd():
    """Reference EUR->USD rate (ECB via Frankfurter). Returns float."""
    data = get_json("https://%s/v1/latest?base=EUR&symbols=USD" % FX_HOST)
    rate = _num(((data or {}).get("rates") or {}).get("USD")) if isinstance(data, dict) else None
    if not rate or rate <= 0:
        raise NetError("no EUR/USD rate")
    return rate


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if f != f or f in (float("inf"), float("-inf")):
        return None
    return f
