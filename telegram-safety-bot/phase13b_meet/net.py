"""Strict SSRF guard + safe HTTPS JSON fetch for Phase 13B /meet (stdlib only).

Rules (Phase 12 review fix: non-canonical IPv4 bypass):
  * https only; no userinfo; no localhost/.local/.internal names; only port 443.
  * IP literals must be CANONICAL. Anything socket.inet_aton / getaddrinfo would read as an
    address but ipaddress does not parse as a plain address is rejected:
      0x7f000001, 2130706433, 127.1, 0177.0.0.1, 0x7f.1, [::1], [::ffff:127.0.0.1], fe80::1%eth0 ...
  * Hostnames are resolved with socket.getaddrinfo and EVERY returned address must be a public,
    global unicast address (no loopback/private/link-local/multicast/reserved/CGNAT/6to4/Teredo...).
  * Redirects are never followed automatically: every hop is re-validated by the same guard.
"""
import ipaddress
import json
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "CostcoCat-MeetCheck/13B (read-only RDAP)"
DEFAULT_TIMEOUT = 4.0
MAX_RESPONSE_BYTES = 512 * 1024
MAX_REDIRECTS = 4

_BLOCKED_NETS = [ipaddress.ip_network(n) for n in (
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12",
    "192.0.0.0/24", "192.0.2.0/24", "192.88.99.0/24", "192.168.0.0/16", "198.18.0.0/15",
    "198.51.100.0/24", "203.0.113.0/24", "224.0.0.0/4", "240.0.0.0/4", "255.255.255.255/32",
    "::/128", "::1/128", "64:ff9b::/96", "64:ff9b:1::/48", "100::/64", "2001::/23", "2001:db8::/32",
    "2002::/16", "fc00::/7", "fe80::/10", "ff00::/8",
)]
_LOCAL_NAMES = ("localhost", ".localhost", ".local", ".internal", ".lan", ".home", ".corp", ".arpa")


class BlockedURL(Exception):
    """The URL (or one of its redirect hops / resolved addresses) is not a safe public https target."""


class FetchError(Exception):
    def __init__(self, kind, message, status=None):
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.status = status


def _embedded_v4(ip):
    """Return the embedded IPv4 for mapped / 6to4 / Teredo / NAT64 IPv6 addresses, else None."""
    if ip.version != 6:
        return None
    if ip.ipv4_mapped:
        return ip.ipv4_mapped
    if getattr(ip, "sixtofour", None):
        return ip.sixtofour
    if getattr(ip, "teredo", None):
        return ip.teredo[1]
    b = ip.packed
    if b[:12] == b"\x00\x64\xff\x9b" + b"\x00" * 8:
        return ipaddress.IPv4Address(b[12:])
    if b[:12] == b"\x00" * 12 and b[12:] != b"\x00" * 4:
        return ipaddress.IPv4Address(b[12:])  # deprecated IPv4-compatible ::a.b.c.d
    return None


def is_public_ip(addr):
    """True only for a public global-unicast address."""
    try:
        ip = ipaddress.ip_address(str(addr).split("%", 1)[0])
    except ValueError:
        return False
    inner = _embedded_v4(ip)
    if inner is not None:
        return is_public_ip(str(inner))
    if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved
            or ip.is_unspecified or not ip.is_global):
        return False
    for net in _BLOCKED_NETS:
        if ip.version == net.version and ip in net:
            return False
    return True


def ip_literal_kind(host):
    """Classify a host string.
    Returns ('none', None)            -> not an IP literal (a DNS name)
            ('canonical', ip)        -> plain canonical IPv4 dotted quad or plain IPv6
            ('noncanonical', ip|None)-> numeric/odd form that resolves like an IP
                                        (0x7f000001, 2130706433, 127.1, 0177.0.0.1, zoned IPv6...)
    """
    h = (host or "").strip().lower()
    if h.startswith("[") and h.endswith("]"):
        h = h[1:-1]
    if not h:
        return ("none", None)
    try:
        ip = ipaddress.ip_address(h)
        # ipaddress accepts some forms we still don't want (e.g. leading zeros are rejected by
        # ipaddress already; zone ids raise ValueError). Canonical means str(ip) round-trips,
        # allowing only case / zero-compression differences for IPv6.
        if ip.version == 4 and str(ip) != h:
            return ("noncanonical", ip)
        return ("canonical", ip)
    except ValueError:
        pass
    # Not a plain address. Does the OS still treat it as one?
    cand = h.split("%", 1)[0]
    if ":" in cand:
        return ("noncanonical", None)
    try:
        packed = socket.inet_aton(cand)
        return ("noncanonical", ipaddress.IPv4Address(packed))
    except (OSError, UnicodeEncodeError):
        pass
    # Pure digits / hex-ish labels that getaddrinfo may still resolve numerically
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


