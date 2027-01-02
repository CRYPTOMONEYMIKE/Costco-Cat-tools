"""Port of src/lib/urlcheck.ts (Safety Hub web app, local-only URL inspection)."""
import re

from .defang import defang_for_display
from .ip import classify_ip_host
from .jsutil import js_len, js_lower, js_trim
from .punycode import decode_punycode_label
from .whatwg import parse_url

HOMOGLYPHS = {
    "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p", "\u0441": "c", "\u0443": "y", "\u0445": "x",
    "\u0456": "i", "\u0458": "j", "\u0455": "s", "\u0501": "d", "\u051b": "q", "\u051d": "w",
    "\u0391": "A", "\u0392": "B", "\u0395": "E", "\u0396": "Z", "\u0397": "H", "\u0399": "I", "\u039a": "K",
    "\u039c": "M", "\u039d": "N", "\u039f": "O", "\u03a1": "P", "\u03a4": "T", "\u03a5": "Y", "\u03a7": "X",
    "\u03b1": "a", "\u03bf": "o", "\u03c1": "p", "\u03bd": "v", "\u03c4": "t", "\u03c5": "u", "\u03c7": "x",
    "\u03b9": "i", "\u03ba": "k",
}

BRANDS = [
    {"name": "Phantom", "hosts": ["phantom.app", "phantom.com"]},
    {"name": "Jupiter", "hosts": ["jup.ag", "jupiter.ag"]},
    {"name": "Uniswap", "hosts": ["uniswap.org", "app.uniswap.org"]},
    {"name": "MetaMask", "hosts": ["metamask.io"]},
    {"name": "Solscan", "hosts": ["solscan.io"]},
    {"name": "Solana", "hosts": ["solana.com", "explorer.solana.com"]},
    {"name": "Raydium", "hosts": ["raydium.io"]},
    {"name": "Costco Cat", "hosts": ["costcocat.com", "www.costcocat.com"]},
]

SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "cutt.ly", "rb.gy", "shorturl.at"}
DANGEROUS_SCHEMES = {"javascript", "data", "vbscript", "file", "blob", "about"}
TWO_PART_SUFFIXES = {"co.uk", "com.au", "org.uk", "com.br", "co.jp"}

_SCHEME_PREFIX = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I | re.A)
_SCHEME_SLASHES = re.compile(r"^[a-z][a-z0-9+.-]*://", re.I | re.A)
_LATIN = re.compile(r"[A-Za-z]")
_NON_ASCII = re.compile(r"[^\u0000-\u007f]")
_LURE = re.compile(r"(claim|airdrop|free-mint|wallet-connect|verify-wallet|seed|unlock)", re.I | re.A)
_PORT_SUFFIX = re.compile(r":\d+\Z")


def _chars(s):
    """Iterate like JS [...value] (code points)."""
    return list(s)


def fold_homoglyphs(value):
    return "".join(HOMOGLYPHS.get(ch, ch) for ch in _chars(value))


def has_mixed_scripts(value):
    return bool(_LATIN.search(value)) and bool(_NON_ASCII.search(value))


def levenshtein(a, b):
    if a == b:
        return 0
    la, lb = js_len(a), js_len(b)
    if abs(la - lb) > 8:
        return abs(la - lb)
    rows = la + 1
    cols = lb + 1
    grid = [[0] * cols for _ in range(rows)]
    for i in range(rows):
        grid[i][0] = i
    for j in range(cols):
        grid[0][j] = j
    for i in range(1, rows):
        for j in range(1, cols):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            grid[i][j] = min(grid[i - 1][j] + 1, grid[i][j - 1] + 1, grid[i - 1][j - 1] + cost)
    return grid[la][lb]


def registrable(hostname):
    parts = [p for p in js_lower(hostname).split(".") if p]
    if len(parts) <= 2:
        return ".".join(parts)
    last_two = ".".join(parts[-2:])
    if last_two in TWO_PART_SUFFIXES and len(parts) >= 3:
        return ".".join(parts[-3:])
    return last_two


def parse_target(raw):
    trimmed = js_trim(raw)
    if _SCHEME_PREFIX.match(trimmed):
        with_scheme = trimmed
    elif trimmed.startswith("//"):
        with_scheme = "https:" + trimmed
    else:
        with_scheme = "https://" + trimmed
    u = parse_url(with_scheme)
    if not u.get("ok"):
        return {"href": with_scheme, "url": None, "error": "Could not parse this as a URL."}
    return {"href": u["href"], "url": u}


