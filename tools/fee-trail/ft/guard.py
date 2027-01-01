"""Input guard and parser for Fee Trail (Telegram).

Accepted: a PUBLIC Pump.fun coin mint, optionally as a pump.fun, DexScreener, Solscan, Birdeye or GeckoTerminal link.
Built-in offline demos: "demo single", "demo sharing", "demo locked".

Refused BEFORE any network call: seed phrases (plain 12/15/18/21/24 incl. numbered lists, leading prose such as
"my seed phrase is ...", prefixed phrases, 13-word phrases and any 12+ word run), base58 / 64-hex / 128-hex private
keys (with or without 0x), JSON keypair files (including quoted numbers), PEM / xprv / yprv / zprv / nsec1 secrets,
and secrets hidden inside links. The refused text is never echoed or logged.

The secret detectors are the hardened set used by the Volume X-Ray / Stake Check Telegram builds (covers the gaps
Kepler #2 flagged on fee-trail v1: 15/18/21-word phrases and numbered lists, plus the later Telegram hardening).
"""
import json
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from .base58 import ALPHABET_MAP, decode_base58

BIP39_LENGTHS = (12, 15, 18, 21, 24)

REFUSAL_TEXT = ("That looks like a private key or seed phrase, so it was NOT checked and nothing was sent. "
                "Never share your seed phrase or private key with anyone, including bots. "
                "Fee Trail only needs a PUBLIC coin address (mint).")
INVALID_TEXT = ("That is not a coin address I can read. Paste one public Pump.fun coin mint (a pump.fun, DexScreener "
                "or Solscan link also works). Check for typos, then try again.")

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


LINK_HOSTS = {
    "pump.fun", "www.pump.fun", "solscan.io", "www.solscan.io", "dexscreener.com", "www.dexscreener.com",
    "birdeye.so", "www.birdeye.so", "geckoterminal.com", "www.geckoterminal.com", "explorer.solana.com",
}
B58_TOKEN_RE = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,44}")
DEMOS = {"single": "single", "creator": "single", "sharing": "sharing-open", "split": "sharing-open",
         "sharing-open": "sharing-open", "open": "sharing-open", "locked": "sharing-locked",
         "sharing-locked": "sharing-locked", "community": "sharing-locked"}


def is_solana_pubkey(value):
    trimmed = (value or "").strip()
    if not (32 <= len(trimmed) <= 44):
        return False
    decoded = decode_base58(trimmed)
    return decoded is not None and len(decoded) == 32


def _from_link(text):
    maybe = text
    if not re.match(r"(?i)^https?://", maybe):
        if re.match(r"(?i)^(?:www\.)?(?:" + "|".join(re.escape(h) for h in sorted(LINK_HOSTS)) + r")/", maybe):
            maybe = "https://" + maybe
        else:
            return None
    try:
        url = urlsplit(maybe)
    except ValueError:
        return None
    host = (url.hostname or "").lower()
    if host not in LINK_HOSTS:
        return ""
    parts = [unquote(p).strip() for p in url.path.split("/") if p]
    low = [p.lower() for p in parts]
    # Prefer the segment right after a known marker (token / coin / account / solana).
    for marker in ("coin", "token", "account"):
        if marker in low:
            i = low.index(marker)
            if i + 1 < len(parts) and B58_TOKEN_RE.fullmatch(parts[i + 1]):
                return parts[i + 1]
    if "solana" in low:
        i = low.index("solana")
        if i + 1 < len(parts) and B58_TOKEN_RE.fullmatch(parts[i + 1]):
            return parts[i + 1]
    for p in parts:
        if B58_TOKEN_RE.fullmatch(p) and is_solana_pubkey(p):
            return p
    m = re.search(r"(?:^|&)(?:address|token|mint)=([^&]+)", url.query or "")
    if m:
        return unquote(m.group(1)).strip()
    return ""


def inspect_fee_trail_input(raw):
    """Return one of:
    {"ok": True, "kind": "usage"}
    {"ok": True, "kind": "demo", "demo": id or "list"}
    {"ok": True, "kind": "mint", "mint": str}
    {"ok": False, "refused_private": bool, "reason": text}
    """
    text = unicodedata.normalize("NFKC", str(raw or "")).replace("\u00a0", " ").strip()
    if not text:
        return {"ok": True, "kind": "usage"}
    if looks_like_secret(text) or (len(text) > 2000 and looks_like_secret(text[:2000])):
        return {"ok": False, "refused_private": True, "reason": REFUSAL_TEXT}
    if len(text) > 300:
        return {"ok": False, "refused_private": False, "reason": "That is too long. Send one public coin mint address."}
    low = text.lower()
    if low in ("demo", "demos", "example", "examples"):
        return {"ok": True, "kind": "demo", "demo": "list"}
    if low.startswith("demo ") or low.startswith("example "):
        key = low.split(None, 1)[1].strip()
        return {"ok": True, "kind": "demo", "demo": DEMOS.get(key, "list")}
    linked = _from_link(text)
    cand = text if linked is None else linked
    if cand != text and cand and looks_like_secret(cand):
        return {"ok": False, "refused_private": True, "reason": REFUSAL_TEXT}
    cand = cand.strip().strip(",.;")
    if is_solana_pubkey(cand):
        return {"ok": True, "kind": "mint", "mint": cand}
    return {"ok": False, "refused_private": False, "reason": INVALID_TEXT}
