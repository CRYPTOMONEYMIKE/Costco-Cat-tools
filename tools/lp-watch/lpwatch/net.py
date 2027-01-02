"""Read-only network access for Liquidity Drain Watch (pattern copied from the Token-Account Hijack Check).

- Solana JSON-RPC POST, read-only methods only: getAccountInfo (is this address a token mint or a wallet?),
  getTokenAccountsByOwner (SPL Token + Token-2022, jsonParsed), getSignaturesForAddress and getTransaction
  (walk each top holder token account back to its first transaction), getTokenLargestAccounts and
  getMultipleAccounts (fallback holder list when RugCheck has no holder list).
- RugCheck GET token report (creator, creatorTokens list), Jupiter lite-api token search (names, dev, market
  cap, liquidity, devMints), DexScreener GET (resolve a DexScreener pair link to its base token).
- Endpoint order: mainnet-beta first, then Pocket, then PublicNode, then Helius as a last resort when HELIUS_API_KEY is set. The key is
  only ever put in the request URL, never logged.
- Fixed https allow-list, redirects refused, response size cap, timeouts. Only validated public addresses are sent.
- No keys, no signing, no transactions, no wallet connect.
"""
import json
import threading
import os
import time
import urllib.error
import urllib.parse
import urllib.request

POCKET_RPC = "https://solana.api.pocket.network"
MAINNET_RPC = "https://api.mainnet-beta.solana.com"
ALLOWED_RPC_METHODS = ("getAccountInfo", "getSignaturesForAddress", "getTransaction",
                       "getMultipleAccounts")

HELIUS_HOST = "mainnet.helius-rpc.com"
GET_HOSTS = {"api.rugcheck.xyz", "lite-api.jup.ag", "api.dexscreener.com", "api.geckoterminal.com"}
TIMEOUT_S = 12
MAX_BYTES = 25_000_000
UA = "CostcoCat-lp-watch/1.0"
# PublicNode first: on Dec 25 2026 it answered pool history fastest (1,000 signatures in ~0.2 s) and supports
# transaction version 1. Only recent pool history is needed here. Helius returned HTTP 429 (out of quota), so it is last.
# Health fix Dec 29 2026: mainnet-beta first. PublicNode / Pocket drop older history (the quiet JESUS
# PumpSwap pool: PublicNode 4 signatures, Pocket 14, mainnet-beta 1,000), so pool history looked short.
PUBLIC_RPCS = [MAINNET_RPC, "https://solana-rpc.publicnode.com", POCKET_RPC]
ALLOWED_HOSTS = {urllib.parse.urlsplit(u).hostname for u in PUBLIC_RPCS} | {HELIUS_HOST}


class RpcError(Exception):
    def __init__(self, message, retryable=False, status=None):
        super().__init__(message)
        self.retryable = retryable
        self.status = status


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RpcError("redirect refused")


_opener = urllib.request.build_opener(_NoRedirect)


def _open(req):
    try:
        with _opener.open(req, timeout=TIMEOUT_S) as resp:
            data = resp.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        raise RpcError("HTTP %s" % e.code, e.code in (429, 500, 502, 503, 504), e.code) from e
    except TimeoutError as e:
        raise RpcError("timeout", True) from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise RpcError("network error (%s)" % type(e).__name__, True) from e
    if len(data) > MAX_BYTES:
        raise RpcError("response too large")
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise RpcError("bad JSON response") from e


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


def _check_rpc_url(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_HOSTS or p.username or p.password or p.port:
        raise RpcError("endpoint not allowed")


def rpc_post(url, method, params):
    if method not in ALLOWED_RPC_METHODS:
        raise RpcError("method not allowed")
    _check_rpc_url(url)
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST", headers={  # noqa: S310
        "Content-Type": "application/json", "Accept": "application/json", "User-Agent": UA})
    payload = _open(req)
    if isinstance(payload, dict) and payload.get("error"):
        err = payload["error"] if isinstance(payload["error"], dict) else {}
        msg = err.get("message") if isinstance(err.get("message"), str) else "RPC error"
        import re
        raise RpcError(msg[:160], re.search(r"rate|timeout|temporar|unavailable|try again", msg, re.I) is not None)
    if not isinstance(payload, dict) or "result" not in payload:
        raise RpcError("RPC response had no result")
    return payload["result"]


def backoff_ms(attempt):
    return min(2000, 250 * 2 ** attempt)


def rpc_request(url, method, params, retries=2, sleep=time.sleep):
    last = None
    for attempt in range(retries + 1):
        try:
            return rpc_post(url, method, params)
        except RpcError as e:
            last = e
            if attempt == retries or not e.retryable:
                raise
            sleep(backoff_ms(attempt) / 1000)
    raise last if last else RpcError("RPC failed")


FULL_HISTORY_HOST = "api.mainnet-beta.solana.com"
_PATCHED = object()
_LAST = threading.local()


def last_signature_endpoint():
    """Endpoint that answered the most recent getSignaturesForAddress on this thread, or None when a test
    replacement answered instead (health fix Dec 29 2026)."""
    url = getattr(_LAST, "sig_url", None)
    return None if url is _PATCHED else url


def try_endpoints(method, params, transport=None):
    """transport(method, params) replaces the network in tests."""
    if transport is not None:
        return transport(method, params)
    if method == "getSignaturesForAddress":
        _LAST.sig_url = _PATCHED
    last = None
    for url in rpc_endpoints():
        try:
            res = rpc_request(url, method, params)
            if method == "getSignaturesForAddress":
                _LAST.sig_url = url
            return res
        except RpcError as e:
            last = e
    raise last if last else RpcError("All RPC endpoints failed")


def token_account_params(owner, program_id):
    return [owner, {"programId": program_id}, {"encoding": "jsonParsed"}]


def http_get_json(url, transport=None):
    """GET JSON from an allow-listed public API. transport(url) replaces the network in tests."""
    if transport is not None:
        return transport(url)
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in GET_HOSTS or p.username or p.password or p.port:
        raise RpcError("endpoint not allowed")
    req = urllib.request.Request(url, method="GET", headers={"Accept": "application/json", "User-Agent": UA})  # noqa: S310
    return _open(req)
