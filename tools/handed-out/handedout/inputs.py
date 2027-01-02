"""Input handling for Handed-Out Supply Check.

Accepts a Solana token mint (contract address), a pool address, a Solscan / Solana Explorer / SolanaFM /
Solana Beach / DexScreener / Pump.fun / Birdeye link, or a $TICKER (resolved with Jupiter search only when it
points at one clear mint). Secrets are checked on the FULL text before anything is removed. Secret checks (including
secret_in_link, the base64 "+" and "/" checks) are copied unchanged from the Year-End PnL Helper."""
import base64
import binascii
import re
import unicodedata
import urllib.parse

from .addresses import is_solana_address
from .secret_guard import is_secret

SECRET_STOP_MESSAGE = "STOP. That looks like a seed phrase or private key."  # noqa: S105  # nosec B105 - warning text

DEMO_ALIASES = {
    "all-bought": "all-bought", "allbought": "all-bought", "demo-all-bought": "all-bought", "bought": "all-bought",
    "some-handed": "some-handed", "somehanded": "some-handed", "demo-some-handed": "some-handed",
    "dev-side-bags": "dev-side-bags", "devsidebags": "dev-side-bags", "demo-dev-side-bags": "dev-side-bags",
    "side-bags": "dev-side-bags", "sidebags": "dev-side-bags",
    "fee-account-sender": "fee-account-sender", "feeaccountsender": "fee-account-sender",
    "demo-fee-account-sender": "fee-account-sender", "fee": "fee-account-sender",
    "history-too-long": "history-too-long", "historytoolong": "history-too-long",
    "demo-history-too-long": "history-too-long", "too-long": "history-too-long",
}

_ADDR = r"([1-9A-HJ-NP-Za-km-z]{32,44})"
_EXPLORER_TOKEN_RE = re.compile(
    r"(?i)(?:https?://)?(?:www\.)?(?:solscan\.io|explorer\.solana\.com|solana\.fm|solanabeach\.io)/token/" + _ADDR)
_EXPLORER_ACCOUNT_RE = re.compile(
    r"(?i)(?:https?://)?(?:www\.)?(?:solscan\.io|explorer\.solana\.com|solana\.fm|solanabeach\.io)/(?:account|address)/" + _ADDR)
_PUMP_RE = re.compile(r"(?i)(?:https?://)?(?:www\.)?pump\.fun/(?:coin/|advanced/coin/)?" + _ADDR)
_DEX_RE = re.compile(r"(?i)(?:https?://)?(?:www\.)?dexscreener\.com/solana/" + _ADDR)
_BIRDEYE_RE = re.compile(r"(?i)(?:https?://)?(?:www\.)?birdeye\.so/(?:token|solana/token)/" + _ADDR)
_DOMAIN_RE = re.compile(r"(?i)^(?:https?://|www\.)|^[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:[/:?#]|$)|^[a-z][a-z0-9+.-]*:")
_STRIP = "<>()[]{}\"'\x60,.;"

INVALID_MESSAGE = ("That is not a Solana token address I can read. Send /handedout followed by a token mint "
                   "(contract address), a pool address, a $TICKER, or a Solscan / DexScreener / Pump.fun / Birdeye link. "
                   "Do not paste a seed phrase or private key.")
TICKER_RE = re.compile(r"\A\$?[A-Za-z][A-Za-z0-9]{0,14}\Z")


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
    if len(words) == 1 and TICKER_RE.match(cand) and cand.lower() not in DEMO_ALIASES:
        return {"kind": "ticker", "ticker": cand.lstrip("$")}
    return {"kind": "invalid", "message": INVALID_MESSAGE}
