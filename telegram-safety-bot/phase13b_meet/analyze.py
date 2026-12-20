"""Phase 13B: /meet — Meeting & Invite Link Checker (stdlib only, zero paid keys).

analyze_meet(arg, ...)  -> dict with verdict level, per-link findings, message-level lure findings
meet_reply(arg, ...)    -> Telegram-ready plain text (<= 3,900 chars)

Never opens, follows or downloads the pasted links. The only network call is an optional read-only
RDAP domain-age lookup (rdap.org) for non-official registrable domains, behind the strict SSRF guard
in net.py and with redirects validated hop by hop.
"""
import functools
import re
import unicodedata
import urllib.parse
from datetime import datetime, timezone

from . import brands as B
from . import net
from .safety import (STOP_TEXT, clean_text, defang_all_in_text, defang_url, looks_like_secret)

VERSION = B.VERSION
MAX_INPUT_CHARS = 4000
MAX_PROCESS_CHARS = 200_000
MAX_REPLY_CHARS = 3900
MAX_LINKS = 25
YOUNG_DAYS = 30

LEVEL_ORDER = {"info": 0, "ok": 0, "caution": 1, "danger": 2}

# ------------------------------------------------------------------ skeleton
_CONFUSABLES_RAW = {
    "а": "a", "ɑ": "a", "α": "a", "à": "a", "á": "a", "â": "a", "ä": "a", "ã": "a", "å": "a",
    "ь": "b", "б": "b", "в": "b", "ʙ": "b", "β": "b",
    "с": "c", "ϲ": "c", "ς": "c", "ć": "c", "č": "c", "ç": "c",
    "ԁ": "d", "ɗ": "d", "đ": "d",
    "е": "e", "ё": "e", "ε": "e", "ҽ": "e", "є": "e", "℮": "e", "é": "e", "è": "e", "ê": "e", "ë": "e",
    "ɡ": "g", "ɢ": "g", "ğ": "g", "һ": "h", "ʜ": "h", "н": "h",
    "і": "i", "ї": "i", "ι": "i", "ӏ": "i", "í": "i", "ì": "i", "î": "i", "ï": "i", "ı": "i", "ɪ": "i",
    "ј": "j", "ʝ": "j", "к": "k", "κ": "k", "ĸ": "k", "ʟ": "l", "ɭ": "l", "ł": "l",
    "м": "m", "ϻ": "m", "ṃ": "m", "п": "n", "ո": "n", "η": "n", "ñ": "n", "ń": "n",
    "о": "o", "ο": "o", "օ": "o", "ө": "o", "ǿ": "o", "ø": "o", "ó": "o", "ò": "o", "ô": "o", "ö": "o",
    "õ": "o", "σ": "o",
    "р": "p", "ρ": "p", "ҏ": "p", "ԛ": "q", "գ": "q", "г": "r", "ʀ": "r", "ɼ": "r",
    "ѕ": "s", "ʂ": "s", "ś": "s", "š": "s", "ş": "s", "т": "t", "τ": "t", "ţ": "t", "ť": "t",
    "υ": "u", "ц": "u", "ú": "u", "ù": "u", "û": "u", "ü": "u", "ս": "u",
    "ν": "v", "ѵ": "v", "ʋ": "v", "ԝ": "w", "ѡ": "w", "ω": "w", "ɯ": "w",
    "х": "x", "χ": "x", "ҳ": "x", "у": "y", "ұ": "u", "γ": "y", "ү": "y", "ý": "y", "ÿ": "y",
    "ʐ": "z", "ż": "z", "ž": "z", "ź": "z",
}
LEET = {"0": "o", "1": "i", "l": "i", "|": "i", "!": "i", "3": "e", "4": "a", "5": "s", "7": "t",
        "@": "a", "$": "s"}
DOT_CHARS = {"\u3002": ".", "\uff0e": ".", "\uff61": ".", "[.]": ".", "(.)": ".", "{.}": "."}


@functools.lru_cache(maxsize=100000)
def skeleton(s):
    s = unicodedata.normalize("NFKC", (s or "").lower())
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = "".join(_CONFUSABLES_RAW.get(c, c) for c in s)
    s = "".join(LEET.get(c, c) for c in s)
    s = s.replace("vv", "w").replace("rn", "m")
    return s


def decode_host(host):
    h = (host or "").strip().lower().rstrip(".")
    had_puny = "xn--" in h
    bad = False
    out = []
    for label in h.split("."):
        if label.startswith("xn--"):
            try:
                label = label[4:].encode("ascii").decode("punycode")
            except Exception:
                bad = True
        out.append(label)
    return ".".join(out), had_puny, bad


