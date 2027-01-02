#!/usr/bin/env python3
"""Text + link analysis for the Phishing Screenshot Checker (Dec 28 2026).

Input: text read from a screenshot by OCR (plus any caption text). Output: a verdict
(Safe / Suspicious / Likely Scam / Couldn't read) with plain-English reasons for a 13-year-old,
emojis, and technical details below.

Read-only and offline: links found in the screenshot are NEVER opened or fetched. Domain checks reuse the
Costco Cat Link X-Ray engine (/workspace/tools/link-xray/lxray) with no live backend: official brand domains,
lookalike / typosquat / extra-word domains, unicode homoglyphs and punycode, suspicious endings, bait words,
shorteners, IP hosts and the @ trick. Known phishing / drainer domains are matched against the local
~493k-domain feed (/workspace/telegram/job2a_phishing_drainer_domains.json).
"""
import json
import os
import re
import sys
import threading
import time
import unicodedata

LX_DIR = os.environ.get("LINK_XRAY_DIR") or "/workspace/tools/link-xray"
if LX_DIR not in sys.path:
    sys.path.insert(0, LX_DIR)
from lxray import brands as B  # noqa: E402
from lxray.analyze import analyze_url  # noqa: E402
from lxray.defang import defang_url  # noqa: E402
from lxray.homoglyph import fold_homoglyphs  # noqa: E402
from lxray.secret_guard import BIP39_SET  # noqa: E402

from . import secret_rules as SR  # noqa: E402  (Dec 29 2026 rework: one rule set for seed / private key text)

PHISH_FEED_PATH = os.environ.get("PSC_PHISH_FEED") or "/workspace/telegram/job2a_phishing_drainer_domains.json"
DISCLAIMER = "\U0001F6E1\uFE0F Safety aid, not a guarantee. Never share your seed phrase."
ICON = "\U0001F50E\U0001F6E1\uFE0F"

# pass 5c: a word-based checker can never catch every disguise, so the lowest result is not called "Safe"
VERDICT_SAFE = "No known scam signs found"
NEVER_SHARE_LINE = "\U0001F510 Never share your seed phrase or private key with anyone."
VERDICT_SUSPICIOUS = "Suspicious"
VERDICT_SCAM = "Likely Scam"
VERDICT_UNREADABLE = "Couldn't read it"
VERDICT_ERROR = "Check failed"

OCR_ERROR_TEXT = None   # set below, after ICON / DISCLAIMER

UNREADABLE_TEXT = (ICON + " Phishing Screenshot Checker\n\n"
                   "\U0001F615 I couldn't read that screenshot.\n"
                   "\U0001F4F8 Try a clearer screenshot (crop it to the message or website, and don't zoom out), "
                   "or paste the link with /linkxray <link> in the group.\n\n" + NEVER_SHARE_LINE + "\n" + DISCLAIMER)
OCR_ERROR_TEXT = (ICON + " Phishing Screenshot Checker\n\n"
                  "\u26A0\uFE0F My screenshot reader had a problem just now, so I could NOT check this one. "
                  "Please try again in a few minutes. Until then, treat it as unchecked. \U0001F6D1\n\n" + NEVER_SHARE_LINE + "\n" +
                  DISCLAIMER)

# ---------------------------------------------------------------- known phishing feed
# review M2: a missing / unreadable / empty feed is "degraded" (retried every 60 s and reloaded when the file
# changes), and callers are told so they never give an unqualified Safe. review M5: entries are stored both as
# written and without a leading "www.".
_FEED = {"set": None, "mtime": None, "checked": 0.0, "error": "", "logged": ""}
_PHISH_LOCK = threading.Lock()
FEED_RETRY_S = 60


def _load_feed():
    with open(PHISH_FEED_PATH, encoding="utf-8") as fh:
        data = json.load(fh)
    doms = data.get("domains") if isinstance(data, dict) else data
    s = set()
    for d in doms or []:
        h = str(d or "").strip().lower().rstrip(".")
        if h:
            s.add(h)
            if h.startswith("www."):
                s.add(h[4:])
    return s


def _phish_set():
    now = time.time()
    with _PHISH_LOCK:
        try:
            mt = os.path.getmtime(PHISH_FEED_PATH)
        except OSError:
            mt = None
        fresh = _FEED["set"] is not None and mt == _FEED["mtime"]
        if fresh and (_FEED["set"] or now - _FEED["checked"] < FEED_RETRY_S):
            return _FEED["set"]
        try:
            s = _load_feed() if mt is not None else set()
            err = "" if s else ("missing" if mt is None else "empty")
        except Exception as e:  # noqa: BLE001
            s, err = set(), type(e).__name__
        if err and _FEED["logged"] != err:
            sys.stderr.write("psc phishing feed unavailable: %s\n" % err)
        _FEED.update({"set": s, "mtime": mt, "checked": now, "error": err, "logged": err})
        return s


