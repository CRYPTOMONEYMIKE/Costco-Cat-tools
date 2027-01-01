"""Input handling for Bought or Gifted Check.

Accepts a PUBLIC Solana wallet (or a Solscan / Solana Explorer / SolanaFM / Solana Beach account link), optionally
followed by one token mint (or a token link) for the single-coin answer: /giftcheck <wallet> [mint].
Secrets are checked on the FULL text before anything is removed. Secret checks (including secret_in_link, the
base64 "+" and "/" checks) are copied unchanged from the Sweeper-Bot Detector / Year-End PnL Helper."""
import base64
import binascii
import re
import unicodedata
import urllib.parse

from .addresses import is_solana_address
from .secret_guard import is_secret

SECRET_STOP_MESSAGE = "STOP. That looks like a seed phrase or private key."  # noqa: S105  # nosec B105 - warning text

DEMO_ALIASES = {
    "bought": "bought", "buys": "bought", "real": "bought",
    "gifted": "gifted", "gift": "gifted", "gifts": "gifted", "sent": "gifted",
    "devgift": "devgift", "dev-gift": "devgift", "dev": "devgift", "creator": "devgift", "plant": "devgift",
    "spam": "spam", "junk": "spam", "dust": "spam",
    "partial": "partial", "long": "partial", "busy": "partial",
}

_ADDR = r"([1-9A-HJ-NP-Za-km-z]{32,44})"
_EXPLORER_ACCOUNT_RE = re.compile(
    r"(?i)(?:https?://)?(?:www\.)?(?:solscan\.io|explorer\.solana\.com|solana\.fm|solanabeach\.io)/(?:account|address)/" + _ADDR)
_EXPLORER_TOKEN_RE = re.compile(
    r"(?i)(?:https?://)?(?:www\.)?(?:solscan\.io|explorer\.solana\.com|solana\.fm|solanabeach\.io)/token/" + _ADDR)
_PUMP_RE = re.compile(r"(?i)(?:https?://)?(?:www\.)?pump\.fun/(?:coin/|advanced/coin/)?" + _ADDR)
_BIRDEYE_RE = re.compile(r"(?i)(?:https?://)?(?:www\.)?birdeye\.so/(?:token|solana/token)/" + _ADDR)
_DOMAIN_RE = re.compile(r"(?i)^(?:https?://|www\.)|^[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:[/:?#]|$)|^[a-z][a-z0-9+.-]*:")
_STRIP = "<>()[]{}\"'`,.;"

INVALID_MESSAGE = ("That is not a Solana wallet address I can read. Send /giftcheck followed by a public wallet address "
                   "(optionally then a token mint), or a Solscan / Solana Explorer account link. "
                   "Do not paste a seed phrase or private key.")
TOO_MANY_MESSAGE = ("Please send one wallet, optionally followed by one token mint: /giftcheck <wallet> [mint]. "
                    "Do not paste a seed phrase or private key.")


def account_link(word):
    m = _EXPLORER_ACCOUNT_RE.search(word)
    return m.group(1) if m else None


def token_link(word):
    for rx in (_EXPLORER_TOKEN_RE, _PUMP_RE, _BIRDEYE_RE):
        m = rx.search(word)
        if m:
            return m.group(1)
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


_B64_RUN_RE = re.compile(r"[A-Za-z0-9+/_\-]{80,90}={0,2}")


def _b64_run_secret(text):
    """A base64 64-byte keypair can contain both '+' and '/'. '/' is also a link path separator, so the part
    split above can cut such a key in two. Scan for whole base64 runs (86-88 chars) that decode to 64 bytes.
    Public addresses (32 bytes, 32-44 base58 chars) are far shorter and never match."""
    for m in _B64_RUN_RE.finditer(text):
        run = m.group(0)
        # '/' is inside the base64 alphabet here, so a run can start with the path slash before the key
        # ("/account/<key>"). Try the whole run and the tail pieces that have the length of a 64-byte key.
        pieces = {run, run.rstrip("=")}
        for n in (86, 87, 88):
            if len(run) >= n:
                pieces.add(run[-n:])
                pieces.add(run[-n:].rstrip("="))
        if any(_b64_is_keypair(x) for x in pieces):
            return True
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
        if _b64_run_secret(variant):
            return True
    return False