def _lev(a, b):
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


# ------------------------------------------------------------------ domains
def _match_suffix_root(host, roots):
    for r in roots:
        if host == r or host.endswith("." + r):
            return r
    return None


def split_registrable(host):
    """Returns (registrable, name, suffix, sub_labels, shared_root)."""
    labels = [x for x in host.split(".") if x]
    shared = _match_suffix_root(host, B.SHARED_HOSTING_ROOTS)
    if shared and host != shared:
        rest = host[: -(len(shared) + 1)].split(".")
        return host, rest[-1] if rest else "", shared, rest[:-1], shared
    if len(labels) < 2:
        return host, host, "", [], None
    two = ".".join(labels[-2:])
    if two in B.MULTI_SUFFIXES and len(labels) >= 3:
        return ".".join(labels[-3:]), labels[-3], two, labels[:-3], None
    return two, labels[-2], labels[-1], labels[:-2], None


def _is_under(host, d):
    return host == d or host.endswith("." + d)


def official_brand_for(host):
    for b in B.MEETING_BRANDS:
        for d in list(b.get("official", [])) + list(b.get("extra_official", [])):
            if _is_under(host, d):
                return b, d
    return None, None


def official_parent_for(host):
    for b in B.MEETING_BRANDS:
        for d in b.get("official_parents", []):
            if _is_under(host, d):
                return b, d
    return None, None


def _real_brand_text(b):
    offs = list(b.get("official", [])) + list(b.get("extra_official", []))
    return " or ".join(offs[:3])


# ------------------------------------------------------------------ lookalikes
def _token_positions(hay, tok):
    return [m.start() for m in re.finditer(re.escape(tok), hay)]


def _guarded(b, hay, pos, tok):
    for g in b.get("guard_prefix", []):
        gs = skeleton(g)
        if hay.startswith(gs, pos):
            return True
    for g in b.get("guard_suffix", []):
        gs = skeleton(g)
        start = pos + len(tok) - len(gs)
        if start >= 0 and hay.startswith(gs, start):
            return True
    return False


_ALL_TOKENS = {skeleton(t) for b in B.MEETING_BRANDS for t in b["tokens"]} | {"meet", "meeting", "meets"}


