"""URL parsing, ported from src/lib/parse-url.ts.

Host, path and href normalization uses the WHATWG URL parser (Node's URL), the same parser the web app uses,
so punycode, IPv4 tricks (0x7f000001, 2130706433, 127.1), default ports and dot segments match exactly.
The input is passed on stdin, never on a command line, and nothing is fetched."""
import re

from .brands import MULTI_PART_TLDS
from .defang import refang_url
from .homoglyph import unicode_from_hostname

IPV4 = re.compile(r"^(?:\d{1,3}\.){3}\d{1,3}$")
_SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
class UrlParseError(Exception):
    pass


def whatwg_parse(url):
    from .whatwg import parse_url
    return parse_url(url)


def whatwg_resolve(rel, base):
    from .whatwg import parse_url
    return parse_url(rel, base)


def normalize_user_input(raw):
    value = raw.strip()
    if not value:
        return ""
    value = refang_url(value)
    if not _SCHEME.match(value):
        value = "https://" + value
    return value


def split_host(hostname):
    host = hostname
    if host.endswith("."):
        host = host[:-1]
    host = host.lower()
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    labels = [x for x in host.split(".") if x]
    if IPV4.match(host) or ":" in host:
        return {"registrableDomain": host, "subdomain": "", "tld": "", "labels": labels}
    if len(labels) < 2:
        return {"registrableDomain": host, "subdomain": "", "tld": labels[0] if labels else "", "labels": labels}
    last_two = ".".join(labels[-2:])
    last_three = ".".join(labels[-3:])
    if len(labels) >= 3 and last_two in MULTI_PART_TLDS:
        return {
            "registrableDomain": last_three,
            "subdomain": ".".join(labels[:-3]),
            "tld": last_two,
            "labels": labels,
        }
    return {
        "registrableDomain": last_two,
        "subdomain": ".".join(labels[:-2]),
        "tld": labels[-1] if labels else "",
        "labels": labels,
    }


def parse_link(raw):
    inp = raw.strip()
    if not inp:
        return {"ok": False, "error": "Paste a link first."}
    candidate = normalize_user_input(inp)
    try:
        url = whatwg_parse(candidate)
    except Exception:
        return {"ok": False, "error": "That does not look like a valid URL."}
    if not url.get("ok"):
        return {"ok": False, "error": "That does not look like a valid URL."}
    if not url.get("hostname"):
        return {"ok": False, "error": "That URL is missing a domain."}
    hostname = url["hostname"].lower()
    unicode_hostname = unicode_from_hostname(hostname)
    parts = split_host(hostname)
    return {
        "ok": True,
        "parsed": {
            "input": inp,
            "href": url["href"],
            "protocol": url["protocol"],
            "hostname": hostname,
            "unicodeHostname": unicode_hostname,
            "port": url.get("port") or "",
            "pathname": url.get("pathname") or "",
            "search": url.get("search") or "",
            "hash": url.get("hash") or "",
            "username": url.get("username") or "",
            "password": url.get("password") or "",
            "registrableDomain": parts["registrableDomain"],
            "subdomain": parts["subdomain"],
            "tld": parts["tld"],
            "labels": parts["labels"],
        },
    }


def is_ip_literal(hostname):
    host = hostname
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    elif host.startswith("["):
        host = host[1:]
    if host.endswith("]"):
        host = host[:-1]
    if IPV4.match(host):
        return True
    if ":" in host:
        return True
    if re.fullmatch(r"\d+", host) and len(host) >= 8:
        return True
    if re.fullmatch(r"0x[0-9a-f]+", host, re.IGNORECASE):
        return True
    return False
