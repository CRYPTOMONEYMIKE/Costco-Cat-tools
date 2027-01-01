"""Input guard and parser for Volume X-Ray (Telegram).

Accepted: a PUBLIC Solana token mint (or pool address) or an EVM token contract, optionally as a DexScreener, Solscan,
Birdeye, GeckoTerminal, pump.fun or explorer link; or a ticker such as BONK or $WIF (resolved with DexScreener search).
Built-in demo scenarios: "wash", "mixed", "organic".

Refused BEFORE any network call: seed phrases (plain, numbered, with leading prose such as "my seed phrase is ...",
13-word phrases and any 12+ word run), base58 / 64-hex / 128-hex private keys (with or without 0x), JSON keypair files
(including quoted numbers), PEM / xprv / nsec1 secrets. The refused text is never echoed or logged.

The secret detectors are the same hardened set used by the Stake Check Telegram build (covers the gaps Kepler #2
flagged on lst-peg: leading prose, 13 words, quoted numbers, plus 64-hex, 0x 32-byte, PEM, xprv, nsec1).
"""
import json
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from .base58 import ALPHABET_MAP, decode_base58, is_solana_pubkey

SOLSCAN_HOSTS = {"solscan.io", "www.solscan.io"}
BIP39_LENGTHS = (12, 15, 18, 21, 24)
MODE_WORDS = {"stake": "stake", "validator": "validator", "validators": "validator", "vote": "validator",
              "wallet": "wallet", "stakes": "wallet"}

REFUSAL_TEXT = ("That looks like a private key or seed phrase, so it was NOT checked and nothing was sent. "
                "Never share your seed phrase or private key with anyone, including bots. "
                "Stake Check only needs a PUBLIC stake account, validator or wallet address.")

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
        # Bare comma / space separated byte numbers, e.g. "12, 4, 200, ..." (32 or 64 numbers).
        nums = [t for t in re.split(r"[\s,]+", trimmed) if t]
        if len(nums) in (32, 64) and all(re.fullmatch(r"\d{1,3}", n) and int(n) <= 255 for n in nums):
            return True
        return False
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
            # Quoted or unquoted byte numbers, possibly cut off: count number tokens inside the brackets.
            numbers = re.findall(r"\d+", body)
            if len(numbers) >= 32 and all(len(n) <= 3 for n in numbers):
                return True
    return False


def looks_like_hex_secret(raw):
    """64-hex (32-byte seed / EVM key) or 128-hex (64-byte keypair), with or without 0x, anywhere in the text."""
    for tok in re.split(r"[\s,;]+", raw.strip()):
        compact = tok[2:] if tok[:2] in ("0x", "0X") else tok
        if len(compact) in (64, 128) and re.fullmatch(r"[0-9a-fA-F]+", compact):
            return True
    compact = re.sub(r"\s+", "", raw.strip())
    if compact[:2] in ("0x", "0X"):
        compact = compact[2:]
    return len(compact) in (64, 128) and re.fullmatch(r"[0-9a-fA-F]+", compact) is not None


def looks_like_prefixed_secret(raw):
    if re.search(r"-----BEGIN [A-Z ]*PRIVATE KEY-----", raw, re.I):
        return True
    return re.search(r"(?i)(xprv|nsec1)[0-9a-z]{10,}", re.sub(r"\s+", "", raw)) is not None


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
    # Leading prose ("my seed phrase is ...") or a 13-word phrase: any run of 12+ word tokens where most look
    # like BIP-39 words (3-8 letters) is treated as a possible seed phrase.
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
    # Secrets hidden inside a link or joined with / : ? = # & (e.g. solscan.io/token/<64-hex key>).
    if re.search(r"[/?:#&=]", raw):
        for part in re.split(r"[/?:#&=]+", raw):
            part = part.strip()
            if part and (looks_like_hex_secret(part) or looks_like_base58_secret(part)
                         or looks_like_prefixed_secret(part)):
                return True
    return False



