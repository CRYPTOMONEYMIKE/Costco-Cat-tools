"""Secret Guard + wallet input parsing for Wallet Radar (Solana + EVM).

Part 1 ports the web app's lib/detect.ts guard:
- seed phrases of 12/15/18/21/24 words
- private keys: 64 hex (optional 0x), 128 hex, JSON array of 64 byte values, base58 80-90 chars

Part 2 adds Telegram hardening on top (only ever refuses MORE, never less), reusing the hardening shipped with
Nonce Guard / Sandwich Check: numbered seed lists, seed phrases with leading prose, 13-word phrases, longer word
runs, "seed phrase"/"private key" wording followed by words, PEM, xprv/yprv/zprv, nsec1, JSON keypair objects,
space/comma separated byte lists, base58 that decodes to 64+ bytes, and secrets hidden inside links.

Public addresses stay allowed: Solana base58 public keys (32 bytes), 0x + 40 hex EVM addresses, Solscan account
URLs and Etherscan-family /address/ URLs.
"""
import json
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from .base58 import decode_base58, is_base58

STOP_MESSAGE = ("STOP. That looks like a seed phrase or private key. Wallet Radar never needs those, and nothing was "
                "sent or checked. Clear it from your clipboard, and never paste a seed phrase or private key into any "
                "website or bot. If you already pasted it somewhere else, move funds to a wallet made from a brand-new "
                "seed phrase.")
EMPTY_MESSAGE = "Paste a public Solana or 0x EVM wallet address."
INVALID_MESSAGE = ("That does not look like a public Solana address or a 0x EVM address. Paste only a public wallet "
                   "address. Never paste a seed phrase or private key.")

SEED_LENGTHS = {12, 15, 18, 21, 24}
_SECRET_WORDS = re.compile(r"(?i)\b(seed|mnemonic|recovery|secret|private)\s*(phrase|words?|key)\b|\bseedphrase\b")
_STRIP_CHARS = "()<>\"'~,;."
EVM_ADDRESS_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
_EVM_IN_URL_RE = re.compile(r"(?i)/address/(0x[0-9a-fA-F]{40})(?:[/?#]|$)")
_SOL_ACCOUNT_RE = re.compile(r"(?i)(?:https?://)?(?:www\.)?(?:solscan\.io|explorer\.solana\.com)/account/"
                             r"([1-9A-HJ-NP-Za-km-z]+)")

EVM_EXPLORER_CHAINS = {
    "etherscan.io": "1",
    "basescan.org": "8453",
    "arbiscan.io": "42161",
    "bscscan.com": "56",
    "polygonscan.com": "137",
}

CHAIN_WORDS = {
    "eth": "1", "ethereum": "1", "mainnet": "1", "1": "1", "erc20": "1",
    "base": "8453", "8453": "8453",
    "arbitrum": "42161", "arb": "42161", "42161": "42161",
    "bsc": "56", "bnb": "56", "binance": "56", "56": "56",
    "polygon": "137", "matic": "137", "pol": "137", "137": "137",
}


# ---------------------------------------------------------------- web app detectors (lib/detect.ts)
def _web_words(value):
    words = re.split(r"[\s,;]+", value.strip().lower())
    words = [re.sub(r"[^a-z]", "", w) for w in words]
    return [w for w in words if w]


def web_looks_like_seed_phrase(value):
    words = _web_words(value)
    if len(words) not in SEED_LENGTHS:
        return False
    return all(re.fullmatch(r"[a-z]+", w) and 2 <= len(w) <= 12 for w in words)


def web_looks_like_private_key(value):
    trimmed = value.strip()
    if re.fullmatch(r"(0x)?[0-9a-fA-F]{64}", trimmed) and not EVM_ADDRESS_RE.match(trimmed):
        return True
    compact = re.sub(r"\s+", "", trimmed)
    if compact.startswith("[") and compact.endswith("]"):
        parts = [p.strip() for p in compact[1:-1].split(",")]
        parts = [p for p in parts if p]
        if len(parts) == 64 and all(re.fullmatch(r"\d{1,3}", p) for p in parts):
            return True
    if re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{80,90}", compact):
        return True
    if re.fullmatch(r"[0-9a-fA-F]+", compact) and len(compact) == 128:
        return True
    return False


def web_detect_secret(value):
    if web_looks_like_seed_phrase(value):
        return "seed"
    if web_looks_like_private_key(value):
        return "private-key"
    return None


# ---------------------------------------------------------------- Telegram hardening (extra refusals only)
def _is_byte(v):
    if isinstance(v, bool):
        return False
    if isinstance(v, int):
        return 0 <= v <= 255
    if isinstance(v, float):
        return v.is_integer() and 0 <= v <= 255
    if isinstance(v, str) and re.fullmatch(r"\d{1,3}", v.strip()):
        return 0 <= int(v.strip()) <= 255
    return False


def _byte_list(value):
    return isinstance(value, list) and len(value) >= 8 and all(_is_byte(x) for x in value)


def looks_like_json_keypair(text):
    trimmed = text.strip()
    start = min([i for i in (trimmed.find("["), trimmed.find("{")) if i >= 0] or [-1])
    if start < 0:
        nums = [t for t in re.split(r"[\s,]+", trimmed) if t]
        return len(nums) in (32, 64) and all(re.fullmatch(r"\d{1,3}", n) and int(n) <= 255 for n in nums)
    body = trimmed[start:]
    try:
        parsed = json.loads(body)
        if _byte_list(parsed):
            return True
        if isinstance(parsed, dict):
            for key in ("secretKey", "secret", "privateKey", "keypair", "_keypair"):
                if _byte_list(parsed.get(key)):
                    return True
    except ValueError:
        if "[" in body:
            numbers = re.findall(r"\d+", body)
            if len(numbers) >= 32 and all(len(n) <= 3 for n in numbers):
                return True
    return False


