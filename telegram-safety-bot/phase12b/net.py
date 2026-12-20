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



def _ip_literal_kind(host):
    """Classify host as ('none', None), ('canonical', ip), or ('noncanonical', ip|None).
    Catches 0x7f000001, 2130706433, 127.1, 0177.0.0.1, 0x7f.1, zoned IPv6, etc."""
    h = (host or "").strip().lower()
    if h.startswith("[") and h.endswith("]"):
        h = h[1:-1]
    if not h:
        return ("none", None)
    try:
        ip = ipaddress.ip_address(h)
        if ip.version == 4 and str(ip) != h:
            return ("noncanonical", ip)
        return ("canonical", ip)
    except ValueError:
        pass
    cand = h.split("%", 1)[0]
    if ":" in cand:
        return ("noncanonical", None)
    try:
        packed = socket.inet_aton(cand)
        return ("noncanonical", ipaddress.IPv4Address(packed))
    except (OSError, UnicodeEncodeError):
        pass
    if all(c in "0123456789abcdefx." for c in cand) and any(c.isdigit() for c in cand):
        try:
            infos = socket.getaddrinfo(cand, None, socket.AF_INET, socket.SOCK_STREAM, 0, socket.AI_NUMERICHOST)
            if infos:
                return ("noncanonical", ipaddress.IPv4Address(infos[0][4][0]))
        except (socket.gaierror, OSError, UnicodeError):
            pass
        if cand.replace(".", "").isdigit() or cand.startswith("0x"):
            return ("noncanonical", None)
    return ("none", None)


def _embedded_v4(ip):
    if ip.version != 6:
        return None
    if getattr(ip, "ipv4_mapped", None) is not None:
        return ip.ipv4_mapped
    if getattr(ip, "sixtofour", None) is not None:
        return ip.sixtofour
    if getattr(ip, "teredo", None) is not None:
        return ip.teredo[1]
    b = ip.packed
    if b[:12] == b"\x00\x64\xff\x9b" + b"\x00" * 8:
        return ipaddress.IPv4Address(b[12:])
    if b[:12] == b"\x00" * 12 and b[12:] != b"\x00" * 4:
        return ipaddress.IPv4Address(b[12:])
    return None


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
    kind, ip = _ip_literal_kind(host)
    if kind == "noncanonical":
        raise HttpError("blocked_url", "Non-canonical IP hosts are blocked.")
    if kind == "canonical" and ip is not None:
        inner = _embedded_v4(ip)
        if inner is not None:
            ip = inner
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                or ip.is_multicast or ip.is_unspecified
                or not ip.is_global):  # K2 [M-2]: blocks RFC 6598 CGNAT 100.64.0.0/10 and other non-global ranges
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
