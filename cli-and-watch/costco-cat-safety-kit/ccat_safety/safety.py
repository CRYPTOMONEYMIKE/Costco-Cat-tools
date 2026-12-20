"""Secret guard (zero-echo), defanging and display cleaning for the Costco Cat Safety Kit.

Pure standard library.  Nothing in this module ever returns, prints or logs the secret text
it detects: callers only learn *that* something looked like a secret.
"""
import base64
import os
import re

STOP_TEXT = (
    "Stop! That looks like a seed phrase or private key.\n\n"
    "This tool did not read it, save it, check it or repeat it. Never paste your seed phrase "
    "or private key into any chat, bot, website, app or command line.\n\n"
    "If this was your real recovery phrase or key, move your funds to a new wallet with a new "
    "phrase as soon as you can, and clear your clipboard (copy some normal text)."
)

_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_MAP = {c: i for i, c in enumerate(_B58_ALPHABET)}
HEX_KEY_RE = re.compile(r"(?<![0-9A-Za-z])(?:0x)?(?:[0-9a-fA-F]{64}|[0-9a-fA-F]{128})(?![0-9A-Za-z])")
JSON_ARRAY_RE = re.compile(r"\[(?:\s*\d{1,3}\s*,){31,63}\s*\d{1,3}\s*\]")
SEED_KEYWORD_RE = re.compile(
    r"(?i)\b(seed\s*phrase|private\s*key|secret\s*key|recovery\s*phrase|mnemonic|keypair|seed\s*words|backup\s*phrase)\b")
PEM_PRIVATE_RE = re.compile(
    r"-----BEGIN (?:[A-Z0-9]+ )*(?:PRIVATE KEY|ENCRYPTED PRIVATE KEY)-----")
WIF_RE = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[5KL][1-9A-HJ-NP-Za-km-z]{50,51}(?![1-9A-HJ-NP-Za-km-z])")
XPRV_RE = re.compile(r"(?<![A-Za-z0-9])(?:xprv|yprv|zprv|tprv|uprv|vprv)[1-9A-HJ-NP-Za-km-z]{100,112}(?![A-Za-z0-9])")


def _load_bip39():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "bip39_english.txt")
    try:
        with open(path, encoding="utf-8") as f:
            return frozenset(w.strip().lower() for w in f if w.strip())
    except OSError:
        return frozenset()


BIP39_WORDS = _load_bip39()


def b58decode(s):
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
    raw = b58decode(tok)
    return raw is not None and len(raw) == 64


def _is_b64_64byte(tok):
    if not (80 <= len(tok) <= 90) or not re.fullmatch(r"[A-Za-z0-9+/=_-]+", tok):
        return False
    try:
        padded = tok + ("=" * ((4 - len(tok) % 4) % 4))
        return len(base64.b64decode(padded.replace("-", "+").replace("_", "/"), validate=True)) == 64
    except Exception:
        return False


def _json_keypair(text):
    for m in JSON_ARRAY_RE.finditer(text):
        nums = [int(x) for x in re.findall(r"\d{1,3}", m.group(0))]
        if len(nums) in (32, 64) and all(n <= 255 for n in nums):
            return True
    return False


def bip39_runs(text, min_run=12):
    """Return list of (start_word_index, length) for runs of >= min_run consecutive BIP39 words."""
    if not BIP39_WORDS:
        return []
    toks = re.findall(r"[A-Za-z]+", str(text or "").lower())
    runs, run, start = [], 0, 0
    for i, t in enumerate(toks):
        if t in BIP39_WORDS:
            if run == 0:
                start = i
            run += 1
        else:
            if run >= min_run:
                runs.append((start, run))
            run = 0
    if run >= min_run:
        runs.append((start, run))
    return runs


def find_bip39_run(text, min_run=12):
    runs = bip39_runs(text, min_run)
    return max((n for _, n in runs), default=0)


def _calldata_context(text, m):
    """A 64-hex word directly after a 4-byte selector + argument words is calldata, not a key."""
    before = text[max(0, m.start() - 12):m.start()].lower()
    tok = m.group(0)
    if tok.lower().startswith("0x"):
        # 0x + 8 hex selector ... ; calldata arguments are preceded by hex
        return False
    # bare hex: look back for an 0x-prefixed blob this token belongs to
    j = m.start()
    k = j
    while k > 0 and text[k - 1] in "0123456789abcdefABCDEF":
        k -= 1
    if k >= 2 and text[k - 2:k].lower() == "0x" and (j - k) >= 8:
        return True
    return "calldata" in before


def detect_secret(text, allow_calldata=False):
    """Return a short kind label if text looks like wallet secret material, else None.
    The returned label never contains any of the input."""
    body = str(text or "")
    if not body.strip():
        return None
    if _json_keypair(body):
        return "json-keypair"
    if PEM_PRIVATE_RE.search(body):
        return "pem-private-key"
    if XPRV_RE.search(body):
        return "extended-private-key"
    for m in HEX_KEY_RE.finditer(body):
        if allow_calldata and _calldata_context(body, m):
            continue
        return "hex-private-key"
    if find_bip39_run(body, 12):
        return "seed-phrase"
    words = [w for w in re.split(r"[\s,;]+", body.strip()) if w]
    if len(words) in (12, 15, 18, 21, 24) and all(re.fullmatch(r"[A-Za-z]+", w) for w in words):
        bip = sum(1 for w in words if w.lower() in BIP39_WORDS)
        if bip >= (len(words) * 3 + 3) // 4:
            return "seed-phrase"
    toks = [t.strip("\"'[](){}") for t in re.split(r"[\s,;]+", body)]
    if any(_is_b58_64byte(t) or _is_b64_64byte(t) for t in toks if t):
        return "base58-private-key"
    if WIF_RE.search(body):
        return "wif-private-key"
    if SEED_KEYWORD_RE.search(body):
        rest = SEED_KEYWORD_RE.sub(" ", body)
        bip = sum(1 for w in re.findall(r"[a-z]+", rest.lower()) if w in BIP39_WORDS)
        if bip >= 6:
            return "seed-phrase"
        if re.search(r"(?<![0-9A-Za-z])(?:0x)?[0-9a-fA-F]{40,}(?![0-9A-Za-z])", rest):
            return "private-key"
    return None


def mask_banned_words(text):
    """Mask standing-rule banned words that could arrive inside attacker-controlled text."""
    return _BANNED_WORD_RE.sub(lambda m: m.group(0)[0] + "*" * (len(m.group(0)) - 1), str(text or ""))


_BANNED_WORD_RE = re.compile(r"(?i)(scam\w*|rug(?:s|ged|pull\w*)?|avoid\w*|doxxed|fraud\w*)")


def clean_text(text, max_len=None):
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", "", str(text or ""))
    if max_len and len(s) > max_len:
        s = s[:max_len] + "..."
    return mask_banned_words(s)


_SCHEME_RE = re.compile(r"(?i)\b(https?|hxxps?|fxps?)://")


def defang_url(url):
    """hxxps://evil[.]com/path - never clickable when pasted anywhere."""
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
    host = host.replace(".", "[.]").replace("\u3002", "[.]")
    tail = tail.replace(".", "[.]") if re.search(r"(?i)(hxxps?://|[a-z0-9-]+\.[a-z]{2,})", tail) else tail
    out = head + host + tail
    out = re.sub(r"(?<![\[\w])\b(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})\b", r"\1[.]\2[.]\3[.]\4", out)
    return clean_text(out, 220)
