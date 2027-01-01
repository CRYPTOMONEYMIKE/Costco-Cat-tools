"""Telegram input handling for /poisonradar (alias /addrcheck).

Accepts:
- one PUBLIC Solana wallet (or its Solscan / Solana Explorer / SolanaFM / Solana Beach account link): live history scan
- two addresses separated by a space, comma, newline or "vs" (Solana or EVM, raw or explorer links): before-you-paste diff
- "diff <a> <b>" / "compare <a> <b>"
- demos: demo poisoned | dust | clean | solana | evm
Secrets are checked on the FULL text first (web STOP guard + shared Telegram guard), before anything is parsed,
logged or fetched. Links are only parsed locally, never fetched."""
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from . import addresses as A
from . import secret_guard

MAX_INPUT = 1000

EXPLORER_HOSTS = ("solscan.io", "www.solscan.io", "explorer.solana.com", "www.explorer.solana.com", "solana.fm",
                  "www.solana.fm", "solanabeach.io", "www.solanabeach.io", "etherscan.io", "www.etherscan.io",
                  "basescan.org", "www.basescan.org", "arbiscan.io", "www.arbiscan.io", "bscscan.com",
                  "www.bscscan.com", "polygonscan.com", "www.polygonscan.com", "optimistic.etherscan.io")
_HOST_ALT = "|".join(re.escape(h) for h in sorted(EXPLORER_HOSTS, key=len, reverse=True))
_LINK_RE = re.compile(r"(?i)(?:https?://)?(?:" + _HOST_ALT + r")/[^\s<>\"']+")
_B58_PART = re.compile(r"\A[1-9A-HJ-NP-Za-km-z]{32,44}\Z")
_EVM_PART = re.compile(r"\A0x[0-9a-fA-F]{40}\Z")
_LONG_B58 = re.compile(r"[1-9A-HJ-NP-Za-km-z]{45,}")
_LONG_HEX = re.compile(r"(?<![0-9a-fA-F])(?:0x)?[0-9a-fA-F]{64,}")

DEMO_ALIASES = {
    "poisoned": "poisoned", "poison": "poisoned", "poisoned wallet": "poisoned", "high": "poisoned",
    "poisoned active wallet": "poisoned",
    "dust": "dust", "spam": "dust", "dust-spammed": "dust", "dust spammed": "dust", "dust-spammed wallet": "dust",
    "clean": "clean", "safe": "clean", "clean wallet": "clean",
    "solana": "solana", "sol": "solana", "solana spoof": "solana",
    "evm": "evm", "eth": "evm", "evm spoof": "evm",
}


def normalize(text):
    return unicodedata.normalize("NFKC", str(text or "")).replace("\u00a0", " ")


def _links(text):
    out = []
    for m in _LINK_RE.finditer(text):
        raw = m.group(0).rstrip(".,;:!?)")
        full = raw if re.match(r"(?i)^https?://", raw) else "https://" + raw
        try:
            url = urlsplit(full)
        except ValueError:
            continue
        parts = [unquote(p).strip() for p in url.path.split("/") if p]
        out.append({"raw": raw, "host": (url.hostname or "").lower(), "path": parts, "query": url.query})
    return out


def link_address(link):
    """Public address inside a recognized explorer link, or None."""
    for p in link["path"]:
        if _EVM_PART.match(p) and A.is_evm_address(p):
            return p
        if _B58_PART.match(p) and A.is_solana_address(p):
            return p
    return None


def _link_false_positive(raw):
    """The STOP guards can treat a link such as explorer.solana.com/address/<addr> as a seed phrase when the link
    splits into exactly 12/15/18/21/24 alphabetic words. Clear a recognized explorer link only when it holds a valid
    public address, holds no long base58/hex run (a key pasted inside a link), and nothing else in the message is a
    secret."""
    text = normalize(raw)
    links = _links(text)
    if not links:
        return False
    rest = text
    for link in links:
        addr = link_address(link)
        if not addr or secret_guard.is_secret(addr):
            return False
        if _LONG_B58.search(link["raw"]) or _LONG_HEX.search(link["raw"]):
            return False
        rest = rest.replace(link["raw"], " ")
    if rest.strip() and secret_guard.is_secret(rest):
        return False
    return True


