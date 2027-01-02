"""Telegram Secret Guard for Safety Hub.

Starts from the faithful port of the Safety Hub web STOP guard (web_secrets.looks_like_wallet_secret) and adds
the extra secret shapes the other Costco Cat Telegram tools already refuse (same extra checks as the Bubble X-Ray /
Copycat Radar guard): WIF, PEM, nsec1, xprv family, base64 64-byte keypairs, JSON keypair objects, comma/semicolon
seed lists, zero-width-hidden secrets, labelled secrets, and secrets hidden inside link paths. It only ever refuses
MORE than the web guard. Valid public Solana mints and wallet addresses are not secrets. Never returns or logs the
secret itself."""
import base64
import binascii
import re
import unicodedata

from . import web_secrets as WS

WS._web_secret = lambda text: WS.detect_secret(text) is not None
from .base58 import decode_base58, is_solana_pubkey as is_valid_solana_ca
from .bip39_english import BIP39_ENGLISH as BIP39_WORDS

SEED_LENGTHS = (12, 15, 18, 21, 24)
_ZW = "\u200b\u200c\u200d\ufeff"

_B64_RE = re.compile(r"(?<![A-Za-z0-9+/=_\-])([A-Za-z0-9+/_\-]{43,90}={0,2})(?![A-Za-z0-9+/=_\-])")
_NSEC_RE = re.compile(r"(?i)\bnsec1[02-9ac-hj-np-z]{50,}")
_XPRV_RE = re.compile(r"(?i)\b(?:xprv|yprv|zprv|tprv|uprv|vprv)[1-9A-HJ-NP-Za-km-z]{95,116}\b", re.ASCII)
_PEM_RE = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")
_WIF_RE = re.compile(r"(^|[^1-9A-HJ-NP-Za-km-z])([5KL][1-9A-HJ-NP-Za-km-z]{50,51})(?![1-9A-HJ-NP-Za-km-z])")
_B58_LONG_RE = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])([1-9A-HJ-NP-Za-km-z]{85,90})(?![1-9A-HJ-NP-Za-km-z])")
_HEX_LONG_RE = re.compile(r"(?<![0-9a-fA-F])(?:0x)?([0-9a-fA-F]{64}|[0-9a-fA-F]{128})(?![0-9a-fA-F])")
_BYTE_LIST_RE = re.compile(r"\[\s*(?:\"?\d{1,3}\"?(?:\s*,\s*|\s+)){30,}\"?\d{1,3}\"?\s*\]")
_JSON_KEY_RE = re.compile(
    r"(?i)[\"']?(?:secret_?key|private_?key|priv_?key|seed(?:_?phrase)?|mnemonic)[\"']?\s*[:=]")
_LABEL_ANY_RE = re.compile(
    r"(?i)\b(?:private[_\s-]?key|secret[_\s-]?key|secretkey|priv(?:ate)?key|privkey|seed[_\s-]?phrase|mnemonic|recovery[_\s-]?phrase)\b")


def strip_zero_width(text):
    return text.translate({ord(c): None for c in _ZW})


def zero_width_as_spaces(text):
    return text.translate({ord(c): " " for c in _ZW})


def _b64_keypair(text):
    for m in _B64_RE.finditer(text):
        cand = m.group(1)
        if is_valid_solana_ca(cand):
            continue
        c = cand.replace("-", "+").replace("_", "/")
        c += "=" * (-len(c) % 4)
        try:
            raw = base64.b64decode(c, validate=True)
        except (binascii.Error, ValueError):
            continue
        if len(raw) == 64:
            return True
    return False


def _wif(text):
    for m in _WIF_RE.finditer(text):
        data = decode_base58(m.group(2))
        if data is not None and len(data) in (37, 38) and data[0] == 0x80:
            return True
    return False


def _embedded_base58_secret(text):
    for m in _B58_LONG_RE.finditer(text):
        d = decode_base58(m.group(1))
        if d is not None and len(d) in (64, 32):
            return True
    return False


def _json_secret(text):
    m = _BYTE_LIST_RE.search(text)
    if m:
        nums = [int(x) for x in re.findall(r"\d{1,3}", m.group(0))]
        if len(nums) >= 32 and all(n <= 255 for n in nums):
            return True
    if "{" in text and _JSON_KEY_RE.search(text):
        return True
    return False


def _words(text):
    s = re.sub(r"[^a-z\s]", " ", text.lower(), flags=re.ASCII)
    return [w for w in re.split(r"\s+", s) if w]


def _seed_windows(words):
    if len(words) in SEED_LENGTHS and all(w in BIP39_WORDS for w in words):
        return True
    if len(words) > 12:
        for length in SEED_LENGTHS:
            for start in range(0, len(words) - length + 1):
                if all(w in BIP39_WORDS for w in words[start:start + length]):
                    return True
    return False


def detect(text):
    """Return a secret kind string, or None."""
    s = unicodedata.normalize("NFKC", str(text or "")).replace("\u00a0", " ")
    if not s.strip():
        return None
    if WS._web_secret(s):
        return "web-stop-guard"
    stripped = strip_zero_width(s)
    if stripped != s and WS._web_secret(stripped):
        return "web-stop-guard"
    kind = _extra(s, stripped)
    if kind == "hex-private-key" and _explorer_tx_only(s):
        return None
    return kind


def _explorer_tx_only(s):
    """The web STOP guard deliberately lets a 64-hex transaction hash through when it sits in a known explorer
    /tx/ or /transaction/ link. Keep that allowance only when the text is exactly one such link and the hash is the
    only secret-looking thing in it."""
    t = s.strip()
    if not t or re.search(r"\s", t):
        return False
    if not WS.is_explorer_tx_url(t):
        return False
    if _HEX_LONG_RE.search(t) is None:
        return False
    rest = _HEX_LONG_RE.sub(" ", t)
    if WS._web_secret(rest):
        return False
    return _extra(rest, strip_zero_width(rest)) in (None, "hex-private-key")


def _extra(s, stripped):
    for variant in {s, stripped, zero_width_as_spaces(s)}:
        if _PEM_RE.search(variant):
            return "pem"
        if _XPRV_RE.search(variant):
            return "xprv"
        if _NSEC_RE.search(variant):
            return "nsec"
        if _wif(variant):
            return "wif"
        if _embedded_base58_secret(variant):
            return "base58-private-key"
        if _HEX_LONG_RE.search(variant):
            return "hex-private-key"
        if _json_secret(variant):
            return "json-keypair"
        if _b64_keypair(variant):
            return "base64-private-key"
        words = _words(re.sub(r"[,;|]+", " ", variant))
        if _seed_windows(words):
            return "seed-phrase"
        if _LABEL_ANY_RE.search(variant) and re.search(r"[1-9A-HJ-NP-Za-km-z0-9+/]{40,}", variant):
            blob = re.findall(r"[1-9A-HJ-NP-Za-km-z+/=_\-]{40,}", variant)
            if any(not is_valid_solana_ca(b) for b in blob):
                return "labeled-secret"
    # Secrets hidden inside link paths / query strings.
    if re.search(r"[/?:#&=]", s):
        for part in re.split(r"[/?:#&=+,]+", s):
            part = part.strip()
            if part and len(part) >= 51 and (WS._web_secret(part) or _embedded_base58_secret(part)
                                             or _b64_keypair(part)):
                return "secret-in-link"
    return None


def is_secret(text):
    try:
        return detect(text) is not None
    except Exception:  # noqa: BLE001 - fail closed
        s = str(text or "")
        return len(s.split()) >= 12 or len(s.strip()) >= 64
