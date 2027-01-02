"""Faithful port of the Launch Radar web app v2 src/lib/secrets.ts (the web STOP guard)."""
import json
import re

from .base58 import MAX_INPUT_CHARS, is_solana_secret_key, is_wif_private_key
from .bip39_english import BIP39_ENGLISH as BIP39

STOP_MESSAGE = ("STOP. That looks like a seed phrase or private key. The box was cleared and nothing was sent. "
                "This radar never needs wallet secrets. Paste only a public Solana contract address.")

HEX_SECRET = re.compile(r"(?:^|[^a-fA-F0-9])(?:0x)?(?:[a-fA-F0-9]{128}|[a-fA-F0-9]{64})(?:$|[^a-fA-F0-9])")
JSON_ARRAY = re.compile(r"\[[^\[\]]{2,2048}\]")
BASE58_TOKEN = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,90}")
_ALPHA = re.compile(r"^[a-z]+$")
_DIGITS = re.compile(r"^\d{1,3}$")


def _js_len(s):
    return len(s.encode("utf-16-le")) // 2


def words_of(text):
    s = re.sub(r"[^a-z\s]", " ", text.lower())
    return [w for w in re.split(r"\s+", s) if w]


def has_seed_phrase(text):
    words = words_of(text)
    if len(words) < 12:
        return False
    if len(words) in (12, 24) and all(_ALPHA.match(w) for w in words):
        return True
    for size in (24, 12):
        if len(words) < size:
            continue
        for i in range(0, len(words) - size + 1):
            if all(w in BIP39 for w in words[i:i + size]):
                return True
    return False


def _is_byte_array(values):
    if len(values) not in (32, 64):
        return False
    return all(isinstance(v, (int, float)) and not isinstance(v, bool) and float(v).is_integer() and 0 <= v <= 255
               for v in values)


def parse_json_keypair(candidate):
    trimmed = candidate.strip()
    if not trimmed.startswith("[") or not trimmed.endswith("]"):
        return False
    try:
        parsed = json.loads(trimmed)
        return isinstance(parsed, list) and _is_byte_array(parsed)
    except ValueError:
        parts = [p.strip() for p in trimmed[1:-1].split(",")]
        parts = [p for p in parts if p]
        if len(parts) not in (32, 64):
            return False
        return all(_DIGITS.match(p) and 0 <= int(p) <= 255 for p in parts)


def find_json_keypair(text):
    if parse_json_keypair(text):
        return True
    return any(parse_json_keypair(m) for m in JSON_ARRAY.findall(text))


def find_wif_or_secret(text):
    return any(is_wif_private_key(t) or is_solana_secret_key(t) for t in BASE58_TOKEN.findall(text))


def looks_like_wallet_secret(raw):
    text = raw if raw is not None else ""
    if not text.strip():
        return False
    if _js_len(text) > MAX_INPUT_CHARS:
        return True
    if has_seed_phrase(text):
        return True
    if HEX_SECRET.search(" " + text + " "):
        return True
    if find_json_keypair(text):
        return True
    if find_wif_or_secret(text):
        return True
    return False
