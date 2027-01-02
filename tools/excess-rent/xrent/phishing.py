"""Fake "claim excess SOL" / rent-refund URL checker.

Starts from the Rent Reclaim fake-incinerator checker (port of rent-reclaim web lib/phishing.ts) and adds the
"excess SOL" / "claim excess" / "rent refund" drainer wording seen on X since the Dec 2026 rent cut.

Uses the WHATWG URL parser (ada via the optional 'ada_url' package, the same parser family browsers and Node use)
when available, and falls back to urllib otherwise."""
import json
import re
from urllib.parse import urlsplit

try:
    import ada_url as _ada
except Exception:  # pragma: no cover - optional dependency
    _ada = None

OFFICIAL_HOSTS = {"solana.com", "docs.solana.com", "phantom.app", "phantom.com", "solflare.com", "backpack.app",
                  "costcocat.com", "www.costcocat.com"}
KNOWN_TOOL_HOSTS = {"sol-incinerator.com", "www.sol-incinerator.com", "docs.sol-incinerator.com"}
SUSPICIOUS_TLDS = {"xyz", "top", "click", "zip", "mov", "gq", "tk", "ml", "cf", "ga", "rest", "icu", "buzz", "cam",
                   "monster", "quest", "cfd", "sbs", "bond", "cyou", "lol"}
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "cutt.ly", "rb.gy"}
HOMOGLYPHS = {
    "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p", "\u0441": "c", "\u0443": "y", "\u0445": "x",
    "\u0456": "i", "\u0458": "j", "\u0455": "s", "\u0391": "A", "\u0412": "B", "\u0395": "E", "\u039d": "N",
    "\u039f": "O", "\u0420": "P", "\u0421": "C", "\u03a4": "T", "\u03a7": "X",
}
EXCESS_PATTERNS = {"excess", r"rent[-_.]?refund|refund[-_.]?rent|rent[-_.]?back|sol[-_.]?refund|refund[-_.]?sol",
                  r"claim[-_.]?(?:your[-_.]?)?sol|sol[-_.]?claim|claimyour"}

LOOKALIKE_PATTERNS = [
    (re.compile(r"sol[-_.]?incinerat"), "The host looks like a Sol Incinerator copy, not the exact official domain."),
    (re.compile(r"incinerator"), "The host uses \u201cincinerator,\u201d a word fake reclaim sites copy."),
    (re.compile(r"claim[-_.]?rent|rent[-_.]?claim|reclaim[-_.]?sol|sol[-_.]?reclaim"),
     "The host uses a claim-rent or reclaim-SOL name that phishing pages reuse."),
    (re.compile(r"wallet[-_.]?clean|close[-_.]?account|empty[-_.]?account"), "The host looks like a wallet-cleaner lure."),
    (re.compile(r"unfreeze|thaw[-_.]?account"),
     "The host mentions unfreezing accounts. Fake unfreeze pages are a common drain."),
    (re.compile(r"excess"),
     "The host or path uses “excess.” Fake “claim your excess SOL” pages are a known drainer lure."),
    (re.compile(r"rent[-_.]?refund|refund[-_.]?rent|rent[-_.]?back|sol[-_.]?refund|refund[-_.]?sol"),
     "The host or path advertises a rent refund. Real excess rent is withdrawn inside your own wallet."),
    (re.compile(r"claim[-_.]?(?:your[-_.]?)?sol|sol[-_.]?claim|claimyour"),
     "The host or path uses a “claim SOL” name that drainer pages reuse."),
]


def _registrable_hint(host):
    parts = [p for p in host.split(".") if p]
    if len(parts) <= 2:
        return host
    return ".".join(parts[-2:])


def _decode_punycode_label(label):
    if not label.startswith("xn--"):
        return label
    try:
        return parse_url("http://" + label)["hostname"]
    except Exception:
        return label


def decode_host(host):
    return ".".join(_decode_punycode_label(label) for label in host.split("."))


def _fold_homoglyphs(host):
    changed = False
    out = []
    for ch in host:
        mapped = HOMOGLYPHS.get(ch)
        if mapped:
            changed = True
            out.append(mapped.lower())
        else:
            out.append(ch)
    return "".join(out), changed


def _looks_like_ip(host):
    return re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", host) is not None or ":" in host


NODE_URL_SCRIPT = (
    "const t=require('fs').readFileSync(0,'utf8');"
    "try{const u=new URL(t);process.stdout.write(JSON.stringify({protocol:u.protocol,hostname:u.hostname,"
    "host:u.host,pathname:u.pathname,username:u.username,password:u.password}))}"
    "catch(e){process.stdout.write('INVALID')}"
)


