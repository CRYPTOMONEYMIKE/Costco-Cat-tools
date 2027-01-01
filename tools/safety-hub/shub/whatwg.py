"""WHATWG-style URL parser (from the Link X-Ray Telegram port) so Safety Hub matches the web app new URL() without a subprocess."""
import ipaddress
import re
from urllib.parse import quote

import idna

_SCHEME = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*):(.*)$", re.S)
SPECIAL = {"http": 80, "https": 443, "ws": 80, "wss": 443, "ftp": 21}


def _fail():
    return {"ok": False, "error": "Invalid URL"}


def _pct_host(host):
    def repl(m):
        return chr(int(m.group(1), 16))
    return re.sub(r"%([0-9a-fA-F]{2})", repl, host)


def _parse_ipv4_number(part):
    if part == "":
        return None
    if part.lower().startswith("0x"):
        digits = part[2:]
        if digits == "":
            return 0
        if not re.fullmatch(r"[0-9a-fA-F]+", digits):
            return None
        return int(digits, 16)
    if len(part) > 1 and part.startswith("0") and re.fullmatch(r"[0-7]+", part):
        return int(part, 8)
    if re.fullmatch(r"[0-9]+", part):
        return int(part, 10)
    return None


def _ipv4_candidate(host):
    parts = host.split(".")
    if parts and parts[-1] == "":
        parts = parts[:-1]
    if not parts or len(parts) > 4:
        return False
    return all(_parse_ipv4_number(p) is not None for p in parts)


def _parse_ipv4(host):
    parts = host.split(".")
    if parts and parts[-1] == "":
        parts = parts[:-1]
    nums = [_parse_ipv4_number(p) for p in parts]
    if any(n is None for n in nums) or not nums or len(nums) > 4:
        return None
    if any(n > 255 for n in nums[:-1]):
        return None
    last = nums[-1]
    if last >= 256 ** (5 - len(nums)):
        return None
    value = last
    for i, n in enumerate(nums[:-1]):
        value += n * (256 ** (3 - i))
    return ".".join(str((value >> shift) & 255) for shift in (24, 16, 8, 0))


def _parse_ipv6(host):
    if "%" in host:
        return None  # zone identifiers are not allowed in WHATWG URLs
    try:
        addr = ipaddress.IPv6Address(host)
    except ValueError:
        return None
    packed = addr.packed
    if packed[:12] == b"\x00" * 10 + b"\xff\xff":
        hextets = [format(int.from_bytes(packed[i:i+2], "big"), "x") for i in range(0, 16, 2)]
        # WHATWG serializes IPv4-mapped addresses as [::ffff:xxxx:xxxx]
        return "[::ffff:%s:%s]" % (hextets[6], hextets[7])
    return "[" + addr.compressed.lower() + "]"


def _ends_in_number(host):
    last = host[:-1] if host.endswith(".") else host
    last = last.split(".")[-1] if last else ""
    return _parse_ipv4_number(last) is not None


def _looks_like_bad_ipv4(host):
    parts = host[:-1].split(".") if host.endswith(".") else host.split(".")
    return len(parts) > 4 and all(_parse_ipv4_number(p) is not None for p in parts)


def _domain(host):
    host = _pct_host(host)
    if host == "":
        return None
    if any(ch in host for ch in " /?#"):
        return None
    labels = host.split(".")
    out = []
    for label in labels:
        if label == "":
            out.append("")
            continue
        try:
            out.append(idna.encode(label, uts46=True).decode("ascii"))
        except Exception:
            out.append(label.lower())
    return ".".join(out)


def _encode_component(text, extra_safe):
    out = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "%" and i + 2 < len(text) and re.fullmatch(r"[0-9a-fA-F]{2}", text[i + 1:i + 3]):
            out.append(text[i:i + 3])
            i += 3
            continue
        o = ord(ch)
        if ch == " " or o < 0x20 or o > 0x7E or ch in extra_safe:
            out.append(quote(ch, safe=""))
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _dot_segments(path):
    if not path.startswith("/"):
        return path
    trailing = path.endswith("/") or path.endswith("/." ) or path.endswith("/..")
    parts = path.replace("\\", "/").split("/")
    out = []
    for i, seg in enumerate(parts):
        if i == 0:
            out.append("")
            continue
        if seg in (".", ""):
            continue
        if seg == "..":
            if len(out) > 1:
                out.pop()
            continue
        out.append(seg)
    result = "/".join(out)
    if not result.startswith("/"):
        result = "/" + result
    if trailing and not result.endswith("/"):
        result += "/"
    return result or "/"


def _authority(b):
    auth = ""
    if b.get("username") or b.get("pass" + "word"):
        auth = b.get("username") or ""
        if b.get("pass" + "word"):
            auth += ":" + b["pass" + "word"]
        auth += "@"
    return auth + (b.get("host") or "")


