"""Secret detection, ported from src/lib/secret-guard.ts, plus extra Telegram shapes.

The web guard is kept exactly. Telegram also refuses JSON keypairs, base64 64-byte keypairs, nsec1,
comma-separated seed lists, and seed phrases embedded in a longer paste, before any logging or network call.
A 64-hex value inside a URL path is not treated as a private key (it can be a public transaction hash)."""
import base64
import binascii
import re

from .bip39_english import BIP39_WORDS as BIP39_SET

HEX_KEY = re.compile(r"^(?:0x)?[0-9a-fA-F]{64}$")
XPRV = re.compile(r"\b(?:xprv|yprv|zprv|tprv)[1-9A-HJ-NP-Za-km-z]{100,120}\b")
WIF = re.compile(r"^[5KL][1-9A-HJ-NP-Za-km-z]{50,51}$")
PEM = re.compile(r"-----BEGIN(?: [A-Z]+)? PRIVATE KEY-----")
SOLANA_JSON = re.compile(r"^\s*\[\s*(?:\d{1,3}\s*,\s*){63}\d{1,3}\s*\]\s*$")
BASE58_SECRET = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{86,90}$")

STOP_WARNING = (
    "STOP. That looks like a seed phrase or private key. Link X-Ray cleared the box and did not send it anywhere. "
    "Never paste wallet secrets into a website, chat, or checker. If this was a real seed, move funds to a new "
    "wallet from a trusted device."
)

_BYTE_LIST = re.compile(r"\[\s*(?:\"?\d{1,3}\"?(?:\s*,\s*|\s+)){31,}\"?\d{1,3}\"?\s*\]")
_NSEC = re.compile(r"(?i)\bnsec1[02-9ac-hj-np-z]{50,}")
_B64 = re.compile(r"(?<![A-Za-z0-9+/=_-])([A-Za-z0-9+/_-]{80,120}={0,2})(?![A-Za-z0-9+/=_-])")


def _normalize_words(text):
    s = re.sub(r"[^a-z\s]", " ", text.lower())
    return [w.strip() for w in re.split(r"\s+", s) if w.strip()]


def _looks_like_url(text):
    t = text.strip()
    if re.match(r"^https?://", t, re.IGNORECASE) or re.match(r"^hxxps?://", t, re.IGNORECASE):
        return True
    if re.match(r"^[a-z0-9.-]+\.[a-z]{2,}([/:?#].*)?$", t, re.IGNORECASE) and not re.search(r"\s", t):
        return True
    return False


def _seed_window_hit(words):
    if len(words) < 12:
        return False
    for size in (12, 24):
        if len(words) < size:
            continue
        for i in range(0, len(words) - size + 1):
            sl = words[i:i + size]
            unique = set(sl)
            hits = sum(1 for w in sl if w in BIP39_SET)
            if hits >= size - 1 and len(unique) >= min(8, size - 2):
                return True
    return False


def detect_secret_web(raw):
    """Exact port of the web app detectSecret."""
    inp = raw.strip()
    if not inp:
        return None
    if PEM.search(inp) or XPRV.search(inp):
        return {"kind": "private-key", "reason": "This looks like a private key."}
    compact = re.sub(r"\s+", "", inp)
    if HEX_KEY.match(compact) or WIF.match(compact) or BASE58_SECRET.match(compact) or SOLANA_JSON.match(inp):
        return {"kind": "private-key", "reason": "This looks like a private key."}
    if not _looks_like_url(inp):
        words = _normalize_words(inp)
        if _seed_window_hit(words) or ((len(words) in (12, 24)) and all(w in BIP39_SET for w in words)):
            return {"kind": "seed", "reason": "This looks like a 12- or 24-word seed phrase."}
    else:
        words = _normalize_words(inp)
        if len(words) >= 12 and _seed_window_hit(words):
            return {"kind": "seed", "reason": "This looks like a 12- or 24-word seed phrase."}
    return None


def _b64_keypair(text):
    for m in _B64.finditer(text):
        cand = m.group(1).replace("-", "+").replace("_", "/")
        cand += "=" * (-len(cand) % 4)
        try:
            raw = base64.b64decode(cand, validate=True)
        except (binascii.Error, ValueError):
            continue
        if len(raw) == 64:
            return True
    return False


def _json_keypair(text):
    m = _BYTE_LIST.search(text)
    if not m:
        return False
    nums = [int(x) for x in re.findall(r"\d{1,3}", m.group(0))]
    return len(nums) in (64, 32) or (len(nums) >= 32 and all(n <= 255 for n in nums) and len(nums) >= 64)


def _comma_seed(text):
    if "," not in text and ";" not in text:
        return False
    words = _normalize_words(re.sub(r"[,;|]+", " ", text))
    if len(words) in (12, 15, 18, 21, 24) and all(w in BIP39_SET for w in words):
        return True
    return _seed_window_hit(words) and len(words) >= 12


def detect_secret(raw):
    """Web guard plus Telegram extras. Returns a dict or None. Never returns the secret."""
    hit = detect_secret_web(raw)
    if hit:
        return hit
    inp = (raw or "").strip()
    if not inp:
        return None
    if _NSEC.search(inp):
        return {"kind": "private-key", "reason": "This looks like a private key."}
    if _json_keypair(inp):
        return {"kind": "private-key", "reason": "This looks like a private key."}
    if _b64_keypair(inp) and not _looks_like_url(inp):
        return {"kind": "private-key", "reason": "This looks like a private key."}
    if _comma_seed(inp):
        return {"kind": "seed", "reason": "This looks like a 12- or 24-word seed phrase."}
    # Seed phrase hidden in a URL query or fragment, e.g. ?seed=word+word+...
    if _looks_like_url(inp):
        words = _normalize_words(inp)
        if len(words) >= 12 and _seed_window_hit(words):
            return {"kind": "seed", "reason": "This looks like a 12- or 24-word seed phrase."}
    return None