def _node_parse(text):
    """Parse with Node's WHATWG URL parser (exact web behaviour). Input goes on stdin, never on a command line."""
    import shutil
    import subprocess  # nosec B404 - fixed argv, no shell, input on stdin
    node = shutil.which("node")
    if not node:
        return None, False
    try:
        proc = subprocess.run([node, "-e", NODE_URL_SCRIPT], input=text, capture_output=True, text=True,  # nosec B603  # noqa: S603 - fixed argv, no shell, input on stdin
                              timeout=8, check=False)
    except (OSError, subprocess.SubprocessError):
        return None, False
    out = proc.stdout
    if proc.returncode != 0 or not out:
        return None, False
    if out == "INVALID":
        return None, True
    try:
        return json.loads(out), True
    except ValueError:
        return None, False


def _fallback_parse(text):
    """Best-effort parser used only when Node is unavailable."""
    from urllib.parse import quote, unquote
    p = urlsplit(text)
    scheme = p.scheme.lower()
    if scheme in ("http", "https"):
        if not p.netloc:
            raise ValueError("invalid URL")
        host = p.hostname or ""
        port = p.port  # raises ValueError on a bad port
        bad_chars = set(" <>" + chr(34) + "{}|^" + chr(96))
        if not host or any(c in bad_chars for c in host):
            raise ValueError("invalid URL")
        if host.startswith("[") or ":" in host:
            host_ascii = "[" + host.strip("[]") + "]"
            if host.strip("[]").lower().startswith("v"):
                raise ValueError("invalid URL")
        else:
            host = unquote(host)
            host_ascii = host if host.isascii() else ".".join(
                label.encode("idna").decode("ascii") if not label.isascii() else label for label in host.split("."))
            host_ascii = host_ascii.lower()
        h = host_ascii
        if port is not None and not ((scheme == "https" and port == 443) or (scheme == "http" and port == 80)):
            h = "%s:%d" % (host_ascii, port)
        path = quote(p.path or "/", safe="/%:@!$&'()*+,;=-._~")
        return {"protocol": scheme + ":", "hostname": host_ascii, "host": h, "pathname": path,
                "username": p.username or "", "password": p.password or ""}
    if not scheme:
        raise ValueError("invalid URL")
    rest = text[len(p.scheme) + 1:]
    return {"protocol": scheme + ":", "hostname": "", "host": "", "pathname": rest.split("#")[0].split("?")[0],
            "username": "", "password": ""}  # nosec B105 - empty URL fields, not a secret


def parse_url(text):
    """Return dict(protocol, hostname, host, pathname, username, password) like the WHATWG URL object."""
    if _ada is not None:
        u = _ada.URL(text)
        return {"protocol": u.protocol, "hostname": u.hostname or "", "host": u.host or "",
                "pathname": u.pathname or "", "username": u.username or "", "password": u.password or ""}
    parsed, ran = _node_parse(text)
    if ran:
        if parsed is None:
            raise ValueError("invalid URL")
        return parsed
    return _fallback_parse(text)