def _hardened_words(text):
    words = []
    for token in re.split(r"[\s,;|/]+", text.strip()):
        token = re.sub(r"^\d+\s*[-:.)\]]\s*", "", token)
        token = re.sub(r"^\d+[-:.)\]]", "", token)
        token = re.sub(r"[^a-zA-Z]", "", token)
        if token:
            words.append(token)
    return words


def looks_like_seed_phrase_extra(text):
    words = _hardened_words(text)
    if len(words) in SEED_LENGTHS and all(2 <= len(w) <= 12 for w in words):
        return True
    run = []
    for w in words + [""]:
        if w.isalpha() and len(w) <= 12:
            run.append(w)
            continue
        if len(run) >= 12:
            bip_like = sum(1 for x in run if 3 <= len(x) <= 8)
            if bip_like >= 0.75 * len(run):
                return True
        run = []
    if _SECRET_WORDS.search(text) and sum(1 for w in words if 3 <= len(w) <= 8) >= 6:
        return True
    numbered = re.findall(r"(?:^|\s)\d{1,2}\s*[-:.)\]]\s*[A-Za-z]{3,8}", text)
    return len(numbered) >= 12


def looks_like_prefixed_key(text):
    if re.search(r"-----BEGIN", text, re.I):
        return True
    compact = re.sub(r"\s+", "", text)
    return re.search(r"(?i)(xprv|yprv|zprv|nsec1)[0-9a-z]{10,}", compact) is not None


def looks_like_hex_key(text):
    for tok in re.split(r"[\s,;]+", text.strip()):
        compact = tok[2:] if tok[:2] in ("0x", "0X") else tok
        if len(compact) in (64, 128) and re.fullmatch(r"[0-9a-fA-F]+", compact):
            return True
    return False


def looks_like_base58_key(text):
    for tok in text.split():
        tok = tok.strip(_STRIP_CHARS)
        if len(tok) < 64 or not is_base58(tok):
            continue
        if 87 <= len(tok) <= 88:
            return True
        decoded = decode_base58(tok)
        if decoded is not None and len(decoded) >= 64:
            return True
    return False


def detect_secret_hardened(text):
    if looks_like_json_keypair(text):
        return "json-bytes"
    if looks_like_seed_phrase_extra(text):
        return "seed"
    if looks_like_prefixed_key(text) or looks_like_hex_key(text):
        return "private-key"
    if looks_like_base58_key(text):
        return "private-key"
    if re.search(r"[/?:#&=]", text):
        for part in re.split(r"[/?:#&=]+", text):
            part = unquote(part).strip()
            if part and (looks_like_hex_key(part) or looks_like_base58_key(part)
                         or looks_like_prefixed_key(part) or looks_like_json_keypair(part)):
                return "private-key"
    return None


def detect_secret(text):
    """Return a secret kind ('seed' | 'private-key' | 'json-bytes') or None."""
    return web_detect_secret(text) or detect_secret_hardened(text)


# ---------------------------------------------------------------- public address parsing
def is_solana_public_key(value):
    if not (32 <= len(value) <= 44):
        return False
    decoded = decode_base58(value)
    return decoded is not None and len(decoded) == 32


def _host_of(url):
    try:
        host = (urlsplit(url if "://" in url else "https://" + url).hostname or "").lower()
    except ValueError:
        return ""
    return host[4:] if host.startswith("www.") else host


def extract_address(text):
    """Return (address, chain hint from explorer host or None)."""
    m = _SOL_ACCOUNT_RE.search(text)
    if m:
        return m.group(1), None
    m = _EVM_IN_URL_RE.search(text)
    if m:
        return m.group(1), EVM_EXPLORER_CHAINS.get(_host_of(text.strip()))
    return text, None


def guard_wallet_input(raw):
    """Parse the text after /walletradar.

    Returns {"ok": True, "kind": "solana"|"evm", "address": ..., "chainId": ...} or
            {"ok": False, "kind": secret kind | "invalid" | "empty", "message": ...}.
    Secrets are checked on the FULL text before any link, demo word or chain word is removed, and again on the value.
    """
    raw = unicodedata.normalize("NFKC", str(raw or "")).replace("\u00a0", " ")
    text = raw.strip()
    if not text:
        return {"ok": False, "kind": "empty", "message": EMPTY_MESSAGE}
    secret = detect_secret(text)
    if secret:
        return {"ok": False, "kind": secret, "message": STOP_MESSAGE}

    chain_id = None
    parts = text.split()
    if len(parts) >= 2 and parts[-1].lower().strip(".,") in CHAIN_WORDS and not parts[0].lower().startswith("demo"):
        chain_id = CHAIN_WORDS[parts[-1].lower().strip(".,")]
        text = " ".join(parts[:-1]).strip()

    value, hint = extract_address(text)
    value = value.strip().strip(_STRIP_CHARS)
    nested = detect_secret(value) or detect_secret(text)
    if nested:
        return {"ok": False, "kind": nested, "message": STOP_MESSAGE}

    if EVM_ADDRESS_RE.match(value):
        return {"ok": True, "kind": "evm", "address": value.lower(), "chainId": chain_id or hint or "1"}
    if is_solana_public_key(value):
        return {"ok": True, "kind": "solana", "address": value, "chainId": None}
    if len(value) > 60 or len(text.split()) > 1:
        return {"ok": False, "kind": "invalid", "message": INVALID_MESSAGE}
    return {"ok": False, "kind": "invalid", "message": INVALID_MESSAGE}


def shorten_address(address):
    if len(address) <= 12:
        return address
    return address[:6] + "\u2026" + address[-4:]
