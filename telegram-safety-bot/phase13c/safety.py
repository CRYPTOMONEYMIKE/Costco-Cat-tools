"""Shared safety helpers for Phase 13C (/repocheck and /locks).

Design rules:
  * Secret-paste Stop! guard ALWAYS runs BEFORE any length check or truncation
    and NEVER echoes the user's input.
  * Never silently truncate oversized input into a clean/safe verdict.
  * All Telegram replies are capped <= 3,900 characters.
  * Defang untrusted URLs before printing so no clickable lure links appear.
  * Timestamps are formatted in both UTC and PT (America/Los_Angeles).
"""

import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

PT_TZ = ZoneInfo("America/Los_Angeles")
UTC_TZ = timezone.utc

MAX_TELEGRAM_CHARS = 3900

NFA_LINE = (
    "Read-only safety check. Not financial advice (NFA) — always double-check before "
    "running code or buying tokens. Not affiliated with Costco Wholesale. 🛡️🐈"
)

SECRET_WARNING = (
    "🛑 STOP! That looks like a private key, seed phrase, or secret token. 🚨\n\n"
    "1. Delete that message from the chat right now. 🧹\n"
    "2. NEVER paste private keys, seed phrases, or API tokens in any chat or website. 🔒\n"
    "3. If a wallet key or seed phrase was pasted here, treat that wallet as exposed and move "
    "your funds to a brand-new wallet with a brand-new seed phrase. 🏃\n"
    "4. If that was a GitHub, npm, PyPI, or API token, revoke and rotate it right away. 🔑\n"
    "5. For /repocheck and /locks you only ever need a public repo URL, package name, or public token mint. ✅\n\n"
    "⚠️ Watch out for anyone who DMs you offering to \"recover\" funds — that is almost always a second trap. 🙅\n\n"
    + NFA_LINE
)

# Banned-word masking for untrusted external text (repo descriptions, token names)
_BANNED_WORD_RE = re.compile(
    r"(?i)(?:scam\w*|rug(?:s|ged|pull\w*)?|avoid\w*|doxxed|fraud\w*|zero minimum holding threshold)"
)

# Secret detection patterns
_HEX_KEY_RE = re.compile(r"(?<![0-9A-Za-z])(?:0x)?([0-9a-fA-F]{64}|[0-9a-fA-F]{128})(?![0-9A-Za-z])")
_JSON_ARRAY_RE = re.compile(r"\[(?:\s*\d{1,3}\s*,){11,63}\s*\d{1,3}\s*\]")
_SEED_KEYWORD_RE = re.compile(
    r"(?i)\b(seed\s*phrase|seed|private\s*key|secret\s*key|recovery\s*phrase|mnemonic|keypair)\b"
)
_API_TOKEN_RE = re.compile(
    r"(?<![0-9A-Za-z_-])(?:"
    r"ghp_[A-Za-z0-9]{20,}|"
    r"gho_[A-Za-z0-9]{20,}|"
    r"github_pat_[A-Za-z0-9_]{20,}|"
    r"npm_[A-Za-z0-9]{20,}|"
    r"pypi-[A-Za-z0-9_-]{30,}|"
    r"AKIA[0-9A-Z]{16}|"
    r"sk-(?:proj-|ant-)?[A-Za-z0-9_-]{24,}"
    r")(?![0-9A-Za-z_-])"
)

_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_MAP = {c: i for i, c in enumerate(_B58_ALPHABET)}
EVM_ADDR_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")


def strip_command(text: str) -> str:
    s = str(text or "").strip()
    if s.startswith("/"):
        parts = s.split(None, 1)
        s = parts[1].strip() if len(parts) > 1 else ""
    return s


def _tokens(text: str) -> list[str]:
    return [w for w in re.split(r"[\s,;]+", text or "") if w]