def feed_ok():
    return bool(_phish_set())


def in_phish_feed(host):
    ps = _phish_set()
    h = (host or "").strip().lower().rstrip(".")
    if not ps or not h:
        return False
    for cand in {h, h[4:] if h.startswith("www.") else h}:
        parts = [p for p in cand.split(".") if p]
        if any(".".join(parts[i:]) in ps for i in range(0, max(len(parts) - 1, 1))):
            return True
    return False


# ---------------------------------------------------------------- text patterns
def _rx(p):
    return re.compile(p, re.I)



PATTERNS = [
    # (id, weight, regex, kid reason)
    # Dec 29 2026 rework: seed phrase / private key requests are no longer regex patterns here; they are decided
    # by psc/secret_rules.py (clause-by-clause, negation only covers its own verb). See analyze_text().
    ("approval", 70, _rx(r"set\s*approval\s*for\s*all|setapprovalforall|approve\s*all\b|approval\s*for\s*all|"
                         r"unlimited\s*(?:approval|allowance|spend)|approve\s*unlimited|"
                         r"\bdelegate\b[^.\n]{0,30}\b(?:authority|tokens?|account)|set\s*authority|"
                         r"change\s*(?:the\s*)?authority|revoke.{0,10}owner|"
                         r"\bapprove\s*checked\b|\bapprovechecked\b|\bspl\s*(?:token\s*)?approve\b|"
                         r"\bapprove\s*instruction|\bsets?\s*(?:the\s*)?delegate\b|\"delegate\"\s*:|"
                         r"\bdelegate\b[^.\n]{0,40}\b(?:spl|approve)\b"),
     "\u270D\uFE0F It wants you to approve or delegate access to your tokens or NFTs. That lets someone else move "
     "them out of your wallet without asking again."),
    ("connect_prompt", 30, _rx(r"connect\s*(?:your\s*)?wallet|connect\s*to\s*(?:claim|receive|verify)|"
                               r"sync\s*(?:your\s*)?wallet|validate\s*(?:your\s*)?wallet|"
                               r"verify\s*(?:your\s*)?wallet|rectify|restore\s*(?:your\s*)?wallet|"
                               r"unlock\s*(?:your\s*)?wallet|import\s*(?:your\s*)?wallet"),
     "\U0001F50C It pushes you to connect, verify, sync or validate your wallet. Drainer sites use exactly these "
     "buttons to get you to sign away your coins."),
    ("sign_prompt", 35, _rx(r"\bsign\s*(?:this|the)?\s*(?:message|transaction|request)?\s*to\s*(?:verify|claim|"
                            r"confirm|receive|unlock|continue)|approve\s*(?:the\s*)?transaction|"
                            r"confirm\s*(?:the\s*)?transaction|signature\s*request"),
     "\u270D\uFE0F It asks you to sign or approve something. A signature can give away your tokens, so only sign "
     "on sites you opened yourself and understand."),
    ("support_dm", 25, _rx(r"\b(?:support\s*(?:team|agent|desk)|customer\s*(?:support|service)|help\s*desk|"
                           r"technical\s*support|admin(?:istrator)?\s*(?:here|from)|official\s*support)\b"),
     "\U0001F3A7 It says it is \"support\". Real wallet and exchange support never DM you first and never ask you "
     "to connect or verify a wallet."),
    ("airdrop_bait", 25, _rx(r"\b(?:airdrop|claim\s*(?:your|now|rewards?|tokens?)|free\s*(?:mint|tokens?|sol|eth)|"
                             r"eligible\s*(?:for|to)|you(?:'ve|\s*have)?\s*(?:won|been\s*selected|received)|"
                             r"giveaway|rewards?\s*(?:waiting|available)|whitelist\s*spot)\b"),
     "\U0001F381 It talks about an airdrop, prize, reward or free tokens. Fake giveaways are one of the most "
     "common ways wallets get drained."),
    ("urgency", 15, _rx(r"\b(?:urgent(?:ly)?|immediately|right\s*now|within\s*\d+\s*(?:hours?|hrs?|minutes?|mins?)|"
                        r"in\s*the\s*next\s*\d+\s*(?:hours?|minutes?)|expire[sd]?|expiring|suspend(?:ed)?|"
                        r"last\s*chance|act\s*now|limited\s*time|final\s*(?:notice|warning)|"
                        r"before\s*it'?s\s*too\s*late|hurry|ends\s*(?:today|soon)|24\s*hours)\b"),
     "\u23F0 It rushes you (urgent, limited time, suspended, expires). Scammers hurry you so you don't stop and think."),
    ("dm_first", 10, _rx(r"\b(?:dm|message|contact)\s*(?:me|us)\b|whatsapp|text\s*me"),
     "\U0001F4E9 It asks you to DM or contact someone. Scammers move you to private chat where nobody can warn you."),
    # review M8: needs doubling / reward / "unlock" wording, not just "send SOL ... get"
    ("send_crypto", 45, _rx(r"\bsend\s*(?:\d+(?:\.\d+)?\s*)?(?:sol|eth|btc|usdt|usdc|crypto|funds)\b[\s\S]{0,50}?"
                            r"\b(?:double[ds]?|2x|x2|twice|back|returned|multipl\w*|unlock|bonus|"
                            r"(?:receive|get)\s*\d)"),
     "\U0001F4B8 It asks you to send crypto to get something back. That's a classic scam: the money never comes back."),
    ("remote_access", 60, _rx(r"\b(?:anydesk|teamviewer|screen\s*shar(?:e|ing)|remote\s*(?:access|desktop)|"
                              r"download\s*(?:this|our)\s*(?:app|software))\b"),
     "\U0001F5A5\uFE0F It asks for remote access or a download. That can let a stranger control your device and wallet."),
    # review M8: weak words on their own need another signal before anything is flagged
    ("weak_words", 8, _rx(r"\b(?:congratulations|bonus|locked|wallet\s*connect)\b"),
     "\U0001F914 It uses words scammers like (congratulations, bonus, locked, WalletConnect). On their own these "
     "are often harmless."),
]

