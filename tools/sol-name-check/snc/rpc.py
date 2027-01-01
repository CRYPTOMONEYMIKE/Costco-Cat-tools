"""Read-only Solana JSON-RPC client for sol-name-check.

Safety:
- Only fixed, allow-listed public RPC hosts are contacted (never a URL from user input), over https only.
- Every request has a strict timeout; responses are size-capped.
- Only read methods are used (getMultipleAccounts, getAccountInfo, getTokenLargestAccounts).
- Falls back to the next endpoint on errors / rate limits. Optional Helius endpoint only if HELIUS_API_KEY is set.
"""
import json
import os
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

PUBLIC_ENDPOINTS = [
    "https://solana-rpc.publicnode.com",
    "https://solana-mainnet.gateway.tatum.io",
    "https://api.mainnet-beta.solana.com",
]
# Endpoints known to serve the indexed getTokenLargestAccounts call (publicnode refuses it with 403).
INDEXED_ENDPOINTS = [
    "https://solana-mainnet.gateway.tatum.io",
    "https://api.mainnet-beta.solana.com",
]
ALLOWED_HOSTS = {"solana-rpc.publicnode.com", "solana-mainnet.gateway.tatum.io",
                 "api.mainnet-beta.solana.com", "mainnet.helius-rpc.com"}
ALLOWED_METHODS = {"getMultipleAccounts", "getAccountInfo", "getTokenLargestAccounts"}
TIMEOUT = 8          # seconds per request
MAX_BYTES = 4_000_000
TOTAL_DEADLINE = 20   # seconds for the whole response body (guards against a slow trickle)
UA = "CostcoCat-sol-name-check/1.0"


class RpcError(Exception):
    pass


def _helius():
    key = os.environ.get("HELIUS_API_KEY", "").strip()
    if key and all(c.isalnum() or c == "-" for c in key):
        return "https://mainnet.helius-rpc.com/?api-key=" + key
    return None


def endpoints(indexed=False):
    eps = list(INDEXED_ENDPOINTS if indexed else PUBLIC_ENDPOINTS)
    h = _helius()
    if h:
        eps.append(h)       # last resort: only used if the free endpoints fail
    extra = os.environ.get("SOL_NAME_CHECK_RPC", "").strip()
    if extra and urlsplit(extra).scheme == "https" and urlsplit(extra).hostname in ALLOWED_HOSTS:
        eps.insert(0, extra)
    return eps


def _check_url(url):
    p = urlsplit(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_HOSTS:
        raise RpcError("RPC endpoint not allowed")


def call(method, params, indexed=False, timeout=TIMEOUT):
    if method not in ALLOWED_METHODS:
        raise RpcError("method not allowed")
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    errors = []
    for url in endpoints(indexed):
        _check_url(url)
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json",  # noqa: S310
                                                             "User-Agent": UA}, method="POST")
        try:
            started = time.monotonic()
            with urllib.request.urlopen(req, timeout=timeout) as r:  # nosec B310  # noqa: S310 - https + allow-listed host checked above
                chunks, size = [], 0
                reader = getattr(r, "read1", r.read)
                while size <= MAX_BYTES:
                    if time.monotonic() - started > TOTAL_DEADLINE:
                        raise RpcError("response too slow")
                    part = reader(65536)
                    if not part:
                        break
                    chunks.append(part)
                    size += len(part)
                raw = b"".join(chunks)
            if len(raw) > MAX_BYTES:
                raise RpcError("response too large")
            data = json.loads(raw.decode("utf-8", "replace"))
            if not isinstance(data, dict) or "result" not in data:
                raise RpcError("rpc error: %s" % str((data or {}).get("error", "no result"))[:120])
            return data["result"]
        except (urllib.error.URLError, urllib.error.HTTPError, RpcError, ValueError, OSError) as e:
            errors.append("%s: %s" % (urlsplit(url).hostname, type(e).__name__))
            time.sleep(0.2)
    raise RpcError("all Solana RPC endpoints failed (%s)" % "; ".join(errors)[:300])


def get_multiple_accounts(keys):
    """keys: list of base58 strings. Returns list of account dicts or None, same order. Batches of 100."""
    out = []
    keys = list(keys)
    for i in range(0, len(keys), 100):
        chunk = keys[i:i + 100]
        res = call("getMultipleAccounts", [chunk, {"encoding": "base64", "commitment": "confirmed"}])
        vals = (res or {}).get("value")
        if not isinstance(vals, list) or len(vals) != len(chunk):
            raise RpcError("unexpected getMultipleAccounts response")
        out.extend(vals)
    return out


def get_token_largest_accounts(mint):
    res = call("getTokenLargestAccounts", [mint, {"commitment": "confirmed"}], indexed=True)
    vals = (res or {}).get("value")
    if not isinstance(vals, list):
        raise RpcError("unexpected getTokenLargestAccounts response")
    return vals
