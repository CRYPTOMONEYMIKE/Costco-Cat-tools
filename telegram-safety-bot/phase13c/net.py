"""Strict SSRF-hardened stdlib HTTP/JSON client for Phase 13C.

Security properties:
  * HTTPS-only by default (explicit scheme allowlist).
  * Rejects embedded URL credentials (user:pass@host) and control chars.
  * Rejects ALL non-canonical IPv4 literals (hex 0x7f000001, integer 2130706433,
    short dotted 127.1 / 127.0.1, octal 0177.0.0.1, leading zeros 127.00.0.1).
  * Resolves DNS via socket.getaddrinfo and blocks loopback, private, link-local,
    CGNAT, multicast, reserved, unspecified, and IPv4-mapped/6to4/Teredo private IPs.
  * Validates EVERY redirect hop (max 5 hops) with the same SSRF & host rules.
  * Bounded response body reads (max_bytes) and request timeouts.
  * Lightweight in-memory TTL cache to protect free-tier API rate limits.
"""

import hashlib
import ipaddress
import json
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Optional, Sequence

USER_AGENT = "CostcoCatSafetyBot/1.3 (+https://costcocat.com)"
DEFAULT_TIMEOUT = 12.0
DEFAULT_MAX_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_REDIRECTS = 5

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f\s]")
_NUMERIC_LABEL_RE = re.compile(r"^(?:0[xX][0-9a-fA-F]+|[0-9]+)$")
_CANONICAL_OCTET_RE = re.compile(r"^(?:0|[1-9][0-9]{0,2})$")
_FORBIDDEN_HOST_SUFFIXES = (
    ".localhost",
    ".local",
    ".internal",
    ".home.arpa",
    ".localdomain",
)
_FORBIDDEN_HOSTS = {
    "localhost",
    "ip6-localhost",
    "ip6-loopback",
    "metadata.google.internal",
}

# In-memory TTL cache: key -> (expires_at, parsed_value)
_CACHE: dict[str, tuple[float, Any]] = {}


class HttpError(Exception):
    def __init__(self, code: str, message: str, status: Optional[int] = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def clear_cache() -> None:
    _CACHE.clear()


_TRANSPARENT_PROXY_NET = ipaddress.ip_network("198.18.0.0/15")


def _is_forbidden_ip(
    ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address,
    *,
    allow_transparent_proxy: bool = False,
) -> bool:
    """Return True if IP is non-global (loopback, private, link-local, CGNAT, reserved, etc.)."""
    if isinstance(ip_obj, ipaddress.IPv6Address):
        if ip_obj.ipv4_mapped is not None and _is_forbidden_ip(ip_obj.ipv4_mapped):
            return True
        if ip_obj.sixtofour is not None and _is_forbidden_ip(ip_obj.sixtofour):
            return True
        if ip_obj.teredo is not None:
            for part in ip_obj.teredo:
                if _is_forbidden_ip(part):
                    return True
    if allow_transparent_proxy and isinstance(ip_obj, ipaddress.IPv4Address) and ip_obj in _TRANSPARENT_PROXY_NET:
        return False
    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
        or not ip_obj.is_global
    ):
        return True
    return False


def _check_non_canonical_ipv4(host: str) -> None:
    """Reject hex, integer, octal, leading-zero, and short-form IPv4 literals."""
    labels = host.split(".")
    if not labels:
        raise HttpError("ssrf_blocked", "Empty hostname blocked.")
    # If every dot-separated label looks numeric (dec/hex/oct), enforce strict canonical dotted-quad
    if all(_NUMERIC_LABEL_RE.match(lbl) for lbl in labels):
        if len(labels) != 4:
            raise HttpError("ssrf_blocked", "Non-canonical IPv4 literal blocked.")
        for lbl in labels:
            if not _CANONICAL_OCTET_RE.match(lbl):
                raise HttpError("ssrf_blocked", "Non-canonical IPv4 literal blocked.")
            if int(lbl) > 255:
                raise HttpError("ssrf_blocked", "Invalid IPv4 literal blocked.")


def _host_matches_allowlist(host: str, allowed_hosts: Sequence[str]) -> bool:
    for entry in allowed_hosts:
        e = entry.lower().rstrip(".")
        if e.startswith("."):
            if host.endswith(e) and len(host) > len(e):
                return True
        elif host == e:
            return True
    return False