# review M7/M8: a match is ignored only when THAT occurrence is a warning or safe-backup advice
# Dec 29 2026 review N1: only a clear warning DIRECTLY attached to the request is ignored ("never share",
# "don't send", "we won't ask", "will never ask you to send"). Words in between ("Don't delay send",
# "Not a problem send") no longer hide a real request.
WARN_BEFORE = re.compile(
    r"(?:\bnever|\bnot|n't|\bno\s+one(?:\s+will)?|\bnobody(?:\s+will)?)"
    r"(?:\s+ever)?"
    r"(?:\s+(?:ask(?:s|ed|ing)?|want|need|install|download|approve|connect|sign|use|open|click|scan|enable|grant|allow)"
    r"(?:\s+(?:you|u|anyone))?(?:\s+(?:to|for))?)?"
    r"\s*$", re.I)
# a seed request that tells the reader to SEND / GIVE / SHARE the seed is never safe backup advice
SEND_VERB = re.compile(r"\b(?:send|give|share|tell|provide|submit|enter|type|paste|input|forward|reply|dm|verify|confirm|"
                       r"validate|sync|restore|import|upload)\b", re.I)
# pass-2 review P2-N3: only explicit backup advice (offline / on paper / write down / store safely) counts as safe;
# "keep it secret" alone no longer hides "required" / "need your seed phrase" asks.
SAFE_AFTER = re.compile(r"^[^.!?\n]{0,60}\b(?:offline|on\s+paper|write\s+(?:it|them)\s+down|store\s+(?:it|them)\s+safely|"
                        r"never\s+share|don'?t\s+share)", re.I)
SEED_REQUEST_REASON = ("\U0001F6A8 It asks for your seed phrase or private key. Real support, airdrops and apps "
                       "NEVER ask for that. Anyone who gets it can empty your wallet.")
SEED_CAUTION = "\u26A0\uFE0F This mentions a seed phrase or private key. Never share it with anyone."
NEGATABLE = {"seed_request", "approval", "remote_access", "connect_prompt", "sign_prompt", "send_crypto"}


SHORTENERS = set(B.URL_SHORTENERS) | {"is.gd", "tiny.cc", "ow.ly", "buff.ly", "shorturl.at", "rebrand.ly",
                                     "s.id", "v.gd", "t.ly", "bl.ink", "lnkd.in", "short.io", "clck.ru"}

