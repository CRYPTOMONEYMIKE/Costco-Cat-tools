"""Port of src/lib/detect.ts (Safety Hub web app)."""
import re

from .base58 import is_solana_pubkey
from .jsutil import JS_NOT_S, JS_S, js_lower, js_trim, js_upper
from .web_secrets import detect_secret

EVM_ADDRESS = re.compile(r"^0x[a-fA-F0-9]{40}\Z")
TICKER = re.compile(r"^\$?[A-Za-z][A-Za-z0-9]{1,14}\Z")
_SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I | re.A)
_WS = re.compile(JS_S)
_DOMAIN = re.compile(r"^(?:[a-z0-9-]+\.)+[a-z]{2,}(?::\d+)?(?:[/?#].*)?\Z", re.I | re.A | re.S)
_IPISH = re.compile(r"^\[?[0-9a-f:.]+\]?(?::\d+)?(?:[/?#].*)?\Z", re.I | re.A | re.S)
_BRACKET_IP = re.compile(r"^\[[0-9a-f:.]+\](?::\d+)?(?:[/?#].*)?\Z", re.I | re.A | re.S)
_XN = re.compile(r"xn--", re.I | re.A)


def looks_like_url(text):
    value = js_trim(text)
    if not value:
        return False
    if _SCHEME.search(value):
        return True
    if _WS.search(value):
        return False
    if "/" in value and "." in value:
        return True
    if _DOMAIN.match(value):
        return True
    if _IPISH.match(value) and re.search(r"[.:]", value):
        return True
    if _BRACKET_IP.match(value):
        return True
    if _XN.search(value):
        return True
    if value.startswith("//") and "." in value:
        return True
    return False


def detect_input(raw):
    normalized = js_trim(raw)
    if not normalized:
        return {"kind": "empty", "raw": raw, "normalized": normalized, "tool": None, "label": "Waiting for input"}
    if detect_secret(normalized):
        return {"kind": "secret", "raw": raw, "normalized": "", "tool": None, "label": "Secret blocked"}
    if looks_like_url(normalized):
        return {"kind": "url", "raw": raw, "normalized": normalized, "tool": "xray", "label": "Crypto URL / domain"}
    if EVM_ADDRESS.match(normalized):
        return {"kind": "evm", "raw": raw, "normalized": js_lower(normalized), "tool": "wallet",
                "label": "EVM 0x wallet"}
    if is_solana_pubkey(normalized):
        return {"kind": "solana", "raw": raw, "normalized": normalized, "tool": "rug-check",
                "label": "Solana mint or wallet"}
    if TICKER.match(normalized):
        return {"kind": "ticker", "raw": raw, "normalized": js_upper(re.sub(r"^\$", "", normalized)),
                "tool": "copycat", "label": "Ticker keyword"}
    return {"kind": "unknown", "raw": raw, "normalized": normalized, "tool": None, "label": "Unrecognized input"}


PLACEHOLDER = "Paste a Solana CA, 0x wallet, ticker, or crypto URL to route & inspect..."
JS_NOT_S = JS_NOT_S  # exported for reuse
