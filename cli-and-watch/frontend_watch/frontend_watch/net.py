"""Strict SSRF-guarded HTTPS JSON fetch + TLS probe for Frontend Watch (stdlib only).

Rules:
  * https only, port 443 only, no userinfo.
  * The URL host must be a DNS name on an allowlist (DoH / RDAP / IANA bootstrap hosts). IP-literal
    URLs are always refused, canonical or not.
  * Host names are resolved and EVERY resolved address must be public global unicast. The one
    exception: the box egress proxy range 198.18.0.0/15 is accepted only AFTER DNS resolution and
    only when the host is on the allowlist. It is never accepted as a literal or for other hosts.
  * Redirects are never followed automatically; each hop is re-validated by the same guard.
"""
import http.client
import ipaddress
import json
import socket
import ssl
import urllib.parse

USER_AGENT = "CostcoCat-FrontendWatch/1.0 (read-only DNS/RDAP/TLS monitor; https://costcocat.com)"
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 3
PROXY_NET = ipaddress.ip_network("198.18.0.0/15")

DOH_HOSTS = {"dns.google", "cloudflare-dns.com"}
BOOTSTRAP_HOSTS = {"data.iana.org"}

_BLOCKED_NETS = [ipaddress.ip_network(n) for n in (
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12",
    "192.0.0.0/24", "192.0.2.0/24", "192.88.99.0/24", "192.168.0.0/16", "198.18.0.0/15",
    "198.51.100.0/24", "203.0.113.0/24", "224.0.0.0/4", "240.0.0.0/4", "255.255.255.255/32",
    "::/128", "::1/128", "64:ff9b::/96", "64:ff9b:1::/48", "100::/64", "2001::/23", "2001:db8::/32",
    "2002::/16", "fc00::/7", "fe80::/10", "ff00::/8",
)]
_LOCAL_NAMES = (".localhost", ".local", ".internal", ".lan", ".home", ".corp", ".arpa")


class BlockedURL(Exception):
    pass


class FetchError(Exception):
    def __init__(self, kind, message, status=None):
        super().__init__(message)
        self.kind = kind
        self.status = status


def _embedded_v4(ip):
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
        return ipaddress.IPv4Address(b[12:])
    return None


def _parse_part(p):
    if p == "":
        return None
    try:
        if p.lower().startswith("0x"):
            return int(p, 16) if len(p) > 2 else 0
        if len(p) > 1 and p.startswith("0"):
            return int(p, 8)
        if p.isdigit():
            return int(p, 10)
    except ValueError:
        return None
    return None


def loose_ipv4(host):
    h = (host or "").strip().lower().rstrip(".")
    if not h or len(h) > 64:
        return None
    parts = h.split(".")
    if len(parts) > 4:
        return None
    nums = [_parse_part(p) for p in parts]
    if any(n is None for n in nums):
        return None
    n = len(nums)
    limits = {1: [0xFFFFFFFF], 2: [0xFF, 0xFFFFFF], 3: [0xFF, 0xFF, 0xFFFF], 4: [0xFF] * 4}[n]
    if any(v > lim for v, lim in zip(nums, limits)):
        return None
    value = 0
    for i, v in enumerate(nums):
        value |= v if i == n - 1 else v << (8 * (4 - i - 1))
    return ipaddress.IPv4Address(value)


def ip_literal_kind(host):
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
    if ":" in h:
        return ("noncanonical", None)
    ip4 = loose_ipv4(h)
    if ip4 is not None:
        return ("noncanonical", ip4)
    return ("none", None)


def is_public_ip(addr):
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
    for n in _BLOCKED_NETS:
        if ip.version == n.version and ip in n:
            return False
    return True


def is_proxy_ip(addr):
    try:
        ip = ipaddress.ip_address(str(addr))
    except ValueError:
        return False
    return ip.version == 4 and ip in PROXY_NET


def default_resolver(host):
    infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    out = []
    for i in infos:
        a = i[4][0]
        if a not in out:
            out.append(a)
    return out


def host_allowed(host, allowed_hosts):
    h = host.lower().rstrip(".")
    return h in {a.lower() for a in allowed_hosts}


def check_url(url, allowed_hosts, resolver=None):
    """Validate an outbound URL. Returns (host, resolved_ips). Raises BlockedURL."""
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
    kind, _ = ip_literal_kind(host)
    if kind != "none":
        raise BlockedURL("IP-literal URLs are not allowed")
    if host == "localhost" or host.endswith(_LOCAL_NAMES) or "." not in host:
        raise BlockedURL("local name")
    if not host_allowed(host, allowed_hosts):
        raise BlockedURL("host not on allowlist")
    try:
        ips = (resolver or default_resolver)(host)
    except Exception:
        raise FetchError("dns", "DNS resolution failed")
    if not ips:
        raise FetchError("dns", "no addresses")
    for a in ips:
        if not (is_public_ip(a) or is_proxy_ip(a)):
            raise BlockedURL("resolved to a non-public address")
    return host, ips