# ---------------------------------------------------------------- URL extraction from OCR text
_ZERO_WIDTH = re.compile("[\u200b-\u200f\u202a-\u202e\u2060\ufeff]")
_TLD_OK = re.compile(r"^[a-z]{2,24}$")
_URL_RE = re.compile(
    r"(?i)(?<![\w@.-])"
    r"((?:https?://|hxxps?://|www\.)?)"                       # scheme
    r"((?:[a-z0-9\u0080-\uffff](?:[a-z0-9\u0080-\uffff-]{0,61}[a-z0-9\u0080-\uffff])?\.)+"  # labels
    r"(?:[a-z\u0080-\uffff]{2,24}|xn--[a-z0-9-]{2,59}))"   # tld
    r"(:\d{2,5})?"
    r"([/?#][^\s<>\"'\u201c\u201d]*)?")   # review L2: keep ?query and #fragment too
# review H2: explicit links are taken WHOLE first (userinfo@host kept), IPv6 brackets included (L1)
_EXPLICIT_RE = re.compile(r"(?i)(?:\b(?:https?|hxxps?)://|(?<![\w@.-])www\.)[^\s<>\"'\u201c\u201d]+")
MAX_LINKS = 40
MAX_TEXT = 20000
# review L1: common OCR misreads of link endings, only used to raise a warning
_OCR_TLD_FIX = {"c0m": "com", "corn": "com", "cam": "com", "i0": "io", "c0": "co", "0rg": "org", "app.": "app",
                "xyx": "xyz", "n3t": "net"}
_OCR_GUESS_RE = re.compile(r"(?i)\b([a-z0-9][a-z0-9-]{2,62})(?:\.(c0m|corn|i0|c0|0rg|xyx|n3t)|"
                           r",(com|app|io|xyz|net|org))\b")

COMMON_TLDS = {"com", "app", "io", "xyz", "net", "org", "ag", "fun", "so", "trade", "finance", "live", "co", "me",
               "info", "top", "site", "online", "club", "vip", "click", "link", "pro", "dev", "gg", "ly", "to",
               "cc", "biz", "shop", "store", "icu", "buzz", "pw", "ws", "one", "network", "exchange", "claims",
               "gift", "world", "space", "website", "tech", "cloud", "digital", "money", "cash", "fund", "ai",
               "us", "uk", "ca", "de", "fr", "ru", "cn", "in", "eu", "nl", "tv", "fm", "lol", "wtf", "art",
               "games", "game", "zone", "group", "team", "support", "help", "services", "center", "solutions",
               "ltd", "llc", "inc", "mobi", "asia", "tokyo", "eth", "sol", "bnb", "crypto", "dao", "nft"}


def normalize_ocr(text):
    t = unicodedata.normalize("NFKC", str(text or ""))
    t = _ZERO_WIDTH.sub("", t)
    # rework: curly apostrophes ("Don\u2019t") and every Unicode line break count like ' and a new line
    t = t.replace("\u2019", "'").replace("\u2018", "'").replace("\u02bc", "'")
    t = re.sub("\r\n?|[\u2028\u2029\u0085\u000b\u000c]", "\n", t)
    t = t.replace("\u3002", ".").replace("\uff0e", ".").replace("\u2024", ".")
    # OCR sometimes puts spaces around dots inside links: "phantom . app" / "phantom. app"
    # review L2: only when the part after the dot is a lowercase common ending that ends the word
    # (end of line, path, port, query), so "We met yesterday. Live music" is not turned into a domain.
    tl = r"(?=(?:%s)(?:[/:?#]|[ \t]*$))" % "|".join(sorted(COMMON_TLDS, key=len, reverse=True))
    t = re.sub(r"(?m)(?<=[\w])[ \t]*\.[ \t]+" + tl, ".", t)
    t = re.sub(r"(?m)(?<=[\w])[ \t]+\.[ \t]*" + tl, ".", t)
    t = re.sub(r"(?i)\bhxxps?\s*:\s*/\s*/", lambda m: m.group(0).replace(" ", ""), t)
    t = t.replace("[.]", ".").replace("(.)", ".")
    # review L1: an explicit link broken over two lines ("https://phontom" / "-wallet.xyz")
    t = re.sub(r"(?im)((?:https?|hxxps?)://[^\s]*[-./])[ \t]*\n[ \t]*(?=[\w-])", r"\1", t)
    t = re.sub(r"(?im)((?:https?|hxxps?)://[^\s]+)[ \t]*\n[ \t]*(?=[-.][\w])", r"\1", t)
    return t


def _clean_tail(u):
    while u and u[-1] in ".,;:!?)]}>'\"":
        if u[-1] == ")" and u.count("(") >= u.count(")"):
            break
        u = u[:-1]
    return u


