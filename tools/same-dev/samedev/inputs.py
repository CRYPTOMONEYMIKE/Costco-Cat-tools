"""Input handling for Same-Dev Bag Check.

Accepts a token mint, a wallet, or a Solscan / Solana Explorer / SolanaFM / DexScreener / Pump.fun link.
Secrets are checked on the FULL text before anything is removed."""
import base64
import binascii
import re
import unicodedata
import urllib.parse

from .addresses import is_solana_address
from .secret_guard import is_secret

SECRET_STOP_MESSAGE = "STOP. That looks like a seed phrase or private key."  # noqa: S105  # nosec B105 - warning text

DEMO_ALIASES = {
    "serialrug": "serialrug", "serial": "serialrug", "rug": "serialrug", "rugs": "serialrug",
    "serial-rug": "serialrug", "serialrugger": "serialrug",
    "clean": "clean", "good": "clean", "ok": "clean",
    "fresh": "fresh", "new": "fresh", "first": "fresh",
    "wallet": "wallet", "bags": "wallet", "bag": "wallet",
}

_ADDR = r"([1-9A-HJ-NP-Za-km-z]{32,44})"
_EXPLORER_TOKEN_RE = re.compile(
    r"(?i)(?:https?://)?(?:www\.)?(?:solscan\.io|explorer\.solana\.com|solana\.fm|solanabeach\.io)/token/" + _ADDR)
_EXPLORER_ACCOUNT_RE = re.compile(
    r"(?i)(?:https?://)?(?:www\.)?(?:solscan\.io|explorer\.solana\.com|solana\.fm|solanabeach\.io)/account/" + _ADDR)
_PUMP_RE = re.compile(r"(?i)(?:https?://)?(?:www\.)?pump\.fun/(?:coin/|advanced/coin/)?" + _ADDR)
_DEX_RE = re.compile(r"(?i)(?:https?://)?(?:www\.)?dexscreener\.com/solana/" + _ADDR)
_BIRDEYE_RE = re.compile(r"(?i)(?:https?://)?(?:www\.)?birdeye\.so/token/" + _ADDR)
_DOMAIN_RE = re.compile(r"(?i)^(?:https?://|www\.)|^[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:[/:?#]|$)|^[a-z][a-z0-9+.-]*:")
_STRIP = "<>()[]{}\"'\x60,.;"

INVALID_MESSAGE = ("That is not a Solana token or wallet address I can read. Send /samedev followed by a token "
                   "mint (contract address), a Solscan / DexScreener / Pump.fun link, or a public wallet. "
                   "Do not paste a seed phrase or private key.")


def extract_link(text):
    """Return (address, hint) from a supported link, or None. hint: token | account | dexpair."""
    for rx, hint in ((_EXPLORER_TOKEN_RE, "token"), (_PUMP_RE, "token"), (_BIRDEYE_RE, "token"),
                     (_EXPLORER_ACCOUNT_RE, "account"), (_DEX_RE, "dexpair")):
        m = rx.search(text)
        if m:
            return m.group(1), hint
    return None


def looks_like_url(text):
    return bool(_DOMAIN_RE.search(text.strip()))


_LINK_PART_RE = re.compile(r"[/?#&=]+")
_B64_PART_RE = re.compile(r"\A[A-Za-z0-9+/_\-]{43,90}={0,2}\Z")


def _b64_is_keypair(part):
    if not _B64_PART_RE.match(part) or is_solana_address(part):
        return False
    c = part.replace("-", "+").replace("_", "/")
    c += "=" * (-len(c) % 4)
    try:
        return len(base64.b64decode(c, validate=True)) == 64
    except (binascii.Error, ValueError):
        return False


def secret_in_link(text):
    """Extra check on top of the unchanged Secret Guard: a base64 64-byte keypair inside a link path or query,
    including percent-encoded forms (%2B, %2F, %3D). The guard splits link parts on '+', so a base64 key that
    contains '+' could otherwise slip through. Public mints / wallets (32 bytes) are never flagged."""
    s = str(text or "")
    if not re.search(r"[/?:#&=]|%", s):
        return False
    for variant in {s, urllib.parse.unquote(s)}:
        if is_secret(variant):
            return True
        for part in _LINK_PART_RE.split(variant):
            if _b64_is_keypair(part.strip()):
                return True
    return False


def parse_input(rest):
    """Classify the text after the command.

    Returns dict kind: empty | secret | demo | demo_list | demo_unknown | address | invalid.
    For address: {"address", "hint": token|account|dexpair|None}."""
    raw = unicodedata.normalize("NFKC", str(rest or "")).replace("\u00a0", " ")
    text = raw.strip()
    if not text:
        return {"kind": "empty"}
    if is_secret(text) or secret_in_link(text):
        return {"kind": "secret", "message": SECRET_STOP_MESSAGE}
    low = text.lower()
    if low in ("demo", "demos"):
        return {"kind": "demo_list"}
    if low.startswith("demo"):
        word = low[4:].strip(" :-")
        if not word:
            return {"kind": "demo_list"}
        if word in DEMO_ALIASES:
            return {"kind": "demo", "demo": DEMO_ALIASES[word]}
        return {"kind": "demo_unknown", "word": word[:30]}
    if low in ("help", "?"):
        return {"kind": "empty"}
    link = extract_link(text)
    if link and is_solana_address(link[0]):
        return {"kind": "address", "address": link[0], "hint": link[1]}
    if looks_like_url(text):
        return {"kind": "invalid", "message": INVALID_MESSAGE}
    words = text.split()
    cand = words[0].strip(_STRIP) if words else ""
    if len(words) == 1 and is_solana_address(cand):
        if is_secret(cand):
            return {"kind": "secret", "message": SECRET_STOP_MESSAGE}
        return {"kind": "address", "address": cand, "hint": None}
    return {"kind": "invalid", "message": INVALID_MESSAGE}
