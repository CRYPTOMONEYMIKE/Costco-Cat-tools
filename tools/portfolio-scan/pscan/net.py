"""Read-only network access for Portfolio Rug-Exposure Scan.

- Solana JSON-RPC POST: getBalance and getTokenAccountsByOwner (SPL Token + Token-2022, jsonParsed) only.
- DexScreener GET https://api.dexscreener.com/tokens/v1/solana/<mints>.
- RugCheck GET https://api.rugcheck.xyz/v1/tokens/<mint>/report, then /report/summary (web fallback order).
- RPC order: the web app's public endpoints (publicnode, mainnet-beta), then Helius as a last resort when
  HELIUS_API_KEY is set. The key is only ever put in the request URL, never logged.
- Fixed https allow-list, redirects refused, response size cap, timeouts. Only validated public addresses are sent.
- No keys, no signing, no transactions, no wallet connect.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

from .constants import TOKEN_2022_PROGRAM_ID, TOKEN_PROGRAM_ID
from .dexscreener import dexscreener_url
from .errors import ScanHttpError
from .rpc import PUBLIC_RPCS, holdings_from_rpc
from .rugcheck import rugcheck_report_url, rugcheck_summary_url

HELIUS_HOST = "mainnet.helius-rpc.com"
TIMEOUT_S = 15
MAX_BYTES = 12_000_000
UA = "CostcoCat-portfolio-scan/1.0"
ALLOWED_RPC_METHODS = frozenset(["getBalance", "getTokenAccountsByOwner"])
RPC_HOSTS = {urllib.parse.urlsplit(u).hostname for u in PUBLIC_RPCS} | {HELIUS_HOST}
GET_HOSTS = {"api.dexscreener.com", "api.rugcheck.xyz"}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ScanHttpError("redirect refused", 502)


_opener = urllib.request.build_opener(_NoRedirect)


def helius_endpoint():
    key = os.environ.get("HELIUS_API_KEY", "").strip()
    if key and all(c.isalnum() or c == "-" for c in key):
        return "https://%s/?api-key=%s" % (HELIUS_HOST, key)
    return None


def rpc_endpoints():
    eps = list(PUBLIC_RPCS)
    h = helius_endpoint()
    if h:
        eps.append(h)
    return eps


def _read_json(resp):
    chunks, size = [], 0
    while True:
        chunk = resp.read(65536)
        if not chunk:
            break
        size += len(chunk)
        if size > MAX_BYTES:
            raise ScanHttpError("response too large", 502)
        chunks.append(chunk)
    return json.loads(b"".join(chunks).decode("utf-8"))


def _open(req):
    try:
        with _opener.open(req, timeout=TIMEOUT_S) as resp:
            return _read_json(resp)
    except urllib.error.HTTPError as e:
        raise ScanHttpError("Request failed (%d)." % e.code, e.code) from None
    except ScanHttpError:
        raise
    except Exception as e:
        raise ScanHttpError("network error: %s" % type(e).__name__, 503) from None


def rpc_post(url, method, params):
    if method not in ALLOWED_RPC_METHODS:
        raise ScanHttpError("RPC method not allowed", 400)
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in RPC_HOSTS:
        raise ScanHttpError("endpoint not allowed", 400)
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(url, data=body, method="POST", headers={  # noqa: S310 - https allow-list checked above
        "Content-Type": "application/json", "Accept": "application/json", "User-Agent": UA})
    payload = _open(req)
    if isinstance(payload, dict) and payload.get("error"):
        err = payload["error"] if isinstance(payload["error"], dict) else {}
        msg = err.get("message") if isinstance(err.get("message"), str) else "RPC error"
        import re
        limited = re.search(r"rate|limit|too many", msg, re.I) is not None or err.get("code") == 429
        raise ScanHttpError(msg[:160], 429 if limited else 502)
    if not isinstance(payload, dict) or "result" not in payload:
        raise ScanHttpError("RPC returned an empty result.", 502)
    return payload["result"]


def http_get_json(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in GET_HOSTS:
        raise ScanHttpError("endpoint not allowed", 400)
    req = urllib.request.Request(url, method="GET", headers={"Accept": "application/json", "User-Agent": UA})  # noqa: S310
    return _open(req)


def make_rpc_holdings(transport=None):
    """transport(method, params) replaces the network in tests. Mirrors web fetchWalletHoldings."""
    def call(method, params):
        if transport is not None:
            return transport(method, params)
        last = None
        for url in rpc_endpoints():
            try:
                return rpc_post(url, method, params)
            except ScanHttpError as e:
                last = e
        raise last if last else ScanHttpError("Could not reach a Solana RPC endpoint.", 503)

    def holdings(wallet):
        lamports = call("getBalance", [wallet])
        spl = call("getTokenAccountsByOwner", [wallet, {"programId": TOKEN_PROGRAM_ID}, {"encoding": "jsonParsed"}])
        t22 = call("getTokenAccountsByOwner", [wallet, {"programId": TOKEN_2022_PROGRAM_ID}, {"encoding": "jsonParsed"}])
        return holdings_from_rpc(wallet, lamports, spl, t22)
    return holdings


def make_dex_lookup(transport=None):
    def lookup(mints):
        url = dexscreener_url(mints)
        if transport is not None:
            return transport(url)
        return http_get_json(url)
    return lookup


def make_rug_lookup(transport=None):
    def lookup(mint):
        last = None
        for url in (rugcheck_report_url(mint), rugcheck_summary_url(mint)):
            try:
                return transport(url) if transport is not None else http_get_json(url)
            except Exception as e:
                last = e
        raise last if last else ScanHttpError("RugCheck failed", 502)
    return lookup