def b58decode_len(token: str) -> int:
    if not token or not re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]+", token):
        return -1
    num = 0
    for ch in token:
        num = num * 58 + _B58_MAP[ch]
    raw = num.to_bytes((num.bit_length() + 7) // 8, "big") if num else b""
    leading_zeros = len(token) - len(token.lstrip("1"))
    return leading_zeros + len(raw)


def _mnemonic_like(text: str, min_words: int) -> bool:
    words = _tokens(text)
    if len(words) < min_words:
        return False
    alpha = [w for w in words if re.fullmatch(r"[A-Za-z]{2,10}", w)]
    return len(alpha) >= min_words and len(alpha) >= 0.8 * len(words)


def looks_like_secret(text: str) -> bool:
    """Return True if raw input looks like a private key, seed phrase, keypair, or API token.

    MUST be called on the FULL raw input BEFORE any truncation. Never echo input when True.
    """
    body = strip_command(text)
    if not body:
        return False
    if _API_TOKEN_RE.search(body):
        return True
    if _JSON_ARRAY_RE.search(body):
        return True
    if _HEX_KEY_RE.search(body):
        return True
    if _SEED_KEYWORD_RE.search(body):
        rest = _SEED_KEYWORD_RE.sub(" ", body)
        if _mnemonic_like(rest, 6) or _HEX_KEY_RE.search(rest):
            return True
        for t in _tokens(rest):
            if 86 <= len(t) <= 90 and b58decode_len(t) == 64:
                return True
    if _mnemonic_like(body, 12):
        return True
    for t in _tokens(body):
        if 86 <= len(t) <= 90 and b58decode_len(t) == 64:
            return True
    return False


def is_valid_solana_mint(addr: str) -> bool:
    """Strict Solana base58 mint validation (32-44 chars, decodes to exactly 32 bytes)."""
    s = str(addr or "").strip()
    if not (32 <= len(s) <= 44):
        return False
    return b58decode_len(s) == 32


def is_evm_address(addr: str) -> bool:
    return bool(EVM_ADDR_RE.match(str(addr or "").strip()))


def short_addr(addr: str, n: int = 4) -> str:
    s = str(addr or "")
    return s if len(s) <= n * 2 + 3 else f"{s[: n + 2]}…{s[-n:]}"


def sanitize_untrusted(text: str, max_len: int = 120) -> str:
    """Clean untrusted repo/token text: collapse whitespace, mask banned words, cap length."""
    s = re.sub(r"[\r\n\t]+", " ", str(text or "")).strip()
    s = re.sub(r"\s{2,}", " ", s)
    s = _BANNED_WORD_RE.sub("[redacted]", s)
    if len(s) > max_len:
        s = s[: max_len - 1].rstrip() + "…"
    return s


def defang_url(url: str) -> str:
    """Defang a URL so Telegram never renders it as a clickable link."""
    s = str(url or "").strip()
    if not s:
        return ""
    s = re.sub(r"^https://", "hxxps://", s, flags=re.IGNORECASE)
    s = re.sub(r"^http://", "hxxp://", s, flags=re.IGNORECASE)
    # Defang dots in the host portion only (or whole string if no scheme)
    m = re.match(r"^(hxxps?://)([^/?#]+)(.*)$", s)
    if m:
        host = m.group(2).replace(".", "[.]")
        return f"{m.group(1)}{host}{m.group(3)}"
    return s.replace(".", "[.]")


def format_ts_utc_pt(ts) -> str:
    """Format a unix timestamp (seconds or ms) in both UTC and PT."""
    try:
        val = int(ts)
        if val <= 0:
            return "permanent / no unlock date"
        if val > 10**12:
            val //= 1000
        dt_utc = datetime.fromtimestamp(val, tz=UTC_TZ)
        dt_pt = dt_utc.astimezone(PT_TZ)
        return (
            f"{dt_utc.strftime('%b %d, %Y %H:%M UTC')} "
            f"({dt_pt.strftime('%b %d, %Y %I:%M %p %Z')})"
        )
    except Exception:
        return "unknown time"


def now_utc_pt_str() -> str:
    dt_utc = datetime.now(UTC_TZ)
    dt_pt = dt_utc.astimezone(PT_TZ)
    return (
        f"{dt_utc.strftime('%b %d, %Y %H:%M UTC')} "
        f"({dt_pt.strftime('%b %d, %Y %I:%M %p %Z')})"
    )


def cap_reply(text: str, max_chars: int = MAX_TELEGRAM_CHARS) -> str:
    """Guarantee Telegram reply stays <= max_chars (default 3,900) while keeping NFA footer."""
    s = str(text or "")
    if len(s) <= max_chars:
        return s
    note = "\n… (trimmed for Telegram length) …\n\n"
    footer = NFA_LINE
    if footer in s:
        budget = max_chars - len(note) - len(footer)
        if budget > 80:
            head = s[:budget].rstrip()
            return f"{head}{note}{footer}"
    return s[: max_chars - 24].rstrip() + "\n… (trimmed)"
