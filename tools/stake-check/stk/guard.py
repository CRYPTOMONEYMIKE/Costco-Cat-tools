"""Input guard and parser for Stake Check.

Accepted: a public Solana stake account address, a validator vote account, a validator identity (node) address, or a
wallet address (its native stake accounts are then listed), optionally as a Solscan link. An optional first word
"stake", "validator" or "wallet" forces that view (e.g. "/stake validator <vote account>").

Refused BEFORE any network call: seed phrases (plain, numbered, with leading prose such as "my seed phrase is ...",
13-word phrases and any 12+ word run), base58 / 64-hex / 128-hex private keys (with or without 0x), JSON keypair files
(including quoted numbers), PEM / xprv / nsec1 secrets. The refused text is never echoed or logged.

The web v3 Secret-Input Guard only caught 12-24 word phrases, 32/64-byte JSON arrays and 64-byte base58 keys. The
Telegram guard also covers the gaps Kepler #2 flagged on the sister lst-peg tool (leading prose, 13 words, quoted
numbers) plus the extra formats required for Telegram (64-hex, 0x 32-byte, PEM, xprv, nsec1, prefixed phrases).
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
    return (looks_like_json_keypair(raw) or looks_like_prefixed_secret(raw) or looks_like_hex_secret(raw)
            or looks_like_base58_secret(raw) or looks_like_seed_phrase(raw))


def extract_address_candidate(raw):
    """Pull the address out of a Solscan /account/, /address/ or /token/ link."""
    trimmed = raw.strip()
    maybe = trimmed
    if "solscan.io" in trimmed.lower() and not re.match(r"(?i)^https?://", trimmed):
        maybe = "https://" + trimmed
    try:
        url = urlsplit(maybe)
    except ValueError:
        return trimmed
    if (url.hostname or "").lower() in SOLSCAN_HOSTS:
        parts = [p for p in url.path.split("/") if p]
        for i, part in enumerate(parts):
            if part in ("account", "address", "token") and i + 1 < len(parts):
                return unquote(parts[i + 1]).strip()
    return trimmed


def inspect_stake_input(raw):
    """Return one of:
    {"ok": True, "address": None | str, "mode": "auto" | "stake" | "validator" | "wallet"}
    {"ok": False, "refused_private": bool, "reason": text}
    """
    text = unicodedata.normalize("NFKC", str(raw or "")).replace("\u00a0", " ").strip()
    if not text:
        return {"ok": True, "address": None, "mode": "auto"}
    if looks_like_secret(text) or (len(text) > 2000 and looks_like_secret(text[:2000])):
        return {"ok": False, "refused_private": True, "reason": REFUSAL_TEXT}
    if len(text) > 300:
        return {"ok": False, "refused_private": False,
                "reason": "That is too long. Send one public stake account, validator or wallet address."}
    mode = "auto"
    tokens = text.split()
    if len(tokens) >= 1 and tokens[0].lower().rstrip(":") in MODE_WORDS and (len(tokens) > 1 or not is_solana_pubkey(tokens[0])):
        mode = MODE_WORDS[tokens[0].lower().rstrip(":")]
        tokens = tokens[1:]
        if not tokens:
            return {"ok": True, "address": None, "mode": mode}
    rest = " ".join(tokens)
    cand = extract_address_candidate(rest)
    if cand != rest and looks_like_secret(cand):
        return {"ok": False, "refused_private": True, "reason": REFUSAL_TEXT}
    parts = cand.split()
    if len(parts) == 1 and is_solana_pubkey(parts[0]):
        return {"ok": True, "address": parts[0], "mode": mode}
    return {"ok": False, "refused_private": False,
            "reason": "That is not a public Solana address. Paste one stake account, validator vote account or wallet "
                      "address (a Solscan link also works). Check for typos, then try again."}
