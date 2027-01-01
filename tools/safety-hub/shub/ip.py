"""Port of src/lib/ip.ts (Safety Hub web app)."""
import re

from .jsutil import js_lower, js_trim

_V4 = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}\Z")
_HEX4 = re.compile(r"^[0-9a-f]{1,4}\Z", re.I | re.A)


def parse_ipv4(hostname):
    if not _V4.match(hostname):
        return None
    parts = [int(p) for p in hostname.split(".")]
    if any(p > 255 for p in parts):
        return None
    return parts


def is_cgnat_ipv4(parts):
    a = parts[0] if parts else None
    b = parts[1] if len(parts) > 1 else None
    return a == 100 and b is not None and 64 <= b <= 127


def is_private_or_reserved_ipv4(parts):
    a = parts[0] if parts else None
    b = parts[1] if len(parts) > 1 else None
    if a in (0, 10, 127):
        return True
    if a == 169 and b == 254:
        return True
    if a == 172 and b is not None and 16 <= b <= 31:
        return True
    if a == 192 and b == 168:
        return True
    if a == 198 and b in (18, 19):
        return True
    if is_cgnat_ipv4(parts):
        return True
    if a is not None and a >= 224:
        return True
    return False


def _parse_hextet(part):
    if not _HEX4.match(part):
        return None
    return int(part, 16)


def parse_ipv6(hostname):
    host = js_lower(js_trim(hostname))
    host = re.sub(r"^\[|\]\Z", "", host)
    zone = host.find("%")
    if zone >= 0:
        host = host[:zone]
    if ":" not in host:
        return None
    ipv4_tail = None
    last_colon = host.rfind(":")
    maybe_v4 = host[last_colon + 1:]
    if "." in maybe_v4:
        ipv4_tail = parse_ipv4(maybe_v4)
        if not ipv4_tail:
            return None
        host = "%s:%s:%s" % (host[:last_colon], format((ipv4_tail[0] << 8) | ipv4_tail[1], "x"),
                             format((ipv4_tail[2] << 8) | ipv4_tail[3], "x"))
    halves = host.split("::")
    if len(halves) > 2:
        return None
    left = halves[0].split(":") if halves[0] else []
    right = halves[1].split(":") if len(halves) == 2 and halves[1] else []
    if any(p == "" for p in left) or any(p == "" for p in right):
        return None
    missing = 8 - (len(left) + len(right))
    if len(halves) == 1 and missing != 0:
        return None
    if len(halves) == 2 and missing < 0:
        return None
    parts = left + (["0"] * missing if len(halves) == 2 else []) + right
    if len(parts) != 8:
        return None
    hextets = [_parse_hextet(p) for p in parts]
    if any(v is None for v in hextets):
        return None
    return hextets


def _mapped_ipv4(hextets):
    prefix_zero = all(p == 0 for p in hextets[:5])
    if prefix_zero and hextets[5] == 0xFFFF:
        return [hextets[6] >> 8, hextets[6] & 0xFF, hextets[7] >> 8, hextets[7] & 0xFF]
    return None


def classify_ip_host(hostname):
    ipv4 = parse_ipv4(hostname)
    if ipv4:
        return "stop" if is_private_or_reserved_ipv4(ipv4) else "caution"
    ipv6 = parse_ipv6(hostname)
    if not ipv6:
        return None
    mapped = _mapped_ipv4(ipv6)
    if mapped:
        return "stop" if is_private_or_reserved_ipv4(mapped) else "caution"
    first = ipv6[0]
    all_zero = all(p == 0 for p in ipv6)
    loopback = all(p == 0 for p in ipv6[:7]) and ipv6[7] == 1
    link_local = (first & 0xFFC0) == 0xFE80
    ula = (first & 0xFE00) == 0xFC00
    multicast = (first & 0xFF00) == 0xFF00
    if all_zero or loopback or link_local or ula or multicast:
        return "stop"
    return "caution"