def brand_signals(host_uni, path="", query=""):
    """Find meeting-brand lookalike signals in a non-official host.
    Returns (list of {brand, kind, strength ('strong'|'weak'), detail}, meta)."""
    reg, name, suffix, subs, shared = split_registrable(host_uni)
    if shared:
        labels = [x for x in host_uni[: -(len(shared) + 1)].split(".") if x]
    else:
        labels = subs + [name]
    label_sk = [skeleton(x) for x in labels]
    pieces = []
    for x in label_sk:
        pieces.extend([p for p in re.split(r"[-_]+", x) if p])
    flat = "".join(label_sk).replace("-", "").replace("_", "")
    path_words = re.split(r"[^a-z0-9]+", skeleton(urllib.parse.unquote((path or "") + " " + (query or ""))))
    bait = [w for w in B.UPDATE_BAIT_WORDS if w in pieces or w in path_words]
    strong_bait = [w for w in B.STRONG_UPDATE_BAIT if w in pieces or w in path_words]
    meet_words = [w for w in B.MEETING_WORDS if w in pieces]
    tld = suffix.split(".")[-1] if suffix else ""

    found = []
    brands_hit = set()
    for b in B.MEETING_BRANDS:
        hit = None
        official_domains = list(b.get("official", [])) + list(b.get("extra_official", []))
        # 1. official domain embedded in a different host: zoom.us.secure-login.com, zoom-us.live
        for d in official_domains:
            dsk = skeleton(d)
            flat_d = dsk.replace(".", "")
            if dsk in host_uni and not _is_under(host_uni, d):
                hit = ("embedded", "strong", "contains '%s' but the real site here is not %s" % (d, d))
                break
            if dsk.replace(".", "-") in host_uni:
                hit = ("embedded", "strong", "writes '%s' with a dash instead of a dot" % d)
                break
            if len(flat_d) >= 6 and "." in d and flat_d in flat:
                hit = ("embedded", "strong", "contains a squashed form of %s" % d)
                break
        # 2. brand token in host labels
        if not hit:
            for tok in b["tokens"]:
                tsk = skeleton(tok)
                weak = tok in b.get("weak", [])
                for pos in _token_positions(flat, tsk):
                    if _guarded(b, flat, pos, tsk):
                        continue
                    exact_piece = tsk in pieces
                    if weak and exact_piece:
                        others = sorted(set(w for w in bait + meet_words if w != tok))
                        if others or tld in B.RISKY_TLDS:
                            hit = ("combo", "strong", "uses the %s name together with %s" % (
                                b["brand"], ", ".join(others) if others else "a risky ending"))
                        else:
                            hit = ("weak_exact", "weak", "uses the word '%s', which is also an ordinary word" % tok)
                    else:
                        hit = ("token", "strong", "uses the %s name '%s'" % (b["brand"], tok) +
                               ("" if exact_piece else " inside the address"))
                    break
                if hit:
                    break
                # typo of the token (only for tokens >= 4 chars), on label pieces
                if len(tsk) >= 4:
                    lim = 1 if len(tsk) <= 6 else 2
                    for p in pieces:
                        if p in _ALL_TOKENS or any(p in skeleton(w) or skeleton(w) in p for w in B.MEETING_WORDS if len(w) >= 4):
                            continue
                        if p != tsk and p[:1] == tsk[:1] and abs(len(p) - len(tsk)) <= lim and _lev(p, tsk) <= lim and not _guarded(b, p, 0, p):
                            hit = ("typo", "strong", "'%s' looks like a misspelling of '%s'" % (p, tok))
                            break
                if hit:
                    break
        if not hit:
            continue
        entry = {"brand": b["brand"], "kind": hit[0], "strength": hit[1], "detail": hit[2], "_b": b,
                 "bait": sorted(set(bait)), "strong_bait": sorted(set(strong_bait))}
        if hit[1] == "strong":
            brands_hit.add(b["brand"])
        found.append(entry)

    # 3. "meet" as a meeting-brand signal: meet-google-invite.com / g00gle-meet.live
    if "Google Meet" not in brands_hit:
        google_like = any(p == "google" or (len(p) >= 5 and _lev(p, "google") <= 1) for p in pieces) or "google" in flat
        meet_piece = any(p in ("meet", "meeting", "meets") for p in pieces)
        lure_meet = any(w in meet_words for w in ("invite", "invitation", "interview", "podcast", "webinar"))
        if meet_piece and (google_like or lure_meet or (strong_bait and "meeting" not in pieces)):
            gb = next(b for b in B.MEETING_BRANDS if b["brand"] == "Google Meet")
            found.append({"brand": "Google Meet", "kind": "meet_combo", "strength": "strong",
                          "detail": "uses 'meet' together with " + ("the Google name" if google_like else "meeting bait words"),
                          "_b": gb, "bait": sorted(set(bait)), "strong_bait": sorted(set(strong_bait))})
            brands_hit.add("Google Meet")
    for f in found:
        if f["strength"] == "weak" and brands_hit:
            f["strength"] = "strong"
            f["detail"] = "uses the %s name" % f["brand"]
    return found, {"bait": sorted(set(bait)), "strong_bait": sorted(set(strong_bait)),
                   "meeting_words": sorted(set(meet_words)), "tld": tld, "shared": shared,
                   "registrable": reg}


# ------------------------------------------------------------------ URL extraction
_DEFANG_FIX = [("hxxps://", "https://"), ("hxxp://", "http://"), ("fxp://", "ftp://"),
               ("[.]", "."), ("(.)", "."), ("{.}", "."), ("[:]", ":"), ("\u3002", "."), ("\uff0e", "."),
               ("\uff61", ".")]
_Q = "\\s<>\"'|" + chr(96)
_URL_RE = re.compile(
    "(?i)(?:(?:https?|ftp|hxxps?|fxp)://[^" + _Q + "]+"
    "|\\b(?:[a-z0-9\\u0080-\\uffff](?:[a-z0-9\\u0080-\\uffff-]{0,62})\\.)+(?:xn--[a-z0-9-]{2,59}|[a-z\\u0080-\\uffff]{2,24})\\b(?::\\d{1,5})?(?:/[^" + _Q + "]*)?"
    "|\\b(?:0x[0-9a-f]+|\\d{1,10})(?:\\.(?:0x[0-9a-f]+|\\d{1,10})){0,3}\\b(?::\\d{1,5})?(?:/[^\\s<>\"']*)?"
    "|\\[[0-9a-f:.]{2,45}\\](?::\\d{1,5})?(?:/[^\\s<>\"']*)?)")
_TRAIL = ".,;:!?)]}>'\"" + "\u2026"
_FILE_EXT_NOT_DOMAIN = set(B.PATH_EXEC_EXTENSIONS) | {"txt", "pdf", "doc", "docx", "png", "jpg", "jpeg", "gif", "mp4", "mp3", "csv", "json"}


