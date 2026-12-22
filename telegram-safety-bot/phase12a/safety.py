"""Shared safety utilities for Phase 12A (/admincheck, /scamcheck, /sendcheck).

Adapted from the Phase 11B/11C safety module; adds BIP39 word-list seed detection for pasted messages.

Covers:
  * Base58 encode / decode (pure stdlib)
  * Ed25519 on-curve validation (pure stdlib) to distinguish personal wallets from PDAs
  * Secret-paste detection (seed phrases, 64-byte raw/base58 private keys, hex keys, JSON keypair arrays)
  * Banned-word & AI-giveaway checks + attacker-controlled text masking
"""

import base64
import os
import re
from datetime import datetime
from zoneinfo import ZoneInfo

PT_TZ = ZoneInfo("America/Los_Angeles")
NFA_LINE = "Read-only safety check. Not financial advice (NFA) — always verify on-chain before acting. Not affiliated with Costco Wholesale. 🛡️🐈"

SECRET_WARNING = (
    "🛑 Stop! That looks like a seed phrase or private key. "
    "NEVER paste a seed phrase or private key anywhere — not here, not in any chat, and not on any website. "
    "If you already pasted it in a public chat, move your funds to a brand-new wallet right away. 🚨"
)

# Standing-rule banned words & AI giveaways (must never appear in member-facing output)
BANNED_WORDS = [
    "scam",
    "rug",
    "avoid",
    "doxxed",
    "fraud",
    "zero minimum holding threshold",
]

AI_GIVEAWAYS = [
    "delve",
    "tapestry",
    "game-changer",
    "game changer",
    "in conclusion",
    "it's important to note",
    "navigate the",
    "landscape of",
]

_BANNED_WORD_RE = re.compile(
    r"(?i)(?:scam\w*|rug(?:s|ged|pull\w*)?|avoid\w*|doxxed|fraud\w*|zero minimum holding threshold)"
)

_EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF\U00002B00-\U00002BFF\U00002300-\U000023FF]"
)

_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_MAP = {c: i for i, c in enumerate(_B58_ALPHABET)}
_B58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]+$")

_HEX_KEY_RE = re.compile(r"(?<![0-9A-Za-z])(?:0x)?([0-9a-fA-F]{64}|[0-9a-fA-F]{128})(?![0-9A-Za-z])")
_JSON_ARRAY_RE = re.compile(r"\[(?:\s*\d{1,3}\s*,){31,63}\s*\d{1,3}\s*\]")
_SEED_KEYWORD_RE = re.compile(r"(?i)\b(seed\s*phrase|private\s*key|secret\s*key|recovery\s*phrase|mnemonic|keypair)\b")
_SEED_PREFIX_RE = re.compile(r"(?i)^(seed|private|secret|mnemonic|recovery)\b")

# Ed25519 curve constants for pure-Python on-curve check
_ED25519_P = (1 << 255) - 19
_ED25519_D = (-121665 * pow(121666, _ED25519_P - 2, _ED25519_P)) % _ED25519_P


def now_pt_str():
    """Current timestamp formatted in Pacific Time (America/Los_Angeles)."""
    return datetime.now(PT_TZ).strftime("%b %d, %Y %I:%M %p %Z")


def format_ts_pt(unix_ts):
    """Format a Unix timestamp in Pacific Time."""
    if unix_ts is None:
        return "unknown time"
    try:
        return datetime.fromtimestamp(int(unix_ts), tz=PT_TZ).strftime("%b %d, %Y %I:%M %p %Z")
    except Exception:
        return "unknown time"


def short(addr, n=4):
    """Compact display of a Solana address or signature."""
    s = str(addr or "")
    if len(s) <= n * 2 + 3:
        return s
    return f"{s[:n]}…{s[-n:]}"


def b58encode(data):
    """Pure-stdlib Base58 encoder."""
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("b58encode expects bytes")
    if not data:
        return ""
    num = int.from_bytes(data, "big")
    chars = []
    while num > 0:
        num, rem = divmod(num, 58)
        chars.append(_B58_ALPHABET[rem])
    leading_zeros = 0
    for b in data:
        if b == 0:
            leading_zeros += 1
        else:
            break
    return ("1" * leading_zeros) + "".join(reversed(chars))


