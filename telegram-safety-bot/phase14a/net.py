"""Hardened pure-stdlib HTTP & JSON-RPC client for Phase 14A.

Security guarantees:
  * Strict canonical IPv4/IPv6 SSRF guard BEFORE DNS resolution AND AFTER DNS resolution.
  * Explicitly rejects non-canonical IPv4 literals:
      - Hex forms: 0x7f000001, 0x7f.0.0.1
      - Integer forms: 2130706433
      - Shortened dotted forms: 127.1, 127.0.1, 10.1
      - Octal forms: 0177.0.0.1, 017700000001
  * Rejects loopback, private, link-local, reserved, multicast, unspecified, CGNAT (100.64/10),
    IPv4-mapped IPv6 (::ffff:127.0.0.1), and local hostnames (localhost, *.local, *.internal).
  * Safe redirect handler re-validates every redirect Location hop against SSRF & allowed_hosts.
  * Strict response byte cap to prevent memory exhaustion.
"""

from __future__ import annotations

import ipaddress
import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DEFAULT_TIMEOUT = 10
MAX_RESPONSE_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_REDIRECTS = 3
USER_AGENT = "CostcoCatSafetyBot/1.0 (+https://costcocat.com)"

_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")
_BENCHMARK_NET = ipaddress.ip_network("198.18.0.0/15")
_TEST_NETS = (
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
)

# Any host whose labels are all numeric (decimal, hex 0x..., or octal 0...)
_NUMERIC_LABEL_RE = re.compile(r"^(?:0[xX][0-9a-fA-F]+|0[0-7]+|[0-9]+)$")
_CANONICAL_IPV4_RE = re.compile(r"^(?:0|[1-9]\d{0,2})(?:\.(?:0|[1-9]\d{0,2})){3}$")
_LOCAL_SUFFIXES = (".localhost", ".local", ".localdomain", ".internal", ".arpa", ".home.arpa")


