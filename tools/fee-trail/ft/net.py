"""Read-only network client for Fee Trail (port of fee-trail web v2 src/lib/rpc.ts + market.ts fetch).

Only read methods are used: getAccountInfo and getMinimumBalanceForRentExemption. Fixed allow-listed https hosts,
redirects refused, per-request timeout, response size cap, JSON content type required. No API keys.

Kepler #2 v1 polish: primary/fallback are tried round-robin (primary, fallback, primary, fallback) instead of retrying
the primary twice back-to-back. Telegram addition: api.mainnet-beta.solana.com is tried last as a third fallback.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from .constants import (COINGECKO_HOST, DEXSCREENER_HOST, RPC_FALLBACK, RPC_PRIMARY, RPC_THIRD)

RPC_HOSTS = [RPC_PRIMARY, RPC_FALLBACK, RPC_THIRD]
ALLOWED_HOSTS = set(RPC_HOSTS) | {DEXSCREENER_HOST, COINGECKO_HOST}
RPC_TIMEOUT = 8
TOTAL_DEADLINE = 25
MAX_BYTES = 4_000_000
UA = "CostcoCat-fee-trail/1.0"
READ_METHODS = {"getAccountInfo", "getMinimumBalanceForRentExemption"}


class RpcReadError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RpcReadError("redirect refused")


_opener = urllib.request.build_opener(_NoRedirect)


def _check_url(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_HOSTS or p.username or p.password or p.port:
        raise RpcReadError("endpoint not allowed")


def _read_limited(r, started):
    chunks, size = [], 0
    reader = getattr(r, "read1", r.read)
    while True:
        if time.monotonic() - started > TOTAL_DEADLINE:
            raise RpcReadError("response too slow")
        part = reader(65536)
        if not part:
            break
        size += len(part)
        if size > MAX_BYTES:
            raise RpcReadError("response too large")
        chunks.append(part)
    return b"".join(chunks)


def http_json(url, payload=None, timeout=RPC_TIMEOUT):
    """GET (payload None) or POST JSON. Returns parsed JSON. Raises RpcReadError on any failure."""
    _check_url(url)
    headers = {"Accept": "application/json", "User-Agent": UA}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET", headers=headers)  # noqa: S310
    try:
        started = time.monotonic()
        with _opener.open(req, timeout=timeout) as r:  # nosec B310 - https + allow-listed host checked above
            ctype = (r.headers.get("Content-Type") or "").lower()
            body = _read_limited(r, started)
    except urllib.error.HTTPError as e:
        raise RpcReadError("HTTP %s" % e.code) from e
    except RpcReadError:
        raise
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise RpcReadError("request failed (%s)" % type(e).__name__) from e
    if "json" not in ctype:
        raise RpcReadError("response was not JSON")
    try:
        return json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise RpcReadError("unreadable response") from e


def rpc_attempt_order(hosts=None):
    """Round-robin order: primary, fallback, primary, fallback (web v2), then the third fallback once."""
    hosts = list(hosts or RPC_HOSTS)
    primary, fallback = hosts[0], hosts[1] if len(hosts) > 1 else hosts[0]
    order = [primary, fallback, primary, fallback]
    return order + hosts[2:]


class FeeTrailClient:
    def __init__(self, transport=None, rpc_hosts=None, timeout=RPC_TIMEOUT):
        self.transport = transport or http_json
        self.rpc_hosts = list(rpc_hosts or RPC_HOSTS)
        self.timeout = timeout
        self.next_id = 1
        self.calls = []  # (method or url) for tests; only validated public addresses are ever sent

    def rpc(self, method, params):
        if method not in READ_METHODS:
            raise RpcReadError("method not allowed")
        last = None
        for host in rpc_attempt_order(self.rpc_hosts):
            self.calls.append((host, method))
            try:
                payload = self.transport("https://%s/" % host,
                                         {"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params},
                                         self.timeout)
                self.next_id += 1
                if not isinstance(payload, dict):
                    raise RpcReadError("RPC returned an unreadable response")
                if payload.get("error"):
                    err = payload["error"]
                    msg = err.get("message") if isinstance(err, dict) else None
                    raise RpcReadError(str(msg or "RPC error")[:120])
                if "result" not in payload:
                    raise RpcReadError("RPC response missing result")
                return payload["result"]
            except RpcReadError as e:
                last = e
            except (OSError, ValueError) as e:
                last = RpcReadError("RPC request failed (%s)" % type(e).__name__)
        raise last if last is not None else RpcReadError()

    def get_json(self, url):
        """Market lookups: return parsed JSON or None (market data is optional, never fatal)."""
        self.calls.append((urllib.parse.urlsplit(url).hostname, "GET"))
        try:
            return self.transport(url, None, self.timeout)
        except Exception:
            return None
