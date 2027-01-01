"""Telegram input handling for /launchradar.

Accepts a mint, a Solscan / Solana Explorer / SolanaFM / Solana Beach token link, a DexScreener Solana link (token
mint or pair address; a pair address is resolved to its token later), or a demo. Secrets are checked on the FULL
text first, before anything is parsed, logged or fetched."""
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from . import secret_guard
from .base58 import CA_REGEX, is_valid_solana_ca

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
_MINT_IN_TEXT = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![1-9A-HJ-NP-Za-km-z])")

DEMO_ALIASES = {
    "healthy": "healthy", "harbor": "healthy", "established": "healthy", "healthy established pool": "healthy",
    "low": "healthy", "low risk": "healthy", "good": "healthy",
    "thin": "thin", "pond": "thin", "fresh": "thin", "thin liquidity": "thin", "thin-liquidity": "thin",
    "thin-liquidity fresh launch": "thin", "caution": "thin",
    "high": "high", "high risk": "high", "high-risk": "high", "washl": "high", "wash": "high", "rug": "high",
    "high-risk wash/rug pattern": "high", "wash/rug": "high",
}


def _link_false_positive(raw):
    """The web STOP guard treats any text of exactly 12 or 24 alphabetic words as a seed phrase. A link such as
    https://explorer.solana.com/address/<mint> can split into exactly 12 words (digits inside the mint split it),
    so a recognized Solana link is re-checked with the link removed. Only a link whose address is a valid public
    32-byte address, with no secret anywhere else in the message, is cleared. Real secrets stay refused."""
    text = unicodedata.normalize("NFKC", str(raw or "")).replace(" ", " ")
    link = find_link(text)
    if not link:
        return False
    addr, _dex, err = address_from_link(link)
    if err or not addr or not is_valid_solana_ca(addr):
        return False
    if secret_guard.is_secret(addr):
        return False
    rest = text.replace(link["url"], " ")
    bare = re.sub(r"(?i)^https?://", "", link["url"])
    rest = rest.replace(bare, " ")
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
    return {"kind": LINK_HOSTS[host], "path": parts, "url": raw}


def address_from_link(link):
    """Return (address, is_dexscreener, error)."""
    parts = link["path"]
    dex = link["kind"] == "dexscreener"
    if dex and parts and parts[0].lower() != "solana":
        return None, True, "not-solana"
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
    if CA_REGEX.match(text):
        return {"kind": "mint", "mint": text}
    found = [m for m in _MINT_IN_TEXT.findall(text)]
    if found and len(text.split()) <= 3:
        found.sort(key=len, reverse=True)
        return {"kind": "mint", "mint": found[0]}
    return {"kind": "invalid"}


def is_mint(value):
    return is_valid_solana_ca(value)
