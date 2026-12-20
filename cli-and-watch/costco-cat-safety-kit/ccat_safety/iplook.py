"""IP-literal classification: canonical vs disguised (non-canonical) IPv4/IPv6, and public check."""
import ipaddress
import socket

_BLOCKED_NETS = [ipaddress.ip_network(n) for n in (
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12",
    "192.0.0.0/24", "192.0.2.0/24", "192.88.99.0/24", "192.168.0.0/16", "198.18.0.0/15",
    "198.51.100.0/24", "203.0.113.0/24", "224.0.0.0/4", "240.0.0.0/4", "255.255.255.255/32",
    "::/128", "::1/128", "64:ff9b::/96", "64:ff9b:1::/48", "100::/64", "2001::/23", "2001:db8::/32",
    "2002::/16", "fc00::/7", "fe80::/10", "ff00::/8",
)]


def _parse_part(p):
    """Parse one inet_aton component: decimal, 0-prefixed octal, or 0x-prefixed hex."""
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
    """Parse an IPv4 literal the way browsers / inet_aton do (1-4 parts, hex, octal, decimal dword).
    Returns an ipaddress.IPv4Address or None."""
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
    # inet_aton rules: last part fills the remaining bytes
    limits = {1: [0xFFFFFFFF], 2: [0xFF, 0xFFFFFF], 3: [0xFF, 0xFF, 0xFFFF], 4: [0xFF] * 4}[n]
    if any(v > lim for v, lim in zip(nums, limits)):
        return None
    value = 0
    for i, v in enumerate(nums):
        if i == n - 1:
            value |= v
        else:
            value |= v << (8 * (4 - i - 1))
    return ipaddress.IPv4Address(value)


def ip_literal_kind(host):
    """('none', None) | ('canonical', ip) | ('noncanonical', ip|None)."""
    h = (host or "").strip().lower()
    bracketed = h.startswith("[") and h.endswith("]")
    if bracketed:
        h = h[1:-1]
    if not h:
        return ("none", None)
    try:
        ip = ipaddress.ip_address(h)
        if ip.version == 4 and str(ip) != h:
            return ("noncanonical", ip)
        if ip.version == 6 and bracketed is False and False:
            return ("noncanonical", ip)
        return ("canonical", ip)
    except ValueError:
        pass
    if ":" in h:
        return ("noncanonical", None)  # zoned / odd IPv6 spellings
    ip4 = loose_ipv4(h)
    if ip4 is not None:
        return ("noncanonical", ip4)
    cand = h
    if all(c in "0123456789abcdefx." for c in cand) and any(c.isdigit() for c in cand):
        try:
            infos = socket.getaddrinfo(cand, None, socket.AF_INET, socket.SOCK_STREAM, 0, socket.AI_NUMERICHOST)
            if infos:
                return ("noncanonical", ipaddress.IPv4Address(infos[0][4][0]))
        except (socket.gaierror, OSError, UnicodeError):
            pass
    return ("none", None)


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
    for net in _BLOCKED_NETS:
        if ip.version == net.version and ip in net:
            return False
    return True
