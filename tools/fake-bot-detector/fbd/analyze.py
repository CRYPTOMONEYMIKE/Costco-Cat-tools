#!/usr/bin/env python3
"""Fake AI Trading-Bot Detector: analyze a pitch, URL, GitHub repo, handle, or pasted script.

Module API:
    from fbd.analyze import check
    result = check("guaranteed 10% daily, DM me")          # dict
    result = check("https://example.com/bot", fetch=True)  # fetches safely (SSRF-protected)

No paid APIs. Nothing secret is stored: the optional SQLite log keeps only a hash, the input kind, the score and flag ids.
"""
import hashlib
import html
import json
import os
import re
import sqlite3
import time
from urllib.parse import urlsplit

from . import fetch as F
from .rules import find_text_flags

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB = os.environ.get("FAKE_BOT_DETECTOR_DB") or os.path.join(os.path.dirname(HERE), "data", "checks.db")
MAX_INPUT = 60_000

URL_RE = re.compile(r"(?i)\bhttps?://[^\s<>\"'\])]+")
BARE_DOMAIN_RE = re.compile(r"(?i)^(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,24}(?:/\S*)?$")
HANDLE_RE = re.compile(r"^@?[A-Za-z0-9_]{3,32}$")
GITHUB_RE = re.compile(r"(?i)^(?:www\.)?github\.com/([A-Za-z0-9_.-]+)(?:/([A-Za-z0-9_.-]+))?")
TG_RE = re.compile(r"(?i)^(?:t\.me|telegram\.me)/(?:s/)?([A-Za-z0-9_]{3,32})")
X_RE = re.compile(r"(?i)^(?:www\.)?(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})/?$")

SUSPICIOUS_TLDS = {"zip", "mov", "top", "xyz", "click", "country", "gq", "tk", "ml", "cf", "ga", "work", "rest",
                   "icu", "buzz", "cam", "monster", "quest", "cfd", "sbs", "lol"}
BOT_WORDS = re.compile(r"(?i)(bot|ai|trad|mev|sniper|arbitrage|profit|signal)")
KNOWN_BOTS = {
    "bananagun": {"bananagun.io"}, "maestro": {"maestrobots.com"}, "unibot": {"unibot.app"},
    "trojan": {"trojanonsolana.com", "t.me"}, "bonkbot": {"bonkbot.io"}, "soltradingbot": {"soltradingbot.com"},
    "photon": {"photon-sol.tinyastro.io"}, "bullx": {"bullx.io"}, "gmgn": {"gmgn.ai"}, "mevx": {"mevx.io"},
}
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "cutt.ly", "is.gd", "shorturl.at", "rb.gy", "rebrand.ly"}

BANDS = [(75, "Critical", "\U0001F6A8"), (50, "High", "\U0001F534"), (25, "Moderate", "\U0001F7E0"), (0, "Low", "\U0001F7E2")]

CHECKLIST = [
    "Never type your seed phrase or private key anywhere. A real bot never needs them.",
    "Never turn on withdrawal permission for an exchange API key.",
    "Never pay a fee, deposit, or 'gas' to activate, unlock, or withdraw.",
    "Look up the official website yourself. Don't trust links from DMs, ads, or comments.",
    "Check how old the website and social accounts are, and whether the code is really public.",
    "Test with a brand-new empty wallet first, and only money you can afford to lose.",
    "If it promises guaranteed or daily profit, walk away.",
]


def band_for(score):
    for lo, name, icon in BANDS:
        if score >= lo:
            return name, icon
    return "Low", "\U0001F7E2"


def _flag(fid, group, severity, points, title, detail, evidence=""):
    return dict(id=fid, group=group, severity=severity, points=points, title=title, detail=detail, evidence=evidence)


