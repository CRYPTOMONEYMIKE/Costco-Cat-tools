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
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        ip = None
    if ip is not None:
        if getattr(ip, "ipv4_mapped", None) is not None:
            ip = ip.ipv4_mapped
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                or ip.is_multicast or ip.is_unspecified):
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
