"""Telegram Secret Guard for Copycat & Serial-Rugger Radar (copied from the Portfolio Rug-Exposure Scan guard).

Starts from the faithful port of the v3 web STOP guard (stop_guard.inspect_secret_input) and adds the extra secret
shapes the other Costco Cat Telegram tools already refuse (rent-reclaim detect(): WIF, PEM, nsec1, xprv family,
base64 64-byte keypairs, JSON keypair objects, comma/semicolon seed lists, repeated-word seed phrases, secrets
embedded in prose). It only ever refuses MORE than the web guard. Valid public Solana wallet addresses are not
secrets. Never returns or logs the secret itself."""
import re
import unicodedata

from . import stop_guard as SG
from .base58 import decode_base58, is_solana_public_key
from .bip39_english import BIP39_ENGLISH as BIP39_WORDS

SEED_LENGTHS = (12, 15, 18, 21, 24)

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


def _b64_keypair(text):
    import base64
    import binascii
    for m in _B64_RE.finditer(text):
        cand = m.group(1)
        if is_solana_public_key(cand):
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
    web = SG.inspect_secret_input(s)
    if web["blocked"]:
        return web["reason"]
    stripped = SG.strip_zero_width(s)
    if stripped != s:
        web = SG.inspect_secret_input(stripped)
        if web["blocked"]:
            return web["reason"]
    for variant in {s, stripped, SG.zero_width_as_spaces(s)}:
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
        # Labelled secrets followed by a long key-like blob anywhere in the message.
        if _LABEL_ANY_RE.search(variant) and re.search(r"[1-9A-HJ-NP-Za-km-z0-9+/]{40,}", variant):
            blob = re.findall(r"[1-9A-HJ-NP-Za-km-z+/=_\-]{40,}", variant)
            if any(not is_solana_public_key(b) for b in blob):
                return "labeled-secret"
    return None


def is_secret(text):
    try:
        return detect(text) is not None
    except Exception:
        s = str(text or "")
        return len(s.split()) >= 12 or len(s.strip()) >= 64