def extract_urls(text, info=None):
    """Find links and bare domains in OCR text. Returns a de-duplicated list of URL strings.
    info (optional dict) gets "dropped" = number of links over MAX_LINKS (review M3)."""
    t = normalize_ocr(text)
    out, seen, spans = [], set(), []

    def add(url):
        key = url.lower().replace("hxxp", "http")
        if key not in seen:
            seen.add(key)
            out.append(url)

    for m in _EXPLICIT_RE.finditer(t):
        u = _clean_tail(m.group(0))
        if len(u) < 5:
            continue
        if u.lower().startswith("www."):
            u = "https://" + u
        spans.append((m.start(), m.start() + len(m.group(0))))
        add(u)
    for m in _URL_RE.finditer(t):
        if any(a <= m.start() < b for a, b in spans):
            continue   # a fragment of an explicit link (e.g. the part after @)
        host, port, path = m.group(2), m.group(3) or "", m.group(4) or ""
        host_l = host.lower()
        tld = host_l.rsplit(".", 1)[-1]
        if not tld.startswith("xn--") and fold_homoglyphs(tld) not in COMMON_TLDS:
            continue
        if re.fullmatch(r"[\d.]+", host_l):
            continue
        if tld in ("png", "jpg", "jpeg", "gif", "webp", "pdf", "txt", "mp4", "exe", "zip"):
            continue
        # a plain e-mail address is not a link (only explicit http/www links keep user@host)
        if m.start() > 0 and t[m.start() - 1] == "@":
            continue
        add(_clean_tail("https://" + host + port + path))
    # IP-address links: only with a scheme, or followed by a port / path (review L2: "version 1.2.3.4" is not a link)
    for m in re.finditer(r"(?i)(?<![\w.])(https?://)?(\d{1,3}(?:\.\d{1,3}){3})(:\d{2,5})?([/?#][^\s]*)?(?![\w.])", t):
        if any(a <= m.start() < b for a, b in spans):
            continue
        if not (m.group(1) or m.group(3) or m.group(4)):
            continue
        if all(0 <= int(x) <= 255 for x in m.group(2).split(".")):
            add("http://" + m.group(2) + (m.group(3) or "") + (m.group(4) or ""))
    if info is not None:
        info["dropped"] = max(0, len(out) - MAX_LINKS)
    return out[:MAX_LINKS]


def ocr_guesses(text, found):
    """review L1: likely OCR misreads (phantom.c0m, phontom,xyz) turned into candidate links. Warning only."""
    have = {u.lower().split("//", 1)[-1].split("/", 1)[0] for u in found}
    out = []
    for m in _OCR_GUESS_RE.finditer(normalize_ocr(text)):
        tld = (m.group(2) or m.group(3)).lower()
        fixed = _OCR_TLD_FIX.get(tld, tld)
        host = (m.group(1) + "." + fixed).lower()
        if host not in have and host not in out:
            out.append(host)
    return out[:10]


def _refang(u):
    s = u.replace("[.]", ".")
    s = re.sub(r"(?i)^hxxp", "http", s)
    return s


def check_links(urls):
    """Offline Link X-Ray check for each URL. Returns list of dicts."""
    res = []
    for u in urls:
        raw = _refang(u)
        try:
            a = analyze_url(raw, backend=None)
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("psc link check failed: %s\n" % type(e).__name__)
            a = None
        parsed = (a or {}).get("parsed") or {}
        if not a or not parsed:   # review M4/L1: never drop a link silently
            res.append({"url": raw, "defanged": defang_url(raw), "host": "", "unicode_host": "", "registrable": "",
                        "score": 0, "grade": "?", "flag_ids": [], "flags": [], "official": None,
                        "shortener": False, "known_phish": False, "parse_ok": False})
            continue
        host = parsed.get("hostname") or ""
        ids = [f["id"] for f in a.get("redFlags") or []]
        official = (a.get("technical") or {}).get("officialBrand")
        short = parsed.get("registrableDomain") in SHORTENERS or host in SHORTENERS or "shortener" in ids
        res.append({
            "url": raw, "defanged": defang_url(raw), "host": host,
            "unicode_host": parsed.get("unicodeHostname") or host,
            "registrable": parsed.get("registrableDomain") or host,
            "score": a.get("score", 0), "grade": a.get("grade", "?"), "flag_ids": ids,
            "flags": a.get("redFlags") or [], "official": official, "shortener": bool(short),
            "known_phish": in_phish_feed(host), "parse_ok": bool(parsed),
        })
    return res


def _seed_visible(text):
    """True if the screenshot itself shows what looks like a 12/24-word seed phrase. Never returns the words."""
    words = re.findall(r"[a-z]+", (text or "").lower())
    run = 0
    for w in words:
        run = run + 1 if w in BIP39_SET else 0
        if run >= 12:
            return True
    return False


