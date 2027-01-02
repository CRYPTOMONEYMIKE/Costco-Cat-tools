"""Link scoring, ported from the Link X-Ray web app src/lib/analyze.ts."""
import re
from datetime import datetime

from . import brands as B
from .defang import defang_url
from .homoglyph import detect_homoglyphs, fold_homoglyphs
from .levenshtein import levenshtein
from .parse_url import is_ip_literal, parse_link

GENERIC_GREEN_IDS = {"https", "dns", "tld-ok", "no-redir", "redir-same"}

DEMO_PRESETS = [
    {"id": "clean", "label": "Clean Official Site", "gradeHint": "Grade A", "url": "https://jup.ag"},
    {"id": "homoglyph", "label": "Typosquat / Homoglyph Fake Airdrop", "gradeHint": "Grade F",
     "url": "https://ph\u00e4ntom-claim-airdrop.xyz/connect-wallet"},
    {"id": "subdomain", "label": "Subdomain Drainer Trap", "gradeHint": "Grade F",
     "url": "https://claim.jupiter-bonus-drop.top/verify-wallet"},
]


def scan_timestamp():
    # Web uses toLocaleString("en-US", ...). Telegram does not show this field; keep a stable readable stamp.
    return datetime.now().strftime("%b %d, %Y, %I:%M:%S %p")


def _is_fictional_demo(raw, href):
    candidates = set()
    for demo in DEMO_PRESETS:
        parsed = parse_link(demo["url"])
        if parsed["ok"]:
            candidates.add(demo["url"])
            candidates.add(parsed["parsed"]["href"])
        else:
            candidates.add(demo["url"])
    return raw.strip() in candidates or href in candidates


def grade_for(score):
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 50:
        return "D"
    return "F"


def verdict_for(grade):
    if grade == "A":
        return {
            "verdict": "Looks like a normal official-style link",
            "kidSummary": "This link looks pretty normal. Still type official sites yourself instead of trusting a surprise message.",
        }
    if grade == "B":
        return {
            "verdict": "Mostly okay, with a couple of things to double-check",
            "kidSummary": "This link is not screaming scam, but pause and check the domain before you connect a wallet.",
        }
    if grade == "C":
        return {
            "verdict": "Caution \u2014 some warning signs showed up",
            "kidSummary": "This link has warning signs. Do not connect a wallet until you confirm it from the official app or site.",
        }
    if grade == "D":
        return {
            "verdict": "High risk \u2014 treat this as unsafe",
            "kidSummary": "This link looks risky. Close it. Do not connect a wallet or sign anything.",
        }
    return {
        "verdict": "Danger \u2014 this looks like a phishing or fake airdrop trap",
        "kidSummary": "Stop. This looks like a fake site. Do not click through, do not connect a wallet, and do not type a seed phrase.",
    }


def _add(lst, sid, kind, title, detail):
    if any(s["id"] == sid for s in lst):
        return
    lst.append({"id": sid, "kind": kind, "title": title, "detail": detail})


def _tokens_of(value):
    return [t for t in re.split(r"[^a-z0-9]+", fold_homoglyphs(value)) if t]


def brand_hits(parsed_host, folded_host, path_and_query):
    host_tokens = _tokens_of(folded_host)
    path_tokens = _tokens_of(path_and_query)
    sld = fold_homoglyphs(parsed_host.split(".")[0] or parsed_host) if parsed_host.split(".") else fold_homoglyphs(parsed_host)
    # JS: parsedHost.split(".")[0] ?? parsedHost. Empty string is kept.
    parts = parsed_host.split(".")
    sld = fold_homoglyphs(parts[0] if parts else parsed_host)
    hits = []
    for brand in B.active_brands():
        for token in brand["tokens"]:
            needle = token.replace(".", "")
            if len(needle) < 3:
                continue
            if needle in host_tokens or needle in path_tokens or needle in folded_host:
                hits.append({"brand": brand["name"], "reason": 'The brand name "%s" appears in this link.' % brand["name"]})
            candidates = [sld] + [t for t in host_tokens if len(t) >= 4]
            for candidate in candidates:
                if candidate == needle:
                    continue
                max_dist = 1 if len(needle) <= 5 else 2
                dist = levenshtein(candidate, needle)
                if 0 < dist <= max_dist and abs(len(candidate) - len(needle)) <= max_dist:
                    hits.append({
                        "brand": brand["name"],
                        "reason": '"%s" is %d letter%s away from %s.' % (
                            candidate, dist, "" if dist == 1 else "s", brand["name"]),
                        "distance": dist,
                    })
    unique = {}
    for hit in hits:
        key = hit["brand"] + hit["reason"]
        if key not in unique:
            unique[key] = hit
    return list(unique.values())