def b58decode(text):
    """Pure-stdlib Base58 decoder. Returns bytes or raises ValueError."""
    s = str(text or "").strip()
    if not s or not _B58_RE.match(s):
        raise ValueError("Invalid base58 characters")
    num = 0
    for ch in s:
        num = num * 58 + _B58_MAP[ch]
    leading_ones = 0
    for ch in s:
        if ch == "1":
            leading_ones += 1
        else:
            break
    raw = num.to_bytes((num.bit_length() + 7) // 8, "big") if num > 0 else b""
    return (b"\x00" * leading_ones) + raw


def is_on_ed25519_curve(pubkey_bytes):
    """Return True iff 32-byte pubkey_bytes is a valid compressed Ed25519 point.

    In Solana, normal user wallet addresses are on the Ed25519 curve, while
    Program Derived Addresses (PDAs) are intentionally off-curve.
    """
    if not isinstance(pubkey_bytes, (bytes, bytearray)) or len(pubkey_bytes) != 32:
        return False
    p = _ED25519_P
    y = int.from_bytes(pubkey_bytes, "little")
    sign_bit = (y >> 255) & 1
    y &= (1 << 255) - 1
    if y >= p:
        return False
    y2 = (y * y) % p
    u = (y2 - 1) % p
    v = (_ED25519_D * y2 + 1) % p
    if v == 0:
        return False
    x2 = (u * pow(v, p - 2, p)) % p
    if x2 == 0:
        return sign_bit == 0
    # Euler's criterion: x2 is a quadratic residue mod p iff x2^((p-1)/2) == 1 (mod p)
    return pow(x2, (p - 1) // 2, p) == 1


def validate_solana_pubkey(text):
    """Validate a 32-byte base58 Solana public key.

    Returns (pubkey_str, pubkey_bytes, is_on_curve) or (None, None, False).
    """
    s = str(text or "").strip()
    if not (32 <= len(s) <= 44) or not _B58_RE.match(s):
        return None, None, False
    try:
        raw = b58decode(s)
    except ValueError:
        return None, None, False
    if len(raw) != 32:
        return None, None, False
    return s, raw, is_on_ed25519_curve(raw)


def _word_tokens(text):
    return [w for w in re.split(r"[\s,;]+", text or "") if w]


def _mnemonic_like(text, min_words=12):
    """Detect space- or comma-separated seed phrases."""
    words = _word_tokens(text)
    if words and words[0].startswith("/"):
        words = words[1:]
    if len(words) < min_words:
        return False
    alpha = [w for w in words if re.fullmatch(r"[A-Za-z]{2,10}", w)]
    return len(alpha) >= min_words and len(alpha) >= 0.8 * len(words)


def _is_b58_64byte(tok):
    """True if token is an 86-90 char base58 string decoding to 64 bytes (Solana private key)."""
    t = str(tok or "").strip().rstrip("/.,;)")
    if not re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{86,90}", t):
        return False
    try:
        return len(b58decode(t)) == 64
    except ValueError:
        return False


def _is_b64_64byte_raw_key(tok):
    """True if token is a base64 string decoding to exactly 64 bytes (raw secret keypair)."""
    t = str(tok or "").strip()
    if len(t) < 84 or len(t) > 92:
        return False
    if not re.fullmatch(r"[A-Za-z0-9+/=_-]+", t):
        return False
    try:
        padded = t + ("=" * ((4 - len(t) % 4) % 4))
        raw = base64.b64decode(padded.replace("-", "+").replace("_", "/"), validate=True)
        return len(raw) == 64
    except Exception:
        return False



def _load_bip39():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bip39_english.txt")
    try:
        with open(path, encoding="utf-8") as f:
            return frozenset(w.strip().lower() for w in f if w.strip())
    except OSError:
        return frozenset()


BIP39_WORDS = _load_bip39()


def find_bip39_run(text, min_run=12):
    """Return the longest run length of consecutive BIP39 English words found (>= min_run), else 0.

    Handles space, comma, newline and numbered-list separators ("1. apple 2. zoo").
    """
    if not BIP39_WORDS:
        return 0
    toks = re.findall(r"[A-Za-z]+", str(text or "").lower())
    best = run = 0
    for t in toks:
        if t in BIP39_WORDS:
            run += 1
            best = max(best, run)
        else:
            run = 0
    return best if best >= min_run else 0


def looks_like_secret(text, context="generic"):
    """True if text looks like a seed phrase, raw private key, or JSON keypair array.

    NEVER echo or log the input when this returns True.

    Phase 12A change: in message contexts ("scamcheck", "admincheck", "message") a plain run of
    English words is NOT treated as a seed (a pasted DM is normal text). There, seeds are detected
    by runs of 12+ BIP39 English words, explicit seed/key wording followed by key material, hex
    keys, 64-byte base58/base64 keys and JSON keypair arrays.
    """
    s = str(text or "")
    if not s.strip():
        return False

    stripped = s.strip()
    if stripped.startswith("/"):
        parts = stripped.split(None, 1)
        body = parts[1].strip() if len(parts) > 1 else ""
    else:
        body = stripped

    if not body:
        return False
    message_ctx = context in ("scamcheck", "admincheck", "message")

    # 1. JSON byte-array keypair (Solana CLI id.json format: [12, 34, ...])
    if _JSON_ARRAY_RE.search(body):
        return True

    # 2. Hex private key (64 or 128 hex chars, with or without 0x)
    if _HEX_KEY_RE.search(body):
        return True

    # 3. Explicit key/seed wording followed by key-like material
    if _SEED_PREFIX_RE.search(body) or _SEED_KEYWORD_RE.search(body):
        rest = re.sub(
            r"(?i)\b(seed\s*phrase|private\s*key|secret\s*key|recovery\s*phrase|mnemonic|keypair|seed|private|secret|recovery)\b",
            " ",
            body,
        )
        if (
            _mnemonic_like(rest, 6)
            or _HEX_KEY_RE.search(rest)
            or _JSON_ARRAY_RE.search(rest)
            or any(_is_b58_64byte(t) or _is_b64_64byte_raw_key(t) for t in _word_tokens(rest))
        ):
            # In message contexts "enter your seed phrase: word word ..." still counts; a lure that
            # merely ASKS for a seed phrase without listing words does not.
            return True

    # 4. Seed phrase
    if message_ctx:
        if find_bip39_run(body, 12):
            return True
    else:
        if _mnemonic_like(body, 12):
            return True
        if context in ("presign", "drain", "sendcheck") and _mnemonic_like(body, 6):
            return True

    # 5. Raw 64-byte base58 or base64 private key
    if context in ("presign", "drain") or message_ctx or context == "sendcheck":
        for tok in _word_tokens(body):
            if _is_b58_64byte(tok) or _is_b64_64byte_raw_key(tok):
                return True

    return False


def find_banned_words(text):
    """Return any standing-rule banned words or AI-giveaway phrases found in text."""
    low = re.sub(r"\s+", " ", str(text or "").lower())
    return [w for w in BANNED_WORDS + AI_GIVEAWAYS if w in low]


def mask_banned_words(text):
    """Mask any banned words that could come from untrusted/on-chain data (e.g. memos or token labels)."""
    s = str(text or "")
    return _BANNED_WORD_RE.sub(lambda m: m.group(0)[0] + "*" * (len(m.group(0)) - 1), s)


def sanitize_untrusted_text(text, max_len=80):
    """Sanitize attacker-controlled on-chain strings (memos, token symbols): strip links/@, mask banned words."""
    s = str(text or "").strip()
    s = re.sub(r"(?i)(https?://|www\.|t\.me/)\S*", "[link hidden]", s)
    s = s.replace("@", "")
    s = re.sub(r"[\x00-\x1f\x7f]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = mask_banned_words(s)
    s = re.sub(r"(?i)(private[ _-]?key|seed\s*phrase)", "[hidden]", s)
    if len(s) > max_len:
        s = s[: max_len - 1] + "…"
    return s


def count_emojis(text):
    """Count emoji characters in text."""
    return len(_EMOJI_RE.findall(str(text or "")))
