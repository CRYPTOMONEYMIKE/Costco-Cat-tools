"""Input guard and parser for LST Peg.

Accepted: nothing (shows the overview of all curated LSTs), a ticker (JitoSOL, mSOL, ...), a public LST mint, a public
SPL Stake Pool address, the Marinade state address, or a Solscan link to one of those, optionally followed or preceded
by a token amount for the Sell Now vs Unstake calculator (e.g. "/lst JitoSOL 10").

Refused BEFORE any network call: seed phrases (plain, numbered, with leading prose such as "my seed phrase is ...",
and any 12+ word run), base58 / 64-hex / 128-hex private keys (with or without 0x), JSON keypair files (including
quoted numbers), PEM / xprv / nsec1 secrets. The refused text is never echoed or logged.

Kepler #2 optional note 2 on lst-peg web v1: the web Secret-Input Guard missed seed phrases with leading prose,
13-word phrases and JSON keypairs with quoted numbers. All three are refused here.
"""
import json
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from .base58 import ALPHABET_MAP, decode_base58, is_solana_pubkey
from .catalog import find_curated_by_symbol

SOLSCAN_HOSTS = {"solscan.io", "www.solscan.io"}
BIP39_LENGTHS = (12, 15, 18, 21, 24)
MAX_AMOUNT = 1e12

REFUSAL_TEXT = ("That looks like a private key or seed phrase, so it was NOT checked and nothing was sent. "
                "Never share your seed phrase or private key with anyone, including bots. "
                "LST Peg only needs a ticker or a PUBLIC mint / stake pool address.")

_SECRET_WORDS = re.compile(r"(?i)\b(seed|mnemonic|recovery|secret|private)\s*(phrase|words?|key)\b|\bseedphrase\b")
_AMOUNT_RE = re.compile(r"^\$?(\d{1,15}(?:\.\d{1,9})?|\.\d{1,9})$")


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


def looks_like_json_keypair(raw):
    trimmed = raw.strip()
    start = min([i for i in (trimmed.find("["), trimmed.find("{")) if i >= 0] or [-1])
    if start < 0:
        return False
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
            # Quoted or unquoted byte numbers, possibly cut off: count number tokens inside the brackets.
            numbers = re.findall(r"\d+", body)
            if len(numbers) >= 32 and all(int(n) <= 255 for n in numbers if len(n) <= 3) \
                    and all(len(n) <= 3 for n in numbers):
                return True
    return False


def looks_like_hex_secret(raw):
    """64-hex (32-byte seed / EVM key) or 128-hex (64-byte keypair), with or without 0x, anywhere in the text."""
    for tok in re.split(r"[\s,;]+", raw.strip()):
        compact = tok[2:] if tok[:2] in ("0x", "0X") else tok
        if len(compact) in (64, 128) and re.fullmatch(r"[0-9a-fA-F]+", compact):
            return True
    compact = re.sub(r"\s+", "", raw.strip())
    if compact[:2] in ("0x", "0X"):
        compact = compact[2:]
    return len(compact) in (64, 128) and re.fullmatch(r"[0-9a-fA-F]+", compact) is not None


def looks_like_prefixed_secret(raw):
    if re.search(r"-----BEGIN [A-Z ]*PRIVATE KEY-----", raw, re.I):
        return True
    return re.search(r"(?i)(xprv|nsec1)[0-9a-z]{10,}", re.sub(r"\s+", "", raw)) is not None


def looks_like_base58_secret(raw):
    for tok in [re.sub(r"\s+", "", raw.strip())] + raw.split():
        if len(tok) < 64 or not all(ch in ALPHABET_MAP for ch in tok):
            continue
        if 87 <= len(tok) <= 88:
            return True
        decoded = decode_base58(tok)
        if decoded is not None and len(decoded) >= 64:
            return True
    return False


def _words(raw):
    words = []
    for token in re.split(r"[\s,;|/]+", raw.strip()):
        token = re.sub(r"^\d+\s*[-:.)\]]\s*", "", token)
        token = re.sub(r"^\d+[-:.)\]]", "", token)
        token = re.sub(r"[^a-zA-Z]", "", token)
        if token:
            words.append(token)
    return words


