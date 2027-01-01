"""Live metadata checks (DNS, RDAP, HEAD redirect trace), ported from src/lib/backend-check.ts.

Read-only. Private, loopback, link-local, metadata and reserved addresses are blocked before any connection.
At most 5 redirect hops. Short timeouts. Response bodies are never rendered or executed."""
import json
import sys
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

from .parse_url import whatwg_resolve
from .pinned_fetch import pinned_fetch_follow, pinned_request, response_header
from .ssrf import assert_public_addresses, assert_safe_http_url

LOOKUP_TIMEOUT_MS = 2500
FETCH_TIMEOUT_MS = 3500
RDAP_TIMEOUT_MS = 3500
MAX_HOPS = 5
MAX_JSON_BYTES = 64000

_BLOCK_RE = ("private", "loopback", "link-local", "blocked", "non-public", "reserved")


def _blocked_text(text):
    low = (text or "").lower()
    return any(word in low for word in _BLOCK_RE)


def _lookup(hostname, timeout_s):
    result = {}

    def run():
        try:
            infos = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
            addrs = []
            for info in infos:
                addr = info[4][0]
                if addr not in addrs:
                    addrs.append(addr)
            result["addresses"] = addrs
        except Exception as e:
            result["error"] = str(e) or "DNS lookup failed"

    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(timeout_s)
    if t.is_alive():
        return {"addresses": [], "error": "DNS timed out"}
    if "error" in result:
        return {"addresses": [], "error": result["error"]}
    return {"addresses": result.get("addresses") or []}


DNS_LOOKUP = None  # tests replace this with a fake resolver
DOH_LOOKUP = None  # tests replace this with a fake DNS-over-HTTPS resolver


def _doh(hostname):
    """Resolve via DNS-over-HTTPS when the local resolver answers with a non-public proxy address.

    This machine's resolver maps public names into 198.18.0.0/15. Those answers are not the real
    destination, so a public DoH answer is used instead. The DoH answers are still checked by
    assert_public_addresses before any connection."""
    from .http_raw import request as raw_request
    addresses = []
    for qtype in ("A", "AAAA"):
        path = "/dns-query?name=" + quote(hostname, safe="") + "&type=" + qtype
        try:
            infos = socket.getaddrinfo("cloudflare-dns.com", 443, type=socket.SOCK_STREAM)
            connect_ip = infos[0][4][0]
            res = raw_request(
                connect_ip, 443, "cloudflare-dns.com", "cloudflare-dns.com", path, "GET",
                LOOKUP_TIMEOUT_MS / 1000.0, tls=True, max_bytes=MAX_JSON_BYTES,
                headers={"accept": "application/dns-json"},
            )
            if res.status < 200 or res.status >= 300:
                continue
            data = json.loads(res.body.decode("utf-8"))
        except Exception as exc:
            sys.stderr.write("link-xray DoH lookup skipped: %s\n" % type(exc).__name__)
            continue
        for ans in data.get("Answer") or []:
            if ans.get("type") in (1, 28) and ans.get("data"):
                addr = str(ans["data"]).strip()
                if addr not in addresses:
                    addresses.append(addr)
    return addresses


def _benchmark_proxy(ip):
    return isinstance(ip, str) and (ip.startswith("198.18.") or ip.startswith("198.19."))


def resolve_public(hostname):
    try:
        if DNS_LOOKUP is not None:
            records = DNS_LOOKUP(hostname)
            addresses = list(records)
        else:
            got = _lookup(hostname, LOOKUP_TIMEOUT_MS / 1000.0)
            if got.get("error"):
                return {"addresses": [], "error": got["error"]}
            addresses = got["addresses"]
        check = assert_public_addresses(addresses)
        if not check["ok"] and addresses and all(_benchmark_proxy(a) for a in addresses):
            try:
                doh = DOH_LOOKUP(hostname) if DOH_LOOKUP is not None else _doh(hostname)
            except Exception:
                doh = []
            if doh:
                check2 = assert_public_addresses(doh)
                if check2["ok"]:
                    return {"addresses": doh}
                return {"addresses": [], "error": check2["reason"]}
        if not check["ok"]:
            return {"addresses": [], "error": check["reason"]}
        return {"addresses": addresses}
    except Exception as e:
        return {"addresses": [], "error": str(e) or "DNS lookup failed"}


def _registrable_from_host(hostname):
    labels = [x for x in hostname.lower().split(".") if x]
    if len(labels) <= 2:
        return ".".join(labels)
    return ".".join(labels[-2:])


_rdap_cache = {"value": None}


def rdap_base_for_tld(tld):
    now = time.time()
    if not _rdap_cache["value"] or _rdap_cache["value"]["expires"] < now:
        res = pinned_fetch_follow(
            "https://data.iana.org/rdap/dns.json",
            resolve_public,
            method="GET",
            timeout_ms=RDAP_TIMEOUT_MS,
            max_bytes=MAX_JSON_BYTES * 4,
            headers={"accept": "application/json"},
        )
        if res.status < 200 or res.status >= 300:
            return None
        data = json.loads(res.body.decode("utf-8"))
        mapping = {}
        for tlds, urls in data.get("services") or []:
            base = next((u for u in urls if u.startswith("https://")), urls[0] if urls else None)
            if not base:
                continue
            for entry in tlds:
                mapping[entry.lower()] = base if base.endswith("/") else base + "/"
        _rdap_cache["value"] = {"expires": now + 6 * 60 * 60, "map": mapping}
    return _rdap_cache["value"]["map"].get(tld.lower())