def _one(word):
    """Return (address, role) for one word: role wallet-link | token-link | bare, or None."""
    a = account_link(word)
    if a and is_solana_address(a):
        return a, "wallet-link"
    t = token_link(word)
    if t and is_solana_address(t):
        return t, "token-link"
    cand = word.strip(_STRIP)
    if is_solana_address(cand):
        return cand, "bare"
    return None


def _public_pair(text):
    """If text is exactly two public Solana addresses (bare or supported links), neither secret on its own,
    and no other secret marker (seed words, labels, PEM...), return (wallet, mint). Else None."""
    raw = unicodedata.normalize("NFKC", str(text or "")).replace(" ", " ")
    words = [w for w in re.split(r"[\s,]+", raw.strip()) if w.strip(_STRIP)]
    if len(words) != 2:
        return None
    low = raw.lower()
    if re.search(r"private|secret|seed|mnemonic|keypair|phrase|-----|\[|\]", low):
        return None
    parsed = []
    for w in words:
        one = _one(w)
        if one is None or is_secret(one[0]) or secret_in_link(w):
            return None
        parsed.append(one)
    (a1, r1), (a2, r2) = parsed
    if r2 == "wallet-link" and r1 != "wallet-link":
        a1, a2 = a2, a1
        r1 = r2
    if r1 == "token-link" or a1 == a2:
        return None
    return a1, a2


def parse_input(rest):
    """Classify the text after the command.

    Returns dict kind: empty | secret | demo | demo_list | demo_unknown | address | invalid.
    For address: {"address": wallet, "mint": mint or None}."""
    raw = unicodedata.normalize("NFKC", str(rest or "")).replace("\u00a0", " ")
    text = raw.strip()
    if not text:
        return {"kind": "empty"}
    if is_secret(text) or secret_in_link(text):
        pair = _public_pair(text)
        if pair:
            # Two public addresses separated by a space can concatenate (whitespace removed) into something the
            # guard reads as a base58 64-byte key. About a third of real wallet + mint pairs do this. Return a
            # tentative pair; the scanner accepts it only if the second address is a real token mint on chain
            # (checked before any history lookup). Logs keep it redacted.
            return {"kind": "pair_check", "address": pair[0], "mint": pair[1], "message": SECRET_STOP_MESSAGE}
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
    words = [w for w in re.split(r"[\s,]+", text) if w.strip(_STRIP)]
    if len(words) > 2:
        return {"kind": "invalid", "message": TOO_MANY_MESSAGE}
    parsed = []
    for w in words:
        one = _one(w)
        if one is None:
            return {"kind": "invalid", "message": INVALID_MESSAGE}
        if is_secret(one[0]):
            return {"kind": "secret", "message": SECRET_STOP_MESSAGE}
        parsed.append(one)
    if len(parsed) == 1:
        addr, role = parsed[0]
        if role == "token-link":
            return {"kind": "invalid", "message": "That link points at a coin, not a wallet. Send /giftcheck followed "
                    "by the public wallet address, then optionally the coin: /giftcheck <wallet> [mint]."}
        return {"kind": "address", "address": addr, "mint": None}
    (a1, r1), (a2, r2) = parsed
    if r2 == "wallet-link" and r1 != "wallet-link":
        a1, a2 = a2, a1
        r1, r2 = r2, r1
    if r1 == "token-link":
        return {"kind": "invalid", "message": INVALID_MESSAGE}
    if a1 == a2:
        return {"kind": "address", "address": a1, "mint": None}
    return {"kind": "address", "address": a1, "mint": a2}