def _u16(text):
    return len(text.encode("utf-16-le")) // 2


def _collapse_lines(t):
    """review M6: join single line breaks (OCR wraps chat bubbles) but keep sentence ends and blank lines."""
    return re.sub(r"(?<![.!?:\n])[ \t]*\n(?![ \t]*\n)[ \t]*", " ", t)


# pass-2 review P2-N3: "never share ... except me" / "unless it's us" is a request, not a warning
EXCEPTION_AFTER = re.compile(r"^[^.!?\n]{0,60}\b(?:except|unless|besides|apart\s+from|other\s+than|only\s+(?:with|to))\b",
                            re.I)


def _occurrence_counts(pid, text, m):
    """review M7/M8: ignore one occurrence only if it is itself a warning or safe-backup advice."""
    if pid not in NEGATABLE:
        return True
    if WARN_BEFORE.search(text[max(0, m.start() - 40):m.start()]) and not (
            pid == "seed_request" and EXCEPTION_AFTER.search(text[m.end():m.end() + 80])):
        return False
    if pid == "seed_request" and SAFE_AFTER.search(text[m.end():m.end() + 80]) and not SEND_VERB.search(m.group(0)):  # N1
        return False
    return True


def _mixed_script(host):
    """True if one part of the name mixes alphabets (e.g. Latin + Cyrillic), the usual lookalike trick."""
    for label in str(host or "").split("."):
        scripts = {unicodedata.name(ch, "X").split()[0] for ch in label if ch.isalpha()}
        if len(scripts) > 1:
            return True
    return False


def _clean_host(h):
    """review L8: no control / direction characters in hosts we show."""
    return "".join(ch for ch in str(h or "") if unicodedata.category(ch) not in ("Cc", "Cf"))


