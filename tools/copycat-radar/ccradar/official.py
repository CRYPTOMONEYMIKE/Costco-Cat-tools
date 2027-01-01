"""Port of src/lib/official.ts."""
from .jsutil import JS_WS, js_trim, js_upper
import re

OFFICIAL_CCAT_MINT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"

CANONICAL_MINTS = {
    "USDC": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
    "BONK": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
    "CCAT": OFFICIAL_CCAT_MINT,
}

_WS_RUN = re.compile("[" + re.escape(JS_WS) + "]+")


def normalize_ticker(value):
    s = js_trim(value)
    s = re.sub(r"^\$+", "", s)
    s = _WS_RUN.sub(" ", s)
    return js_upper(s)


def is_official_reference_query(raw, classified_mint=None):
    if classified_mint is not None and classified_mint == OFFICIAL_CCAT_MINT:
        return True
    ticker = normalize_ticker(raw)
    return ticker in ("CCAT", "COSTCO CAT", "COSTCOCAT", "COSTCO PUSSY CAT", "COSTCOPUSSYCAT")


def canonical_mint_for_query(normalized_ticker):
    if normalized_ticker in ("COSTCO CAT", "COSTCOCAT", "COSTCO PUSSY CAT", "COSTCOPUSSYCAT"):
        return OFFICIAL_CCAT_MINT
    return CANONICAL_MINTS.get(normalized_ticker)


def is_canonical_mint(mint):
    return mint in CANONICAL_MINTS.values()
