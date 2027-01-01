"""Input safety helpers for the Phase 16 Durable Nonce & Wallet-Takeover Check.

Pure standard library. Never echoes a pasted secret: the secret guard runs on the FULL,
un-truncated input before anything else looks at it.
"""
from __future__ import annotations

import os
import re
from datetime import datetime, timedelta, timezone

try:  # Low #11: real zone (DST-aware); labels use the zone's own abbreviation (MST in winter)
    from zoneinfo import ZoneInfo
    LOCAL_TZ = ZoneInfo("America/Dawson_Creek")
except Exception:  # pragma: no cover - zoneinfo data missing
    LOCAL_TZ = timezone(timedelta(hours=-7), "MST")

MAX_TELEGRAM_CHARS = 3900

B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_INDEX = {c: i for i, c in enumerate(B58_ALPHABET)}
_SOL_ADDR_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
_TX_URL_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:solscan\.io/tx/|explorer\.solana\.com/tx/|solana\.fm/tx/)"
    r"([1-9A-HJ-NP-Za-km-z]{80,90})",
    re.IGNORECASE,
)
_EXPLORER_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:solscan\.io/account/|explorer\.solana\.com/address/|solana\.fm/address/)"
    r"([1-9A-HJ-NP-Za-km-z]{32,44})",
    re.IGNORECASE,
)

SYSTEM_PROGRAM = "11111111111111111111111111111111"
TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"

NFA_LINE = "ℹ️ Read-only check of public on-chain data. Not financial advice. Costco Cat never asks for your seed phrase or private key."

# --- secret detection -------------------------------------------------------
_SOL_KEYPAIR_RE = re.compile(r"\[\s*\d{1,3}\s*(?:,\s*\d{1,3}\s*){31,}\]")
# 64-hex = 32-byte secret; 128-hex = 64-byte Solana keypair (seed + public key). High #4.
_HEX64_RE = re.compile(r"(?<![0-9a-fA-Fx])(?:0x)?[0-9a-fA-F]{64}(?:[0-9a-fA-F]{64})?(?![0-9a-fA-F])")
_WIF_RE = re.compile(r"\b[5KL][1-9A-HJ-NP-Za-km-z]{50,51}\b")
_XPRV_RE = re.compile(r"\b(?:xprv|yprv|zprv|tprv)[1-9A-HJ-NP-Za-km-z]{100,}")
_PEM_RE = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")
_B58_SECRET_RE = re.compile(r"[1-9A-HJ-NP-Za-km-z]{80,90}")
_SEED_WORDS_HINT = re.compile(r"\b(?:seed|recovery|mnemonic)\s*(?:phrase|words?)\b", re.IGNORECASE)

# Common English filler words (fallback heuristic only, used if the BIP-39 list file is missing).
_COMMON_ENGLISH = {
    "the", "and", "this", "that", "with", "from", "your", "have", "please", "check", "wallet",
    "what", "when", "where", "which", "about", "would", "there", "their", "could", "should",
}


def b58decode(s: str) -> bytes:
    n = 0
    for ch in s:
        if ch not in _B58_INDEX:
            raise ValueError("invalid base58 character")
        n = n * 58 + _B58_INDEX[ch]
    body = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    pad = len(s) - len(s.lstrip("1"))
    return b"\x00" * pad + body


def b58encode(b: bytes) -> str:
    n = int.from_bytes(b, "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = B58_ALPHABET[r] + out
    pad = len(b) - len(b.lstrip(b"\x00"))
    return "1" * pad + out


def is_valid_solana_address(addr: str) -> bool:
    s = (addr or "").strip()
    if not _SOL_ADDR_RE.match(s):
        return False
    try:
        return len(b58decode(s)) == 32
    except ValueError:
        return False


_BIP39_CACHE: set[str] | None = None
_BIP39_LEN_CACHE: dict[int, list[str]] | None = None


def _bip39_words() -> set[str]:
    global _BIP39_CACHE
    if _BIP39_CACHE is None:
        try:
            here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bip39_english.txt")
            with open(here, encoding="utf-8") as fh:
                _BIP39_CACHE = {ln.strip().lower() for ln in fh if ln.strip()}
        except OSError:
            _BIP39_CACHE = set()
    return _BIP39_CACHE


def _bip39_by_len() -> dict[int, list[str]]:
    global _BIP39_LEN_CACHE
    if _BIP39_LEN_CACHE is None:
        d: dict[int, list[str]] = {}
        for w in _bip39_words():
            d.setdefault(len(w), []).append(w)
        _BIP39_LEN_CACHE = d
    return _BIP39_LEN_CACHE


def _within_one_edit(a: str, b: str) -> bool:
    """True if a and b differ by at most one substitution, insertion, deletion or adjacent transposition."""
    if a == b:
        return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        diffs = [i for i in range(la) if a[i] != b[i]]
        if len(diffs) == 1:
            return True
        if len(diffs) == 2 and diffs[1] == diffs[0] + 1:
            i, j = diffs
            return a[i] == b[j] and a[j] == b[i]
        return False
    if la > lb:
        a, b, la, lb = b, a, lb, la
    i = 0
    while i < la and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1:]


