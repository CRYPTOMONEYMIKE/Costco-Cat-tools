"""Telegram input handling for /rugscore.

Accepts a mint, a RugCheck / DexScreener / Solscan / Birdeye link (the web app's link hosts), a Solana Explorer /
SolanaFM / Solana Beach token link, or a demo. Secrets are checked on the FULL text first, before anything is parsed,
logged or fetched. Links are only parsed locally, never fetched."""
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from . import secret_guard
from .base58 import is_valid_solana_mint, looks_like_wallet_secret, validate_mint_input

WEB_LINK_HOSTS = ("rugcheck.xyz", "www.rugcheck.xyz", "dexscreener.com", "www.dexscreener.com", "solscan.io",
                  "www.solscan.io", "birdeye.so", "www.birdeye.so")
EXTRA_LINK_HOSTS = {
    "explorer.solana.com": "explorer", "www.explorer.solana.com": "explorer",
    "solana.fm": "explorer", "www.solana.fm": "explorer",
    "solanabeach.io": "explorer", "www.solanabeach.io": "explorer",
}
_HOST_ALT = "|".join(re.escape(h) for h in sorted(tuple(WEB_LINK_HOSTS) + tuple(EXTRA_LINK_HOSTS), key=len,
                                                 reverse=True))
_LINK_RE = re.compile(r"(?i)(?:https?://)?(?:" + _HOST_ALT + r")/[^\s<>\"']+")
_LONG_B58 = re.compile(r"[1-9A-HJ-NP-Za-km-z]{45,}")
_B58_PART = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
_URLISH_RE = re.compile(r"(?i)(?:https?://|\b[a-z0-9.-]+\.[a-z]{2,}/)")

DEMO_ALIASES = {
    "usdc": "usdc", "safe": "usdc", "grade a": "usdc", "a": "usdc",
    "mid": "mid", "paper": "mid", "mid-risk": "mid", "mid risk": "mid", "mid-risk launch": "mid",
    "medium": "mid",
    "high": "high", "fakepump": "high", "rug": "high", "trap": "high", "high-risk": "high", "high risk": "high",
    "high-risk rug trap": "high",
}


def find_link(text):
    m = _LINK_RE.search(text)
    if not m:
        return None
    raw = m.group(0).rstrip(".,;:!?)")
    full = raw if re.match(r"(?i)^https?://", raw) else "https://" + raw
    try:
        url = urlsplit(full)
    except ValueError:
        return None
    host = (url.hostname or "").lower()
    parts = [unquote(p).strip() for p in url.path.split("/") if p]
    return {"host": host, "path": parts, "url": raw, "query": url.query}


def _explorer_address(link):
    for p in link["path"]:
        if _B58_PART.match(p) and is_valid_solana_mint(p):
            return p
    return None


def _link_false_positive(raw):
    """The web STOP guard treats any text of exactly 12/15/18/21/24 alphabetic words as a seed phrase. A link such as
    https://explorer.solana.com/address/<mint> can split into exactly that many words (digits inside the mint split
    it), so a recognized Solana link is re-checked with the link removed. Only a link holding a valid public 32-byte
    address, with no secret anywhere else in the message, is cleared. Real secrets stay refused."""
    text = unicodedata.normalize("NFKC", str(raw or "")).replace("\u00a0", " ")
    link = find_link(text)
    if not link:
        return False
    if link["host"] in EXTRA_LINK_HOSTS:
        addr = _explorer_address(link)
    else:
        v = validate_mint_input(link["url"] if re.match(r"(?i)^https?://", link["url"]) else "https://" + link["url"])
        addr = v["mint"] if v.get("ok") else None
    if not addr or not is_valid_solana_mint(addr) or secret_guard.is_secret(addr):
        return False
    # The web link parser cuts a path segment at 44 base58 chars, so a private key pasted inside a link
    # (e.g. a 51-char WIF or an 88-char key) would be truncated to something that looks like a mint.
    # Never clear a link whose path/query holds a base58 run longer than a public address.
    if _LONG_B58.search(link["url"]):
        return False
    rest = text.replace(link["url"], " ")
    if rest.strip() and secret_guard.is_secret(rest):
        return False
    return True


def is_secret(text):
    if not secret_guard.is_secret(text):
        return False
    try:
        return not _link_false_positive(text)
    except Exception:  # noqa: BLE001 - fail closed
        return True


def parse_input(rest):
    """kinds: empty | secret | demo_list | demo | demo_unknown | mint | invalid"""
    raw = unicodedata.normalize("NFKC", str(rest or "")).replace("\u00a0", " ")
    text = raw.strip()
    if not text:
        return {"kind": "empty"}
    if is_secret(raw) or is_secret(rest):
        return {"kind": "secret"}
    low = re.sub(r"\s+", " ", text.lower())
    if low in ("demo", "demos", "demo list", "samples"):
        return {"kind": "demo_list"}
    if re.match(r"^demo[\s:\-=]", low):
        word = low[4:].strip(" :-=")
        if word in ("", "list"):
            return {"kind": "demo_list"}
        if word in DEMO_ALIASES:
            return {"kind": "demo", "demo": DEMO_ALIASES[word]}
        return {"kind": "demo_unknown"}
    if len(text) > 400:
        return {"kind": "invalid", "error": "That is too long. Send one token mint or one explorer link."}
    link = find_link(text)
    if link and link["host"] in EXTRA_LINK_HOSTS:
        addr = _explorer_address(link)
        if not addr:
            return {"kind": "invalid", "error": "I couldn't find a Solana token mint in that link. Paste the mint, or "
                                                "its RugCheck / DexScreener / Solscan link."}
        if is_secret(addr):
            return {"kind": "secret"}
        return {"kind": "mint", "mint": addr}
    v = validate_mint_input(text)
    if v.get("ok"):
        if is_secret(v["mint"]) or looks_like_wallet_secret(v["mint"]):
            return {"kind": "secret"}
        return {"kind": "mint", "mint": v["mint"]}
    if _URLISH_RE.search(text) and not link:
        return {"kind": "invalid", "error": "Paste a mint address, or a RugCheck / DexScreener / Solscan / Birdeye "
                                            "link. Links are read locally and never fetched."}
    return {"kind": "invalid", "error": v.get("error") or "That does not look like a Solana mint."}
