"""Read-only network client for Volume X-Ray (port of web v2 src/lib/market.ts, server side).

Public GET only:
- DexScreener token pairs: /tokens/v1/solana/{mint}, /latest/dex/tokens/{mint}
- DexScreener pair lookup (when the pasted address is a pool, not a mint): /latest/dex/pairs/solana/{pair}
- Jupiter token search (ticker -> Solana mint, verified tokens preferred): lite-api.jup.ag/tokens/v2/search
- DexScreener search (ticker fallback, ranked by 24h volume): /latest/dex/search?q={ticker}
- GeckoTerminal pool trades: /api/v2/networks/{network}/pools/{pool}/trades
https only, fixed host allow-list, redirects refused, timeouts, response size cap, JSON content-type check
(Kepler #2 v1 should-fix 11: an upstream HTML error page must not be treated as JSON). No keys, no wallet connection.
"""
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

DEX_HOST = "api.dexscreener.com"
GECKO_HOST = "api.geckoterminal.com"
JUP_HOST = "lite-api.jup.ag"
ALLOWED_HOSTS = {DEX_HOST, GECKO_HOST, JUP_HOST}
TIMEOUT = 12
TOTAL_DEADLINE = 20
MAX_BYTES = 4_000_000
UA = "CostcoCat-volume-xray/1.0"
SOL_ADDR_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
EVM_ADDR_RE = re.compile(r"^0x[a-fA-F0-9]{40}$")
TICKER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.\-_]{0,19}$")


class NetworkUnavailableError(Exception):
    pass


class NotFoundError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise NetworkUnavailableError("redirect refused")


_opener = urllib.request.build_opener(_NoRedirect)


def _check_url(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_HOSTS or p.username or p.password or p.port:
        raise NetworkUnavailableError("endpoint not allowed")


def _read_limited(r, started):
    chunks, size = [], 0
    reader = getattr(r, "read1", r.read)
    while True:
        if time.monotonic() - started > TOTAL_DEADLINE:
            raise NetworkUnavailableError("response too slow")
        part = reader(65536)
        if not part:
            break
        size += len(part)
        if size > MAX_BYTES:
            raise NetworkUnavailableError("response too large")
        chunks.append(part)
    return b"".join(chunks)


def http_json(url, timeout=TIMEOUT):
    _check_url(url)
    req = urllib.request.Request(url, method="GET", headers={"Accept": "application/json", "User-Agent": UA})  # noqa: S310
    try:
        started = time.monotonic()
        with _opener.open(req, timeout=timeout) as r:  # nosec B310 - https + allow-listed host checked above
            ctype = (r.headers.get("Content-Type") or "").lower()
            body = _read_limited(r, started)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise NotFoundError("HTTP 404") from e
        raise NetworkUnavailableError("HTTP %s" % e.code) from e
    except NetworkUnavailableError:
        raise
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise NetworkUnavailableError("request failed (%s)" % type(e).__name__) from e
    if "json" not in ctype:
        raise NetworkUnavailableError("upstream did not return JSON")
    try:
        return json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise NetworkUnavailableError("unreadable response") from e


def _addr_ok(a):
    return bool(SOL_ADDR_RE.match(a or "") or EVM_ADDR_RE.match(a or ""))


class VolumeClient:
    def __init__(self, fetch=None):
        self.fetch = fetch or http_json
        self.calls = []   # URLs requested; only validated public addresses / tickers reach here

    def _get(self, url):
        self.calls.append(url)
        return self.fetch(url)

    def dex_solana(self, mint):
        if not SOL_ADDR_RE.match(mint):
            raise NetworkUnavailableError("bad mint")
        return self._get("https://api.dexscreener.com/tokens/v1/solana/" + urllib.parse.quote(mint, safe=""))

    def dex_any(self, mint):
        if not _addr_ok(mint):
            raise NetworkUnavailableError("bad mint")
        return self._get("https://api.dexscreener.com/latest/dex/tokens/" + urllib.parse.quote(mint, safe=""))

    def dex_pair(self, pair, chain="solana"):
        if not _addr_ok(pair) or not re.match(r"^[a-z0-9_-]{2,32}$", chain):
            raise NetworkUnavailableError("bad pair")
        return self._get("https://api.dexscreener.com/latest/dex/pairs/%s/%s" % (chain, urllib.parse.quote(pair, safe="")))

    def dex_search(self, ticker):
        if not TICKER_RE.match(ticker or ""):
            raise NetworkUnavailableError("bad ticker")
        return self._get("https://api.dexscreener.com/latest/dex/search?q=" + urllib.parse.quote(ticker, safe=""))

    def jup_search(self, ticker):
        """Jupiter token search (same public source Tokenized Stock Check uses) for ticker -> mint."""
        if not TICKER_RE.match(ticker or ""):
            raise NetworkUnavailableError("bad ticker")
        return self._get("https://lite-api.jup.ag/tokens/v2/search?query=" + urllib.parse.quote(ticker, safe=""))

    def gecko_trades(self, network, pool):
        from .parse import is_pool_address, NETWORK_RE
        if not NETWORK_RE.match(network or "") or not is_pool_address(pool):
            raise NetworkUnavailableError("bad pool")
        return self._get("https://api.geckoterminal.com/api/v2/networks/%s/pools/%s/trades?trade_volume_in_usd_greater_than=0"
                         % (urllib.parse.quote(network, safe=""), urllib.parse.quote(pool, safe="")))
