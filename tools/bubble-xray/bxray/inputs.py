"""Telegram input handling for /bubblexray.

Accepts a mint, a Solscan / explorer token link, a DexScreener Solana link (token mint or pair address; a pair
address is resolved to its token later), or a demo. Secrets are checked on the FULL text first."""
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from . import secret_guard
from .mint import extract_mint, is_likely_mint
from .web_guard import detect_secret

LINK_HOSTS = {
    "solscan.io": "solscan", "www.solscan.io": "solscan",
    "explorer.solana.com": "explorer", "www.explorer.solana.com": "explorer",
    "solana.fm": "explorer", "www.solana.fm": "explorer",
    "solanabeach.io": "explorer", "www.solanabeach.io": "explorer",
    "dexscreener.com": "dexscreener", "www.dexscreener.com": "dexscreener",
    "app.bubblemaps.io": "bubblemaps", "bubblemaps.io": "bubblemaps", "www.bubblemaps.io": "bubblemaps",
}
_HOST_ALT = "|".join(re.escape(h) for h in sorted(LINK_HOSTS, key=len, reverse=True))
_LINK_RE = re.compile(r"(?i)(?:https?://)?(?:" + _HOST_ALT + r")/[^\s<>\"']+")
_B58_PART = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")

DEMO_ALIASES = {
    "bundle": "bundle", "bundled": "bundle", "bundled cluster": "bundle", "cluster": "bundle",
    "simulated": "bundle", "simulated bundled cluster": "bundle", "offline": "bundle", "sample": "bundle",
    "jup": "jup", "jupiter": "jup", "live jup": "jup", "live-jup": "jup",
    "usdc": "usdc", "live usdc": "usdc", "live-usdc": "usdc",
}


def is_secret(text):
    raw = str(text or "")
    try:
        if detect_secret(raw):
            return True
        if secret_guard.detect(raw):
            return True
        if re.search(r"[/?:#&=]", raw):
            for part in re.split(r"[/?:#&=+,]+", raw):
                part = part.strip()
                if part and len(part) >= 51 and (detect_secret(part) or secret_guard.detect(part)):
                    return True
        return False
    except Exception:
        return len(raw.split()) >= 12 or len(raw.strip()) >= 64


def find_link(text):
    m = _LINK_RE.search(text)
    if not m:
        return None
    raw = m.group(0).rstrip(".,;:!?)")
    if not re.match(r"(?i)^https?://", raw):
        raw = "https://" + raw
    try:
        url = urlsplit(raw)
    except ValueError:
        return None
    host = (url.hostname or "").lower()
    if host not in LINK_HOSTS:
        return None
    parts = [unquote(p).strip() for p in url.path.split("/") if p]
    query = url.query or ""
    return {"kind": LINK_HOSTS[host], "path": parts, "query": query, "url": raw}


def address_from_link(link):
    """Return (address, is_dexscreener, error)."""
    parts = link["path"]
    dex = link["kind"] == "dexscreener"
    if dex and parts and parts[0].lower() != "solana":
        return None, True, "not-solana"
    if link["kind"] == "bubblemaps":
        # app.bubblemaps.io/sol/token/<mint>
        if len(parts) >= 2 and parts[0].lower() not in ("sol", "solana"):
            return None, False, "not-solana"
    for p in parts:
        if _B58_PART.match(p):
            return p, dex, None
    return None, dex, "no-address"


def parse_input(rest):
    """kinds: empty | secret | demo_list | demo | demo_unknown | link | mint | bad_link | invalid | too_long"""
    raw = unicodedata.normalize("NFKC", str(rest or "")).replace("\u00a0", " ")
    text = raw.strip()
    if not text:
        return {"kind": "empty"}
    if is_secret(raw):
        return {"kind": "secret"}
    low = re.sub(r"\s+", " ", text.lower())
    if low in ("demo", "demos", "demo list", "samples"):
        return {"kind": "demo_list"}
    if low == "demo" or re.match(r"^demo[\s:\-=]", low):
        word = low[4:].strip(" :-=")
        if word in ("", "list"):
            return {"kind": "demo_list"}
        if word in DEMO_ALIASES:
            return {"kind": "demo", "demo": DEMO_ALIASES[word]}
        return {"kind": "demo_unknown"}
    link = find_link(text)
    if link:
        addr, dex, err = address_from_link(link)
        if err:
            return {"kind": "bad_link", "reason": err}
        if is_secret(addr):
            return {"kind": "secret"}
        return {"kind": "link", "address": addr, "dexscreener": dex}
    if len(text) > 200:
        return {"kind": "too_long"}
    if is_likely_mint(text):
        return {"kind": "mint", "mint": text}
    m = extract_mint(text)
    if m and len(text.split()) <= 3:
        return {"kind": "mint", "mint": m}
    return {"kind": "invalid"}
