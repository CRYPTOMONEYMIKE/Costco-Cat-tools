"""Port of src/lib/classify.ts."""
import re

from .jsutil import js_trim
from .official import normalize_ticker
from .secrets import looks_like_secret_paste

BASE58_MINT = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
MINT_SHAPED = re.compile(r"^[1-9A-HJ-NP-Za-km-z0OIl]{32,44}$")


def classify_query(inp):
    raw = inp if inp is not None else ""
    trimmed = js_trim(raw)
    if not trimmed:
        return {"kind": "empty", "raw": "", "normalized": "", "display": ""}
    if looks_like_secret_paste(trimmed):
        return {"kind": "blocked", "raw": "", "normalized": "", "display": ""}
    without_dollar = js_trim(re.sub(r"^\$+", "", trimmed))
    if BASE58_MINT.match(without_dollar):
        return {"kind": "mint", "raw": trimmed, "normalized": without_dollar, "display": without_dollar}
    if MINT_SHAPED.match(without_dollar) and len(without_dollar) >= 32:
        return {"kind": "invalid", "raw": trimmed, "normalized": "", "display": ""}
    ticker = normalize_ticker(trimmed)
    return {"kind": "ticker", "raw": trimmed, "normalized": ticker,
            "display": ticker if ticker.startswith("$") else "$" + ticker}


def is_solana_mint(value):
    return BASE58_MINT.match(js_trim(value)) is not None