def _host_is_local_name(host):
    h = host.lower().rstrip(".")
    return h == "localhost" or h.endswith(_LOCAL_NAMES[1:]) or "." not in h


def check_url(url, resolver=None, allowed_hosts=None):
    """Validate a URL for an outbound request. Returns the list of resolved public IPs.
    Raises BlockedURL on any violation. resolver(host) -> list of IP strings (injectable for tests)."""
    try:
        u = urllib.parse.urlsplit(str(url))
        host = (u.hostname or "").lower().rstrip(".")
        port = u.port
    except Exception:
        raise BlockedURL("unreadable URL")
    if u.scheme != "https" or not host:
        raise BlockedURL("only https URLs are allowed")
    if u.username is not None or u.password is not None:
        raise BlockedURL("userinfo in URL")
    if port not in (None, 443):
        raise BlockedURL("non-standard port")
    kind, ip = ip_literal_kind(host)
    if kind == "noncanonical":
        raise BlockedURL("non-canonical IP address")
    if kind == "canonical":
        if not is_public_ip(str(ip)):
            raise BlockedURL("non-public IP address")
        if allowed_hosts is not None and host not in allowed_hosts:
            raise BlockedURL("host not allowed")
        return [str(ip)]
    if _host_is_local_name(host):
        raise BlockedURL("local host name")
    if allowed_hosts is not None and not any(host == a or host.endswith("." + a) for a in allowed_hosts):
        raise BlockedURL("host not allowed")
    try:
        host.encode("ascii")
    except UnicodeEncodeError:
        try:
            host = host.encode("idna").decode("ascii")
        except Exception:
            raise BlockedURL("bad host name")
    try:
        if resolver is not None:
            addrs = list(resolver(host))
        else:
            addrs = [ai[4][0] for ai in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)]
    except Exception:
        raise FetchError("network", "DNS lookup failed")
    if not addrs:
        raise FetchError("network", "DNS lookup returned nothing")
    for a in addrs:
        if not is_public_ip(a):
            raise BlockedURL("host resolves to a non-public address")
    return addrs


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _open(url, timeout):
    opener = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/rdap+json, application/json"})
    return opener.open(req, timeout=timeout)


def safe_get_json(url, timeout=DEFAULT_TIMEOUT, resolver=None, opener=None, allowed_hosts=None):
    """GET a JSON document with the SSRF guard on the first URL and on EVERY redirect hop.
    Returns (status, data_or_None). 404 returns (404, None). Raises BlockedURL / FetchError."""
    opener = opener or _open
    current = url
    for _hop in range(MAX_REDIRECTS + 1):
        check_url(current, resolver=resolver, allowed_hosts=allowed_hosts)
        try:
            resp = opener(current, timeout)
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308):
                loc = e.headers.get("Location") if e.headers else None
                try:
                    e.close()
                except Exception:
                    pass
                if not loc:
                    raise FetchError("http_error", "redirect without Location", e.code)
                current = urllib.parse.urljoin(current, loc)
                continue
            code = e.code
            try:
                e.close()
            except Exception:
                pass
            if code == 404:
                return (404, None)
            if code == 429:
                raise FetchError("rate_limited", "rate limited", 429)
            raise FetchError("http_error", "HTTP %s" % code, code)
        except (socket.timeout, TimeoutError):
            raise FetchError("timeout", "timeout")
        except urllib.error.URLError as e:
            reason = getattr(e, "reason", e)
            if isinstance(reason, (socket.timeout, TimeoutError)):
                raise FetchError("timeout", "timeout")
            raise FetchError("network", "network error")
        except (OSError, ssl.SSLError):
            raise FetchError("network", "network error")
        with resp:
            status = getattr(resp, "status", 200)
            if status in (301, 302, 303, 307, 308):
                loc = resp.headers.get("Location")
                if not loc:
                    raise FetchError("http_error", "redirect without Location", status)
                current = urllib.parse.urljoin(current, loc)
                continue
            raw = resp.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise FetchError("bad_json", "response too large")
        try:
            return (status, json.loads(raw.decode("utf-8")))
        except Exception:
            raise FetchError("bad_json", "bad JSON")
    raise FetchError("http_error", "too many redirects")
