"""Secret redaction + standing-rule word checks for the weekly recap.

Logs can contain pasted secrets (seed phrases, private keys, bot tokens). Nothing read from a log
is ever copied into a draft as-is: addresses are only counted, never printed, and every draft is
passed through redact_secrets() as a final safety net.
"""
import re

REDACTED = "[redacted]"

_SECRET_PATTERNS = [
    # Telegram bot tokens: 123456789:AA...
    re.compile(r"\b\d{6,12}:[A-Za-z0-9_-]{30,}\b"),
    # EVM private keys / 32-byte hex secrets (64 hex chars, with or without 0x)
    re.compile(r"\b(?:0x)?[a-fA-F0-9]{64}\b"),
    # Solana secret keys are base58 and ~87-88 chars (public addresses are 32-44, so they are kept for counting)
    re.compile(r"\b[1-9A-HJ-NP-Za-km-z]{80,90}\b"),
    # key=value / key: value secrets
    re.compile(r"(?i)\b(private[ _-]?key|secret[ _-]?key|seed(?:[ _-]?phrase)?|mnemonic|api[ _-]?key|"
               r"bot[ _-]?token|password|passwd|bearer)\b\s*[:=]\s*\S+"),
    # PEM blocks
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
    # xprv / extended private keys
    re.compile(r"\b(?:xprv|yprv|zprv|tprv)[1-9A-HJ-NP-Za-km-z]{50,120}\b"),
]

# A run of 12+ short lowercase words looks like a BIP-39 seed phrase.
_SEED_RUN_RE = re.compile(r"\b(?:[a-z]{3,8}\s+){11,}[a-z]{3,8}\b")
# Phase 10B review fix: also catch shorter runs (6+) and capitalised seed words, plus comma-separated seeds.
_SEED_RUN_ANY_RE = re.compile(r"\b(?:[A-Za-z]{3,8}[\s,;]+){5,}[A-Za-z]{3,8}\b")


def redact_secrets(text):
    """Replace anything that looks like a secret with [redacted]. Never raises."""
    s = str(text or "")
    for pat in _SECRET_PATTERNS:
        s = pat.sub(REDACTED, s)
    s = _SEED_RUN_RE.sub(REDACTED, s)
    return s


def looks_like_secret(text):
    s = str(text or "")
    return redact_secrets(s) != s


BANNED_WORDS = ["scam", "rug", "avoid", "doxxed", "zero minimum holding threshold"]
AI_GIVEAWAYS = ["delve", "tapestry", "game-changer", "game changer", "in conclusion", "it's important to note",
                "navigate the", "landscape of"]


def scrub_label(text, max_len=40):
    """Make a log-derived label (category / command name) safe to print: redact secrets, mask banned words,
    drop @ and control characters, and cap the length. Phase 10B review fix."""
    s = redact_secrets(str(text or ""))
    # Labels are short log fragments, so a run of 6+ seed-style words (any case) is treated as a partial seed phrase.
    s = _SEED_RUN_ANY_RE.sub(REDACTED, s)
    for w in BANNED_WORDS:
        s = re.sub(re.escape(w), lambda m: m.group(0)[0] + "*" * (len(m.group(0)) - 1), s, flags=re.I)
    s = s.replace("@", "")
    s = "".join(ch for ch in s if ch.isprintable())
    s = re.sub(r"\s+", " ", s).strip()
    return s[:max_len]


def find_banned_words(text):
    low = re.sub(r"\s+", " ", str(text or "").lower())
    return [w for w in BANNED_WORDS + AI_GIVEAWAYS if w in low]


_EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF\U00002B00-\U00002BFF\U00002300-\U000023FF]"
)


def count_emojis(text):
    return len(_EMOJI_RE.findall(str(text or "")))


def x_weighted_length(text):
    """X counts most characters as 1 and emoji / wide characters as 2. URLs count as 23."""
    s = str(text or "")
    urls = re.findall(r"https?://\S+", s)
    for u in urls:
        s = s.replace(u, "")
    n = 23 * len(urls)
    for ch in s:
        o = ord(ch)
        if ch in ("\ufe0f", "\u200d"):
            continue
        n += 1 if (o <= 4351 or 8192 <= o <= 8205 or 8208 <= o <= 8223 or 8242 <= o <= 8247) else 2
    return n