def refang(text):
    s = str(text or "")
    for a, b in _DEFANG_FIX:
        s = s.replace(a, b)
    return s


def extract_urls(text):
    """Return list of URL strings (refanged) in order of appearance, deduplicated."""
    s = refang(text)
    out, seen = [], set()
    for m in _URL_RE.finditer(s):
        start = m.start()
        u = m.group(0).rstrip(_TRAIL)
        has_scheme_or_path = "://" in u or "/" in u
        if not u:
            continue
        core = re.sub(r"(?i)^(?:https?|ftp)://", "", u)
        host = re.split(r"[/?#]", core, maxsplit=1)[0]
        if not host.startswith("["):
            host = host.split(":", 1)[0]
        numeric = bool(re.fullmatch(r"(?:0x[0-9a-f]+|\d+)(?:\.(?:0x[0-9a-f]+|\d+))*", host))
        if numeric:
            if start > 0 and (s[start - 1].isalnum() or s[start - 1] == "."):
                continue  # part of a version like v1.0.3
            if "." not in host and not re.fullmatch(r"(?:\d{8,10}|0x[0-9a-f]{6,8})", host):
                continue
            parts = host.split(".")
            if len(parts) in (2, 3) and not has_scheme_or_path:
                # bare 'a.b' / 'a.b.c' numbers: keep only clear disguised addresses, drop times like 12.30
                clear = (any(x.startswith("0x") for x in parts)
                         or any(len(x) > 1 and x.startswith("0") for x in parts)
                         or any(x.isdigit() and int(x) > 255 for x in parts)
                         or parts[0] in ("0", "10", "127", "169", "172", "192"))
                if not clear:
                    continue
        if "://" not in u and "." in host and not numeric:
            tld = host.rsplit(".", 1)[-1].lower()
            if tld in _FILE_EXT_NOT_DOMAIN and "/" not in u:
                continue
            if len(tld) < 2:
                continue
        key = u.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(u)
    return out


# ------------------------------------------------------------------ message-level lures
MESSAGE_LURES = [
    ("clickfix_run", "danger",
     re.compile(r"(?i)(\bwin(?:dows)?\s*(?:key)?\s*\+\s*r\b|press\s+(?:the\s+)?(?:win(?:dows)?|\u229e)\s*(?:key)?\s*(?:\+|and)\s*r|\bwin\s*\+\s*x\b|press\s+(?:cmd|command|\u2318)\s*\+\s*space)"),
     "asks you to press Windows + R (the Run box)"),
    ("clickfix_paste", "danger",
     re.compile(r"(?i)(paste\s+(?:it\s+|this\s+|the\s+command\s+)?(?:in|into)\s+(?:the\s+)?(?:run|terminal|powershell|command\s*prompt|cmd|iterm)|(?:ctrl|cmd|command|\u2318)\s*\+\s*v\s*(?:,|and|then)?\s*(?:press\s+)?enter|copy\s+(?:the\s+|this\s+)?(?:command|code|fix)\b.{0,40}\bpaste)"),
     "asks you to paste and run a command"),
    ("clickfix_shell", "danger",
     re.compile(r"(?i)(powershell(?:\.exe)?\s+-(?:e|en|enc|encodedcommand|w|nop|ep|c|command)\b|\bmshta\b|\bcmd(?:\.exe)?\s+/c\b|curl\s+[^\n]{0,120}\|\s*(?:ba)?sh\b|\biex\s*\(|invoke-expression|\bosascript\b|\birm\s+https?://)"),
     "contains a command that downloads or runs code"),
    ("clickfix_captcha", "caution",
     re.compile(r"(?i)(verify\s+(?:that\s+)?you(?:'re| are)\s+(?:a\s+)?human|i(?:'m| am)\s+not\s+a\s+robot|click\s+(?:the\s+)?(?:fix|repair)\b|verification\s+steps)"),
     "uses a fake 'verify you are human' step"),
    ("update_lure", "caution",
     re.compile(r"(?i)((?:audio|camera|microphone|mic|video|sdk|plugin|plug-in|software|app|client|driver|codec|launcher|zoom|teams|webex)\s+(?:sdk\s+)?(?:is\s+)?(?:update|upgrade|fix|patch|install(?:er|ation)?|out\s+of\s+date|outdated|expired)|(?:update|upgrade|install|download|reinstall)\s+(?:the\s+|your\s+|a\s+)?(?:required\s+|latest\s+|new\s+)?(?:audio|camera|microphone|video|sdk|plugin|plug-in|software|app|client|driver|codec|launcher|zoom|teams|webex|extension)|(?:failed|unable)\s+to\s+(?:connect|join|load).{0,40}(?:update|install|download)|(?:update|install)\s+required)"),
     "talks about an audio/camera/SDK 'update' or installer"),
    ("download_lure", "caution",
     re.compile(r"(?i)(download\s+(?:the\s+|this\s+|our\s+)?(?:file|attachment|installer|setup|app|software|plugin)|open\s+the\s+(?:attached|downloaded)\s+(?:file|attachment)|\.(?:exe|msi|dmg|pkg|bat|ps1|scr|iso)\b)"),
     "pushes a download or an installer file"),
    ("screenshare_lure", "caution",
     re.compile(r"(?i)(share\s+your\s+(?:screen|wallet)|screen\s*share\s+(?:your|the)\s+wallet|show\s+(?:me\s+)?your\s+(?:wallet|seed|screen))"),
     "asks you to share your screen or wallet"),
    ("seed_request", "danger",
     re.compile(r"(?i)((?:enter|type|verify|confirm|validate|sync|restore|import|provide|share|input)\s+(?:your\s+)?(?:wallet\s+)?(?:seed|recovery|secret|private)\s*(?:phrase|key|words)?|connect\s+(?:your\s+)?wallet\s+to\s+(?:join|verify|continue))"),
     "asks for a wallet, seed phrase or private key"),
    ("remote_access", "danger",
     re.compile(r"(?i)\b(anydesk|teamviewer|rustdesk|screenconnect|connectwise|splashtop|remote\s+(?:access|desktop)\s+(?:tool|app|software))\b"),
     "asks you to install a remote-access tool"),
    ("podcast_interview_lure", "info",
     re.compile(r"(?i)\b(podcast|interview|guest\s+speaker|panel\s+discussion|media\s+appearance)\b"),
     "mentions a podcast/interview invite (a common setup for fake meeting lures)"),
]