def original_hostname(raw):
    trimmed = js_trim(raw)
    without_scheme = re.sub(r"^//", "", _SCHEME_SLASHES.sub("", trimmed, count=1), count=1)
    authority = re.split(r"[/?#]", without_scheme)[0]
    host_port = authority[authority.rfind("@") + 1:] if "@" in authority else authority
    if host_port.startswith("["):
        end = host_port.find("]")
        return host_port[1:end] if end >= 0 else host_port
    return _PORT_SUFFIX.sub("", host_port, count=1)


def has_userinfo_at(raw):
    trimmed = js_trim(raw)
    without_scheme = re.sub(r"^//", "", _SCHEME_SLASHES.sub("", trimmed, count=1), count=1)
    authority = re.split(r"[/?#]", without_scheme)[0]
    return "@" in authority


def decode_host_labels(hostname):
    return ".".join(decode_punycode_label(label) for label in hostname.split("."))


def is_official_host(hostname):
    host = js_lower(hostname)
    return any(host == o or host.endswith("." + o) for b in BRANDS for o in b["hosts"])


def host_tokens(hostname):
    return [t for t in re.split(r"[.-]", js_lower(hostname)) if t]


def brand_hit(folded_host, folded_base, brand_word, official_base):
    if folded_base == official_base:
        return False
    tokens = host_tokens(folded_host)
    if brand_word in tokens:
        return True
    if js_len(brand_word) < 4:
        return False
    host_word = folded_base.split(".")[0] or folded_base
    d = levenshtein(host_word, brand_word)
    if abs(js_len(host_word) - js_len(brand_word)) <= 2 and d > 0 and d <= 2:
        return True

    def token_hit(label):
        compact = label.replace("0", "o").replace("1", "l").replace("3", "e")
        if compact == brand_word:
            return True
        if js_len(compact) < 4:
            return False
        if abs(js_len(compact) - js_len(brand_word)) > 2:
            return False
        dist = levenshtein(compact, brand_word)
        return dist > 0 and dist <= 2

    return any(token_hit(label) for label in tokens)


def _strip_brackets(h):
    return re.sub(r"\]\Z", "", re.sub(r"^\[", "", h, count=1), count=1)