def keyword_hits(haystack):
    folded = fold_homoglyphs(haystack).replace("_", "-")
    return [kw for kw in B.DRAINER_KEYWORDS if kw in folded]


def _blocked_text(text):
    return re.search(r"private|loopback|link-local|blocked|non-public|reserved", text or "", re.IGNORECASE) is not None


def analyze_url(raw, backend=None):
    red_flags = []
    green_signals = []
    parsed_result = parse_link(raw)

    if not parsed_result["ok"]:
        return {
            "input": raw,
            "defanged": defang_url(raw),
            "parsed": None,
            "parseError": parsed_result["error"],
            "score": 0,
            "grade": "F",
            "verdict": "Could not read that link",
            "kidSummary": "Paste a full website link, like https://jup.ag. Do not paste a seed phrase.",
            "advice": ["Paste a normal https link.", "Never paste a seed phrase or private key."],
            "redFlags": [{"id": "parse", "kind": "red", "title": "Unreadable link", "detail": parsed_result["error"]}],
            "greenSignals": [],
            "technical": {"parseError": parsed_result["error"]},
            "backend": backend,
            "scannedAt": scan_timestamp(),
            "fictionalDemo": False,
        }

    parsed = parsed_result["parsed"]
    score = 100
    official = B.find_official_brand(parsed["hostname"])
    glyphs = detect_homoglyphs(parsed["hostname"], parsed["unicodeHostname"])
    folded_host = glyphs["folded"]
    path_and_query = "%s%s%s" % (parsed["pathname"], parsed["search"], parsed["hash"])
    haystack = folded_host + path_and_query
    keywords = keyword_hits(haystack)
    brands = [] if official else brand_hits(parsed["registrableDomain"], folded_host, path_and_query)

    if parsed["protocol"] == "https:":
        _add(green_signals, "https", "green", "Uses HTTPS", "The link starts with https, which encrypts the connection.")
    elif parsed["protocol"] == "http:":
        score -= 12
        _add(red_flags, "http", "red", "Not HTTPS", "This link uses http, so the connection is not encrypted.")
    else:
        score -= 40
        _add(red_flags, "scheme", "red", "Unusual scheme",
             "This link uses %s, which is not a normal website link." % parsed["protocol"])

    if official:
        _add(green_signals, "official", "green", "Matches official %s domain" % official["name"],
             "%s is on the known official list for %s." % (parsed["hostname"], official["name"]))
        score = max(score, 94)

    if glyphs["punycode"]:
        score -= 8 if official else 28
        _add(red_flags, "punycode", "red", "Punycode domain",
             "The domain uses punycode (%s), which can hide lookalike letters." % parsed["hostname"])

    if glyphs["unicode"]:
        score -= 8 if official else 32
        _add(red_flags, "homoglyph", "red", "Lookalike letters",
             "The domain uses Unicode or accented letters (%s). Scammers swap letters so a fake site looks real."
             % parsed["unicodeHostname"])

    if not official and brands:
        close = any((b.get("distance") if b.get("distance") is not None else 99) <= 2 for b in brands)
        score -= 28 if close else 24
        _add(red_flags, "brand", "red", "Brand impersonation or typosquat",
             " ".join(b["reason"] for b in brands[:3]))

    if parsed["tld"] in B.SUSPICIOUS_TLDS:
        score -= 4 if official else 16
        _add(red_flags, "tld", "red", "Suspicious ending .%s" % parsed["tld"],
             "Fake airdrop sites often use cheap endings like .%s." % parsed["tld"])
    elif parsed["tld"]:
        _add(green_signals, "tld-ok", "green", "Common domain ending .%s" % parsed["tld"],
             "The domain ending is not on the high-risk list.")

    if keywords:
        score -= 6 if official else min(28, 10 + len(keywords) * 6)
        _add(red_flags, "keywords", "red", "Claim / verify / wallet bait words",
             "The link contains: %s. Fake airdrops use these words to rush you." % ", ".join(keywords))

    sub_labels = [x for x in parsed["subdomain"].split(".") if x] if parsed["subdomain"] else []
    if len(sub_labels) >= 3:
        score -= 14
        _add(red_flags, "subdomains", "red", "Too many subdomains",
             "%s stacks extra names in front of the real domain, a common disguise." % parsed["hostname"])

    if (not official) and any(
        re.search(r"claim|airdrop|verify|wallet|bonus|secure|login", fold_homoglyphs(label)) for label in sub_labels
    ):
        score -= 12
        _add(red_flags, "bait-subdomain", "red", "Bait subdomain",
             'A subdomain like "%s" is often used on wallet-drainer pages.' % parsed["subdomain"])

    if is_ip_literal(parsed["hostname"]):
        score -= 30
        _add(red_flags, "ip", "red", "IP address instead of a domain",
             "Real wallet and exchange sites use names, not raw IP addresses.")

    if parsed["username"] or parsed["password"] or "@" in parsed["input"]:
        at_trick = re.search(r"//[^/]*@", parsed["href"]) is not None or bool(parsed["username"])
        if at_trick:
            score -= 30
            _add(red_flags, "at", "red", "@ trick in the link",
                 "Text before @ can hide the real site. Browsers ignore the decoy and open the host after @.")

    shortener = None
    for d in B.URL_SHORTENERS:
        if parsed["hostname"] == d or parsed["hostname"].endswith("." + d) or parsed["registrableDomain"] == d:
            shortener = d
            break
    if shortener:
        score -= 18
        _add(red_flags, "shortener", "red", "URL shortener",
             "%s hides the real destination. Expand it only with a safe checker, never by opening it blindly." % shortener)

    if parsed["port"] and parsed["port"] not in ("80", "443"):
        score -= 10
        _add(red_flags, "port", "red", "Unusual port", "This link uses port %s." % parsed["port"])

    if backend and backend.get("attempted"):
        if backend.get("skippedReason"):
            _add(red_flags, "backend-skip", "red", "Live check skipped for safety", backend["skippedReason"])
            if _blocked_text(backend["skippedReason"]):
                score -= 25
        dns = backend.get("dns")
        if dns and dns.get("resolved"):
            _add(green_signals, "dns", "green", "Public DNS resolved", "The domain resolved on the public internet.")
        elif dns and not dns.get("resolved"):
            if _blocked_text(dns.get("error") or ""):
                score -= 25
                _add(red_flags, "dns-fail", "red", "Domain resolved to a blocked address",
                     dns.get("error") or "Blocked DNS answer.")
            else:
                score -= 0 if official else 8
                _add(red_flags, "dns-fail", "red", "Domain did not resolve",
                     dns.get("error") or "No public DNS answer.")

        rdap = backend.get("rdap")
        if rdap and rdap.get("available") and isinstance(rdap.get("ageDays"), (int, float)) and not isinstance(rdap.get("ageDays"), bool):
            age = rdap["ageDays"]
            if age < 30:
                score -= 4 if official else 22
                _add(red_flags, "young", "red", "Very new domain",
                     "This domain looks about %s day(s) old. Scam sites are often brand new." % _js_num(age))
            elif age < 180:
                score -= 2 if official else 10
                _add(red_flags, "recent", "red", "Recently registered domain",
                     "This domain looks about %s days old." % _js_num(age))
            else:
                _add(green_signals, "age", "green", "Domain is not brand new",
                     "Registration looks about %s days old." % _js_num(age))
                if official:
                    score = min(100, score + 2)

        redirects = backend.get("redirects") or {}
        hops = redirects.get("hops") or []
        if redirects.get("blocked"):
            score -= 20
            _add(red_flags, "redir-block", "red", "Redirect blocked",
                 redirects.get("error") or "A redirect pointed at a blocked address.")
        elif len(hops) > 1:
            hosts = set()
            for h in hops:
                try:
                    from .parse_url import whatwg_parse
                    u = whatwg_parse(h.get("url") or "")
                    hosts.add(u["hostname"] if u.get("ok") and u.get("hostname") else h.get("url"))
                except Exception:
                    hosts.add(h.get("url"))
            hosts.discard("")
            hosts.discard(None)
            if len(hosts) > 1:
                score -= 12
                _add(red_flags, "redir-cross", "red", "Redirects to another site",
                     "The link bounced across %d hosts. Check the final destination carefully." % len(hosts))
            else:
                _add(green_signals, "redir-same", "green", "Redirect stayed on the same site",
                     "Any redirects stayed on the same host.")
        elif backend.get("redirects") is not None and not redirects.get("error"):
            _add(green_signals, "no-redir", "green", "No surprise redirects",
                 "The live check did not see a hop to another site.")

    serious = [f for f in red_flags if f["id"] not in ("backend-skip", "dns-fail")]
    if official and not serious:
        score = max(score, 96)

    score = max(0, min(100, _js_round(score)))
    grade = grade_for(score)
    vt = verdict_for(grade)

    if grade in ("D", "F"):
        visible_green = [s for s in green_signals if s["id"] not in GENERIC_GREEN_IDS]
    else:
        visible_green = green_signals

    advice = []
    if grade in ("A", "B"):
        advice.append("If you still want to visit, type the official address yourself instead of using a link from chat.")
        advice.append("A clean score is not a promise. Confirm the domain in the official app before connecting a wallet.")
    else:
        advice.append("Do not open this link, connect a wallet, or sign anything.")
        advice.append("Never type a seed phrase or private key into a website. Real support will never ask for it.")
        advice.append("If a friend sent it, warn them. Scammers hijack accounts and post fake airdrops.")
    if keywords:
        advice.append("Words like claim, verify, and connect-wallet are classic drainer bait. Real airdrops do not rush you on a lookalike site.")

    return {
        "input": raw,
        "defanged": defang_url(parsed["href"]),
        "parsed": parsed,
        "score": score,
        "grade": grade,
        "verdict": vt["verdict"],
        "kidSummary": vt["kidSummary"],
        "advice": advice,
        "redFlags": red_flags,
        "greenSignals": visible_green,
        "scannedAt": scan_timestamp(),
        "fictionalDemo": _is_fictional_demo(raw, parsed["href"]),
        "technical": {
            "href": parsed["href"],
            "hostname": parsed["hostname"],
            "unicodeHostname": parsed["unicodeHostname"],
            "foldedHostname": folded_host,
            "registrableDomain": parsed["registrableDomain"],
            "subdomain": parsed["subdomain"] or "(none)",
            "tld": parsed["tld"],
            "punycode": glyphs["punycode"],
            "unicodeHomoglyph": glyphs["unicode"],
            "officialBrand": official["name"] if official else None,
            "brandHits": brands,
            "keywords": keywords,
            "ipLiteral": is_ip_literal(parsed["hostname"]),
            "shortener": shortener,
            "backend": backend if backend is not None else None,
        },
        "backend": backend,
    }


def _js_round(n):
    import math
    return int(math.floor(n + 0.5))


def _js_num(n):
    if isinstance(n, float) and n.is_integer():
        return str(int(n))
    return str(n)
