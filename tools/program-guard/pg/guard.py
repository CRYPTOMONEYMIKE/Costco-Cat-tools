"""Input guard for Program Guard.

Only a public Solana Program ID (base58, decodes to 32 bytes), a Solscan account link, or a known program name is
accepted. Seed phrases (incl. numbered words), base58 / 64-hex / 128-hex private keys (with or without 0x), JSON
keypair files, PEM / xprv / nsec1 secrets are refused BEFORE any network call. The refused text is never echoed or logged.

Port of the Kepler #2 approved program-guard web v2 secretGuard.ts (which includes the v1 polish item #4:
64-char hex keys), plus PEM / xprv / nsec1 and numbered-seed checks used by the other Telegram tools.
"""
import json
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from .base58 import ALPHABET_MAP, decode_base58, is_solana_pubkey

SOLSCAN_HOSTS = {"solscan.io", "www.solscan.io"}
BIP39_LENGTHS = (12, 15, 18, 21, 24)

KNOWN_PROGRAMS = [
    ("Jupiter Lock", "LocpQgucEQHbqNABEYvBvwoxCPsSbG91A1QaQhQQqjn", "Token lock and vesting vaults"),
    ("Streamflow", "strmRqUCoQUgGUan5YhzUZa6KqdzwX5L6FpUxfmKg5m", "Streaming payments and vesting"),
    ("Marinade Finance", "MarBmsSgKXdrN1egZf5sqe1TMai9K1rChYNDJgjq7aD", "Liquid staking for SOL"),
    ("SPL Stake Pool", "SPoo1Ku8WFXoNDMHPsrGSTSG1Y47rzgn41SLUNakuHy", "Shared stake-pool program"),
    ("Raydium AMM v4", "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8", "Classic Raydium swap pools"),
    ("Squads v4", "SQDS4ep65T869zMMBKyuUq6aD6EgTu8psMjkvj52pCf", "Multisig program used as an admin"),
]
_ALIASES = {
    "jupiter lock": 0, "jupiterlock": 0, "jup lock": 0,
    "streamflow": 1,
    "marinade": 2, "marinade finance": 2,
    "spl stake pool": 3, "stake pool": 3,
    "raydium": 4, "raydium amm": 4, "raydium amm v4": 4, "raydium v4": 4,
    "squads": 5, "squads v4": 5, "squads multisig": 5,
}

REFUSAL_TEXT = ("That looks like a private key or seed phrase, so it was NOT checked and nothing was sent. "
                "Never share your seed phrase or private key with anyone, including bots. "
                "Program Guard only needs a PUBLIC Program ID.")


def _is_byte(v):
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 255


def looks_like_json_keypair(raw):
    trimmed = raw.strip()
    if not (trimmed.startswith("[") or trimmed.startswith("{")):
        return False
    try:
        parsed = json.loads(trimmed)
        if isinstance(parsed, list) and len(parsed) >= 8 and all(_is_byte(x) for x in parsed):
            return True
        if isinstance(parsed, dict):
            for key in ("secretKey", "secret", "privateKey", "keypair"):
                value = parsed.get(key)
                if isinstance(value, list) and len(value) >= 8 and all(_is_byte(x) for x in value):
                    return True
    except ValueError:
        numbers = re.findall(r"\d+", trimmed)
        if "[" in trimmed and len(numbers) >= 32:
            return True
    return False


def looks_like_hex_secret(raw):
    """64-hex (32-byte seed / EVM key) or 128-hex (64-byte keypair), with or without 0x."""
    compact = re.sub(r"\s+", "", raw.strip())
    if compact[:2] in ("0x", "0X"):
        compact = compact[2:]
    return len(compact) in (64, 128) and re.fullmatch(r"[0-9a-fA-F]+", compact) is not None


def looks_like_prefixed_secret(raw):
    trimmed = raw.strip()
    compact = re.sub(r"\s+", "", trimmed)
    if re.search(r"-----BEGIN [A-Z ]*PRIVATE KEY-----", trimmed, re.I):
        return True
    if re.search(r"(?i)\b(xprv|nsec1)[0-9a-z]{10,}", compact):
        return True
    return re.match(r"(?i)^(xprv|nsec1)", compact) is not None


def looks_like_base58_secret(raw):
    compact = re.sub(r"\s+", "", raw.strip())
    if len(compact) < 64 or not all(ch in ALPHABET_MAP for ch in compact):
        return False
    if 87 <= len(compact) <= 88:
        return True
    decoded = decode_base58(compact)
    return decoded is not None and len(decoded) >= 64


def looks_like_seed_phrase(raw):
    words = []
    for token in re.split(r"[\s,;]+", raw.strip()):
        token = re.sub(r"^\d+\s*[-:.)]\s*", "", token)
        token = re.sub(r"^\d+[-:.)]", "", token)
        token = re.sub(r"[^a-zA-Z]", "", token)
        if token:
            words.append(token)
    if len(words) not in BIP39_LENGTHS:
        return False
    return all(len(w) >= 2 for w in words)


def _secret(raw):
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


def known_program(text):
    key = " ".join(re.sub(r"[^a-z0-9 ]+", " ", text.lower()).split())
    idx = _ALIASES.get(key)
    if idx is None:
        return None
    name, pid, _ = KNOWN_PROGRAMS[idx]
    return name, pid


def inspect_program_input(raw):
    """Return {"ok": True, "program_id": p, "label": name|None} or
    {"ok": False, "reason": text, "refused_private": bool, "usage": bool}."""
    text = unicodedata.normalize("NFKC", str(raw or "")).strip()
    if not text:
        return {"ok": False, "refused_private": False, "usage": True, "reason": "usage"}
    if len(text) > 2000:
        secret = _secret(text[:2000]) or looks_like_json_keypair(text)
        return {"ok": False, "refused_private": secret, "usage": False,
                "reason": REFUSAL_TEXT if secret else "That is too long. Send one public Program ID."}
    if _secret(text):
        return {"ok": False, "refused_private": True, "usage": False, "reason": REFUSAL_TEXT}
    candidate = extract_address_candidate(text)
    if candidate != text and _secret(candidate):
        return {"ok": False, "refused_private": True, "usage": False, "reason": REFUSAL_TEXT}
    parts = candidate.split()
    if len(parts) == 1 and is_solana_pubkey(parts[0]):
        label = next((n for n, pid, _ in KNOWN_PROGRAMS if pid == parts[0]), None)
        return {"ok": True, "program_id": parts[0], "label": label}
    known = known_program(candidate)
    if known:
        return {"ok": True, "program_id": known[1], "label": known[0]}
    return {"ok": False, "refused_private": False, "usage": False,
            "reason": "That is not a Program ID. A Solana Program ID is a public address, usually 32 to 44 letters "
                      "and numbers. Check for typos, then try again. You can also type a known name, like "
                      "/program Squads v4."}