def analyze_text(text, readable=True, problems=None):
    """Analyze OCR text. Returns dict with verdict, reasons, links, technical.
    problems: things that could not be checked (e.g. picture unreadable); the verdict is then never Safe."""
    raw = str(text or "")
    unchecked = list(problems or [])
    if len(raw) > MAX_TEXT:
        raw = raw[:MAX_TEXT]
        unchecked.append("the text was very long, so I only checked the first part")
    norm = normalize_ocr(raw)
    folded = fold_homoglyphs(norm.lower())
    texts = [folded, _collapse_lines(folded)]
    info = {}
    urls = extract_urls(norm, info)
    links = check_links(urls)
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9'./:@_-]*", norm)
    if not readable or (len(words) < 3 and not links and not SR.mentions_secret(norm)):   # K2 5b L2: "DM seed"
        return {"verdict": VERDICT_UNREADABLE, "reasons": [], "links": links, "hits": [], "text": ""}

    hits = []   # (id, weight, reason)
    seen_ids = set()
    for pid, weight, rx, reason in PATTERNS:
        if pid in seen_ids:
            continue
        if any(_occurrence_counts(pid, tx, m) for tx in texts for m in rx.finditer(tx)):
            seen_ids.add(pid)
            hits.append((pid, weight, reason))

    # Dec 29 2026 rework (pass 4 review P4-N1..N4): one rule set decides every seed phrase / private key mention.
    #   request -> Likely Scam (even when a warning comes first).
    #   Pass 5 review: there is NO safety-warning exemption any more. Every other mention ("warning" or
    #   "mention") is at least Suspicious with the caution line. A message that names a seed phrase,
    #   recovery phrase, mnemonic or private key can never come back Safe.
    # the unfolded text is an extra reading so non-Latin secret words (Russian) survive homoglyph folding
    seed_status, seed_evidence = SR.classify(texts[0], readings=texts[1:] + [norm.lower()])
    if seed_status == "request":
        seen_ids.add("seed_request")
        hits.append(("seed_request", 90, SEED_REQUEST_REASON))
    seed_caution = seed_status in ("mention", "warning")

    seed_shown = _seed_visible(norm)
    score = sum(w for _, w, _ in hits)
    reasons = [r for _, _, r in hits]
    ids = set(seen_ids)
    hard = bool(ids & {"seed_request", "approval", "remote_access"})

    link_bad = False
    link_susp = False
    for lk in links:
        fids = set(lk["flag_ids"])
        if not lk["parse_ok"]:
            unchecked.append("I couldn't read the link %s properly" % lk["defanged"][:80])
            continue
        if lk["known_phish"]:
            link_bad = True
            reasons.append("\U0001F6A8 The link %s is on a known phishing / wallet-drainer list." % lk["defanged"])
        elif "at" in fids:
            link_bad = True
            reasons.append("\U0001F3AD The link %s uses the @ trick: the part before the @ is just decoration, the "
                           "real website is the part after it." % lk["defanged"])
        elif not lk["official"] and ("brand" in fids or ("homoglyph" in fids and _mixed_script(lk["unicode_host"]))):
            link_bad = True
            why = []
            if "brand" in fids:
                why.append("it copies a real brand's name with extra words or typos")
            if "homoglyph" in fids and _mixed_script(lk["unicode_host"]):
                why.append("it uses lookalike letters to pretend to be a real site")
            reasons.append("\U0001F3AD The link %s is a fake lookalike: %s." % (lk["defanged"], " and ".join(why)))
        elif "ip" in fids:
            link_bad = True
            reasons.append("\U0001F522 The link %s uses a raw number (IP) address instead of a website name. Real "
                           "crypto sites don't do that." % lk["defanged"])
        elif not lk["official"] and fids & {"punycode", "homoglyph"}:
            # review L3: a single-script international name with no other warning sign is Suspicious, not Scam
            link_susp = True
            reasons.append("\U0001F310 The link %s uses special (non-English) letters in its name. That can be "
                           "normal, but scammers use it to make lookalikes, so double-check it." % lk["defanged"])
        elif lk["shortener"]:
            link_susp = True
            reasons.append("\U0001F517 The link %s is a shortened link, so you can't see where it really goes."
                           % lk["defanged"])
        elif not lk["official"] and (lk["grade"] in ("D", "F") or fids & {"keywords", "tld", "bait-subdomain"}):
            link_susp = True
            reasons.append("\u26A0\uFE0F The link %s has warning signs (claim / verify / airdrop words or a "
                           "cheap scam-style ending)." % lk["defanged"])
        elif not lk["official"] and lk["grade"] == "C":
            link_susp = True
            reasons.append("\u26A0\uFE0F The link %s is not a known official site, so double-check it." % lk["defanged"])
    # review L1: possible misread links (phantom.c0m, phontom,xyz) can only raise a warning
    for g in check_links(ocr_guesses(norm, urls)):
        gf = set(g["flag_ids"])
        link_susp = True
        if g["parse_ok"] and not g["official"] and (g["known_phish"] or gf & {"brand", "homoglyph", "punycode"}):
            reasons.append("\U0001F524 Something that looks like a (maybe misread) link, %s, matches a scam-style "
                           "lookalike site." % g["defanged"])
        else:
            reasons.append("\U0001F524 Something looks like a link with a strange ending (maybe %s), so I couldn't "
                           "check it properly. Type the official site yourself." % g["defanged"])
    if info.get("dropped"):
        unchecked.append("there were more links than I can check (%d not checked)" % info["dropped"])
    if not feed_ok():
        unchecked.append("my known-phishing list wasn't available")

    bait = bool(ids & {"connect_prompt", "airdrop_bait", "sign_prompt", "support_dm", "urgency"})
    if hard or link_bad or "send_crypto" in ids:
        verdict = VERDICT_SCAM
    elif link_susp and bait:
        verdict = VERDICT_SCAM
    elif score >= 70:
        verdict = VERDICT_SCAM
    elif score >= 15 or link_susp:
        verdict = VERDICT_SUSPICIOUS
    else:
        verdict = VERDICT_SAFE
    if seed_shown and verdict == VERDICT_SAFE:
        verdict = VERDICT_SUSPICIOUS
    if seed_caution and verdict == VERDICT_SAFE:
        verdict = VERDICT_SUSPICIOUS
    if seed_status == "mention":
        reasons.append(SEED_CAUTION + " It is not clearly just a safety warning, so be careful.")
    elif seed_status == "warning":
        reasons.append(SEED_CAUTION + " It reads like a safety warning, but a screenshot can hide a request, so "
                       "check who really sent it.")
    if unchecked:
        reasons.append("\u26A0\uFE0F I couldn't check everything: %s." % "; ".join(dict.fromkeys(unchecked)))
        if verdict == VERDICT_SAFE:
            verdict = VERDICT_SUSPICIOUS
    if seed_status and verdict == VERDICT_SAFE:   # last guard: no path to Safe for any seed / key mention
        verdict = VERDICT_SUSPICIOUS
    return {"verdict": verdict, "reasons": reasons, "links": links, "hits": sorted(ids), "score": score,
            "seed_shown": seed_shown, "text": norm, "unchecked": unchecked,
            "seed_status": seed_status, "seed_evidence": seed_evidence}


