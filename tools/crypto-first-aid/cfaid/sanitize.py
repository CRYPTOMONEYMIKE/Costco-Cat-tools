"""Field sanitizers (port of crypto-first-aid web src/sanitize.ts).

sanitize_url mirrors the browser URL parser for the cases the web app cares about: only http/https, no user:pass,
fragment removed, host lower-cased, default ports dropped, bare hosts get a trailing slash, spaces percent-encoded."""
import re
from urllib.parse import quote

CONTROL_AND_BIDI = re.compile(
    "[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F\u200B-\u200F\u202A-\u202E\u2066-\u2069]")

FIELD_LIMITS = {"address": 88, "txHash": 90, "url": 300, "notes": 500}

_SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:")
_WS = re.compile(r"\s+")
_BAD_HOST = set(' <>"|\u0060{}')


def strip_unsafe_chars(value):
    return _WS.sub(" ", CONTROL_AND_BIDI.sub("", value)).strip()


def clamp(value, max_len):
    """JS String.slice counts UTF-16 code units."""
    units = value.encode("utf-16-le")
    if len(units) // 2 <= max_len:
        return value
    return units[:max_len * 2].decode("utf-16-le", errors="ignore")


def sanitize_plain(value, max_len):
    return clamp(strip_unsafe_chars(value), max_len)


def sanitize_address(value):
    cleaned = sanitize_plain(value, FIELD_LIMITS["address"])
    return re.sub(r"[^1-9A-HJ-NP-Za-km-z0-9xXa-fA-F]", "", cleaned)


def sanitize_tx_hash(value):
    cleaned = sanitize_plain(value, FIELD_LIMITS["txHash"])
    return re.sub(r"[^1-9A-HJ-NP-Za-km-z0-9xXa-fA-F]", "", cleaned)


def _parse_ipv4_number(part):
    """WHATWG IPv4 number parser: returns int or None (failure)."""
    if part == "":
        return None
    radix = 10
    if len(part) >= 2 and part[:2].lower() == "0x":
        part, radix = part[2:], 16
    elif len(part) >= 2 and part[0] == "0":
        part, radix = part[1:], 8
    if part == "":
        return 0
    digits = {10: "0123456789", 16: "0123456789abcdefABCDEF", 8: "01234567"}[radix]
    if any(c not in digits for c in part):
        return None
    return int(part, radix)


def _ends_in_number(host):
    parts = host.split(".")
    if parts and parts[-1] == "":
        if len(parts) == 1:
            return False
        parts = parts[:-1]
    last = parts[-1] if parts else ""
    if last and all(c in "0123456789" for c in last):
        return True
    return _parse_ipv4_number(last) is not None


def _ipv4_or_domain(host):
    if not _ends_in_number(host):
        return host
    parts = host.split(".")
    if parts and parts[-1] == "":
        parts = parts[:-1]
    if len(parts) > 4:
        return None
    nums = []
    for p in parts:
        n = _parse_ipv4_number(p)
        if n is None:
            return None
        nums.append(n)
    if any(n > 255 for n in nums[:-1]):
        return None
    if nums[-1] >= 256 ** (5 - len(nums)):
        return None
    ipv4 = nums[-1]
    for i, n in enumerate(nums[:-1]):
        ipv4 += n * 256 ** (3 - i)
    return ".".join(str((ipv4 >> shift) & 255) for shift in (24, 16, 8, 0))


def _js_url_to_string(scheme, netloc, path, query):
    hostport = netloc
    port = ""
    if hostport.startswith("["):
        end = hostport.find("]")
        if end < 0:
            return None
        host, rest = hostport[:end + 1], hostport[end + 1:]
        if rest.startswith(":"):
            port = rest[1:]
        elif rest:
            return None
    elif ":" in hostport:
        host, port = hostport.rsplit(":", 1)
    else:
        host = hostport
    host = host.lower()
    if "%" in host:
        if re.search(r"%(?![0-9A-Fa-f]{2})", host):
            return None
        try:
            from urllib.parse import unquote_to_bytes
            host = unquote_to_bytes(host).decode("utf-8")
        except Exception:
            return None
        host = host.lower()
    if any(ord(c) > 127 for c in host):
        try:
            host = host.encode("idna").decode("ascii")
        except Exception:
            return None
    if (scheme == "https" and port == "443") or (scheme == "http" and port == "80"):
        port = ""
    if port and not port.isdigit():
        return None
    if not host or host in ("[]",):
        return None
    if not host.startswith("["):
        host = _ipv4_or_domain(host)
        if host is None:
            return None
    safe = "!$&'()*+,-./:;=?@_~%"
    path = quote(path, safe=safe)
    query = quote(query, safe=safe + "?")
    if not path:
        path = "/"
    out = "%s://%s%s%s" % (scheme, host, ":" + port if port else "", path)
    if query:
        out += "?" + query
    return out


def sanitize_url(value):
    cleaned = sanitize_plain(value, FIELD_LIMITS["url"])
    if not cleaned:
        return ""
    with_scheme = cleaned if _SCHEME.match(cleaned) else "https://" + cleaned
    m = _SCHEME.match(with_scheme)
    scheme = m.group(0)[:-1].lower()
    if scheme not in ("https", "http"):
        return ""
    rest = with_scheme[len(m.group(0)):].replace("\\", "/")
    # browsers drop tab/newline inside URLs
    rest = rest.replace("\t", "").replace("\n", "").replace("\r", "")
    rest = rest.lstrip("/")
    rest = rest.split("#", 1)[0]
    query = ""
    if "?" in rest:
        rest, query = rest.split("?", 1)
    if "/" in rest:
        netloc, path = rest.split("/", 1)
        path = "/" + path
    else:
        netloc, path = rest, ""
    if any(c in _BAD_HOST for c in netloc):
        return ""
    if "@" in netloc:
        # An empty userinfo ("https://@host") is dropped by browsers; any real user:pass is refused.
        userinfo, hostpart = netloc.rsplit("@", 1)
        if userinfo.strip(":"):
            return ""
        netloc = hostpart
    try:
        out = _js_url_to_string(scheme, netloc, path, query)
    except Exception:
        return ""
    return out or ""


def sanitize_notes(value):
    return sanitize_plain(value, FIELD_LIMITS["notes"])


def is_likely_solana_address(value):
    return re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", value) is not None


def is_likely_evm_address(value):
    return re.fullmatch(r"0x[0-9a-fA-F]{40}", value) is not None


def is_likely_evm_tx_hash(value):
    return re.fullmatch(r"0x[0-9a-fA-F]{64}", value) is not None


def is_likely_solana_signature(value):
    return re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{64,90}", value) is not None