def fetch_rdap_json(url):
    try:
        res = pinned_fetch_follow(
            url,
            resolve_public,
            method="GET",
            timeout_ms=RDAP_TIMEOUT_MS,
            max_bytes=MAX_JSON_BYTES,
            max_hops=MAX_HOPS,
            headers={"accept": "application/rdap+json, application/json"},
        )
        if res.status < 200 or res.status >= 300:
            return None
        return json.loads(res.body.decode("utf-8"))
    except Exception:
        return None


def lookup_rdap(hostname):
    import re
    domain = _registrable_from_host(hostname)
    if not domain or ":" in domain or re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", domain):
        return {"available": False, "error": "RDAP skipped for this host."}
    tld = domain.split(".")[-1] if domain.split(".") else ""
    try:
        base = rdap_base_for_tld(tld)
        urls = []
        if base:
            urls.append(base + "domain/" + quote(domain, safe=""))
        urls.append("https://rdap.org/domain/" + quote(domain, safe=""))
        data = None
        for candidate in urls:
            data = fetch_rdap_json(candidate)
            if data and not data.get("errorCode"):
                break
        if not data or data.get("errorCode"):
            return {"available": False, "error": "RDAP data unavailable"}
        events = data.get("events") if isinstance(data.get("events"), list) else []
        created = None
        for e in events:
            if isinstance(e, dict) and re.search(r"registration|registered", e.get("eventAction") or "", re.IGNORECASE):
                created = e.get("eventDate")
                break
        age_days = None
        if created:
            ts = _parse_date(created)
            if ts is not None:
                age_days = max(0, int((time.time() - ts) // 86400))
        out = {"available": bool(created), "createdAt": created}
        if age_days is not None:
            out["ageDays"] = age_days
        return out
    except Exception as e:
        return {"available": False, "error": str(e) or "RDAP lookup failed"}


def _parse_date(value):
    from datetime import datetime
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text).timestamp()
    except Exception:
        return None


def follow_redirects(start_url):
    hops = []
    current = start_url
    try:
        for _ in range(MAX_HOPS):
            safe = assert_safe_http_url(current)
            if not safe["ok"]:
                return {"hops": hops, "error": safe["reason"], "blocked": True, "finalUrl": current}
            resolved = resolve_public(safe["url"]["hostname"])
            if resolved.get("error"):
                return {
                    "hops": hops,
                    "error": resolved["error"],
                    "blocked": _blocked_text(resolved["error"]),
                    "finalUrl": current,
                }
            res = pinned_request(
                safe["url"],
                resolved["addresses"],
                method="HEAD",
                timeout_ms=FETCH_TIMEOUT_MS,
                headers={"user-agent": "CostcoCat-LinkXRay/1.0 (read-only safety check)"},
            )
            location = response_header(res, "location")
            hop = {"url": safe["url"]["href"], "status": res.status}
            if location:
                hop["location"] = location
            hops.append(hop)
            if 300 <= res.status < 400 and location:
                nxt = whatwg_resolve(location, safe["url"]["href"])
                if not nxt.get("ok"):
                    return {"hops": hops, "error": "Redirect target could not be parsed.", "finalUrl": current}
                current = nxt["href"]
                continue
            return {"hops": hops, "finalUrl": safe["url"]["href"]}
        return {"hops": hops, "finalUrl": current, "error": "Stopped after 5 redirects."}
    except Exception as e:
        return {"hops": hops, "error": str(e) or "Redirect check failed", "finalUrl": current}


def run_backend_metadata(raw_url):
    safe = assert_safe_http_url(raw_url)
    if not safe["ok"]:
        return {"attempted": True, "ok": False, "skippedReason": safe["reason"]}
    dns_result = resolve_public(safe["url"]["hostname"])
    if dns_result.get("error") and _blocked_text(dns_result["error"]):
        return {
            "attempted": True,
            "ok": False,
            "skippedReason": dns_result["error"],
            "dns": {"resolved": False, "addresses": [], "error": dns_result["error"]},
        }
    with ThreadPoolExecutor(max_workers=2) as pool:
        rdap_f = pool.submit(lookup_rdap, safe["url"]["hostname"])
        if dns_result.get("addresses"):
            redir_f = pool.submit(follow_redirects, safe["url"]["href"])
        else:
            redir_f = None
        rdap = rdap_f.result()
        redirects = redir_f.result() if redir_f else {"hops": [], "error": dns_result.get("error")}
    return {
        "attempted": True,
        "ok": not dns_result.get("error"),
        "dns": {
            "resolved": len(dns_result.get("addresses") or []) > 0,
            "addresses": dns_result.get("addresses") or [],
            "error": dns_result.get("error"),
        },
        "rdap": rdap,
        "redirects": redirects,
    }