def _request_once(url, host, timeout, accept):
    u = urllib.parse.urlsplit(url)
    path = u.path or "/"
    if u.query:
        path += "?" + u.query
    ctx = ssl.create_default_context()
    conn = http.client.HTTPSConnection(host, 443, timeout=timeout, context=ctx)
    try:
        conn.request("GET", path, headers={"User-Agent": USER_AGENT, "Accept": accept})
        resp = conn.getresponse()
        status = resp.status
        headers = {k.lower(): v for k, v in resp.getheaders()}
        raw = resp.read(MAX_RESPONSE_BYTES + 1)
    except (socket.timeout, TimeoutError):
        raise FetchError("timeout", "timeout")
    except (OSError, ssl.SSLError, http.client.HTTPException):
        raise FetchError("network", "network error")
    finally:
        conn.close()
    if len(raw) > MAX_RESPONSE_BYTES:
        raise FetchError("too_large", "response too large")
    return status, headers, raw


def fetch_json(url, allowed_hosts, timeout=8.0, resolver=None, transport=None, accept="application/dns-json, application/rdap+json, application/json"):
    """GET JSON with guard + manual redirect validation. Returns (status, parsed_json_or_None).
    404 returns (404, None). transport(url, host, timeout, accept) is injectable for tests."""
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        host, _ips = check_url(current, allowed_hosts, resolver=resolver)
        status, headers, raw = (transport or _request_once)(current, host, timeout, accept)
        if status in (301, 302, 303, 307, 308):
            loc = headers.get("location")
            if not loc:
                raise FetchError("http_error", "redirect without Location", status)
            current = urllib.parse.urljoin(current, loc)
            continue
        if status == 404:
            return 404, None
        if status == 429:
            raise FetchError("rate_limited", "rate limited", 429)
        if status != 200:
            raise FetchError("http_error", "HTTP %s" % status, status)
        try:
            return 200, json.loads(raw.decode("utf-8"))
        except Exception:
            raise FetchError("bad_json", "bad JSON", status)
    raise FetchError("http_error", "too many redirects")


# ------------------------------------------------------------------ TLS probe
DOMAIN_RE = None


def tls_probe(host, timeout=8.0, resolver=None, connector=None):
    """Connect to host:443 with SNI + certificate verification and return the peer certificate dict
    and DER sha256. Only for validated watchlist host names. connector is injectable for tests."""
    import hashlib
    import re
    h = (host or "").strip().lower().rstrip(".")
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+", h):
        raise BlockedURL("bad host name")
    if ip_literal_kind(h)[0] != "none":
        raise BlockedURL("IP literal")
    ips = (resolver or default_resolver)(h)
    if not ips:
        raise FetchError("dns", "no addresses")
    for a in ips:
        if not (is_public_ip(a) or is_proxy_ip(a)):
            raise BlockedURL("resolved to a non-public address")
    if connector:
        return connector(h)
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((h, 443), timeout=timeout) as s:
            with ctx.wrap_socket(s, server_hostname=h) as t:
                cert = t.getpeercert()
                der = t.getpeercert(True)
    except ssl.SSLCertVerificationError as e:
        return {"status": "cert_invalid", "error": (getattr(e, "verify_message", None) or "verify failed")[:120]}
    except (socket.timeout, TimeoutError):
        raise FetchError("timeout", "timeout")
    except (OSError, ssl.SSLError):
        raise FetchError("network", "TLS connection failed")
    return cert_summary(cert, der)


def _name(tuples, key):
    for rdn in tuples or ():
        for k, v in rdn:
            if k == key:
                return v
    return None


def cert_summary(cert, der=None):
    import hashlib
    sans = sorted({v.lower().rstrip(".") for k, v in (cert.get("subjectAltName") or ()) if k == "DNS"})
    out = {
        "status": "ok",
        "issuer_org": _name(cert.get("issuer"), "organizationName"),
        "issuer_cn": _name(cert.get("issuer"), "commonName"),
        "subject_cn": _name(cert.get("subject"), "commonName"),
        "san": sans,
        "not_after": cert.get("notAfter"),
    }
    if der:
        out["fingerprint_sha256"] = hashlib.sha256(der).hexdigest()
    return out