def validate_url(
    url: str,
    *,
    allowed_schemes: Sequence[str] = ("https",),
    allowed_hosts: Optional[Sequence[str]] = None,
    resolve_dns: bool = True,
) -> urllib.parse.SplitResult:
    """Validate URL scheme, host, canonical IP form, allowlist, and resolved DNS IPs."""
    raw = str(url or "").strip()
    if not raw or _CONTROL_RE.search(raw):
        raise HttpError("ssrf_blocked", "Malformed or control-char URL blocked.")

    parsed = urllib.parse.urlsplit(raw)
    scheme = (parsed.scheme or "").lower()
    if scheme not in tuple(s.lower() for s in allowed_schemes):
        raise HttpError("ssrf_blocked", f"Disallowed URL scheme: {scheme or 'none'}.")

    if parsed.username is not None or parsed.password is not None:
        raise HttpError("ssrf_blocked", "URLs with embedded credentials are blocked.")

    host = (parsed.hostname or "").rstrip(".").lower()
    if not host:
        raise HttpError("ssrf_blocked", "Missing hostname.")

    if host in _FORBIDDEN_HOSTS or any(host.endswith(sfx) for sfx in _FORBIDDEN_HOST_SUFFIXES):
        raise HttpError("ssrf_blocked", "Local or internal hostname blocked.")

    # Reject non-canonical IPv4 literals (0x7f000001, 2130706433, 127.1, 0177.0.0.1, etc.)
    _check_non_canonical_ipv4(host)

    # Check direct IP literal (IPv4 or IPv6)
    try:
        ip_literal = ipaddress.ip_address(host)
    except ValueError:
        ip_literal = None

    if ip_literal is not None and _is_forbidden_ip(ip_literal):
        raise HttpError("ssrf_blocked", "Private or non-global IP literal blocked.")

    if allowed_hosts is not None and not _host_matches_allowlist(host, allowed_hosts):
        raise HttpError("ssrf_blocked", f"Host not in allowlist: {host}.")

    if resolve_dns:
        port = parsed.port or (443 if scheme == "https" else 80)
        try:
            infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except socket.gaierror:
            raise HttpError("network", f"DNS lookup failed for {host}.")
        except Exception:
            raise HttpError("network", f"DNS lookup error for {host}.")
        if not infos:
            raise HttpError("network", f"No DNS records for {host}.")
        for info in infos:
            addr_str = info[4][0]
            # Strip IPv6 zone index if present
            if "%" in addr_str:
                addr_str = addr_str.split("%", 1)[0]
            try:
                resolved_ip = ipaddress.ip_address(addr_str)
            except ValueError:
                raise HttpError("ssrf_blocked", "Unparseable resolved IP blocked.")
            allow_proxy = allowed_hosts is not None and ip_literal is None
            if _is_forbidden_ip(resolved_ip, allow_transparent_proxy=allow_proxy):
                raise HttpError("ssrf_blocked", "Resolved IP is private or non-global.")

    return parsed


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(
        self,
        *,
        allowed_schemes: Sequence[str],
        allowed_hosts: Optional[Sequence[str]],
        max_redirects: int = MAX_REDIRECTS,
    ):
        super().__init__()
        self.allowed_schemes = allowed_schemes
        self.allowed_hosts = allowed_hosts
        self.max_redirects = max_redirects
        self.hops = 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.hops += 1
        if self.hops > self.max_redirects:
            raise HttpError("ssrf_blocked", "Too many redirects.")
        target = urllib.parse.urljoin(req.full_url, newurl)
        validate_url(
            target,
            allowed_schemes=self.allowed_schemes,
            allowed_hosts=self.allowed_hosts,
            resolve_dns=True,
        )
        return super().redirect_request(req, fp, code, msg, headers, target)


def _cache_key(url: str, method: str, body_bytes: Optional[bytes]) -> str:
    h = hashlib.sha256()
    h.update(method.encode("utf-8"))
    h.update(b"|")
    h.update(url.encode("utf-8"))
    if body_bytes:
        h.update(b"|")
        h.update(body_bytes)
    return h.hexdigest()


