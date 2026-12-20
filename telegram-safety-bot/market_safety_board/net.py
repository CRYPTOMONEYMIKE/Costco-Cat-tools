"""Tiny stdlib-only HTTP/JSON helper with honest error classification."""
import json
import socket
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "CostcoCat-MarketSafetyBoard/1.0 (read-only)"
DEFAULT_TIMEOUT = 12.0
MAX_RESPONSE_BYTES = 16 * 1024 * 1024   # Phase 9B review fix: cap response size (memory guard)


class FetchError(Exception):
    """Raised when a public API could not be read. kind is one of:
    rate_limited, timeout, http_error, network, bad_json, rpc_error."""

    def __init__(self, kind, message, status=None):
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.status = status


def _check_url(url):
    """Phase 9B review fix (SSRF guard): https only, and never localhost / private / link-local / reserved hosts."""
    import ipaddress
    try:
        u = urllib.parse.urlsplit(str(url))
        host = (u.hostname or "").lower().rstrip(".")
    except Exception:
        raise FetchError("blocked_url", "The data source URL couldn't be read.")
    if u.scheme != "https" or not host or u.username or u.password:
        raise FetchError("blocked_url", "The data source URL isn't an allowed public https API.")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise FetchError("blocked_url", "The data source URL isn't an allowed public https API.")
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        ip = None
    if ip is not None and (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                           or ip.is_multicast or ip.is_unspecified):
        raise FetchError("blocked_url", "The data source URL isn't an allowed public https API.")


def request_json(url, payload=None, timeout=DEFAULT_TIMEOUT, headers=None):
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    if headers:
        hdrs.update(headers)
    try:
        _check_url(url)
    except FetchError:
        raise
    req = urllib.request.Request(url, data=data, headers=hdrs, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise FetchError("bad_json", "The public API sent back more data than we can safely read.")
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise FetchError("rate_limited", "The public API is rate-limiting requests right now (HTTP 429).", 429)
        raise FetchError("http_error", "The public API returned HTTP %s." % e.code, e.code)
    except socket.timeout:
        raise FetchError("timeout", "The public API took too long to answer (timeout).")
    except urllib.error.URLError as e:
        reason = getattr(e, "reason", e)
        if isinstance(reason, socket.timeout) or "timed out" in str(reason).lower():
            raise FetchError("timeout", "The public API took too long to answer (timeout).")
        raise FetchError("network", "Couldn't reach the public API (%s)." % reason)
    except (TimeoutError, ConnectionError, OSError) as e:
        if isinstance(e, (socket.timeout, TimeoutError)):
            raise FetchError("timeout", "The public API took too long to answer (timeout).")
        raise FetchError("network", "Couldn't reach the public API (%s)." % e)
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        raise FetchError("bad_json", "The public API sent back data that couldn't be read as JSON.")


def rpc_call(url, method, params, timeout=DEFAULT_TIMEOUT):
    """JSON-RPC call (Solana). Returns result or raises FetchError."""
    body = request_json(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=timeout)
    if not isinstance(body, dict):
        raise FetchError("bad_json", "The Solana RPC sent back an unexpected response.")
    if "error" in body:
        err = body.get("error") or {}
        code = err.get("code") if isinstance(err, dict) else None
        msg = err.get("message") if isinstance(err, dict) else str(err)
        if code == 429 or "rate" in str(msg).lower() or "too many" in str(msg).lower():
            raise FetchError("rate_limited", "The Solana RPC is rate-limiting requests right now.", 429)
        raise FetchError("rpc_error", "The Solana RPC returned an error: %s" % msg)
    if "result" not in body:
        raise FetchError("bad_json", "The Solana RPC response had no result.")
    return body["result"]
