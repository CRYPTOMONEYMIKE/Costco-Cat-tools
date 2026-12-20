"""Hardened pure-stdlib HTTP client for Phase 15 with canonical SSRF & redirect protection.

Security guarantees:
  * Strict canonical IPv4/IPv6 SSRF guard BEFORE and AFTER DNS resolution via _ip_literal_kind & _embedded_v4.
  * Explicitly rejects non-canonical IPv4 literals (0x7f000001, 2130706433, 127.1, 0177.0.0.1, 0x7f.1).
  * Rejects loopback, private, link-local, metadata (169.254.169.254), CGNAT (100.64/10),
    IPv4-mapped/6to4/Teredo/NAT64 embedded IPv4, multicast, reserved, unspecified, and local hostnames.
  * Re-validates every redirect Location hop against SSRF and allowed_hosts.
  * Strict response byte cap (2 MB) and timeout.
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

DEFAULT_TIMEOUT = 8
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 3
USER_AGENT = "CostcoCatSafetyBot/1.0 (+https://costcocat.com)"

_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")
_BENCHMARK_NET = ipaddress.ip_network("198.18.0.0/15")
_NAT64_NET = ipaddress.ip_network("64:ff9b::/96")
_TEST_NETS = (
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
)

_NUMERIC_LABEL_RE = re.compile(r"^(?:0[xX][0-9a-fA-F]+|0[0-7]+|[0-9]+)$")
_CANONICAL_IPV4_RE = re.compile(r"^(?:0|[1-9]\d{0,2})(?:\.(?:0|[1-9]\d{0,2})){3}$")
_LOCAL_SUFFIXES = (".localhost", ".local", ".localdomain", ".internal", ".arpa", ".home.arpa")


class HttpError(Exception):
    def __init__(self, code: str, message: str, status: int | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _embedded_v4(ip_obj: ipaddress.IPv6Address) -> ipaddress.IPv4Address | None:
    """Extract embedded IPv4 address from IPv4-mapped, 6to4, Teredo, or NAT64 IPv6 addresses."""
    if ip_obj.ipv4_mapped is not None:
        return ip_obj.ipv4_mapped
    if ip_obj.sixtofour is not None:
        return ip_obj.sixtofour
    if ip_obj.teredo is not None:
        return ip_obj.teredo[1]
    if ip_obj in _NAT64_NET:
        return ipaddress.IPv4Address(int(ip_obj) & 0xFFFFFFFF)
    return None


def _ip_literal_kind(host: str) -> str:
    """Classify host as 'noncanonical_ipv4', 'ipv4', 'ipv6', or 'hostname'."""
    h = (host or "").strip().strip("[]").rstrip(".")
    if not h:
        return "noncanonical_ipv4"
    # IPv6 literal (contains colon)
    if ":" in h:
        try:
            ipaddress.IPv6Address(h.split("%")[0])
            return "ipv6"
        except ValueError:
            return "noncanonical_ipv4"
    labels = h.split(".")
    if all(_NUMERIC_LABEL_RE.match(lbl) for lbl in labels):
        if not _CANONICAL_IPV4_RE.match(h):
            return "noncanonical_ipv4"
        try:
            ipaddress.IPv4Address(h)
            return "ipv4"
        except ValueError:
            return "noncanonical_ipv4"
    return "hostname"


def _is_blocked_ip(
    ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address,
    *,
    allow_transparent_proxy_net: bool = False,
) -> bool:
    if isinstance(ip_obj, ipaddress.IPv6Address):
        emb = _embedded_v4(ip_obj)
        if emb is not None:
            return _is_blocked_ip(emb, allow_transparent_proxy_net=allow_transparent_proxy_net)
    if allow_transparent_proxy_net and isinstance(ip_obj, ipaddress.IPv4Address) and ip_obj in _BENCHMARK_NET:
        return False
    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
        or not ip_obj.is_global  # K2 [M-2]: CGNAT 100.64.0.0/10 etc.
    ):
        return True
    if isinstance(ip_obj, ipaddress.IPv4Address):
        if ip_obj in _CGNAT_NET or ip_obj in _BENCHMARK_NET:
            return True
        if any(ip_obj in net for net in _TEST_NETS):
            return True
    return False


def is_disguised_ip_host(host: str) -> bool:
    """Return True if host is an IP literal (especially non-canonical hex/int/octal/shortened IPv4)."""
    kind = _ip_literal_kind(host)
    return kind in ("noncanonical_ipv4", "ipv4", "ipv6")


def validate_url(
    url: str,
    *,
    allowed_hosts: set[str] | frozenset[str] | list[str] | tuple[str, ...] | None = None,
    allow_http: bool = False,
    resolve_dns: bool = True,
    allowed_host_suffixes: tuple[str, ...] | list[str] | None = None,
    allow_transparent_proxy_net: bool | None = None,
) -> urllib.parse.ParseResult:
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

    if host == "localhost" or any(host.endswith(suf) for suf in _LOCAL_SUFFIXES):
        raise HttpError("ssrf_blocked", "Local hostnames are blocked.")

    kind = _ip_literal_kind(host)
    if kind == "noncanonical_ipv4":
        raise HttpError("ssrf_blocked", "Non-canonical IPv4 host is blocked.")
    if kind in ("ipv4", "ipv6"):
        ip_literal = ipaddress.ip_address(host.split("%")[0])
        if _is_blocked_ip(ip_literal):
            raise HttpError("ssrf_blocked", "Non-public IP address is blocked.")

    if allowed_hosts is not None or allowed_host_suffixes:
        # Phase 15.1: a host passes if it is exactly listed OR (for redirect hops only) ends with a
        # verified registry suffix such as ".verisign.com" / ".centralnic.com". Suffixes always start
        # with a dot and are matched on label boundaries, so "evil-verisign.com" never matches.
        allowed_norm = {h.strip().lower().rstrip(".") for h in (allowed_hosts or ())}
        suffix_ok = False
        for suf in (allowed_host_suffixes or ()):
            suf = str(suf).strip().lower()
            if suf.startswith(".") and len(suf) > 2 and kind == "hostname" and host.endswith(suf) and len(host) > len(suf):
                suffix_ok = True
                break
        if host not in allowed_norm and not suffix_ok:
            raise HttpError("ssrf_blocked", "Host is not in the allowed API list.")

    proxy_ok = (allowed_hosts is not None) if allow_transparent_proxy_net is None else bool(allow_transparent_proxy_net)
    if resolve_dns and kind == "hostname":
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
            if _is_blocked_ip(resolved_ip, allow_transparent_proxy_net=proxy_ok):
                raise HttpError("ssrf_blocked", "Host resolved to a non-public IP address.")

    return parsed


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, allowed_hosts=None, allow_http=False, max_redirects=MAX_REDIRECTS,
                 redirect_allowed_hosts=None, redirect_host_suffixes=None):
        super().__init__()
        self.allowed_hosts = allowed_hosts
        self.allow_http = allow_http
        self.max_redirects = max_redirects
        self.redirect_count = 0
        # Phase 15.1: optional separate allowlist for redirect hops (e.g. rdap.org -> registry RDAP).
        self.redirect_allowed_hosts = redirect_allowed_hosts
        self.redirect_host_suffixes = redirect_host_suffixes

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.redirect_count += 1
        if self.redirect_count > self.max_redirects:
            raise HttpError("ssrf_blocked", "Too many redirects.")
        resolved_url = urllib.parse.urljoin(req.full_url, newurl)
        if self.redirect_allowed_hosts is None and not self.redirect_host_suffixes:
            validate_url(
                resolved_url,
                allowed_hosts=self.allowed_hosts,
                allow_http=self.allow_http,
                resolve_dns=True,
            )
        else:
            # Redirect hops: still HTTPS only, still no credentials, still IP-literal / DNS SSRF checks
            # (private, loopback, link-local, CGNAT, non-canonical IPs stay blocked). Only the host
            # allowlist is widened, and only to the caller's verified redirect hosts/suffixes.
            validate_url(
                resolved_url,
                allowed_hosts=self.redirect_allowed_hosts,
                allowed_host_suffixes=self.redirect_host_suffixes,
                allow_http=False,
                resolve_dns=True,
                allow_transparent_proxy_net=(self.allowed_hosts is not None or bool(self.redirect_allowed_hosts)),
            )
        return urllib.request.Request(
            resolved_url,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            method="GET",
        )


def fetch_json(
    url: str,
    *,
    timeout: int = DEFAULT_TIMEOUT,
    allowed_hosts: set[str] | frozenset[str] | list[str] | tuple[str, ...] | None = None,
    max_bytes: int = MAX_RESPONSE_BYTES,
    redirect_allowed_hosts: set[str] | frozenset[str] | list[str] | tuple[str, ...] | None = None,
    redirect_host_suffixes: tuple[str, ...] | list[str] | None = None,
) -> Any:
    validate_url(url, allowed_hosts=allowed_hosts, allow_http=False, resolve_dns=True)
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        method="GET",
    )
    opener = urllib.request.build_opener(
        _SafeRedirectHandler(
            allowed_hosts=allowed_hosts, allow_http=False, max_redirects=MAX_REDIRECTS,
            redirect_allowed_hosts=redirect_allowed_hosts, redirect_host_suffixes=redirect_host_suffixes,
        )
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
        return json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError:
        raise HttpError("bad_json", "API returned invalid JSON.")
