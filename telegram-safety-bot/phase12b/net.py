"""Stdlib-only HTTP layer for Phase 12B: SSRF guard, response cap, clamped timeouts.

  * Only public https URLs, no embedded credentials, no localhost / internal names,
    no private / loopback / link-local / reserved / multicast IPs (incl. IPv4-mapped IPv6).
  * Every redirect target is re-checked.
  * Response size cap (default 4 MB) and clamped timeouts.
  * Host allow-list: only the configured public RPC hosts and api.gopluslabs.io.
"""

import ipaddress
import json
import socket
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "CostcoCat-SafetyTools/1.0 (read-only)"
DEFAULT_TIMEOUT = 8.0
MAX_TIMEOUT = 20.0
MAX_RESPONSE_BYTES = 4 * 1024 * 1024


class HttpError(Exception):
    """kind: blocked_url, rate_limited, timeout, http_error, network, bad_json, too_large."""

    def __init__(self, kind, message, status=None):
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.status = status


def check_url(url, allowed_hosts=None):
    try:
        u = urllib.parse.urlsplit(str(url))
        host = (u.hostname or "").lower().rstrip(".")
    except Exception:
        raise HttpError("blocked_url", "The URL couldn't be read.")
    if u.scheme != "https" or not host or u.username or u.password:
        raise HttpError("blocked_url", "Only public https URLs without credentials are allowed.")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".lan", ".home.arpa")):
        raise HttpError("blocked_url", "Local or internal hosts are blocked.")
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        ip = None
    if ip is not None:
        if getattr(ip, "ipv4_mapped", None) is not None:
            ip = ip.ipv4_mapped
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                or ip.is_multicast or ip.is_unspecified):
            raise HttpError("blocked_url", "Private or reserved IP hosts are blocked.")
    if allowed_hosts is not None and host not in allowed_hosts:
        raise HttpError("blocked_url", "Host is not on the allowed public-data list.")


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    allowed_hosts = None

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl, self.allowed_hosts)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def clamp_timeout(timeout):
    try:
        t = float(timeout)
    except (TypeError, ValueError):
        return DEFAULT_TIMEOUT
    if t != t or t <= 0:
        return DEFAULT_TIMEOUT
    return min(t, MAX_TIMEOUT)


def fetch(url, payload=None, timeout=DEFAULT_TIMEOUT, allowed_hosts=None, max_bytes=MAX_RESPONSE_BYTES):
    """GET (payload None) or POST JSON. Returns parsed JSON. Raises HttpError."""
    check_url(url, allowed_hosts)
    timeout = clamp_timeout(timeout)
    handler = _SafeRedirectHandler()
    handler.allowed_hosts = allowed_hosts
    opener = urllib.request.build_opener(handler)
    headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read(max_bytes + 1)
            if len(raw) > max_bytes:
                raise HttpError("too_large", "Response too large to read safely.")
    except HttpError:
        raise
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise HttpError("rate_limited", "Rate-limited (HTTP 429).", status=429)
        raise HttpError("http_error", f"HTTP {e.code}.", status=e.code)
    except urllib.error.URLError as e:
        reason = getattr(e, "reason", e)
        if isinstance(reason, HttpError):
            raise reason
        if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in str(reason).lower():
            raise HttpError("timeout", "Timed out.")
        raise HttpError("network", "Couldn't connect.")
    except (socket.timeout, TimeoutError):
        raise HttpError("timeout", "Timed out.")
    except (ConnectionError, OSError):
        raise HttpError("network", "Couldn't connect.")
    except Exception:
        raise HttpError("network", "Request failed.")
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        raise HttpError("bad_json", "Unreadable JSON response.")


def rpc_call(url, method, params, timeout=DEFAULT_TIMEOUT, allowed_hosts=None):
    """Single JSON-RPC call. Returns 'result' or raises HttpError."""
    data = fetch(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                 timeout=timeout, allowed_hosts=allowed_hosts)
    if not isinstance(data, dict):
        raise HttpError("bad_json", "Unexpected RPC response shape.")
    if data.get("error"):
        err = data["error"]
        code = err.get("code") if isinstance(err, dict) else None
        msg = str(err.get("message") if isinstance(err, dict) else err).lower()
        if code == 429 or "rate" in msg or "limit" in msg or "too many" in msg:
            raise HttpError("rate_limited", "RPC rate-limited.")
        raise HttpError("rpc_error", "RPC returned an error.")
    if "result" not in data:
        raise HttpError("bad_json", "RPC response missing result.")
    return data.get("result")