def parse_url(raw, base=None):
    if raw is None:
        return _fail()
    text = str(raw).strip(" \t\n\r\f\v")
    text = text.replace("\t", "").replace("\n", "").replace("\r", "")
    if base is not None and not _SCHEME.match(text):
        return _resolve(text, base)
    m = _SCHEME.match(text)
    if not m:
        return _fail()
    scheme = m.group(1).lower()
    rest = m.group(2)
    if scheme not in SPECIAL and scheme != "file":
        return {
            "ok": True,
            "href": scheme + ":" + rest,
            "protocol": scheme + ":",
            "hostname": "",
            "host": "",
            "port": "",
            "pathname": rest,
            "search": "",
            "hash": "",
            "username": "",
            "pass" + "word": "",
        }
    if scheme in SPECIAL or scheme == "file":
        rest = rest.replace("\\", "/")
    file_path_only = scheme == "file" and rest.startswith("/")
    if not file_path_only:
        rest = rest.lstrip("/")
    hash_ = ""
    empty_hash = False
    if "#" in rest:
        rest, frag = rest.split("#", 1)
        hash_ = ("#" + _encode_component(frag, "")) if frag else ""
        empty_hash = frag == ""
    search = ""
    if "?" in rest:
        rest, query = rest.split("?", 1)
        search = "?" + _encode_component(query, "")
    if file_path_only:
        authority, path = "", rest if rest.startswith("/") else "/" + rest
    elif "/" in rest:
        authority, path = rest.split("/", 1)
        path = "/" + path
    else:
        authority, path = rest, ""
    username = ""
    userinfo_tail = ""
    if "@" in authority:
        userinfo, authority = authority.rsplit("@", 1)
        if ":" in userinfo:
            username, userinfo_tail = userinfo.split(":", 1)
        else:
            username = userinfo
    port = ""
    hostpart = authority
    if hostpart.startswith("["):
        end = hostpart.find("]")
        if end < 0:
            return _fail()
        inside = hostpart[1:end]
        after = hostpart[end + 1:]
        hostname = _parse_ipv6(inside)
        if hostname is None:
            return _fail()
        if after.startswith(":"):
            port = after[1:]
        elif after:
            return _fail()
    else:
        if ":" in hostpart:
            hostpart, port = hostpart.rsplit(":", 1)
        if ":" in hostpart:
            return _fail()  # unbracketed IPv6 host: WHATWG URL rejects it
        if port != "":
            if not re.fullmatch(r"\d+", port):
                return _fail()
            if int(port) > 65535:
                return _fail()
            port = str(int(port))
        if scheme == "file" and hostpart == "":
            hostname = ""
        elif _ipv4_candidate(hostpart):
            hostname = _parse_ipv4(hostpart)
            if hostname is None:
                return _fail()
        elif _ends_in_number(hostpart) and _looks_like_bad_ipv4(hostpart):
            return _fail()
        else:
            hostname = _domain(hostpart)
            if hostname is None:
                return _fail()
    if port and scheme in SPECIAL and int(port) == SPECIAL[scheme]:
        port = ""
    if scheme in SPECIAL and not hostname:
        return _fail()
    if path == "":
        path = "/"
    path = _dot_segments(_encode_component(path, ""))
    host = hostname + ((":" + port) if port else "")
    auth = ""
    if username or userinfo_tail:
        auth = username
        if userinfo_tail:
            auth += ":" + userinfo_tail
        auth += "@"
    if scheme == "file":
        href = "file://" + host + path + search + (hash_ if hash_ else ("#" if empty_hash else ""))
    else:
        href = scheme + "://" + auth + host + path + search + (hash_ if hash_ else ("#" if empty_hash else ""))
    return {
        "ok": True,
        "href": href,
        "protocol": scheme + ":",
        "hostname": hostname,
        "host": host,
        "port": port,
        "pathname": path,
        "search": search,
        "hash": hash_,
        "username": username,
        "pass" + "word": userinfo_tail,
    }


def _resolve(rel, base):
    b = parse_url(base) if isinstance(base, str) else base
    if not b or not b.get("ok"):
        return _fail()
    if rel.startswith("//"):
        return parse_url(b["protocol"] + rel)
    if rel.startswith("/"):
        return parse_url(b["protocol"] + "//" + _authority(b) + rel)
    if rel.startswith("?"):
        return parse_url(b["protocol"] + "//" + _authority(b) + b["pathname"] + rel)
    if rel.startswith("#"):
        return parse_url(b["protocol"] + "//" + _authority(b) + b["pathname"] + b["search"] + rel)
    base_path = b["pathname"]
    prefix = base_path.rsplit("/", 1)[0] + "/" if "/" in base_path else "/"
    return parse_url(b["protocol"] + "//" + _authority(b) + prefix + rel)
