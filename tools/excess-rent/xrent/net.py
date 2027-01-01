"""Read-only network access for Excess Rent Finder (copied from Rent Reclaim).

- Solana JSON-RPC POST: getBalance, getTokenAccountsByOwner (SPL Token + Token-2022, jsonParsed)
  and getMinimumBalanceForRentExemption (current rent-exempt minimum for an account byte length).
- DexScreener GET for SOL/USD and token prices.
- Endpoint order: the web app's list (Pocket, then mainnet-beta), then Helius as a last resort when
  HELIUS_API_KEY is set (same pattern as sol-name-check). The key is only ever put in the request URL, never logged.
- Fixed https allow-list, redirects refused, response size cap, timeouts. Only a validated public address is sent.
- No keys, no signing, no transactions, no wallet connect.
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

POCKET_RPC = "https://solana.api.pocket.network"
MAINNET_RPC = "https://api.mainnet-beta.solana.com"
ALLOWED_RPC_METHODS = ("getTokenAccountsByOwner", "getBalance", "getMinimumBalanceForRentExemption")

HELIUS_HOST = "mainnet.helius-rpc.com"
DEX_HOST = "api.dexscreener.com"
TIMEOUT_S = 12
MAX_BYTES = 25_000_000
UA = "CostcoCat-excess-rent/1.0"
PUBLIC_RPCS = [POCKET_RPC, MAINNET_RPC]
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
    reader = getattr(resp, "read1", resp.read)
    started = time.monotonic()
    while True:
        part = reader(65536)
        if not part:
            break
        size += len(part)
        if size > MAX_BYTES:
            raise RpcError("response too large")
        if time.monotonic() - started > 40:
            raise RpcError("response too slow", True)
        chunks.append(part)
    try:
        return json.loads(b"".join(chunks).decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise RpcError("response was not JSON") from e


def _open(req):
    try:
        with _opener.open(req, timeout=TIMEOUT_S) as r:  # nosec B310 - https + allow-listed host checked by callers
            return _read_json(r)
    except urllib.error.HTTPError as e:
        raise RpcError("HTTP %s" % e.code, e.code == 429 or e.code >= 500, e.code) from e
    except RpcError:
        raise
    except TimeoutError as e:
        raise RpcError("timeout", True) from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise RpcError("network error (%s)" % type(e).__name__, True) from e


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


def rpc_request(url, method, params, retries=3, sleep=time.sleep):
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


def try_endpoints(method, params, transport=None):
    """transport(method, params) replaces the network in tests."""
    if transport is not None:
        return transport(method, params)
    last = None
    for url in rpc_endpoints():
        try:
            return rpc_request(url, method, params)
        except RpcError as e:
            last = e
    raise last if last else RpcError("All RPC endpoints failed")


def token_account_params(owner, program_id):
    return [owner, {"programId": program_id}, {"encoding": "jsonParsed"}]


def http_get_json(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname != DEX_HOST:
        raise RpcError("endpoint not allowed")
    req = urllib.request.Request(url, method="GET", headers={"Accept": "application/json", "User-Agent": UA})  # noqa: S310
    return _open(req)