def message_lures(text):
    hits = []
    s = str(text or "")
    for key, level, rx, desc in MESSAGE_LURES:
        m = rx.search(s)
        if m:
            hits.append({"key": key, "level": level, "desc": desc, "match": clean_text(m.group(0), 60)})
    return hits


# ------------------------------------------------------------------ single URL
def _parse(u):
    raw = u.strip()
    with_scheme = raw if re.match(r"(?i)^[a-z][a-z0-9+.-]*://", raw) else "https://" + raw
    try:
        sp = urllib.parse.urlsplit(with_scheme)
        host = sp.hostname or ""
        try:
            port = sp.port
        except ValueError:
            port = None
        netloc = sp.netloc or ""
        userinfo = sp.username is not None or sp.password is not None
        scheme = (sp.scheme or "").lower()
        path, query, fragment = sp.path or "", sp.query or "", sp.fragment or ""
    except Exception:
        return None
    return {"scheme": scheme, "host": host.lower().rstrip("."), "userinfo": userinfo,
            "userinfo_text": netloc.rsplit("@", 1)[0] if "@" in netloc else "",
            "path": path, "query": query, "fragment": fragment,
            "port": port, "had_scheme": "://" in raw}


def _path_extensions(path, query):
    exts = []
    for part in [path] + re.split(r"[=&?/]", query or ""):
        m = re.search(r"\.([a-z0-9]{2,5})$", urllib.parse.unquote(part or "").lower().rstrip("/"))
        if m and m.group(1) in B.PATH_EXEC_EXTENSIONS:
            exts.append(m.group(1))
    return sorted(set(exts))


def _redirect_targets(p, host):
    targets = []
    try:
        qs = urllib.parse.parse_qs(p["query"], keep_blank_values=False)
    except Exception:
        qs = {}
    for k, vals in qs.items():
        if k.lower() in B.REDIRECT_PARAMS:
            for v in vals:
                v2 = refang(urllib.parse.unquote(v))
                if re.match(r"(?i)^(?:https?://)", v2) or re.match(r"(?i)^[a-z0-9.-]+\.[a-z]{2,}(?:/|$)", v2):
                    targets.append(v2)
    frag = refang(urllib.parse.unquote(p["fragment"] or ""))
    if re.match(r"(?i)^https?://", frag):
        targets.append(frag)
    is_redirector = False
    if host in B.OPEN_REDIRECTORS:
        paths = B.OPEN_REDIRECTORS[host]
        is_redirector = (not paths) or any((p["path"] or "").startswith(x) for x in paths)
    return targets, is_redirector


