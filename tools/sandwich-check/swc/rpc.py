"""Read-only public RPC + GeckoTerminal client (port of approved sandwich-check web v2 src/lib/rpc.ts + gecko.ts).

- RPC: primary https://api.mainnet-beta.solana.com (full history), then PublicNode as fallback (health fix Dec 29 2026).
- Read-only RPC methods only: getSignaturesForAddress, getTransaction, getBlock.
- getTransaction / getBlock try maxSupportedTransactionVersion 1, then 0 when the node rejects the version (v2).
- Telegram hardening: fixed https host allow-list, redirects refused, timeouts, response size caps, JSON required.
"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request

from .constants import BLOCK_TIMEOUT_MS, GECKO_BASE, MAINNET_RPC, RPC_ENDPOINTS, RPC_TIMEOUT_MS, WSOL_MINT
from .jsnum import js_number

MAX_BYTES = 64_000_000
UA = "CostcoCat-sandwich-check/1.0"
READ_METHODS = {"getSignaturesForAddress", "getTransaction", "getBlock"}
ALLOWED_HOSTS = {urllib.parse.urlsplit(u).hostname for u in list(RPC_ENDPOINTS) + [GECKO_BASE]}
_VERSION_ERR = re.compile(r"maxSupportedTransactionVersion|Transaction version", re.I)


class RpcError(Exception):
    def __init__(self, kind, message, endpoint=None):
        super().__init__(message)
        self.kind = kind
        self.endpoint = endpoint


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RpcError("unavailable", "redirect refused")


_opener = urllib.request.build_opener(_NoRedirect)


def _check_url(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_HOSTS or p.username or p.password or p.port:
        raise RpcError("unavailable", "endpoint not allowed")


def http_json(url, payload=None, timeout=RPC_TIMEOUT_MS / 1000):
    """GET (payload None) or POST JSON. Returns (status, parsed_body_or_None). Raises RpcError on transport failure."""
    _check_url(url)
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Accept": "application/json", "User-Agent": UA}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method="GET" if data is None else "POST", headers=headers)  # noqa: S310
    try:
        with _opener.open(req, timeout=timeout) as r:  # nosec B310 - https + allow-listed host checked above
            status = r.status
            body = _read_body(r)
    except urllib.error.HTTPError as e:
        return e.code, None
    except RpcError:
        raise
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise RpcError("unavailable", "request failed (%s)" % type(e).__name__) from e
    try:
        return status, json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return status, None


def _read_body(resp):
    chunks, size = [], 0
    reader = getattr(resp, "read1", resp.read)
    while True:
        part = reader(65536)
        if not part:
            break
        size += len(part)
        if size > MAX_BYTES:
            raise RpcError("unavailable", "response too large")
        chunks.append(part)
    return b"".join(chunks)


def _post_rpc(endpoint, method, params, timeout_ms, transport):
    try:
        status, payload = transport(endpoint, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                                    timeout_ms / 1000)
    except RpcError:
        raise
    except Exception as e:  # transport failure
        raise RpcError("unavailable", "RPC unavailable (%s)" % type(e).__name__, endpoint) from e
    if not (200 <= status < 300):
        raise RpcError("rate_limited" if status == 429 else "unavailable", "RPC HTTP %s from %s" % (status, endpoint),
                       endpoint)
    if not isinstance(payload, dict):
        raise RpcError("unavailable", "RPC returned an unreadable response", endpoint)
    err = payload.get("error")
    if err:
        message = err.get("message") if isinstance(err, dict) and isinstance(err.get("message"), str) else ""
        message = message or "RPC error"
        code = err.get("code") if isinstance(err, dict) else None
        rate = re.search(r"rate|limit|too many", message, re.I) is not None or code == 429
        raise RpcError("rate_limited" if rate else "rpc", message, endpoint)
    return payload.get("result")


def rpc_call(method, params, transport=None, timeout_ms=RPC_TIMEOUT_MS, endpoints=RPC_ENDPOINTS):
    if method not in READ_METHODS:
        raise RpcError("unavailable", "method not allowed")
    transport = transport or http_json
    last = None
    for endpoint in endpoints:
        try:
            return _post_rpc(endpoint, method, params, timeout_ms, transport)
        except RpcError as e:
            last = e
    raise last or RpcError("unavailable", "RPC unavailable")


def get_signatures_for_address(address, limit=50, transport=None):
    # Review fix H1 (Dec 29 2026): the Telegram wrapper passes rpc.http_json itself, which is the default
    # transport, so treat it like None and run the incomplete-history guard. Only a custom transport
    # (tests, parity) keeps the plain first-answer behaviour.
    if transport is not None and transport is not http_json:
        return rpc_call("getSignaturesForAddress", [address, {"limit": limit}], transport=transport)
    # Health fix Dec 29 2026: remember nothing; try endpoints in order and reject a short answer that
    # comes from an endpoint known to drop older history, so the scan says "couldn't check" instead of
    # "no recent swaps".
    last = None
    for endpoint in RPC_ENDPOINTS:
        try:
            res = _post_rpc(endpoint, "getSignaturesForAddress", [address, {"limit": limit}], RPC_TIMEOUT_MS, http_json)
        except RpcError as e:
            last = e
            continue
        if (isinstance(res, list) and len(res) < limit and endpoint != MAINNET_RPC):
            last = RpcError("incomplete_history", "RPC returned incomplete history", endpoint)
            continue
        return res
    raise last or RpcError("unavailable", "RPC unavailable")


def _with_versions(method, build_params, transport, timeout_ms):
    last = None
    for version in (1, 0):
        try:
            return rpc_call(method, build_params(version), transport=transport, timeout_ms=timeout_ms)
        except RpcError as e:
            last = e
            if not _VERSION_ERR.search(str(e)):
                raise
    raise last


def get_transaction(signature, transport=None):
    return _with_versions("getTransaction", lambda v: [signature, {
        "encoding": "json", "commitment": "confirmed", "maxSupportedTransactionVersion": v}],
        transport, RPC_TIMEOUT_MS)


def get_block(slot, transport=None):
    return _with_versions("getBlock", lambda v: [slot, {
        "encoding": "json", "transactionDetails": "accounts", "rewards": False, "commitment": "confirmed",
        "maxSupportedTransactionVersion": v}], transport, BLOCK_TIMEOUT_MS)


# ---------------------------------------------------------------- GeckoTerminal (gecko.ts): failures return None
def gecko_get(path, transport=None):
    transport = transport or http_json
    try:
        status, body = transport(GECKO_BASE + path, None, RPC_TIMEOUT_MS / 1000)
    except Exception:
        return None
    if not (200 <= status < 300) or not isinstance(body, dict):
        return None
    return body


def _parse_usd(value):
    if not value:
        return None
    amount = js_number(value)
    import math
    return amount if math.isfinite(amount) else None


def _attrs(obj):
    data = (obj or {}).get("data")
    return data if isinstance(data, dict) else {}


def fetch_sol_usd(transport=None):
    token = gecko_get("/tokens/" + WSOL_MINT, transport)
    attrs = _attrs(token).get("attributes") or {}
    return _parse_usd(attrs.get("price_usd"))


def resolve_pool_or_token(address, transport=None):
    pool = gecko_get("/pools/" + address, transport)
    pattrs = _attrs(pool).get("attributes") or {}
    if pattrs.get("address"):
        return {"scanAddress": pattrs["address"], "context": {
            "name": pattrs.get("name"), "symbol": None,
            "priceUsd": _parse_usd(pattrs.get("base_token_price_usd")),
            "poolAddress": pattrs["address"], "poolName": pattrs.get("name")}}
    token = gecko_get("/tokens/" + address, transport)
    pools = gecko_get("/tokens/%s/pools?page=1" % address, transport)
    plist = (pools or {}).get("data")
    top = None
    if isinstance(plist, list) and plist and isinstance(plist[0], dict):
        top = (plist[0].get("attributes") or {}).get("address")
    tattrs = _attrs(token).get("attributes") or {}
    top_name = None
    if isinstance(plist, list) and plist and isinstance(plist[0], dict):
        top_name = (plist[0].get("attributes") or {}).get("name")
    return {"scanAddress": top or address, "context": {
        "name": tattrs.get("name"), "symbol": tattrs.get("symbol"),
        "priceUsd": _parse_usd(tattrs.get("price_usd")), "poolAddress": top, "poolName": top_name}}