def looks_like_seed_phrase(raw):
    words = _words(raw)
    if len(words) in BIP39_LENGTHS and all(2 <= len(w) <= 8 for w in words):
        return True
    # Kepler #2 note 2: leading prose ("my seed phrase is ...") or a 13-word phrase. Any run of 12+ word tokens
    # where most look like BIP-39 words (3-8 letters) is treated as a possible seed phrase.
    run = []
    for w in words + [""]:
        if w.isalpha() and len(w) <= 10:
            run.append(w)
            continue
        if len(run) >= 12:
            bip_like = sum(1 for x in run if 3 <= len(x) <= 8)
            if bip_like >= 0.75 * len(run):
                return True
        run = []
    if _SECRET_WORDS.search(raw) and sum(1 for w in words if 3 <= len(w) <= 8) >= 6:
        return True
    numbered = re.findall(r"(?:^|\s)\d{1,2}\s*[-:.)\]]\s*[A-Za-z]{3,8}", raw)
    return len(numbered) >= 12


def looks_like_secret(raw):
    return (looks_like_json_keypair(raw) or looks_like_prefixed_secret(raw) or looks_like_hex_secret(raw)
            or looks_like_base58_secret(raw) or looks_like_seed_phrase(raw))


def extract_address_candidate(raw):
    """Pull the address out of a Solscan /account/, /address/ or /token/ link."""
    trimmed = raw.strip()
    maybe = trimmed
    if "solscan.io" in trimmed.lower() and not re.match(r"(?i)^https?://", trimmed):
        maybe = "https://" + trimmed
    try:
        url = urlsplit(maybe)
    except ValueError:
        return trimmed
    if (url.hostname or "").lower() in SOLSCAN_HOSTS:
        parts = [p for p in url.path.split("/") if p]
        for i, part in enumerate(parts):
            if part in ("account", "address", "token") and i + 1 < len(parts):
                return unquote(parts[i + 1]).strip()
    return trimmed


def _amount(tok):
    m = _AMOUNT_RE.match(tok.replace(",", ""))
    if not m:
        return None
    try:
        v = float(m.group(1))
    except ValueError:
        return None
    return v if 0 < v <= MAX_AMOUNT else None


def inspect_lst_input(raw):
    """Return one of:
    {"ok": True, "target": None | {"symbol": ...} | {"address": ...}, "amount": float|None, "overview": bool}
    {"ok": False, "refused_private": bool, "reason": text}
    """
    text = unicodedata.normalize("NFKC", str(raw or "")).replace("\u00a0", " ").strip()
    if not text:
        return {"ok": True, "target": None, "amount": None, "overview": True}
    if looks_like_secret(text) or (len(text) > 2000 and looks_like_secret(text[:2000])):
        return {"ok": False, "refused_private": True, "reason": REFUSAL_TEXT}
    if len(text) > 300:
        return {"ok": False, "refused_private": False,
                "reason": "That is too long. Send one ticker or one public mint / stake pool address."}
    tokens = text.split()
    amount = None
    if len(tokens) >= 2:
        if _amount(tokens[-1]) is not None:
            amount = _amount(tokens[-1])
            tokens = tokens[:-1]
        elif _amount(tokens[0]) is not None:
            amount = _amount(tokens[0])
            tokens = tokens[1:]
    rest = " ".join(tokens)
    cand = extract_address_candidate(rest)
    if cand != rest and looks_like_secret(cand):
        return {"ok": False, "refused_private": True, "reason": REFUSAL_TEXT}
    parts = cand.split()
    if len(parts) == 1 and is_solana_pubkey(parts[0]):
        return {"ok": True, "target": {"address": parts[0]}, "amount": amount, "overview": False}
    item = find_curated_by_symbol(cand)
    if item:
        return {"ok": True, "target": {"symbol": item["symbol"]}, "amount": amount, "overview": False}
    if amount is None and len(text.split()) == 1 and _amount(text) is not None:
        return {"ok": False, "refused_private": False,
                "reason": "Add the LST too, for example /lst JitoSOL %s." % text}
    return {"ok": False, "refused_private": False,
            "reason": "That is not a known LST ticker or a public Solana mint / stake pool address. Try a ticker "
                      "like JitoSOL, mSOL or bSOL, or paste the public mint. Check for typos, then try again."}