def analyze_url(u, depth=0):
    """Analyze one URL. Returns a finding dict."""
    f = {"input": u, "flags": [], "warn": [], "notes": [], "level": "ok", "kind": "unknown",
         "brand": None, "host": "", "registrable": None, "rdap_candidate": False}
    p = _parse(u)
    if not p or not p["host"]:
        f["kind"] = "bad"
        f["level"] = "caution"
        f["warn"].append("This link could not be read.")
        return f
    host0 = p["host"]
    for k, v in DOT_CHARS.items():
        host0 = host0.replace(k, v)
    f["host"] = host0

    def bump(level):
        if LEVEL_ORDER[level] > LEVEL_ORDER[f["level"]]:
            f["level"] = level

    if p["scheme"] in ("javascript", "data", "file", "vbscript"):
        f["kind"] = "dangerous_scheme"
        f["level"] = "danger"
        f["flags"].append("Uses a '%s:' link, which can run code instead of opening a page." % p["scheme"])
        return f

    ipkind, ip = net.ip_literal_kind(host0)
    uni, had_puny, undecodable = decode_host(host0)
    f["unicode_host"] = uni

    if p["userinfo"]:
        ui = p["userinfo_text"].lower()
        decorated = any(d in ui for b in B.MEETING_BRANDS
                        for d in list(b.get("official", [])) + list(b.get("extra_official", [])))
        f["flags"].append("The link has text before an '@' sign. Browsers ignore that part and open the site AFTER the '@'"
                          + (", so '%s' is only decoration and the real site is %s." % (clean_text(ui, 40), clean_text(uni, 60))
                             if decorated else "."))
        bump("danger")
        f["userinfo_trick"] = True

    if ipkind != "none":
        f["kind"] = "ip"
        f["ip"] = str(ip) if ip else None
        if ipkind == "noncanonical":
            f["flags"].append("Uses a disguised number address (%s%s). Real meeting services never do this." % (
                clean_text(host0, 40), (", which really means %s" % ip) if ip else ""))
        else:
            f["flags"].append("Points straight to a number address (%s) instead of a website name." % (ip or host0))
        if ip is not None and not net.is_public_ip(str(ip)):
            f["flags"].append("That number address is a private/internal address, not a public website.")
        bump("danger")
        return f

    if "." not in host0:
        f["kind"] = "bad"
        f["warn"].append("This doesn't look like a full website address.")
        bump("caution")
        return f

    reg, name, suffix, subs, shared = split_registrable(uni)
    f["registrable"] = reg
    f["shared_hosting"] = shared

    if had_puny:
        f["notes"].append("Punycode address: written as %s, shown as %s." % (defang_url(host0), defang_url(uni)))
    if undecodable:
        f["warn"].append("This address has encoded letters that could not be decoded.")
        bump("caution")
    non_ascii = any(ord(c) > 127 for c in uni)

    exts = _path_extensions(p["path"], p["query"])
    official_b, official_d = official_brand_for(uni)

    if official_b and not p.get("userinfo"):
        f["kind"] = "official"
        f["brand"] = official_b["brand"]
        f["official_domain"] = official_d
        if p["scheme"] == "http":
            f["warn"].append("Uses plain http:// instead of https://.")
            bump("caution")
        if exts:
            f["warn"].append("This official link points straight to a downloadable file (.%s). "
                             "Only install meeting apps from the official site or your app store." % ", .".join(exts))
            bump("caution")
        if non_ascii:
            f["warn"].append("The address mixes in unusual letters.")
            bump("caution")
        return f

    _rt, _ir = _redirect_targets(p, uni)
    parent_b, parent_d = official_parent_for(uni)
    if parent_b and not p.get("userinfo") and not (_rt or _ir):
        f["kind"] = "official_parent"
        f["brand"] = parent_b["brand"]
        f["notes"].append("Real %s site, but not a %s meeting link." % (parent_d, parent_b["brand"]))
        if exts:
            f["warn"].append("Points straight to a downloadable file (.%s)." % ", .".join(exts))
            bump("caution")
        return f

    if uni in B.BENIGN_DOMAINS or reg in B.BENIGN_DOMAINS:
        f["kind"] = "benign"
        f["notes"].append("Known real site whose name happens to contain a meeting word.")
        if exts:
            f["warn"].append("Points straight to a downloadable file (.%s)." % ", .".join(exts))
            bump("caution")
        return f

    # shorteners
    if reg in B.SHORTENERS or uni in B.SHORTENERS:
        f["kind"] = "shortener"
        f["shortener"] = True
        f["warn"].append("Shortened link: it hides the real website. Don't open it; ask the sender for the full link.")
        bump("caution")

    # open redirects
    targets, is_redirector = _redirect_targets(p, uni)
    if targets or is_redirector:
        f["redirect"] = True
        for t in targets[:3]:
            tf = analyze_url(t, depth + 1) if depth < 2 else None
            if not tf:
                continue
            tl = tf["level"]
            if tf["kind"] == "official":
                f["notes"].append("Sends you on to %s (%s official)." % (t, tf["brand"]))
                f["warn"].append("Redirect link: it starts on one site and forwards you to another.")
                bump("caution")
            else:
                f["warn"].append("Redirect link that forwards to another site: %s" % defang_url(t))
                bump("danger" if tl == "danger" else "caution")
                for x in tf["flags"]:
                    f["flags"].append("Redirect target: " + x)
                for x in tf["warn"]:
                    f["warn"].append("Redirect target: " + x)
        if not targets:
            f["warn"].append("This is a redirect service that can forward you to any site.")
            bump("caution")
        if f["kind"] == "unknown":
            f["kind"] = "redirect"

    # brand lookalikes
    sig, meta = brand_signals(uni, p["path"], p["query"])
    strong = [s for s in sig if s["strength"] == "strong"]
    weak = [s for s in sig if s["strength"] == "weak"]
    if strong:
        s0 = strong[0]
        f["kind"] = "lookalike"
        f["brand"] = s0["brand"]
        f["lookalike_brands"] = sorted({s["brand"] for s in strong})
        for s in strong:
            f["flags"].append("Looks like %s but %s. Real %s links are on %s." % (
                s["brand"], s["detail"], s["brand"], _real_brand_text(s["_b"])))
        bump("danger")
    elif weak:
        f["kind"] = "weak_brand_word"
        f["brand"] = weak[0]["brand"]
        f["warn"].append("Uses the word '%s' on a website that is not an official %s site. Needs a look." % (
            weak[0]["brand"], weak[0]["brand"]))
        bump("caution")

    if non_ascii:
        if f["kind"] == "lookalike":
            f["flags"].append("Uses look-alike letters from another alphabet: shown as %s." % defang_url(uni))
        else:
            f["warn"].append("Uses letters from another alphabet (internationalized domain).")
            bump("caution")

    if exts:
        msg = "Links straight to a downloadable program/archive file (.%s)." % ", .".join(exts)
        if f["level"] == "danger" or meta["strong_bait"]:
            f["flags"].append(msg + " Fake meeting 'updates' often install wallet-stealing malware.")
            bump("danger")
        else:
            f["warn"].append(msg + " Only install meeting apps from the official site or app store.")
            bump("caution")
        f["download_exts"] = exts

    if shared:
        if f["kind"] == "lookalike":
            f["notes"].append("Hosted on %s, where anyone can publish a page." % shared)
        elif f["kind"] != "shortener":
            f["warn"].append("Hosted on %s, where anyone can publish a page." % shared)
            bump("caution")

    tld = meta["tld"]
    if tld in B.RISKY_TLDS and f["kind"] != "shortener" and f["level"] == "ok":
        f["warn"].append("Uses the .%s ending, which is often used for throwaway sites." % tld)
        bump("caution")
    if p["scheme"] == "http":
        f["warn"].append("Uses plain http:// instead of https://.")
        bump("caution")
    if p["port"] not in (None, 80, 443):
        f["warn"].append("Uses an unusual port (%s)." % p["port"])
        bump("caution")

    if f["kind"] == "unknown":
        f["kind"] = "other"
        f["notes"].append("Not a known meeting-service address.")
    f["rdap_candidate"] = not shared and f["kind"] != "shortener"
    for s in sig:
        s.pop("_b", None)
    f["brand_signals"] = sig
    f["bait_words"] = meta["bait"]
    return f


