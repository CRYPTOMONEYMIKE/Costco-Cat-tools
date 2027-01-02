"""Telegram input handling for /copyaudit.

Accepts a public Solana wallet, a Solscan / Solana Explorer / SolanaFM / Solana Beach account link, a demo
(educational preset), and optional window (7d, 30d, 90d, all) and copy-delay (1b, 2b, 5s, 15s) options.
Secrets are checked on the FULL text first, before anything is parsed, logged or fetched."""
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from . import secret_guard
from .base58 import is_solana_public_key

LINK_HOSTS = {
    "solscan.io": "solscan", "www.solscan.io": "solscan",
    "explorer.solana.com": "explorer", "www.explorer.solana.com": "explorer",
    "solana.fm": "explorer", "www.solana.fm": "explorer",
    "solanabeach.io": "explorer", "www.solanabeach.io": "explorer",
}
_HOST_ALT = "|".join(re.escape(h) for h in sorted(LINK_HOSTS, key=len, reverse=True))
_LINK_RE = re.compile(r"(?i)(?:https?://)?(?:" + _HOST_ALT + r")/[^\s<>\"']+")
_ANY_URL_RE = re.compile(r"(?i)(?:https?://|www\.)[^\s<>\"']+")
_B58_PART = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
_ADDR_IN_TEXT = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![1-9A-HJ-NP-Za-km-z])")

DEMO_ALIASES = {
    "trap": "exit-trap", "exit": "exit-trap", "exit trap": "exit-trap", "exit-trap": "exit-trap",
    "exit liquidity": "exit-trap", "snipe": "exit-trap", "sniper": "exit-trap", "97": "exit-trap",
    "lottery": "lottery", "lotto": "lottery", "one hit": "lottery", "one-hit": "lottery", "jackpot": "lottery",
    "dump": "transfer-dump", "transfer": "transfer-dump", "transfer dump": "transfer-dump",
    "transfer-dump": "transfer-dump", "fake": "transfer-dump", "fake pnl": "transfer-dump",
    "swing": "swing", "steady": "swing", "steady swing": "swing", "good": "swing",
}
PRESET_ADDRESSES = {
    "Trap111111111111111111111111111111111111111": "exit-trap",
    "Lotto11111111111111111111111111111111111111": "lottery",
    "Dump111111111111111111111111111111111111111": "transfer-dump",
    "Swing11111111111111111111111111111111111111": "swing",
}
WINDOWS = {"7d": "7d", "7": "7d", "30d": "30d", "30": "30d", "90d": "90d", "90": "90d", "all": "all"}
DELAYS = {"1b": "1b", "1block": "1b", "2b": "2b", "2blocks": "2b", "5s": "5s", "15s": "15s"}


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
    return {"kind": LINK_HOSTS[host], "path": parts, "url": m.group(0).rstrip(".,;:!?)")}


def address_from_link(link):
    parts = link["path"]
    if parts and parts[0].lower() in ("tx", "token"):
        # A transaction or token page is not a wallet page, but still look for an account segment.
        if parts[0].lower() == "tx":
            return None, "tx-link"
    for p in parts:
        if _B58_PART.match(p) and is_solana_public_key(p):
            return p, None
    for p in parts:
        if _B58_PART.match(p):
            return p, None
    return None, "no-address"


def _link_false_positive(raw):
    """The web STOP guard treats some 12/24-word splits as a seed phrase, and a link such as
    https://explorer.solana.com/address/<wallet> can split into word runs when digits inside the address split it.
    A recognized Solana link is re-checked with the link removed. Only a link whose address is a valid public
    32-byte address, with no secret anywhere else in the message, is cleared. Real secrets stay refused."""
    text = unicodedata.normalize("NFKC", str(raw or "")).replace("\u00a0", " ")
    link = find_link(text)
    if not link:
        return False
    addr, err = address_from_link(link)
    if err or not addr or not is_solana_public_key(addr):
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


def _options(tokens):
    window, delay, unknown = None, None, []
    for t in tokens:
        k = t.lower().strip(",;")
        if k in WINDOWS and window is None:
            window = WINDOWS[k]
        elif k in DELAYS and delay is None:
            delay = DELAYS[k]
        elif k in ("window", "delay", "copy", "wallet"):
            continue
        else:
            unknown.append(t)
    return window, delay, unknown


def parse_input(rest):
    """kinds: empty | secret | demo_list | demo | demo_unknown | link | wallet | bad_link | invalid | too_long"""
    raw = unicodedata.normalize("NFKC", str(rest or "")).replace("\u00a0", " ")
    text = raw.strip()
    if not text:
        return {"kind": "empty"}
    if is_secret(raw) or is_secret(rest):
        return {"kind": "secret"}
    low = re.sub(r"\s+", " ", text.lower())
    if low in ("demo", "demos", "demo list", "samples", "presets", "preset"):
        return {"kind": "demo_list"}
    if re.match(r"^(?:demo|preset)(?:[\s:\-=]|$)", low):
        word = re.sub(r"^(?:demo|preset)", "", low).strip(" :-=")
        toks = word.split()
        window, delay, unknown = _options(toks)
        name = " ".join(unknown)
        if name in ("", "list"):
            return {"kind": "demo_list"}
        if name in DEMO_ALIASES:
            return {"kind": "demo", "demo": DEMO_ALIASES[name], "window": window, "delay": delay}
        return {"kind": "demo_unknown"}
    link = find_link(text)
    if link:
        addr, err = address_from_link(link)
        if err:
            return {"kind": "bad_link", "reason": err}
        if is_secret(addr):
            return {"kind": "secret"}
        others = text.replace(link["url"], " ").split()
        window, delay, _unknown = _options(others)
        if addr in PRESET_ADDRESSES:
            return {"kind": "demo", "demo": PRESET_ADDRESSES[addr], "window": window, "delay": delay}
        return {"kind": "link", "address": addr, "window": window, "delay": delay}
    if _ANY_URL_RE.search(text):
        return {"kind": "bad_link", "reason": "unsupported"}
    toks = text.split()
    window, delay, unknown = _options(toks)
    cand = " ".join(unknown).strip()
    if cand in PRESET_ADDRESSES:
        return {"kind": "demo", "demo": PRESET_ADDRESSES[cand], "window": window, "delay": delay}
    if len(cand) > 200:
        return {"kind": "too_long"}
    if _B58_PART.match(cand):
        return {"kind": "wallet", "address": cand, "window": window, "delay": delay}
    found = _ADDR_IN_TEXT.findall(cand)
    if found and len(cand.split()) <= 3:
        found.sort(key=len, reverse=True)
        return {"kind": "wallet", "address": found[0], "window": window, "delay": delay}
    return {"kind": "invalid"}