def classify_input(text):
    """Return (kind, target_url or None). kind: url | github | telegram | x | handle | text."""
    t = (text or "").strip()
    if not t:
        return "empty", None
    one = len(t.split()) == 1
    cand = t if one else None
    if cand and "://" not in cand and (BARE_DOMAIN_RE.match(cand) or TG_RE.match(cand)):
        cand = "https://" + cand
    if cand and "://" in cand:
        try:
            p = urlsplit(cand)
        except ValueError:
            return "text", None
        host = (p.hostname or "").lower()
        rest = host + (p.path or "")
        if GITHUB_RE.match(rest):
            return "github", cand
        if TG_RE.match(rest):
            return "telegram", cand
        if X_RE.match(rest):
            return "x", cand
        return "url", cand
    if one and t.startswith("@") and HANDLE_RE.match(t):
        return "handle", None
    return "text", None


def _host_of(url):
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def domain_flags(url):
    flags = []
    host = _host_of(url)
    if not host:
        return flags
    labels = host.split(".")
    tld = labels[-1] if labels else ""
    try:
        import ipaddress
        ipaddress.ip_address(host)
        flags.append(_flag("ip_link", "source", "high", 20, "Link uses a bare number address instead of a website name",
                           "The link points straight to an IP address. Scam pages often skip a real domain name.", host))
    except ValueError:
        pass
    if tld in SUSPICIOUS_TLDS:
        flags.append(_flag("suspicious_tld", "source", "low", 6, "Website ending is often used by scam sites",
                           "The domain ends in .%s, an ending frequently used for short-lived scam sites." % tld, host))
    if "xn--" in host:
        flags.append(_flag("punycode", "source", "high", 20, "Website name uses look-alike characters",
                           "The domain uses punycode (xn--), which can hide look-alike letters from other alphabets.", host))
    if host in SHORTENERS:
        flags.append(_flag("short_link", "source", "medium", 10, "Shortened link hides where it goes",
                           "Link shorteners hide the real destination.", host))
    core = ".".join(labels[:-1]) if len(labels) > 1 else host
    flat = re.sub(r"[^a-z0-9]", "", core)
    for brand, official in KNOWN_BOTS.items():
        if brand in flat and not any(host == o or host.endswith("." + o) for o in official):
            flags.append(_flag("lookalike_brand", "source", "high", 22, "Website name copies a well-known trading bot",
                               "The domain contains '%s' but is not that bot's official site. Copycat sites steal wallets." % brand, host))
            break
    if core.count("-") >= 3 and BOT_WORDS.search(core):
        flags.append(_flag("hyphen_domain", "source", "low", 5, "Website name is stuffed with hype words",
                           "Many hyphens plus words like bot/ai/profit is common for throwaway scam domains.", host))
    if urlsplit(url).scheme == "http":
        flags.append(_flag("no_https", "source", "low", 4, "Website does not use secure https",
                           "The link uses plain http.", host))
    return flags


HTML_DROP = re.compile(r"(?is)<(script|style|noscript|svg)\b.*?</\1>")
TAG_RE = re.compile(r"(?s)<[^>]+>")
SCRIPT_RE = re.compile(r"(?is)<script\b[^>]*>(.*?)</script>")


def html_to_text(body):
    scripts = "\n".join(SCRIPT_RE.findall(body or ""))
    txt = HTML_DROP.sub(" ", body or "")
    txt = TAG_RE.sub(" ", txt)
    txt = html.unescape(txt)
    return re.sub(r"\s+", " ", txt).strip(), scripts


def page_flags(body, scripts):
    flags = []
    low = (body or "").lower()
    if re.search(r"(?i)<input[^>]+type=[\"']?password", body or "") and re.search(r"(?i)seed|mnemonic|private key|recovery phrase", body or ""):
        flags.append(_flag("seed_form", "theft", "critical", 60, "Website has a box asking for a seed phrase or private key",
                           "The page has a password-style input next to seed phrase / private key wording."))
    if re.search(r"(?i)(walletconnect|connect wallet|connect your wallet)", low) and re.search(r"(?i)(claim|verify|validate|sync|rectify)", low):
        flags.append(_flag("connect_to_claim", "theft", "high", 22, "Website asks you to connect your wallet to claim or verify",
                           "Connect-wallet plus claim/verify/sync wording is a common drainer pattern."))
    if scripts and re.search(r"(?i)\beval\s*\(|\batob\s*\(|new Function\s*\(", scripts) and len(re.findall(r"\\x[0-9a-f]{2}|\\u[0-9a-f]{4}", scripts)) > 20:
        flags.append(_flag("obfuscated_js", "theft", "high", 25, "Website runs heavily obfuscated JavaScript",
                           "Inline scripts combine eval/atob with many encoded characters."))
    return flags


