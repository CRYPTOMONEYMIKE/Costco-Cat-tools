"""SSRF guard, ported from src/lib/ssrf.ts."""
import ipaddress
import re

UNSPECIFIED_V4 = ".".join(["0", "0", "0", "0"])

BLOCKED_HOSTS = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata.google.com",
    "metadata",
}


def ipv4_to_int(ip):
    parts = ip.split(".")
    if len(parts) != 4:
        return None
    n = 0
    for part in parts:
        if not re.fullmatch(r"\d{1,3}", part):
            return None
        v = int(part)
        if v > 255:
            return None
        n = (n << 8) + v
    return n & 0xFFFFFFFF


def _in_cidr(ip_int, base, bits):
    base_int = ipv4_to_int(base)
    if base_int is None:
        return False
    mask = 0 if bits == 0 else (~0 << (32 - bits)) & 0xFFFFFFFF
    return (ip_int & mask) == (base_int & mask)


def is_blocked_ipv4(ip):
    n = ipv4_to_int(ip)
    if n is None:
        return True
    ranges = [
        (UNSPECIFIED_V4, 8), ("10.0.0.0", 8), ("100.64.0.0", 10), ("127.0.0.0", 8),
        ("169.254.0.0", 16), ("172.16.0.0", 12), ("192.0.0.0", 24), ("192.0.2.0", 24),
        ("192.88.99.0", 24), ("192.168.0.0", 16), ("198.18.0.0", 15), ("198.51.100.0", 24),
        ("203.0.113.0", 24), ("224.0.0.0", 4), ("240.0.0.0", 4),
    ]
    return any(_in_cidr(n, base, bits) for base, bits in ranges)


def _expand_ipv6(ip):
    raw = ip.lower().split("%")[0]
    dotted = re.match(r"^(.*:)(\d{1,3}(?:\.\d{1,3}){3})$", raw)
    if dotted:
        v4 = ipv4_to_int(dotted.group(2))
        if v4 is None:
            return None
        hi = format((v4 >> 16) & 0xFFFF, "x")
        lo = format(v4 & 0xFFFF, "x")
        raw = dotted.group(1) + hi + ":" + lo
    if ":" not in raw:
        return None
    halves = raw.split("::")
    if len(halves) > 2:
        return None
    head = halves[0].split(":") if halves[0] else []
    tail = halves[1].split(":") if len(halves) == 2 and halves[1] else []
    if any(len(p) > 4 for p in head) or any(len(p) > 4 for p in tail):
        return None
    missing = 8 - (len(head) + len(tail))
    if len(halves) == 1 and len(head) != 8:
        return None
    if len(halves) == 2 and missing < 0:
        return None
    filled = head + (["0"] * (missing if len(halves) == 2 else 0)) + tail
    if len(filled) != 8:
        return None
    return ":".join(p.zfill(4) for p in filled)


def is_blocked_ipv6(ip):
    full = _expand_ipv6(ip)
    if not full:
        return True
    if full in (
        "0000:0000:0000:0000:0000:0000:0000:0001",
        "0000:0000:0000:0000:0000:0000:0000:0000",
    ):
        return True
    if full.startswith("0000:0000:0000:0000:0000:ffff:"):
        last = "".join(full.split(":")[6:])
        a = int(last[0:2], 16)
        b = int(last[2:4], 16)
        c = int(last[4:6], 16)
        d = int(last[6:8], 16)
        return is_blocked_ipv4("%d.%d.%d.%d" % (a, b, c, d))
    first = int(full[0:4], 16)
    second = int(full[5:9], 16)
    if (first & 0xFE00) == 0xFC00:
        return True
    if (first & 0xFFC0) == 0xFE80:
        return True
    if (first & 0xFF00) == 0xFF00:
        return True
    if first == 0x2001 and second == 0x0DB8:
        return True
    if first == 0x0100 and second == 0:
        return True
    if first == 0x2001 and (second & 0xFFF0) == 0x0010:
        return True
    return False


def _ip_version(ip):
    try:
        parsed = ipaddress.ip_address(ip)
    except ValueError:
        return 0
    return parsed.version


def is_blocked_ip(ip):
    version = _ip_version(ip)
    if version == 4:
        return is_blocked_ipv4(ip)
    if version == 6:
        return is_blocked_ipv6(ip)
    return True


def hostname_looks_private(hostname):
    host = hostname
    if host.endswith("."):
        host = host[:-1]
    host = host.lower()
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    if not host:
        return True
    if host in BLOCKED_HOSTS:
        return True
    if host.endswith(".localhost") or host.endswith(".local") or host.endswith(".internal") or host.endswith(".lan"):
        return True
    if _ip_version(host):
        return is_blocked_ip(host)
    return False


def assert_safe_http_url(raw):
    try:
        from .parse_url import whatwg_parse
        url = whatwg_parse(raw)
    except Exception:
        return {"ok": False, "reason": "URL could not be parsed."}
    if not url.get("ok"):
        return {"ok": False, "reason": "URL could not be parsed."}
    if url.get("protocol") not in ("http:", "https:"):
        return {"ok": False, "reason": "Only http and https URLs can be checked."}
    if url.get("username") or url.get("password"):
        return {"ok": False, "reason": "URLs with embedded credentials are not fetched."}
    if url.get("port"):
        port = int(url["port"])
    else:
        port = 443 if url.get("protocol") == "https:" else 80
    if port not in (80, 443):
        return {"ok": False, "reason": "Only ports 80 and 443 can be checked."}
    if hostname_looks_private(url.get("hostname") or ""):
        return {"ok": False, "reason": "Non-public, private, loopback, link-local, and reserved hosts are blocked."}
    return {"ok": True, "url": url}


def assert_public_addresses(addresses):
    if not addresses:
        return {"ok": False, "reason": "Hostname did not resolve to a public address."}
    for address in addresses:
        if is_blocked_ip(address):
            return {"ok": False, "reason": "Hostname resolved to a non-public or reserved address."}
    return {"ok": True}
