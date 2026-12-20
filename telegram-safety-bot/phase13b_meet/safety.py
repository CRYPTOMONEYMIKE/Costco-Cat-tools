"""Secret-paste guard, defanging and display cleaning for Phase 13B /meet (stdlib only)."""
import base64
import os
import re

STOP_TEXT = (
    "🛑 Stop! That looks like a seed phrase or private key.\n\n"
    "I did not read it, save it, check it or repeat it. Never paste your seed phrase or private key "
    "into any chat, bot, website or meeting invite.\n\n"
    "If this was your real recovery phrase or key, move your funds to a new wallet with a new phrase "
    "as soon as you can.\n\n"
    "To check a meeting link, send only the link or the invite text, for example:\n"
    "/meet zoom.us/j/1234567890"
)

_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_MAP = {c: i for i, c in enumerate(_B58_ALPHABET)}
_HEX_KEY_RE = re.compile(r"(?<![0-9A-Za-z])(?:0x)?(?:[0-9a-fA-F]{64}|[0-9a-fA-F]{128})(?![0-9A-Za-z])")
_JSON_ARRAY_RE = re.compile(r"\[(?:\s*\d{1,3}\s*,){31,63}\s*\d{1,3}\s*\]")
_SEED_KEYWORD_RE = re.compile(r"(?i)\b(seed\s*phrase|private\s*key|secret\s*key|recovery\s*phrase|mnemonic|keypair|seed\s*words|backup\s*phrase)\b")


def _load_bip39():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bip39_english.txt")
    try:
        with open(path, encoding="utf-8") as f:
            return frozenset(w.strip().lower() for w in f if w.strip())
    except OSError:
        return frozenset()


BIP39_WORDS = _load_bip39()


def _b58decode(s):
    n = 0
    for ch in s:
        if ch not in _B58_MAP:
            return None
        n = n * 58 + _B58_MAP[ch]
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    pad = len(s) - len(s.lstrip("1"))
    return b"\x00" * pad + raw


def _is_b58_64byte(tok):
    if not (80 <= len(tok) <= 95):
        return False
    raw = _b58decode(tok)
    return raw is not None and len(raw) == 64


def _is_b64_64byte(tok):
    if not (80 <= len(tok) <= 90) or not re.fullmatch(r"[A-Za-z0-9+/=_-]+", tok):
        return False
    try:
        padded = tok + ("=" * ((4 - len(tok) % 4) % 4))
        return len(base64.b64decode(padded.replace("-", "+").replace("_", "/"), validate=True)) == 64
    except Exception:
        return False


def find_bip39_run(text, min_run=12):
    """Longest run of consecutive BIP39 English words (>= min_run), else 0. Numbered lists allowed."""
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


def _strip_cmd(s):
    s = s.strip()
    if s.startswith("/"):
        parts = s.split(None, 1)
        return parts[1].strip() if len(parts) > 1 else ""
    return s


def looks_like_secret(text):
    """True if text looks like a seed phrase, raw private key or JSON keypair array.
    Message context: a pasted invite is normal English, so seeds are caught by runs of 12+ BIP39
    words, key/seed wording plus key material, hex keys, 64-byte base58/base64 keys and JSON arrays.
    NEVER echo or log the input when this returns True."""
    body = _strip_cmd(str(text or ""))
    if not body:
        return False
    if _JSON_ARRAY_RE.search(body):
        return True
    if _HEX_KEY_RE.search(body):
        return True
    if find_bip39_run(body, 12):
        return True
    toks = re.split(r"[\s,;]+", body)
    if any(_is_b58_64byte(t) or _is_b64_64byte(t) for t in toks if t):
        return True
    if _SEED_KEYWORD_RE.search(body):
        rest = _SEED_KEYWORD_RE.sub(" ", body)
        words = re.findall(r"[a-z]+", rest.lower())
        bip = sum(1 for w in words if w in BIP39_WORDS)
        if bip >= 6:
            return True
    return False


_BANNED_WORD_RE = re.compile(r"(?i)(scam\w*|rug(?:s|ged|pull\w*)?|avoid\w*|doxxed|fraud\w*)")


def mask_banned_words(text):
    """Mask standing-rule banned words that could arrive inside attacker-controlled text."""
    return _BANNED_WORD_RE.sub(lambda m: m.group(0)[0] + "*" * (len(m.group(0)) - 1), str(text or ""))


def clean_text(text, max_len=None):
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", "", str(text or ""))
    if max_len and len(s) > max_len:
        s = s[:max_len] + "…"
    return mask_banned_words(s)


_SCHEME_RE = re.compile(r"(?i)\b(https?|hxxps?|fxps?)://")


def defang_url(url):
    """hxxps://evil[.]com/path  — never clickable in Telegram. Dots in host, userinfo and any
    embedded URL inside the path/query are bracketed too."""
    s = str(url or "").strip()
    if not s:
        return ""

    def scheme_sub(m):
        w = m.group(1).lower()
        return "hxxps://" if w in ("https", "hxxps") else "hxxp://"
    had_scheme = bool(_SCHEME_RE.match(s))
    s2 = _SCHEME_RE.sub(scheme_sub, s)
    if had_scheme:
        m = re.match(r"(?i)hxxps?://", s2)
        head, rest = s2[:m.end()], s2[m.end():]
    else:
        head, rest = "", s2
    cut = len(rest)
    for ch in "/?#":
        i = rest.find(ch)
        if i != -1:
            cut = min(cut, i)
    host, tail = rest[:cut], rest[cut:]
    host = host.replace(".", "[.]").replace("。", "[.]")
    tail = tail.replace(".", "[.]") if re.search(r"(?i)(hxxps?://|[a-z0-9-]+\.[a-z]{2,})", tail) else tail
    out = head + host + tail
    out = re.sub(r"(?<![\[\w])\b(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})\b", r"\1[.]\2[.]\3[.]\4", out)
    return clean_text(out, 220)


def defang_all_in_text(text):
    """Defang every URL / domain-looking token inside free text (used for echoed phrases)."""
    s = clean_text(text)
    s = _SCHEME_RE.sub(lambda m: "hxxps://" if m.group(1).lower() in ("https", "hxxps") else "hxxp://", s)
    s = re.sub(r"\b([a-zA-Z0-9-]{1,63})\.(?=[a-zA-Z]{2,24}\b)", r"\1[.]", s)
    return s
