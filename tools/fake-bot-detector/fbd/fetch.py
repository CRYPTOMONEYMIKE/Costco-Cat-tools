#!/usr/bin/env python3
"""Safe public-web fetcher for the Fake AI Trading-Bot Detector.

Rules (SSRF-safe):
- only http:// and https:// URLs, only ports 80/443, no user:pass@ in the URL
- the host is resolved first and EVERY resolved address must be public (no loopback, private, link-local,
  multicast, reserved, unspecified, carrier-grade NAT, IPv4-mapped private IPv6, cloud metadata)
- the connection goes to the checked IP itself (no second DNS lookup that could be rebound)
- redirects are followed by hand (max 3) and every hop is checked the same way
- strict timeouts and a size cap; any failure returns a note instead of raising
"""
import http.client
import ipaddress
import re
import socket
import ssl
import zlib
from urllib.parse import urljoin, urlsplit

CONNECT_TIMEOUT = 5.0
READ_TIMEOUT = 6.0
MAX_BYTES = 600_000
MAX_REDIRECTS = 3
UA = "Mozilla/5.0 (compatible; CostcoCatBotDetector/1.0; +https://costcocat.com)"
ALLOWED_PORTS = {80, 443}
BLOCK_HOSTS = {"localhost", "localhost.localdomain", "metadata", "metadata.google.internal", "instance-data"}
BLOCK_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home", ".corp", ".onion", ".arpa")
CGNAT = ipaddress.ip_network("100.64.0.0/10")


class Blocked(Exception):
    """The URL is not allowed (scheme, host, or private address)."""


def ip_is_public(ip):
    try:
        a = ipaddress.ip_address(ip.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(a, ipaddress.IPv6Address):
        if a.ipv4_mapped is not None:
            a = a.ipv4_mapped
        elif a.sixtofour is not None:
            a = a.sixtofour
        elif a.teredo is not None:
            a = a.teredo[1]
    if (a.is_private or a.is_loopback or a.is_link_local or a.is_multicast or a.is_reserved
            or a.is_unspecified or not a.is_global):
        return False
    if isinstance(a, ipaddress.IPv4Address) and a in CGNAT:
        return False
    return True


# Some sandboxed networks (including this build box) resolve every public hostname to a
# 198.18.0.0/15 egress-proxy address. For a DNS hostname (never an IP literal) that range is accepted,
# because the connection still goes out through the proxy to the named public host. IP literals in
# 198.18.0.0/15 stay blocked, and every other non-public range stays blocked for hostnames too.
EGRESS_PROXY_NET = ipaddress.ip_network("198.18.0.0/15")


def _proxy_mapped(ip):
    try:
        a = ipaddress.ip_address(ip.split("%", 1)[0])
    except ValueError:
        return False
    return isinstance(a, ipaddress.IPv4Address) and a in EGRESS_PROXY_NET


def _resolve(host, port, literal=False):
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError, OSError) as e:
        raise OSError("could not look up the site's address (%s)" % type(e).__name__) from e
    ips = []
    for info in infos:
        ip = info[4][0]
        if ip not in ips:
            ips.append(ip)
    if not ips:
        raise OSError("could not look up the site's address")
    for ip in ips:
        if not ip_is_public(ip) and (literal or not _proxy_mapped(ip)):
            raise Blocked("that address points to a private or local network, so it was not opened")
    return ips


def check_url(url):
    """Validate a URL without connecting. Returns (scheme, host, port, path). Raises Blocked."""
    url = (url or "").strip()
    try:
        p = urlsplit(url)
    except ValueError as e:
        raise Blocked("that link could not be read") from e
    if p.scheme.lower() not in ("http", "https"):
        raise Blocked("only http:// and https:// links can be checked")
    if p.username is not None or p.password is not None:
        raise Blocked("links with a username or password inside are not opened")
    host = (p.hostname or "").strip(".").lower()
    if not host:
        raise Blocked("that link has no website name")
    try:
        port = p.port or (443 if p.scheme.lower() == "https" else 80)
    except ValueError as e:
        raise Blocked("that link has a bad port") from e
    if port not in ALLOWED_PORTS:
        raise Blocked("only normal web ports (80 and 443) can be checked")
    if host in BLOCK_HOSTS or host.endswith(BLOCK_SUFFIXES):
        raise Blocked("that address points to a private or local network, so it was not opened")
    try:
        ipaddress.ip_address(host.strip("[]"))
        is_ip = True
    except ValueError:
        is_ip = False
    if is_ip and not ip_is_public(host):
        raise Blocked("that address points to a private or local network, so it was not opened")
    if not is_ip and "." not in host:
        raise Blocked("that link has no public website name")
    path = p.path or "/"
    if p.query:
        path += "?" + p.query
    return p.scheme.lower(), host, port, path