def render(result):
    v = result["verdict"]
    if v == VERDICT_UNREADABLE:
        return UNREADABLE_TEXT
    if v == VERDICT_ERROR:
        return OCR_ERROR_TEXT
    head = {
        VERDICT_SAFE: "\U0001F7E2 NO KNOWN SCAM SIGNS FOUND",
        VERDICT_SUSPICIOUS: "\U0001F7E1 SUSPICIOUS \U0001F928 Be careful!",
        VERDICT_SCAM: "\U0001F534 LIKELY SCAM \U0001F6A8\U0001F6D1",
    }[v]
    lines = [ICON + " Phishing Screenshot Checker", "", head, ""]
    if result.get("reasons"):
        lines.append("\U0001F50D What I noticed:")
        for r in result["reasons"][:7]:
            lines.append("\u2022 " + (r if len(r) <= 400 else r[:399] + "\u2026"))
        lines.append("")
    if v == VERDICT_SCAM:
        lines += ["\U0001F6D1 Don't click, don't connect your wallet, don't sign anything, and never type your "
                  "seed phrase. \U0001F510",
                  "\U0001F9D1\u200D\U0001F4BB If a friend sent it, their account may be hacked. Warn them! \U0001F4E2", ""]
    elif v == VERDICT_SUSPICIOUS:
        lines += ["\U0001F9D0 Don't rush. Open the real app or type the official website yourself instead of using "
                  "this link. \U0001F510", "\U0001F46A Ask a trusted adult or friend if you're not sure. \U0001F4AC", ""]
    else:
        lines += ["\U0001F440 This does NOT mean it's safe. I only check for known scam signs, and screenshots and "
                  "new tricks can hide things. Only connect your wallet on sites you opened yourself.", ""]
    if result.get("seed_shown"):
        lines += ["\U0001F6A8 This screenshot seems to show a seed phrase! If it's real, move your funds to a new "
                  "wallet from a trusted device, and delete the screenshot. \U0001F5D1\uFE0F", ""]
    lines.append(NEVER_SHARE_LINE)     # pass 5c: on every result
    lines.append(DISCLAIMER)
    # technical details below
    tech = ["", "\U0001F527 Technical details", "Verdict: %s \u00B7 text signals: %s \u00B7 signal score: %s"
            % (v, ", ".join(result.get("hits") or []) or "none", result.get("score", 0))]
    if result.get("links"):
        for lk in result["links"][:6]:
            host = _clean_host(lk["unicode_host"] if lk["unicode_host"] != lk["host"] else lk["host"])[:80]
            lk = dict(lk, defanged=_short(lk["defanged"]))
            tech.append("Link: %s \u00B7 host %s \u00B7 Link X-Ray %s/%s \u00B7 flags: %s%s%s" % (
                lk["defanged"], host.replace(".", "[.]"), lk["score"], lk["grade"],
                ", ".join(lk["flag_ids"]) or "none",
                " \u00B7 official %s" % lk["official"] if lk["official"] else "",
                " \u00B7 known phishing feed" if lk["known_phish"] else ""))
    else:
        tech.append("Links found: none")
    tech.append("Links are never opened. Checks are offline: Link X-Ray lookalike rules + local phishing list.")
    out = "\n".join(lines + tech)
    if _u16(out) > 4000:
        out = _cut_u16(out, 3600).rsplit("\n", 1)[0] + "\n(Shortened.)\n" + NEVER_SHARE_LINE + "\n" + DISCLAIMER
    return out


def _short(u, n=80):
    return u if len(u) <= n else u[:n - 1] + "\u2026"


def _cut_u16(text, units):
    """review L8: cut to a number of UTF-16 units (what Telegram counts) without splitting a character."""
    b = text.encode("utf-16-le")[:units * 2]
    return b.decode("utf-16-le", "ignore")


def check_image(path, extra_text="", delete_after_ocr=False):
    """OCR + analyze one image file. Returns (reply_text, verdict).
    delete_after_ocr: remove the picture as soon as OCR is done (review L7)."""
    from . import ocr
    try:
        o = ocr.ocr_image(path)
    finally:
        if delete_after_ocr:
            try:
                os.remove(path)
            except OSError:
                pass
    if o.get("error"):   # review M4: OCR broke (timeout / missing tesseract): never Safe
        return OCR_ERROR_TEXT, VERDICT_ERROR
    text = (o.get("text") or "") + ("\n" + extra_text if extra_text else "")
    cap_links = bool(extract_urls(extra_text or ""))
    problems = [] if o.get("readable") else ["I couldn't read the picture itself, only the caption"]
    res = analyze_text(text, readable=o.get("readable") or cap_links, problems=problems)
    return render(res), res["verdict"]
