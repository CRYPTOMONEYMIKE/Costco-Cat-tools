"""Tiny stdlib-only HTTP/JSON helper with honest error classification (same style as Phase 9 net.py).

Phase 10A review fixes (Dec 19 2026):
  * SSRF guard: https only, no credentials in the URL, never localhost / private / link-local / reserved hosts,
    and every redirect target is checked the same way before it is followed.
  * Response size cap (8 MB) so a huge or endless response can't exhaust memory.
  * Timeouts are clamped to a sane range.
"""
import ipaddress
import json
import socket
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "CostcoCat-EvmSafetyScanner/1.0 (read-only)"
DEFAULT_TIMEOUT = 12.0
MAX_TIMEOUT = 30.0
MAX_RESPONSE_BYTES = 8 * 1024 * 1024


class FetchError(Exception):
    """Raised when a public API could not be read. kind is one of:
    rate_limited, timeout, http_error, network, bad_json, blocked_url."""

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


def check_url(url):
    """Raise FetchError('blocked_url') unless url is a public https URL."""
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
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_SafeRedirectHandler())
_DEFAULT_URLOPEN = urllib.request.urlopen


def clamp_timeout(timeout):
    try:
        t = float(timeout)
    except (TypeError, ValueError):
        return DEFAULT_TIMEOUT
    if t != t or t <= 0:
        return DEFAULT_TIMEOUT
    return min(t, MAX_TIMEOUT)


def get_json(url, timeout=DEFAULT_TIMEOUT, headers=None):
    """GET a URL and parse JSON. Raises FetchError (never a raw network exception)."""
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    check_url(url)
    req = urllib.request.Request(url, headers=hdrs, method="GET")
    timeout = clamp_timeout(timeout)
    try:
        # Tests patch urllib.request.urlopen; honour a patched urlopen, otherwise use the redirect-checking opener.
        opener_fn = urllib.request.urlopen if urllib.request.urlopen is not _DEFAULT_URLOPEN else _OPENER.open
        with opener_fn(req, timeout=timeout) as resp:
            raw = resp.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise FetchError("bad_json", "The public API sent back more data than we can safely read.")
    except FetchError:
        raise
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise FetchError("rate_limited", "The public API is rate-limiting requests right now (HTTP 429).", 429)
        raise FetchError("http_error", "The public API returned HTTP %s." % e.code, e.code)
    except socket.timeout:
        raise FetchError("timeout", "The public API took too long to answer (timeout).")
    except urllib.error.URLError as e:
        reason = getattr(e, "reason", e)
        if isinstance(reason, FetchError):
            raise reason
        if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in str(reason).lower():
            raise FetchError("timeout", "The public API took too long to answer (timeout).")
        raise FetchError("network", "Couldn't reach the public API.")
    except (TimeoutError, ConnectionError, OSError) as e:
        if isinstance(e, (socket.timeout, TimeoutError)):
            raise FetchError("timeout", "The public API took too long to answer (timeout).")
        raise FetchError("network", "Couldn't reach the public API.")
    except Exception:
        raise FetchError("network", "Couldn't reach the public API.")
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        raise FetchError("bad_json", "The public API sent back data that couldn't be read as JSON.")
