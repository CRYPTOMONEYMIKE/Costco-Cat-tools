"""Faithful port of the bubble-xray web app src/lib/mint.ts."""
import re

from .jsutil import js_trim
from .web_guard import detect_secret

BASE58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]+$")
_MATCH = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,44}")


def is_likely_mint(value):
    m = js_trim(value)
    return 32 <= len(m) <= 44 and BASE58_RE.match(m) is not None


def extract_mint(raw):
    text = js_trim(raw)
    if not text or detect_secret(text):
        return None
    if is_likely_mint(text):
        return text
    matches = _MATCH.findall(text)
    candidates = [m for m in matches if is_likely_mint(m)]
    if not candidates:
        return None
    candidates.sort(key=len, reverse=True)  # JS sort is stable
    return candidates[0]


def mint_validation_error(raw):
    if not js_trim(raw):
        return "Paste a Solana token mint address to scan."
    if detect_secret(raw):
        return "Secret material was blocked. Paste a token mint only."
    if not extract_mint(raw):
        return "That does not look like a Solana mint. Addresses are 32\u201344 base58 characters."
    return None