def fetch_bytes(
    url: str,
    *,
    method: str = "GET",
    json_body: Any = None,
    headers: Optional[dict[str, str]] = None,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = DEFAULT_MAX_BYTES,
    allowed_schemes: Sequence[str] = ("https",),
    allowed_hosts: Optional[Sequence[str]] = None,
    cache_ttl: float = 0.0,
) -> bytes:
    """Perform an SSRF-checked HTTP request and return raw response bytes."""
    validate_url(
        url,
        allowed_schemes=allowed_schemes,
        allowed_hosts=allowed_hosts,
        resolve_dns=True,
    )

    body_bytes: Optional[bytes] = None
    req_headers = {"User-Agent": USER_AGENT}
    if json_body is not None:
        method = "POST"
        body_bytes = json.dumps(json_body).encode("utf-8")
        req_headers["Content-Type"] = "application/json"
    if headers:
        req_headers.update(headers)

    ckey = _cache_key(url, method, body_bytes) if cache_ttl > 0 else ""
    if ckey and ckey in _CACHE:
        exp, val = _CACHE[ckey]
        if time.monotonic() < exp:
            return val
        _CACHE.pop(ckey, None)

    req = urllib.request.Request(url, data=body_bytes, headers=req_headers, method=method)
    opener = urllib.request.build_opener(
        _SafeRedirectHandler(allowed_schemes=allowed_schemes, allowed_hosts=allowed_hosts)
    )

    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read(max_bytes + 1)
            if len(raw) > max_bytes:
                raise HttpError("too_large", "Response exceeded size limit.")
    except HttpError:
        raise
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise HttpError("not_found", "Not found (HTTP 404).", status=404)
        if e.code == 429:
            raise HttpError("rate_limited", "Rate-limited (HTTP 429).", status=429)
        if e.code == 403:
            # GitHub uses 403 for unauthenticated rate limits
            rem = e.headers.get("X-RateLimit-Remaining") if e.headers else None
            if rem == "0":
                raise HttpError("rate_limited", "API rate limit reached (HTTP 403).", status=403)
            raise HttpError("forbidden", "Access forbidden (HTTP 403).", status=403)
        raise HttpError("http_error", f"HTTP {e.code}.", status=e.code)
    except urllib.error.URLError as e:
        reason = getattr(e, "reason", e)
        if isinstance(reason, HttpError):
            raise reason
        if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in str(reason).lower():
            raise HttpError("timeout", "Request timed out.")
        raise HttpError("network", "Could not connect.")
    except (socket.timeout, TimeoutError):
        raise HttpError("timeout", "Request timed out.")
    except (ConnectionError, OSError):
        raise HttpError("network", "Could not connect.")

    if ckey:
        _CACHE[ckey] = (time.monotonic() + cache_ttl, raw)
    return raw


def fetch_json(
    url: str,
    *,
    method: str = "GET",
    json_body: Any = None,
    headers: Optional[dict[str, str]] = None,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = DEFAULT_MAX_BYTES,
    allowed_schemes: Sequence[str] = ("https",),
    allowed_hosts: Optional[Sequence[str]] = None,
    cache_ttl: float = 0.0,
) -> Any:
    raw = fetch_bytes(
        url,
        method=method,
        json_body=json_body,
        headers=headers,
        timeout=timeout,
        max_bytes=max_bytes,
        allowed_schemes=allowed_schemes,
        allowed_hosts=allowed_hosts,
        cache_ttl=cache_ttl,
    )
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        raise HttpError("bad_json", "Unreadable JSON response.")


def fetch_text(
    url: str,
    *,
    headers: Optional[dict[str, str]] = None,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = 128 * 1024,
    allowed_schemes: Sequence[str] = ("https",),
    allowed_hosts: Optional[Sequence[str]] = None,
    cache_ttl: float = 0.0,
) -> str:
    raw = fetch_bytes(
        url,
        headers=headers,
        timeout=timeout,
        max_bytes=max_bytes,
        allowed_schemes=allowed_schemes,
        allowed_hosts=allowed_hosts,
        cache_ttl=cache_ttl,
    )
    return raw.decode("utf-8", errors="replace")
