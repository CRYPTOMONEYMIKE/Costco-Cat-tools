"""Pinned HTTP client, ported from src/lib/pinned-fetch.ts.

Connects to a previously resolved public IP (so DNS cannot rebind between the check and the connection),
sends the original Host header, uses SNI for HTTPS, never follows redirects itself, never runs JavaScript,
and never reads a response body for HEAD."""
import ipaddress

from .parse_url import whatwg_resolve
from .ssrf import assert_public_addresses, assert_safe_http_url, is_blocked_ip


class PinnedResponse:
    def __init__(self, status, headers, body, url):
        self.status = status
        self.headers = headers
        self.body = body
        self.url = url


def response_header(res, name):
    value = res.headers.get(name.lower())
    if isinstance(value, list):
        return value[0] if value else None
    return value


def pinned_request(url, addresses, method, timeout_ms, max_bytes=0, headers=None):
    check = assert_public_addresses(addresses)
    if not check["ok"]:
        raise RuntimeError(check["reason"])
    ip = addresses[0] if addresses else ""
    try:
        ipaddress.ip_address(ip)
        valid = True
    except ValueError:
        valid = False
    if not ip or is_blocked_ip(ip) or not valid:
        raise RuntimeError("Refusing to connect to a blocked address.")

    protocol = url["protocol"]
    port = int(url["port"]) if url.get("port") else (443 if protocol == "https:" else 80)
    path = (url.get("pathname") or "/") + (url.get("search") or "")
    host_header = url.get("host") or url.get("hostname")
    timeout = timeout_ms / 1000.0
    req_headers = {"host": host_header}
    if headers:
        req_headers.update(headers)

    if protocol not in ("http:", "https:"):
        raise RuntimeError("Only http and https URLs can be checked.")
    from .http_raw import request as raw_request
    res = raw_request(
        ip, port, url["hostname"], host_header, path, method, timeout,
        tls=(protocol == "https:"), max_bytes=max_bytes, headers=req_headers,
    )
    return PinnedResponse(res.status, res.headers, res.body, url["href"])


def pinned_fetch_follow(start_url, resolve_public, method, timeout_ms, max_bytes=0, max_hops=5, headers=None):
    current = start_url
    for _ in range(max_hops):
        safe = assert_safe_http_url(current)
        if not safe["ok"]:
            raise RuntimeError(safe["reason"])
        resolved = resolve_public(safe["url"]["hostname"])
        if resolved.get("error") or not resolved.get("addresses"):
            raise RuntimeError(resolved.get("error") or "Hostname did not resolve to a public address.")
        res = pinned_request(safe["url"], resolved["addresses"], method, timeout_ms, max_bytes, headers)
        location = response_header(res, "location")
        if 300 <= res.status < 400 and location:
            nxt = whatwg_resolve(location, safe["url"]["href"])
            if not nxt.get("ok"):
                raise RuntimeError("Redirect target could not be parsed.")
            current = nxt["href"]
            continue
        return res
    raise RuntimeError("Stopped after too many redirects.")
