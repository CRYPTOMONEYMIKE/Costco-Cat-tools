"""Input handling for the Year-End PnL / Cost-Basis Helper.

Accepts a PUBLIC Solana wallet, or a Solscan / Solana Explorer / SolanaFM / Solana Beach account link, optionally
followed by the word "csv" (attach a CSV of the swaps found). Secrets are checked on the FULL text before anything
is removed. Secret checks (including secret_in_link, the base64 "+" check) are copied unchanged from Same-Dev Bag Check."""
import base64
import binascii
import re
import unicodedata
import urllib.parse

from .addresses import is_solana_address
from .secret_guard import is_secret

SECRET_STOP_MESSAGE = "STOP. That looks like a seed phrase or private key."  # noqa: S105  # nosec B105 - warning text

DEMO_ALIASES = {
    "profit": "profit", "win": "profit", "winner": "profit", "gain": "profit", "gains": "profit",
    "loss": "loss", "lose": "loss", "loser": "loss", "losses": "loss",
    "active": "active", "busy": "active", "trader": "active", "partial": "active",
}

_ADDR = r"([1-9A-HJ-NP-Za-km-z]{32,44})"
_EXPLORER_ACCOUNT_RE = re.compile(
    r"(?i)(?:https?://)?(?:www\.)?(?:solscan\.io|explorer\.solana\.com|solana\.fm|solanabeach\.io)/(?:account|address)/" + _ADDR)
_DOMAIN_RE = re.compile(r"(?i)^(?:https?://|www\.)|^[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:[/:?#]|$)|^[a-z][a-z0-9+.-]*:")
_STRIP = "<>()[]{}\"'\x60,.;"

INVALID_MESSAGE = ("That is not a Solana wallet address I can read. Send /taxpnl followed by a public wallet address "
                   "or a Solscan / Solana Explorer account link. Add the word csv at the end to get a CSV file. "
                   "Do not paste a seed phrase or private key.")


def extract_link(text):
    """Return the wallet address from a supported account link, or None."""
    m = _EXPLORER_ACCOUNT_RE.search(text)
    return m.group(1) if m else None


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


def _csv_flag(words):
    """Pull a trailing/leading 'csv' word out. Returns (remaining words, want_csv)."""
    keep, want = [], False
    for w in words:
        if w.lower().strip(_STRIP) == "csv":
            want = True
        else:
            keep.append(w)
    return keep, want


def parse_input(rest):
    """Classify the text after the command.

    Returns dict kind: empty | secret | demo | demo_list | demo_unknown | address | invalid.
    Every result carries "csv": bool. For address: {"address"}."""
    raw = unicodedata.normalize("NFKC", str(rest or "")).replace("\u00a0", " ")
    text = raw.strip()
    if not text:
        return {"kind": "empty", "csv": False}
    if is_secret(text) or secret_in_link(text):
        return {"kind": "secret", "message": SECRET_STOP_MESSAGE, "csv": False}
    words, want_csv = _csv_flag(text.split())
    low = " ".join(words).lower()
    if not low:
        return {"kind": "empty", "csv": want_csv}
    if low in ("demo", "demos"):
        return {"kind": "demo_list", "csv": want_csv}
    if low.startswith("demo"):
        word = low[4:].strip(" :-")
        if not word:
            return {"kind": "demo_list", "csv": want_csv}
        if word in DEMO_ALIASES:
            return {"kind": "demo", "demo": DEMO_ALIASES[word], "csv": want_csv}
        return {"kind": "demo_unknown", "word": word[:30], "csv": want_csv}
    if low in ("help", "?"):
        return {"kind": "empty", "csv": want_csv}
    joined = " ".join(words)
    link = extract_link(joined)
    if link and is_solana_address(link):
        return {"kind": "address", "address": link, "csv": want_csv}
    if looks_like_url(joined):
        return {"kind": "invalid", "message": INVALID_MESSAGE, "csv": want_csv}
    cand = words[0].strip(_STRIP) if words else ""
    if len(words) == 1 and is_solana_address(cand):
        if is_secret(cand):
            return {"kind": "secret", "message": SECRET_STOP_MESSAGE, "csv": False}
        return {"kind": "address", "address": cand, "csv": want_csv}
    return {"kind": "invalid", "message": INVALID_MESSAGE, "csv": want_csv}