def inspect_url(raw):
    findings = []
    technical = []
    parsed = parse_target(raw)
    defanged = defang_for_display(js_trim(raw))

    if parsed["url"] is None:
        return {
            "input": raw, "defanged": defanged, "href": parsed["href"], "hostname": "", "verdict": "CAUTION",
            "score": 40,
            "kidSummary": "This does not look like a normal web link. Do not tap it until a grown-up checks it.",
            "findings": [{"id": "parse", "severity": "caution", "title": "Could not parse the link",
                          "detail": parsed.get("error") or "The text is not a usable URL."}],
            "technical": ["URL parser rejected the input."],
        }

    url = parsed["url"]
    hostname = _strip_brackets(url.get("hostname") or "")
    unicode_host = original_hostname(raw) or hostname
    decoded_host = decode_host_labels(hostname if "xn--" in unicode_host else (unicode_host or hostname))
    inspect_host = decode_host_labels(unicode_host) or decoded_host or hostname
    scheme = js_lower(re.sub(r":\Z", "", url.get("protocol") or "", count=1))
    technical.append("Scheme: " + scheme)
    technical.append("Host: " + (hostname or "(none)"))
    if inspect_host != hostname:
        technical.append("Unicode host: " + inspect_host)
    port = url.get("port") or ""
    technical.append("Port: " + (port or ("443" if scheme == "https" else "80" if scheme == "http" else "default")))
    technical.append("Inspection stayed in this browser. No request was made to the target.")

    if scheme in DANGEROUS_SCHEMES:
        findings.append({"id": "scheme", "severity": "stop", "title": "Dangerous link type",
                         "detail": scheme + ": links can run code or hide a fake page. Close it."})

    if url.get("username") or url.get("password") or has_userinfo_at(raw):
        findings.append({"id": "userinfo", "severity": "stop", "title": "Hidden real destination",
                         "detail": "The @ trick can show a trusted name first while sending you somewhere else."})

    if scheme == "http":
        findings.append({"id": "http", "severity": "caution", "title": "Not using HTTPS",
                         "detail": "The page is not encrypted. Treat wallet or claim pages on HTTP as unsafe."})

    if port and port != "80" and port != "443":
        findings.append({"id": "port", "severity": "caution", "title": "Unusual port",
                         "detail": "This link uses port " + port + ". Real wallet sites almost always use 443."})

    labels = hostname.split(".")
    if any(label.startswith("xn--") for label in labels):
        findings.append({"id": "punycode", "severity": "stop", "title": "Punycode lookalike host",
                         "detail": "xn-- names can hide foreign letters that look like English. This is a classic "
                                   "fake-site trick."})
        technical.append("Punycode decoded: " + decode_host_labels(hostname))

    if (has_mixed_scripts(inspect_host) or any(ch in HOMOGLYPHS for ch in _chars(inspect_host))
            or has_mixed_scripts(decoded_host)):
        findings.append({"id": "homoglyph", "severity": "stop", "title": "Lookalike letters in the name",
                         "detail": "Some characters are not plain English letters. Fake sites swap in lookalike "
                                   "letters so the name still looks familiar."})
        technical.append("Homoglyph fold: " + fold_homoglyphs(inspect_host))

    folded_host = js_lower(fold_homoglyphs(inspect_host))
    folded_base = registrable(folded_host)
    official = (is_official_host(js_lower(hostname)) and not has_mixed_scripts(inspect_host)
                and not any(label.startswith("xn--") for label in hostname.split(".")))

    if not official:
        seen = set()
        for brand in BRANDS:
            for official_host in brand["hosts"]:
                official_base = registrable(official_host)
                brand_word = official_base.split(".")[0] or official_base
                if brand["name"] in seen:
                    continue
                if brand_hit(folded_host, folded_base, brand_word, official_base):
                    seen.add(brand["name"])
                    findings.append({"id": "typosquat-" + brand_word, "severity": "stop",
                                     "title": "Looks like a fake " + brand["name"] + " site",
                                     "detail": "The name is close to " + official_host + ", but it is not the official "
                                               "site. Type the real address yourself."})
    else:
        findings.append({"id": "official-host", "severity": "info", "title": "Host matches a known official name",
                         "detail": "The spelling matches a known official site. Still check the full address bar "
                                   "before you connect anything."})

    ip_class = classify_ip_host(hostname) or classify_ip_host(unicode_host)
    if ip_class:
        findings.append({"id": "raw-ip", "severity": ip_class,
                         "title": "Private, reserved, or local IP address" if ip_class == "stop" else "Raw IP address",
                         "detail": "Wallet and claim pages should use a real domain name, not a bare IP."})

    if hostname == "localhost" or hostname.endswith(".localhost") or hostname.endswith(".local"):
        findings.append({"id": "local-host", "severity": "stop", "title": "Local machine address",
                         "detail": "This points at a local or private name, not a public crypto site."})

    if js_lower(hostname) in SHORTENERS or registrable(hostname) in SHORTENERS:
        findings.append({"id": "shortener", "severity": "caution", "title": "Shortened link",
                         "detail": "Short links hide the real site. Expand them from a trusted source before you tap."})

    haystack = js_lower(hostname + " " + (url.get("pathname") or "") + " " + (url.get("search") or ""))
    if _LURE.search(haystack):
        findings.append({"id": "claim-lure", "severity": "caution", "title": "Claim or airdrop wording",
                         "detail": "Fake giveaways rush you to connect a wallet. Slow down and check the contract and "
                                   "the domain."})

    stop_count = sum(1 for f in findings if f["severity"] == "stop")
    caution_count = sum(1 for f in findings if f["severity"] == "caution")
    verdict = "LOOKS_LOCAL_OK"
    score = 12
    if stop_count > 0:
        verdict = "STOP"
        score = min(98, 70 + stop_count * 8)
    elif caution_count > 0:
        verdict = "CAUTION"
        score = min(68, 35 + caution_count * 10)

    if verdict == "STOP":
        kid = "Do not tap this link. It looks like a trick that could steal a wallet. Close it and ask a trusted adult."
    elif verdict == "CAUTION":
        kid = ("Slow down. This link has warning signs. Do not connect a wallet until you check the real official site "
               "yourself.")
    else:
        kid = ("This local check did not see the usual fake-link tricks. That is not a promise it is safe. Still type "
               "official sites yourself.")

    return {"input": raw, "defanged": defanged, "href": url["href"], "hostname": hostname, "verdict": verdict,
            "score": score, "kidSummary": kid, "findings": findings, "technical": technical}