def check_excess_url(raw):
    reasons = []
    trimmed = str(raw or "").strip()
    if not trimmed:
        return {"verdict": "CAUTION", "headline": "Paste a URL to check it.", "reasons": ["No URL was entered."],
                "host": "", "decodedHost": ""}
    try:
        parsed = parse_url(trimmed if "://" in trimmed else "https://" + trimmed)
    except Exception:
        return {"verdict": "STOP", "headline": "STOP. That is not a usable web address.",
                "reasons": ["The text could not be parsed as a URL."], "host": "", "decodedHost": ""}

    if parsed["protocol"] not in ("https:", "http:"):
        return {"verdict": "STOP", "headline": "STOP. That link is not a normal https page.",
                "reasons": ["The scheme is %s, which a real reclaim page should not use."
                            % parsed["protocol"].replace(":", "", 1)],
                "host": parsed["host"], "decodedHost": parsed["host"]}

    host = parsed["hostname"].lower()
    decoded_host = decode_host(host)
    folded, changed = _fold_homoglyphs(decoded_host)
    ascii_host = folded
    root = _registrable_hint(ascii_host)
    parts = ascii_host.split(".")
    tld = parts[-1] if parts else ""

    if parsed["protocol"] == "http:":
        reasons.append("The link uses http, not https.")
    if "xn--" in host or decoded_host != host or re.search(r"[^\u0000-\u007f]", trimmed):
        reasons.append("The host uses punycode. That is a common way to hide lookalike letters.")
    if changed:
        reasons.append("The host mixes lookalike letters from another alphabet.")
    if _looks_like_ip(host):
        reasons.append("The link points at a raw IP address instead of a named site.")
    if root in SHORTENERS or host in SHORTENERS:
        reasons.append("This is a shortened link. Expand it and check the real host before you open it.")
    if tld in SUSPICIOUS_TLDS:
        reasons.append("The .%s ending is often used by throwaway phishing sites." % tld)
    if parsed["username"] or parsed["password"]:
        reasons.append("The URL hides a username or password field, which can disguise the real host.")

    haystack = (ascii_host + parsed["pathname"]).lower()
    official_host = host in OFFICIAL_HOSTS or root in OFFICIAL_HOSTS or ascii_host in OFFICIAL_HOSTS
    for rx, reason in LOOKALIKE_PATTERNS:
        # Excess-rent wording in the PATH of an exact official host (e.g. the official Solana docs page about
        # excess lamports) is not a drainer sign; on the host itself it still counts.
        target = ascii_host if (official_host and rx.pattern in EXCESS_PATTERNS) else haystack
        if rx.search(target) and host not in KNOWN_TOOL_HOSTS and ascii_host not in KNOWN_TOOL_HOSTS:
            reasons.append(reason)

    labels = ascii_host.split(".")
    if any(re.search(r"claim-?rent|reclaim-?sol|free-?sol|airdrop", label) for label in labels) \
            and root not in OFFICIAL_HOSTS:
        reasons.append("A subdomain is advertising a claim or reclaim. Official wallet apps do not need a special "
                       "claim-rent subdomain.")
    elif any(re.search(r"excess|refund|claim-?sol", label) for label in labels[:-2]) \
            and root not in OFFICIAL_HOSTS:
        reasons.append("A subdomain is advertising a claim or reclaim. Official wallet apps do not need a special "
                       "claim-rent subdomain.")

    if host in KNOWN_TOOL_HOSTS or ascii_host in KNOWN_TOOL_HOSTS:
        if len(reasons) == 0:
            return {"verdict": "CAUTION",
                    "headline": ("This matches the well-known Sol Incinerator domain. Still type the address yourself "
                                 "and read every transaction."),
                    "reasons": ["The host matches sol-incinerator.com exactly.",
                                "A real rent reclaim only closes empty accounts and sends SOL into your wallet.",
                                "Never paste a seed phrase. This estimator stays read-only and never connects a wallet."],
                    "host": host, "decodedHost": decoded_host}

    if (host in OFFICIAL_HOSTS or root in OFFICIAL_HOSTS or ascii_host in OFFICIAL_HOSTS) and len(reasons) == 0:
        return {"verdict": "OFFICIAL",
                "headline": ("This host matches a known official site. Withdrawing excess rent inside your own wallet "
                             "is the safer path."),
                "reasons": ["The domain matches an official wallet, Solana, or Costco Cat host.",
                            "Still read the transaction: SOL should come into your wallet, and a real excess-rent withdrawal only moves "
                            "the surplus above the rent minimum."],
                "host": host, "decodedHost": decoded_host}

    stop_re = re.compile(r"punycode|lookalike|incinerator|claim-rent|reclaim-SOL|unfreez|raw IP|not a normal|username"
                         r"|excess|rent refund|claim SOL",
                         re.IGNORECASE)
    stop_signals = any(stop_re.search(reason) for reason in reasons)

    if stop_signals or len(reasons) >= 2:
        return {"verdict": "STOP", "headline": "STOP. This link looks like a fake excess-SOL, rent-refund or incinerator page.",
                "reasons": reasons if reasons else ["The host does not match a known official practice."],
                "host": host, "decodedHost": decoded_host}

    if len(reasons) == 1:
        return {"verdict": "CAUTION", "headline": "Be careful. This URL has a warning sign.", "reasons": reasons,
                "host": host, "decodedHost": decoded_host}

    return {"verdict": "CAUTION",
            "headline": "Unknown site. Do not connect a wallet until you have checked the exact domain yourself.",
            "reasons": ["This host is not a known official wallet or documentation site.",
                        "Fake excess-SOL and incinerator pages often look polished and still drain wallets.",
                        "Safer path: withdraw excess rent or close empty accounts inside a wallet you already trust, opened yourself."],
            "host": host, "decodedHost": decoded_host}