def github_info(url):
    """Read public repo facts from the free GitHub API. Returns (flags, notes, readme_text)."""
    flags, notes, readme = [], [], ""
    p = urlsplit(url)
    m = GITHUB_RE.match((p.hostname or "").lower() + (p.path or ""))
    if not m or not m.group(2):
        notes.append("That GitHub link is not a repository, so only the link text was checked.")
        return flags, notes, readme
    owner, repo = m.group(1), m.group(2)
    if repo.endswith(".git"):
        repo = repo[:-4]
    res = F.safe_get("https://api.github.com/repos/%s/%s" % (owner, repo), accept="application/vnd.github+json")
    if not res["ok"]:
        if res["status"] == 404:
            flags.append(_flag("repo_missing", "source", "high", 22, "GitHub repository does not exist or is private",
                               "The GitHub API returned 404 for %s/%s. A pitch that claims open-source code but links a missing repo is a red flag." % (owner, repo)))
        else:
            notes.append("Couldn't read GitHub (%s)." % (res["note"] or "HTTP %s" % res["status"]))
        return flags, notes, readme
    try:
        info = json.loads(res["body"])
    except ValueError:
        notes.append("GitHub returned data that could not be read.")
        return flags, notes, readme
    created = info.get("created_at") or ""
    age_days = None
    try:
        age_days = (time.time() - time.mktime(time.strptime(created[:19], "%Y-%m-%dT%H:%M:%S"))) / 86400 + time.timezone / 86400
    except (ValueError, TypeError):
        pass
    if age_days is not None and age_days < 60:
        flags.append(_flag("repo_new", "source", "medium", 12, "GitHub repository is brand new",
                           "The repo was created about %d day(s) ago. Scam bot repos are often freshly made copies." % max(0, int(age_days))))
    if info.get("fork"):
        flags.append(_flag("repo_fork", "source", "low", 6, "GitHub repository is a copy (fork) of another repo",
                           "Forks are not bad by themselves, but copycat bot scams often re-upload someone else's code."))
    if (info.get("size") or 0) < 30:
        flags.append(_flag("repo_tiny", "source", "low", 5, "GitHub repository has almost no code",
                           "The repo is very small, so it may not hold a real working bot."))
    desc = " ".join(str(info.get(k) or "") for k in ("name", "description"))
    rd = F.safe_get("https://api.github.com/repos/%s/%s/readme" % (owner, repo), accept="application/vnd.github.raw")
    if rd["ok"]:
        readme = rd["body"][:MAX_INPUT]
    notes.append("GitHub repo %s/%s: created %s, stars %s, fork: %s." % (
        owner, repo, created[:10] or "unknown", info.get("stargazers_count", "?"), "yes" if info.get("fork") else "no"))
    return flags, notes, desc + "\n" + readme


def score_flags(flags):
    score = sum(f["points"] for f in flags)
    sev = {f["severity"] for f in flags}
    groups = {f["group"] for f in flags}
    if "critical" in sev:
        score = max(score, 80)
    highs = sum(1 for f in flags if f["severity"] == "high")
    if highs >= 2:
        score = max(score, 70)
    elif highs == 1:
        score = max(score, 50)
    if len(groups) >= 3:
        score += 5
    return max(0, min(100, int(round(score))))


def verdict_for(band, flags, kind):
    ids = {f["id"] for f in flags}
    if band == "Critical":
        if ids & {"seed_phrase", "private_key", "api_withdraw", "seed_form", "approval_drain", "stealer_targets"}:
            return "Danger: this looks like a wallet-stealing trap. Don't share keys, connect, or send anything."
        return "Danger: this looks like a scam bot. Don't deposit, deploy, or download anything."
    if band == "High":
        return "Very likely a scam. Stay away unless every claim below is proven independently."
    if band == "Moderate":
        return "Some warning signs. Don't send money or connect a wallet until you check it carefully."
    if kind in ("handle", "x", "telegram"):
        return "No scam wording found, but a name alone can't prove a bot is real. Check the list below."
    return "No big scam signs found in what was checked. Still follow the safety checklist."