def _two_public_addresses(raw):
    """The web STOP guard strips whitespace before its base58 private-key check, so two public Solana addresses
    pasted side by side for the before-you-paste diff can decode together as 64 bytes and look like a private key.
    Two tokens that are each a valid public address (or an explorer link holding one) are public, not a secret."""
    text = normalize(raw)
    body = re.sub(r"(?i)^\s*(?:diff|compare|check)\b[\s:\-]*", "", text)
    expanded = expand_links(body)
    if _links(expanded):
        return False
    toks = _tokens(expanded)
    if len(toks) != 2:
        return False
    for t in toks:
        t = A.normalize_address_input(t)
        if not A.is_public_address(t) or secret_guard.is_secret(t):
            return False
    return True


def is_secret(text):
    try:
        if not secret_guard.is_secret(text):
            return False
        if _two_public_addresses(text):
            return False
        return not _link_false_positive(text)
    except Exception:  # noqa: BLE001 - fail closed
        return True


def expand_links(text):
    """Replace recognized explorer links by the public address they contain (local parsing only)."""
    out = text
    for link in _links(text):
        addr = link_address(link)
        if addr:
            out = out.replace(link["raw"], " " + addr + " ")
    return out


def _tokens(text):
    t = re.sub(r"(?i)(?:^|\s)(?:vs\.?|versus|and|compared?\s+to|with)(?=\s|$)", " ", text)
    t = t.replace(",", " ").replace("|", " ").replace(";", " ")
    return [x for x in t.split() if x]


def parse_input(rest):
    """kinds: empty | secret | demo_list | demo | demo_unknown | scan | diff | invalid | too_long"""
    raw = str(rest or "")
    norm = normalize(raw)
    text = norm.strip()
    if not text:
        return {"kind": "empty"}
    if is_secret(raw) or is_secret(norm):
        return {"kind": "secret"}
    low = re.sub(r"\s+", " ", text.lower())
    if low in ("demo", "demos", "demo list", "samples"):
        return {"kind": "demo_list"}
    if re.match(r"^demo(?:[\s:\-=]|$)", low):
        word = low[4:].strip(" :-=")
        if word in ("", "list"):
            return {"kind": "demo_list"}
        if word in DEMO_ALIASES:
            return {"kind": "demo", "demo": DEMO_ALIASES[word]}
        return {"kind": "demo_unknown"}
    if len(text) > MAX_INPUT:
        return {"kind": "too_long"}
    body = text
    forced_diff = False
    m = re.match(r"(?i)^(?:diff|compare|check)\b[\s:\-]*(.*)$", body, re.S)
    if m:
        forced_diff = True
        body = m.group(1)
    expanded = expand_links(body)
    toks = _tokens(expanded)
    if len(toks) == 2:
        a, b = (A.normalize_address_input(x) for x in toks)
        if is_secret(a) or is_secret(b):
            return {"kind": "secret"}
        return {"kind": "diff", "expected": a, "pasted": b}
    if len(toks) == 1 and not forced_diff:
        a = A.normalize_address_input(toks[0])
        if is_secret(a):
            return {"kind": "secret"}
        if A.is_solana_address(a):
            return {"kind": "scan", "wallet": a}
        if A.is_evm_address(a):
            return {"kind": "invalid", "error": "That is an EVM 0x address. The history scan reads Solana wallets. "
                                                "To compare two addresses before you send, use /poisonradar <expected "
                                                "address> <pasted address>."}
        return {"kind": "invalid", "error": "That does not look like a public Solana wallet address. Paste a public "
                                            "wallet, its Solscan / explorer link, or two addresses to compare."}
    if len(toks) == 1 and forced_diff:
        return {"kind": "invalid", "error": "To compare, send two addresses: /poisonradar <expected address> "
                                            "<pasted address>."}
    if len(toks) == 0:
        return {"kind": "invalid", "error": "Paste a public Solana wallet, or two addresses to compare."}
    return {"kind": "invalid", "error": "Please send one public Solana wallet to scan, or exactly two addresses to "
                                        "compare: /poisonradar <expected address> <pasted address>."}