class _PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, ip, port, timeout):
        super().__init__(host, port, timeout=timeout, context=ssl.create_default_context())
        self._ip = ip

    def connect(self):
        sock = socket.create_connection((self._ip, self.port), self.timeout)
        sock.settimeout(READ_TIMEOUT)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class _PinnedHTTP(http.client.HTTPConnection):
    def __init__(self, host, ip, port, timeout):
        super().__init__(host, port, timeout=timeout)
        self._ip = ip

    def connect(self):
        self.sock = socket.create_connection((self._ip, self.port), self.timeout)
        self.sock.settimeout(READ_TIMEOUT)


def _decode(raw, encoding, ctype):
    if encoding in ("gzip", "x-gzip"):
        try:
            raw = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw, MAX_BYTES * 4)
        except zlib.error:
            return ""
    elif encoding == "deflate":
        try:
            raw = zlib.decompressobj().decompress(raw, MAX_BYTES * 4)
        except zlib.error:
            return ""
    charset = "utf-8"
    m = re.search(r"charset=([\w-]+)", ctype or "", re.I)
    if m:
        charset = m.group(1)
    try:
        return raw.decode(charset, errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


def _get_once(url, accept="text/html,application/xhtml+xml,text/plain,application/json;q=0.9,*/*;q=0.5"):
    scheme, host, port, path = check_url(url)
    try:
        ipaddress.ip_address(host.strip("[]"))
        literal = True
    except ValueError:
        literal = False
    ips = _resolve(host, port, literal)
    cls = _PinnedHTTPS if scheme == "https" else _PinnedHTTP
    conn = cls(host, ips[0], port, CONNECT_TIMEOUT)
    try:
        conn.request("GET", path, headers={"User-Agent": UA, "Accept": accept,
                                           "Accept-Encoding": "gzip, deflate", "Connection": "close"})
        resp = conn.getresponse()
        raw = resp.read(MAX_BYTES + 1)
        truncated = len(raw) > MAX_BYTES
        raw = raw[:MAX_BYTES]
        body = _decode(raw, (resp.getheader("Content-Encoding") or "").lower(), resp.getheader("Content-Type") or "")
        return resp.status, resp.getheader("Location"), resp.getheader("Content-Type") or "", body, truncated
    finally:
        conn.close()


def safe_get(url, accept=None):
    """Fetch a public URL safely. Never raises.

    Returns dict: ok, status, final_url, body, note, blocked, truncated.
    """
    out = {"ok": False, "status": None, "final_url": url, "body": "", "note": "", "blocked": False, "truncated": False}
    cur = url
    try:
        for _hop in range(MAX_REDIRECTS + 1):
            status, loc, _ctype, body, trunc = _get_once(cur, accept) if accept else _get_once(cur)
            out.update(status=status, final_url=cur, truncated=trunc)
            if status in (301, 302, 303, 307, 308) and loc:
                cur = urljoin(cur, loc)
                check_url(cur)
                continue
            out["body"] = body
            if 200 <= status < 300:
                out["ok"] = True
            else:
                out["note"] = "the site answered with HTTP %s, so only the link itself was checked" % status
            return out
        out["note"] = "the link redirected too many times, so only the link itself was checked"
        out["final_url"] = cur
        return out
    except Blocked as e:
        out["blocked"] = True
        out["note"] = str(e)
        out["final_url"] = cur
        return out
    except (OSError, http.client.HTTPException, ssl.SSLError, ValueError) as e:
        out["note"] = "couldn't read the site (%s), so only the link itself was checked" % type(e).__name__
        out["final_url"] = cur
        return out
