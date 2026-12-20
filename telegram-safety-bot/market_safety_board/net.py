"""Tiny stdlib-only HTTP/JSON helper with honest error classification."""
import ipaddress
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


def _check_url(url):
    """Phase 9B + Phase 12 review fix (SSRF guard): https only, canonical public hosts only."""
    try:
        u = urllib.parse.urlsplit(str(url))
        host = (u.hostname or "").lower().rstrip(".")
    except Exception:
        raise FetchError("blocked_url", "The data source URL couldn't be read.")
    if u.scheme != "https" or not host or u.username or u.password:
        raise FetchError("blocked_url", "The data source URL isn't an allowed public https API.")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".lan", ".home.arpa")):
        raise FetchError("blocked_url", "The data source URL isn't an allowed public https API.")
    kind, ip = _ip_literal_kind(host)
    if kind == "noncanonical":
        raise FetchError("blocked_url", "The data source URL isn't an allowed public https API.")
    if kind == "canonical" and ip is not None:
        inner = _embedded_v4(ip)
        if inner is not None:
            ip = inner
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                or ip.is_multicast or ip.is_unspecified
                or not ip.is_global):  # K2 [M-2]: blocks RFC 6598 CGNAT 100.64.0.0/10 and other non-global ranges
            raise FetchError("blocked_url", "The data source URL isn't an allowed public https API.")


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_SafeRedirectHandler())
_DEFAULT_URLOPEN = urllib.request.urlopen


def request_json(url, payload=None, timeout=DEFAULT_TIMEOUT, headers=None):
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    if headers:
        hdrs.update(headers)
    _check_url(url)
    req = urllib.request.Request(url, data=data, headers=hdrs, method="POST" if data is not None else "GET")
    opener = _OPENER.open if urllib.request.urlopen is _DEFAULT_URLOPEN else urllib.request.urlopen
    try:
        with opener(req, timeout=timeout) as resp:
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