SOLSCAN_HOSTS = {"solscan.io", "www.solscan.io"}
LINK_HOSTS = SOLSCAN_HOSTS | {
    "dexscreener.com", "www.dexscreener.com", "birdeye.so", "www.birdeye.so", "geckoterminal.com",
    "www.geckoterminal.com", "pump.fun", "www.pump.fun", "jup.ag", "www.jup.ag", "rugcheck.xyz", "www.rugcheck.xyz",
    "dextools.io", "www.dextools.io", "photon-sol.tinyastro.io", "gmgn.ai", "www.gmgn.ai",
}
SCENARIOS = {"wash": "wash-loop", "wash-loop": "wash-loop", "loop": "wash-loop", "mixed": "mixed-hype",
             "mixed-hype": "mixed-hype", "organic": "organic-tape", "organic-tape": "organic-tape",
             "healthy": "organic-tape"}
EVM_RE = re.compile(r"^0x[a-fA-F0-9]{40}$")
TICKER_RE = re.compile(r"^\$?[A-Za-z0-9][A-Za-z0-9.\-_]{0,19}$")
B58_TOKEN_RE = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,44}")

REFUSAL_TEXT = ("That looks like a private key or seed phrase, so it was NOT checked and nothing was sent. "
                "Never share your seed phrase or private key with anyone, including bots. "
                "Volume X-Ray only needs a PUBLIC token mint address or ticker.")


def _from_link(text):
    """Return the address inside a known explorer / chart link, else None."""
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
    if (url.hostname or "").lower() not in LINK_HOSTS:
        return None
    parts = [unquote(p).strip() for p in url.path.split("/") if p]
    query = url.query or ""
    for p in parts:
        if EVM_RE.match(p):
            return p
    for p in parts:
        if B58_TOKEN_RE.fullmatch(p) and is_solana_pubkey(p):
            return p
    m = re.search(r"(?:^|&)(?:address|token|mint)=([^&]+)", query)
    if m:
        return unquote(m.group(1)).strip()
    return ""


def inspect_volume_input(raw):
    """Return one of:
    {"ok": True, "kind": "usage"}
    {"ok": True, "kind": "scenario", "scenario": id}
    {"ok": True, "kind": "address", "address": str, "chain": "solana" | "evm"}
    {"ok": True, "kind": "ticker", "ticker": str}
    {"ok": False, "refused_private": bool, "reason": text}
    """
    text = unicodedata.normalize("NFKC", str(raw or "")).replace("\u00a0", " ").strip()
    if not text:
        return {"ok": True, "kind": "usage"}
    if looks_like_secret(text) or (len(text) > 2000 and looks_like_secret(text[:2000])):
        return {"ok": False, "refused_private": True, "reason": REFUSAL_TEXT}
    if len(text) > 300:
        return {"ok": False, "refused_private": False,
                "reason": "That is too long. Send one public token mint address or ticker."}
    low = text.lower()
    if low in ("demo", "example", "examples", "scenarios"):
        return {"ok": True, "kind": "scenario", "scenario": "list"}
    if low.startswith("demo ") or low.startswith("scenario "):
        key = low.split(None, 1)[1].strip()
        if key in SCENARIOS:
            return {"ok": True, "kind": "scenario", "scenario": SCENARIOS[key]}
        return {"ok": True, "kind": "scenario", "scenario": "list"}
    linked = _from_link(text)
    cand = text if linked is None else linked
    if cand != text and cand and looks_like_secret(cand):
        return {"ok": False, "refused_private": True, "reason": REFUSAL_TEXT}
    cand = cand.strip().strip(",.;")
    if is_solana_pubkey(cand):
        return {"ok": True, "kind": "address", "address": cand, "chain": "solana"}
    if EVM_RE.match(cand):
        return {"ok": True, "kind": "address", "address": cand, "chain": "evm"}
    if linked is None and len(text.split()) == 1 and TICKER_RE.match(text) and not text.startswith("0x"):
        tick = text[1:] if text.startswith("$") else text
        if tick:
            return {"ok": True, "kind": "ticker", "ticker": tick}
    return {"ok": False, "refused_private": False,
            "reason": "That is not a token mint or ticker I can read. Paste one public Solana token mint (a "
                      "DexScreener or Solscan link also works) or a ticker like BONK. Check for typos, then try again."}
