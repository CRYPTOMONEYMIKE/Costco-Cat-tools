"""Classify what a member pasted after /signdecoder (port of web lib/input.ts, plus demos and Solscan links)."""
import re
import unicodedata

from .base58 import decode_base58, is_base58
from .decode_tx import try_decode_transaction_bytes
from .scenarios import SCENARIOS, find_scenario
from .secret_guard import STOP_MESSAGE, decode_base64, decode_base64_loose, detect_secret, is_base64

MAX_INPUT = 16_384
_SIG_URL_RE = re.compile(r"(?i)(?:https?://)?(?:www\.)?(?:solscan\.io|explorer\.solana\.com)/tx/"
                         r"([1-9A-HJ-NP-Za-km-z]{64,90})")
_WRAP = "\"'" + chr(96)

ERROR_MESSAGE = ("Could not read that as a Solana transaction or signature. Paste a base64/base58 transaction, a "
                 "transaction signature, or a Solscan transaction link. Or try a demo: /signdecoder demo fake-airdrop")


def _is_signature(compact):
    if not is_base58(compact) or not (64 <= len(compact) <= 90):
        return False
    b = decode_base58(compact)
    return b is not None and len(b) == 64


def classify_user_input(raw):
    raw = unicodedata.normalize("NFKC", str(raw or "")).replace("\u00a0", " ")
    trimmed = raw.strip()
    if not trimmed:
        return {"type": "empty"}
    # Secrets are checked on the FULL text before anything else is parsed or sent anywhere.
    secret = detect_secret(trimmed)
    if secret:
        return {"type": "secret", "kind": secret, "warning": STOP_MESSAGE}
    if len(trimmed) > MAX_INPUT:
        return {"type": "error", "message": "That paste is too large to decode safely."}

    words = trimmed.split()
    if words[0].lower() == "demo":
        if len(words) == 1:
            return {"type": "demo-list"}
        scenario = find_scenario(" ".join(words[1:]).lower().replace(" ", "-"))
        if scenario is None:
            return {"type": "error", "message": "Unknown demo. Try: " + " | ".join(s["id"] for s in SCENARIOS)}
        return {"type": "scenario", "id": scenario["id"]}
    scenario = find_scenario(trimmed.lower())
    if scenario is not None and len(words) <= 2:
        return {"type": "scenario", "id": scenario["id"]}

    m = _SIG_URL_RE.search(trimmed)
    if m and _is_signature(m.group(1)):
        return {"type": "signature", "signature": m.group(1)}

    compact = re.sub(r"\s+", "", trimmed)
    # Allow copying with surrounding quotes / code formatting.
    compact = compact.strip(_WRAP)

    if is_base64(compact):
        decoded = decode_base64(compact)
        if decoded is not None and try_decode_transaction_bytes(decoded):
            return {"type": "raw", "bytes": decoded, "encoding": "base64"}

    if is_base58(compact):
        decoded = decode_base58(compact)
        if decoded is not None and len(decoded) == 64:
            return {"type": "signature", "signature": compact}
        if decoded is not None and try_decode_transaction_bytes(decoded):
            return {"type": "raw", "bytes": decoded, "encoding": "base58"}

    # URL-safe base64 or missing padding (some wallets export these).
    if ("-" in compact or "_" in compact or len(compact) % 4 != 0) and re.fullmatch(r"[A-Za-z0-9+/_-]+={0,2}", compact):
        decoded = decode_base64_loose(compact)
        if decoded is not None and try_decode_transaction_bytes(decoded):
            return {"type": "raw", "bytes": decoded, "encoding": "base64"}

    if _is_signature(compact):
        return {"type": "signature", "signature": compact}

    return {"type": "error", "message": ERROR_MESSAGE}
