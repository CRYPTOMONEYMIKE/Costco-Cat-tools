"""Read-only network access for LP Owner Check (copied from Real Pool / Side-Pool Check).

- Solana JSON-RPC POST, read-only methods only: getAccountInfo (is this address a token mint or a pool?),
  getMultipleAccounts (what kind of account owns each LP token account: wallet, program vault, locker),
  getTokenSupply (LP mint supply, Pocket first).
- RugCheck GET token report (markets[].lp: lpLockedPct, LP holders, lockers, knownAccounts, creator),
  DexScreener token pairs and pair lookup (pool list, dexId, labels, liquidity, which side the coin is on),
  GeckoTerminal token pools as a fallback pool list, Jupiter lite-api token search (ticker -> one clear mint).
- Endpoint order: Pocket first (supports getTokenSupply), then PublicNode (refuses getTokenSupply without a
  personal token), then mainnet-beta, then Helius as a last resort when HELIUS_API_KEY is set. The key is
  only ever put in the request URL, never logged.
- Fixed https allow-list, redirects refused, response size cap, timeouts. Only validated public addresses are sent.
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
ALLOWED_RPC_METHODS = ("getAccountInfo", "getMultipleAccounts", "getTokenSupply")

HELIUS_HOST = "mainnet.helius-rpc.com"
GET_HOSTS = {"api.rugcheck.xyz", "lite-api.jup.ag", "api.dexscreener.com", "api.geckoterminal.com"}
TIMEOUT_S = 12
MAX_BYTES = 25_000_000
UA = "CostcoCat-lp-owners/1.0"
# Pocket first: on Dec 26 2026 PublicNode refused getTokenSupply ("Indexed requests require a personal token")
# and mainnet-beta rate-limited. Helius is out of quota, so it is last.
PUBLIC_RPCS = [POCKET_RPC, "https://solana-rpc.publicnode.com", MAINNET_RPC]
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


def try_endpoints(method, params, transport=None):
    """transport(method, params) replaces the network in tests.

    No retries: a failing endpoint is skipped and the next public endpoint is tried right away, so one
    rate-limited endpoint cannot add seconds of backoff. If every endpoint failed with a retryable error,
    the list is tried once more after a short pause."""
    if transport is not None:
        return transport(method, params)
    last = None
    eps = rpc_endpoints()
    for round_ in range(2):
        retryable = False
        for url in eps:
            try:
                return rpc_request(url, method, params, retries=0)
            except RpcError as e:
                last = e
                retryable = retryable or e.retryable
        if not retryable:
            break
        if round_ == 0:
            time.sleep(0.5)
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
