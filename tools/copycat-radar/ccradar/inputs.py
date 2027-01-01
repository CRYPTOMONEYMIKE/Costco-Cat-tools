"""Telegram input handling for /copycat.

Accepts a ticker, a mint, a Solscan / explorer token link, or a DexScreener Solana link (token mint or pair
address; a pair address is resolved to its token later). Secrets are checked on the FULL text first."""
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from .classify import BASE58_MINT
from .jsutil import js_trim
from .secret_guard import detect
from .secrets import looks_like_secret_paste

LINK_HOSTS = {
    "solscan.io": "solscan", "www.solscan.io": "solscan",
    "explorer.solana.com": "explorer", "www.explorer.solana.com": "explorer",
    "solana.fm": "explorer", "www.solana.fm": "explorer",
    "solanabeach.io": "explorer", "www.solanabeach.io": "explorer",
    "dexscreener.com": "dexscreener", "www.dexscreener.com": "dexscreener",
}
_HOST_ALT = "|".join(re.escape(h) for h in sorted(LINK_HOSTS, key=len, reverse=True))
_LINK_RE = re.compile(r"(?i)(?:https?://)?(?:" + _HOST_ALT + r")/[^\s<>\"']+")
_B58_PART = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")

DEMO_ALIASES = {
    "bonk": "bonk", "live": "bonk", "clones": "bonk", "ticker": "bonk", "live ticker clone scan": "bonk",
    "serial": "serial", "rugger": "serial", "serial-rugger": "serial", "serial rugger": "serial",
    "fakecat": "serial", "$fakecat": "serial", "serial-rugger chain": "serial",
    "usdc": "usdc", "clean": "usdc", "original": "usdc", "clean original": "usdc",
}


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
    return {"kind": LINK_HOSTS[host], "path": [unquote(p).strip() for p in url.path.split("/") if p], "url": raw}


def address_from_link(link):
    """Return (address, is_dexscreener) or (None, ...) when the link has no Solana address."""
    parts = link["path"]
    dex = link["kind"] == "dexscreener"
    if dex and parts and parts[0].lower() != "solana":
        return None, True, "not-solana"
    for p in parts:
        if _B58_PART.match(p):
            return p, dex, None
    return None, dex, "no-address"


def parse_input(rest):
    """Classify the text after the command.
    kinds: empty | secret | demo_list | demo | link | query | bad_link"""
    raw = unicodedata.normalize("NFKC", str(rest or "")).replace("\u00a0", " ")
    text = raw.strip()
    if not text:
        return {"kind": "empty"}
    if detect(raw) or looks_like_secret_paste(raw):
        return {"kind": "secret"}
    # Secrets hidden inside a link path or query (e.g. solscan.io/token/<private key>).
    if re.search(r"[/?:#&=]", raw):
        for part in re.split(r"[/?:#&=+,]+", raw):
            part = part.strip()
            if part and len(part) >= 51 and (detect(part) or looks_like_secret_paste(part)):
                return {"kind": "secret"}
    low = re.sub(r"\s+", " ", text.lower())
    if low in ("demo", "demos", "demo list"):
        return {"kind": "demo_list"}
    if low.startswith("demo"):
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
        if detect(addr) or looks_like_secret_paste(addr):
            return {"kind": "secret"}
        return {"kind": "link", "address": addr, "dexscreener": dex}
    if len(text) > 120:
        return {"kind": "too_long"}
    return {"kind": "query", "query": js_trim(text)}


def is_mint(value):
    return BASE58_MINT.match(value or "") is not None