def _near_bip39(word: str, bip: set[str]) -> bool:
    if word in bip:
        return True
    lw = len(word)
    by_len = _bip39_by_len()
    for cand_len in (lw - 1, lw, lw + 1):
        for cand in by_len.get(cand_len, ()):
            if _within_one_edit(word, cand):
                return True
    return False


def is_tx_url(text: str) -> bool:
    return bool(_TX_URL_RE.search(text or ""))


def _strip_tx_urls(text: str) -> str:
    """Low #14: a Solscan/Explorer /tx/ link holds an 88-char base58 SIGNATURE (64 bytes). It is public,
    not a secret, so remove such links before the 64-byte base58 secret check."""
    return _TX_URL_RE.sub(" ", text)


def detect_secret_paste(text: str) -> bool:
    """True if the text looks like a seed phrase, private key, keypair array, WIF, xprv or PEM key.

    Call on the FULL input before any truncation. The whole text is scanned (no length cap).
    """
    if not text or not isinstance(text, str):
        return False
    cleaned = re.sub(r"^\s*/[a-zA-Z0-9_]+(?:@\w+)?\s*", "", text)
    if _SOL_KEYPAIR_RE.search(cleaned) or _PEM_RE.search(cleaned) or _XPRV_RE.search(cleaned):
        return True
    if _HEX64_RE.search(cleaned) or _WIF_RE.search(cleaned):
        return True
    for m in _B58_SECRET_RE.finditer(_strip_tx_urls(cleaned)):
        try:
            if len(b58decode(m.group(0))) == 64:
                return True
        except ValueError:
            pass
    words = [w.lower() for w in re.findall(r"[a-zA-Z]+", cleaned)]
    if len(words) >= 11:
        bip = _bip39_words()
        hinted = bool(_SEED_WORDS_HINT.search(cleaned))
        for size in (24, 21, 18, 15, 12):
            if len(words) < size:
                continue
            for i in range(0, len(words) - size + 1):
                win = words[i: i + size]
                if not bip:
                    if (sum(1 for w in win if w in _COMMON_ENGLISH) <= 2 and len(set(win)) >= size - 3
                            and all(3 <= len(w) <= 8 for w in win)):
                        return True
                    continue
                hits = sum(1 for w in win if w in bip)
                if hits == size:
                    return True
                # High #4: one mistyped word in a 12+ word run still counts when the odd word is a
                # near-miss of a BIP-39 word, or the text itself says "seed phrase" / "recovery phrase".
                if hits == size - 1:
                    odd = next(w for w in win if w not in bip)
                    if hinted or (3 <= len(odd) <= 9 and _near_bip39(odd, bip)):
                        return True
        if hinted and bip and sum(1 for w in words if w in bip) >= 8:
            return True
    return False


def extract_address(arg: str) -> str | None:
    """Return the Solana address from a bare address or a Solscan / Explorer / SolanaFM account URL.

    Transaction (/tx/) links return None (handled separately as 'tx_url').
    """
    s = (arg or "").strip()
    if is_tx_url(s):
        return None
    m = _EXPLORER_RE.search(s)
    if m:
        return m.group(1)
    s = s.strip("<>()[]{}.,;'\"")
    return s or None


def short(addr: str | None, n: int = 4) -> str:
    # v4 Medium #3: never crash on a non-string value from a malformed reply.
    if addr is not None and not isinstance(addr, str):
        addr = str(addr) if isinstance(addr, (int, float)) and not isinstance(addr, bool) else "?"
    s = (addr or "").strip()
    if len(s) <= 2 * n + 3:
        return s
    return f"{s[:n]}…{s[-n:]}"


def fmt_pt(ts: int | float | None) -> str:
    if ts is None:
        return "unknown time"
    try:
        return datetime.fromtimestamp(int(ts), LOCAL_TZ).strftime("%b %d, %Y %-I:%M %p %Z")
    except (OverflowError, OSError, ValueError):
        return "unknown time"


def now_pt_str() -> str:
    return datetime.now(LOCAL_TZ).strftime("%b %d, %Y %-I:%M %p %Z")


def clean_text(text: str, max_len: int = 80) -> str:
    s = re.sub(r"[\r\n\t]+", " ", str(text or ""))
    s = re.sub(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", "", s).strip()
    return s if len(s) <= max_len else s[: max_len - 1] + "…"


def enforce_telegram_cap(text: str, limit: int = MAX_TELEGRAM_CHARS) -> str:
    if len(text) <= limit:
        return text
    suffix = "\n… (trimmed for Telegram length)\n" + NFA_LINE
    return text[: max(0, limit - len(suffix))].rstrip() + suffix
