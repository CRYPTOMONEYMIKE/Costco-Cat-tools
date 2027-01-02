"""Input guard for Fee Meter (Telegram).

Fee Meter is a fee calculator: it never needs a wallet, a key, or a coin address. Seed phrases (incl. numbered,
13-word, leading prose and prefixed), private keys (incl. 64-hex / 0x 32-byte seeds), keypair files (incl. quoted
numbers) and PEM/xprv/nsec1 secrets are refused, never echoed or logged, and the pasted message is deleted when possible.

The secret detectors are the hardened set used by the Fee Trail / Volume X-Ray / Stake Check Telegram builds.
"""
import json
import re
from urllib.parse import unquote

from .base58 import ALPHABET_MAP, decode_base58

BIP39_LENGTHS = (12, 15, 18, 21, 24)

REFUSAL_TEXT = ("That looks like a private key or seed phrase, so nothing was calculated and nothing was sent. "
                "Never share your seed phrase or private key with anyone, including bots. "
                "Fee Meter only needs plain numbers like your trade size and trades per day.")

_SECRET_WORDS = re.compile(r"(?i)\b(seed|mnemonic|recovery|secret|private)\s*(phrase|words?|key)\b|\bseedphrase\b")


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


def looks_like_hex_secret(raw):
    for tok in re.split(r"[\s,;]+", raw.strip()):
        compact = tok[2:] if tok[:2] in ("0x", "0X") else tok
        if len(compact) in (64, 128) and re.fullmatch(r"[0-9a-fA-F]+", compact):
            return True
    compact = re.sub(r"\s+", "", raw.strip())
    if compact[:2] in ("0x", "0X"):
        compact = compact[2:]
    return len(compact) in (64, 128) and re.fullmatch(r"[0-9a-fA-F]+", compact) is not None


def looks_like_prefixed_secret(raw):
    if re.search(r"-----BEGIN", raw, re.I) or re.search(r"(?i)private key", raw):
        return True
    compact = re.sub(r"\s+", "", raw)
    return re.search(r"(?i)(xprv|yprv|zprv|nsec1)[0-9a-z]{10,}", compact) is not None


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
    if len(words) in BIP39_LENGTHS and all(2 <= len(w) <= 12 for w in words):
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
    if _SECRET_WORDS.search(raw) and sum(1 for w in words if 3 <= len(w) <= 8) >= 6:
        return True
    numbered = re.findall(r"(?:^|\s)\d{1,2}\s*[-:.)\]]\s*[A-Za-z]{3,8}", raw)
    return len(numbered) >= 12


def looks_like_secret(raw):
    if (looks_like_json_keypair(raw) or looks_like_prefixed_secret(raw) or looks_like_hex_secret(raw)
            or looks_like_base58_secret(raw) or looks_like_seed_phrase(raw)):
        return True
    if re.search(r"[/?:#&=]", raw):
        for part in re.split(r"[/?:#&=]+", raw):
            part = unquote(part).strip()
            if part and (looks_like_hex_secret(part) or looks_like_base58_secret(part)
                         or looks_like_prefixed_secret(part) or looks_like_json_keypair(part)):
                return True
    return False