def check(text, fetch=True, log=False, db_path=None):
    raw = (text or "").strip()
    truncated_input = len(raw) > MAX_INPUT
    raw = raw[:MAX_INPUT]
    kind, target = classify_input(raw)
    flags, notes, sources = [], [], []
    analyzed = raw
    blocked = False
    if kind == "empty":
        return {"ok": False, "error": "empty", "kind": "empty"}
    if target:
        try:
            F.check_url(target)
        except F.Blocked as e:
            blocked = True
            notes.append("Link not opened: %s." % e)
        flags += domain_flags(target)
        if fetch and not blocked:
            if kind == "github":
                gf, gn, extra = github_info(target)
                flags += gf
                notes += gn
                analyzed = raw + "\n" + extra
                sources.append("github")
            else:
                res = F.safe_get(target)
                if res["blocked"]:
                    blocked = True
                    notes.append("Link not opened: %s." % res["note"])
                elif res["ok"]:
                    page_text, scripts = html_to_text(res["body"])
                    analyzed = raw + "\n" + page_text + "\n" + scripts[:MAX_INPUT]
                    flags += page_flags(res["body"], scripts)
                    sources.append("page")
                    if res["truncated"]:
                        notes.append("The page was very long, so only the first part was checked.")
                    final = res.get("final_url") or target
                    if _host_of(final) and _host_of(final) != _host_of(target):
                        notes.append("The link redirected to a different website (%s)." % _host_of(final))
                        flags += [f for f in domain_flags(final) if f["id"] not in {x["id"] for x in flags}]
                else:
                    notes.append(res["note"] or "Couldn't read the site, so only the link itself was checked.")
                if kind in ("x", "telegram"):
                    notes.append("Social accounts can't be fully verified automatically. Check the account age and official links yourself.")
        elif not fetch and not blocked:
            notes.append("Online lookup was turned off, so only the link itself was checked.")
    elif kind == "handle":
        notes.append("Only a handle was given. Check the account age, follower history, and the official website yourself.")
    # URLs inside pasted text: check their domains too (no fetch)
    if not target:
        for u in URL_RE.findall(raw)[:5]:
            flags += [f for f in domain_flags(u) if f["id"] not in {x["id"] for x in flags}]
    seen = {f["id"] for f in flags}
    for f in find_text_flags(analyzed):
        if f["id"] not in seen:
            flags.append(f)
            seen.add(f["id"])
    # remix pattern: hidden recipient inside a solidity contract raises confidence; already separate flags
    score = score_flags(flags)
    if blocked and not flags:
        score = 0
    band, icon = band_for(score)
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    flags.sort(key=lambda f: (order.get(f["severity"], 9), -f["points"]))
    grouped = {}
    for f in flags:
        grouped.setdefault(f["severity"], []).append(f)
    result = {
        "ok": True, "kind": kind, "target": target, "score": score, "band": band, "icon": icon,
        "verdict": ("This link was not opened because it is not a public website. " + (notes[0] if notes else "")) if blocked and not flags
        else verdict_for(band, flags, kind),
        "flags": flags, "grouped": grouped, "notes": notes, "checklist": list(CHECKLIST),
        "blocked": blocked, "sources": sources, "input_truncated": truncated_input,
    }
    if log:
        try:
            log_check(result, raw, db_path)
        except (sqlite3.Error, OSError):
            result["notes"].append("Could not save this check to the local log.")
    return result


def log_check(result, raw, db_path=None):
    path = db_path or DEFAULT_DB
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path, timeout=5)
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS checks (id INTEGER PRIMARY KEY, ts REAL, input_sha256 TEXT, kind TEXT, "
                     "score INTEGER, band TEXT, flag_ids TEXT)")
        conn.execute("INSERT INTO checks (ts, input_sha256, kind, score, band, flag_ids) VALUES (?,?,?,?,?,?)",
                     (time.time(), hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest(), result["kind"],
                      result["score"], result["band"], ",".join(f["id"] for f in result["flags"])))
        conn.commit()
    finally:
        conn.close()