# ------------------------------------------------------------------ RDAP
RDAP_URL = "https://rdap.org/domain/{domain}"
_DOMAIN_OK = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$")


def default_rdap_fetch(domain, timeout=4.0):
    """Read-only RDAP lookup through the SSRF guard. Returns (status, json)."""
    d = domain.strip().lower().rstrip(".")
    try:
        d = d.encode("idna").decode("ascii")
    except Exception:
        raise net.BlockedURL("bad domain")
    if not _DOMAIN_OK.match(d):
        raise net.BlockedURL("bad domain")
    return net.safe_get_json(RDAP_URL.format(domain=urllib.parse.quote(d)), timeout=timeout)


def rdap_age(domain, fetcher=None, now=None, timeout=4.0):
    """Returns dict {status: 'ok'|'not_found'|'unavailable'|'blocked', age_days, created}."""
    fetcher = fetcher or default_rdap_fetch
    now = now or datetime.now(timezone.utc)
    try:
        status, data = fetcher(domain, timeout)
    except net.BlockedURL:
        return {"status": "blocked"}
    except Exception:
        return {"status": "unavailable"}
    if status == 404:
        return {"status": "not_found"}
    if not isinstance(data, dict):
        return {"status": "unavailable"}
    created = None
    for ev in data.get("events") or []:
        if isinstance(ev, dict) and str(ev.get("eventAction", "")).lower() == "registration":
            created = ev.get("eventDate")
            break
    if not created:
        return {"status": "unavailable"}
    try:
        dt = datetime.fromisoformat(str(created).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
    except Exception:
        return {"status": "unavailable"}
    return {"status": "ok", "age_days": max(0, (now - dt).days), "created": dt.date().isoformat()}


# ------------------------------------------------------------------ whole input
def _strip_command(arg):
    s = str(arg or "")
    m = re.match(r"(?i)^\s*/meet(?:@\w+)?(?:\s+|$)", s)
    return s[m.end():] if m else s


def analyze_meet(arg, rdap=True, rdap_fetcher=None, now=None, rdap_timeout=4.0, max_rdap=5):
    """Analyze a link or a pasted invite. Returns a dict:
    {status: 'ok'|'empty'|'secret'|'too_long', level, links: [...], lures: [...], coverage: {...}, ...}
    Secret pastes are detected BEFORE any length limit and the result never contains the input."""
    body = _strip_command(arg)
    if looks_like_secret(body):
        return {"status": "secret", "level": "stop"}
    if not body.strip():
        return {"status": "empty", "level": "info"}
    too_long = len(body) > MAX_INPUT_CHARS
    work = body[:MAX_PROCESS_CHARS]
    capped_processing = len(body) > MAX_PROCESS_CHARS

    urls = extract_urls(work)
    extra_links = max(0, len(urls) - MAX_LINKS)
    links = [analyze_url(u) for u in urls[:MAX_LINKS]]
    lures = message_lures(work)

    coverage = {"rdap": "off" if not rdap else "complete", "rdap_checked": 0, "rdap_failed": 0,
                "links_found": len(urls), "links_skipped": extra_links, "too_long": too_long,
                "processing_capped": capped_processing}
    if rdap:
        cands = []
        for f in links:
            if f.get("rdap_candidate") and f.get("registrable") and f["registrable"] not in cands:
                cands.append(f["registrable"])
        ages = {}
        for d in cands[:max_rdap]:
            ages[d] = rdap_age(d, fetcher=rdap_fetcher, now=now, timeout=rdap_timeout)
        for f in links:
            if not f.get("rdap_candidate"):
                continue
            a = ages.get(f.get("registrable"))
            if a is None:
                coverage["rdap_failed"] += 1
                continue
            f["rdap"] = a
            if a["status"] == "ok":
                coverage["rdap_checked"] += 1
                if a["age_days"] < YOUNG_DAYS:
                    f["warn"].append("This website was registered only %d day(s) ago (%s). Brand-new sites are a common trick." % (a["age_days"], a["created"]))
                    if LEVEL_ORDER[f["level"]] < 1:
                        f["level"] = "caution"
                    if f["kind"] == "lookalike":
                        f["flags"].append("Registered only %d day(s) ago." % a["age_days"])
            elif a["status"] == "not_found":
                coverage["rdap_checked"] += 1
                f["notes"].append("No registration record found (the domain may be unregistered or its registry may not publish RDAP).")
            else:
                coverage["rdap_failed"] += 1
        if not cands:
            coverage["rdap"] = "not_needed"
        elif coverage["rdap_failed"]:
            coverage["rdap"] = "partial" if coverage["rdap_checked"] else "unavailable"

    level = "ok"
    for f in links:
        if LEVEL_ORDER[f["level"]] > LEVEL_ORDER[level]:
            level = f["level"]
    for l in lures:
        if l["level"] in LEVEL_ORDER and LEVEL_ORDER[l["level"]] > LEVEL_ORDER[level]:
            level = l["level"]
    keys = {l["key"] for l in lures}
    if ("update_lure" in keys or "download_lure" in keys) and any(f["kind"] != "official" for f in links):
        level = "danger"
    if not links and not [l for l in lures if l["level"] != "info"]:
        level = "info"
    incomplete = too_long or capped_processing or extra_links > 0
    return {"status": "too_long" if too_long else "ok", "level": level, "links": links, "lures": lures,
            "coverage": coverage, "incomplete": incomplete, "input_chars": len(body),
            "green_allowed": (not incomplete) and level == "ok" and bool(links)}
