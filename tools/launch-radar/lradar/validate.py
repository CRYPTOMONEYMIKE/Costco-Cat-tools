"""Faithful port of the Launch Radar web app v2 src/lib/validate.ts."""
from .base58 import CA_REGEX, is_valid_solana_ca
from .jsutil import js_trim
from .web_secrets import STOP_MESSAGE, looks_like_wallet_secret


def validate_scan_input(raw):
    if looks_like_wallet_secret(raw):
        return {"ok": False, "error": STOP_MESSAGE, "stopped": True}
    mint = js_trim(raw)
    if not mint:
        return {"ok": False, "error": "Paste a Solana contract address, or tap a FICTIONAL DEMO button.",
                "stopped": False}
    if not CA_REGEX.match(mint) or not is_valid_solana_ca(mint):
        return {"ok": False, "error": "That is not a valid Solana contract address. Use 32\u201344 base58 characters.",
                "stopped": False}
    return {"ok": True, "mint": mint}