class HttpError(Exception):
    """Structured network/HTTP error with safe user-facing message."""

    def __init__(self, code: str, message: str, status: int | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _is_blocked_ip(
    ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address,
    *,
    allow_transparent_proxy_net: bool = False,
) -> bool:
    """Return True if IP is non-public / unsafe for outbound SSRF.

    When allow_transparent_proxy_net=True (ONLY used post-DNS for explicitly
    allowlisted domain names, never for IP literals or arbitrary hosts),
    RFC 2544 198.18.0.0/15 used by transparent egress proxies is permitted
    while loopback, RFC1918, link-local, CGNAT, ULA, multicast, and reserved
    ranges remain strictly blocked.
    """
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        return _is_blocked_ip(ip_obj.ipv4_mapped, allow_transparent_proxy_net=allow_transparent_proxy_net)
    if allow_transparent_proxy_net and isinstance(ip_obj, ipaddress.IPv4Address) and ip_obj in _BENCHMARK_NET:
        return False
    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        return True
    if isinstance(ip_obj, ipaddress.IPv4Address):
        if ip_obj in _CGNAT_NET or ip_obj in _BENCHMARK_NET:
            return True
        if any(ip_obj in net for net in _TEST_NETS):
            return True
    return False


def _looks_like_noncanonical_ipv4(host: str) -> bool:
    """Detect hex, decimal-int, octal, or shortened dotted IPv4 literals."""
    h = host.strip().rstrip(".")
    if not h:
        return True
    labels = h.split(".")
    # If every label is numeric (e.g. 2130706433, 0x7f000001, 127.1, 0177.0.0.1, 0x7f.0.0.1)
    if all(_NUMERIC_LABEL_RE.match(lbl) for lbl in labels):
        # Only allow strict canonical dotted-quad decimal with no leading zeros
        if not _CANONICAL_IPV4_RE.match(h):
            return True
        # Even if canonical 4-part decimal, verify each octet <= 255
        try:
            ipaddress.IPv4Address(h)
        except ValueError:
            return True
    return False


def validate_url(
    url: str,
    *,
    allowed_hosts: set[str] | frozenset[str] | list[str] | tuple[str, ...] | None = None,
    allow_http: bool = False,
    resolve_dns: bool = True,
) -> urllib.parse.ParseResult:
    """Validate URL scheme, canonical host, allowlist, and resolved IPs against SSRF.

    Raises HttpError("ssrf_blocked", ...) on any unsafe target.
    """
    if not url or not isinstance(url, str):
        raise HttpError("ssrf_blocked", "Invalid URL.")
    parsed = urllib.parse.urlparse(url.strip())
    scheme = (parsed.scheme or "").lower()
    allowed_schemes = ("https", "http") if allow_http else ("https",)
    if scheme not in allowed_schemes:
        raise HttpError("ssrf_blocked", f"Disallowed URL scheme: {scheme or 'none'}.")

    if parsed.username or parsed.password:
        raise HttpError("ssrf_blocked", "Credentials in URL are not allowed.")

    raw_host = parsed.hostname
    if not raw_host:
        raise HttpError("ssrf_blocked", "Missing URL host.")

    host = raw_host.strip().lower().rstrip(".")
    if not host or any(c.isspace() or ord(c) < 32 for c in host):
        raise HttpError("ssrf_blocked", "Invalid characters in host.")

    # Reject localhost and local-network suffixes
    if host == "localhost" or any(host.endswith(suf) for suf in _LOCAL_SUFFIXES):
        raise HttpError("ssrf_blocked", "Local hostnames are blocked.")

    # Reject non-canonical IPv4 forms (0x7f000001, 2130706433, 127.1, 0177.0.0.1, etc.)
    if _looks_like_noncanonical_ipv4(host):
        raise HttpError("ssrf_blocked", "Non-canonical IPv4 host is blocked.")

    # Reject direct IP literals if they are non-public
    try:
        ip_literal = ipaddress.ip_address(host)
    except ValueError:
        ip_literal = None

    if ip_literal is not None:
        if _is_blocked_ip(ip_literal):
            raise HttpError("ssrf_blocked", "Non-public IP address is blocked.")

    # Enforce host allowlist when supplied
    if allowed_hosts is not None:
        allowed_norm = {h.strip().lower().rstrip(".") for h in allowed_hosts}
        if host not in allowed_norm:
            raise HttpError("ssrf_blocked", "Host is not in the allowed API list.")

    # Post-DNS resolution SSRF check
    if resolve_dns and ip_literal is None:
        port = parsed.port or (443 if scheme == "https" else 80)
        try:
            infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except socket.gaierror:
            raise HttpError("network", "Could not resolve API host.")
        if not infos:
            raise HttpError("network", "No DNS records returned for API host.")
        for info in infos:
            addr_str = info[4][0]
            try:
                resolved_ip = ipaddress.ip_address(addr_str.split("%")[0])
            except ValueError:
                raise HttpError("ssrf_blocked", "Unparseable resolved IP.")
            if _is_blocked_ip(resolved_ip, allow_transparent_proxy_net=(allowed_hosts is not None)):
                raise HttpError("ssrf_blocked", "Host resolved to a non-public IP address.")

    return parsed


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Re-validates every redirect hop against canonical SSRF + allowed_hosts."""

    def __init__(self, allowed_hosts=None, allow_http=False, max_redirects=MAX_REDIRECTS):
        super().__init__()
        self.allowed_hosts = allowed_hosts
        self.allow_http = allow_http
        self.max_redirects = max_redirects
        self.redirect_count = 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.redirect_count += 1
        if self.redirect_count > self.max_redirects:
            raise HttpError("ssrf_blocked", "Too many redirects.")
        resolved_url = urllib.parse.urljoin(req.full_url, newurl)
        validate_url(
            resolved_url,
            allowed_hosts=self.allowed_hosts,
            allow_http=self.allow_http,
            resolve_dns=True,
        )
        # Never forward POST bodies across redirects
        new_req = urllib.request.Request(
            resolved_url,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            method="GET",
        )
        return new_req


def fetch_json(
    url: str,
    payload: dict[str, Any] | list[Any] | None = None,
    *,
    timeout: int = DEFAULT_TIMEOUT,
    allowed_hosts: set[str] | frozenset[str] | list[str] | tuple[str, ...] | None = None,
    max_bytes: int = MAX_RESPONSE_BYTES,
    headers: dict[str, str] | None = None,
) -> Any:
    """Perform a hardened GET or POST JSON request with SSRF & redirect protection."""
    validate_url(url, allowed_hosts=allowed_hosts, allow_http=False, resolve_dns=True)

    req_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
    }
    if headers:
        req_headers.update(headers)

    data = None
    method = "GET"
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req_headers["Content-Type"] = "application/json"
        method = "POST"

    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    opener = urllib.request.build_opener(
        _SafeRedirectHandler(allowed_hosts=allowed_hosts, allow_http=False, max_redirects=MAX_REDIRECTS)
    )

    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read(max_bytes + 1)
            if len(raw) > max_bytes:
                raise HttpError("too_large", "API response exceeded size limit.")
    except HttpError:
        raise
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise HttpError("rate_limited", "API rate-limited (HTTP 429).", status=429)
        if e.code == 404:
            raise HttpError("not_found", "Not found (HTTP 404).", status=404)
        raise HttpError("http_error", f"API returned HTTP {e.code}.", status=e.code)
    except urllib.error.URLError as e:
        reason = getattr(e, "reason", e)
        if isinstance(reason, HttpError):
            raise reason
        if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in str(reason).lower():
            raise HttpError("timeout", "API request timed out.")
        raise HttpError("network", "Could not connect to API.")
    except (socket.timeout, TimeoutError):
        raise HttpError("timeout", "API request timed out.")
    except (ConnectionError, OSError):
        raise HttpError("network", "Could not connect to API.")

    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        raise HttpError("bad_json", "API returned unreadable JSON.")


def rpc_call(
    url: str,
    method: str,
    params: list[Any],
    *,
    timeout: int = DEFAULT_TIMEOUT,
    allowed_hosts: set[str] | frozenset[str] | list[str] | tuple[str, ...] | None = None,
) -> Any:
    """Single JSON-RPC 2.0 call with SSRF protection."""
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    data = fetch_json(url, payload=body, timeout=timeout, allowed_hosts=allowed_hosts)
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
    return data["result"]
