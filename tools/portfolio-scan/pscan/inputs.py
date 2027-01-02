"""Telegram input handling for /portscan."""
import re
import unicodedata

from .base58 import _js_trim, is_solana_public_key
from .presets import DEMO_PRESETS
from .secret_guard import detect

_SOL_ACCOUNT_RE = re.compile(
    r"(?i)(?:https?://)?(?:www\.)?(?:solscan\.io|explorer\.solana\.com|solana\.fm|solanabeach\.io)"
    r"/account/([1-9A-HJ-NP-Za-km-z]{32,44})")
_STRIP = "<>()[]{}\"'`,.;"

DEMO_ALIASES = {
    "": None,
    "degen": "degen-trench-survivor", "trench": "degen-trench-survivor", "survivor": "degen-trench-survivor",
    "degen-trench-survivor": "degen-trench-survivor", "degen trench survivor": "degen-trench-survivor",
    "clean": "clean-blue-chip", "bluechip": "clean-blue-chip", "blue-chip": "clean-blue-chip",
    "blue chip": "clean-blue-chip", "clean-blue-chip": "clean-blue-chip", "clean blue chip": "clean-blue-chip",
    "risky": "high-risk-red-flag", "risk": "high-risk-red-flag", "redflag": "high-risk-red-flag",
    "red-flag": "high-risk-red-flag", "red flag": "high-risk-red-flag", "high-risk": "high-risk-red-flag",
    "high risk": "high-risk-red-flag", "high-risk-red-flag": "high-risk-red-flag",
    "high risk red flag": "high-risk-red-flag",
}


def extract_wallet(text):
    s = text.strip()
    m = _SOL_ACCOUNT_RE.search(s)
    if m:
        return m.group(1)
    return _js_trim(s.strip(_STRIP))


def parse_input(rest):
    """Classify text after the command. Secrets are checked on the FULL text first."""
    raw = unicodedata.normalize("NFKC", str(rest or "")).replace("\u00a0", " ")
    text = raw.strip()
    if not text:
        return {"kind": "empty"}
    if detect(raw):
        return {"kind": "secret"}
    low = re.sub(r"\s+", " ", text.lower())
    if low in ("demo", "demos"):
        return {"kind": "demo_list"}
    if low.startswith("demo"):
        word = low[4:].strip(" :-=")
        if word in ("", "list"):
            return {"kind": "demo_list"}
        if word in DEMO_ALIASES and DEMO_ALIASES[word]:
            return {"kind": "demo", "demo": DEMO_ALIASES[word]}
        return {"kind": "demo_unknown"}
    wallet = extract_wallet(text)
    if detect(wallet):
        return {"kind": "secret"}
    if is_solana_public_key(wallet) and (len(text.split()) == 1 or _SOL_ACCOUNT_RE.search(text)):
        return {"kind": "wallet", "wallet": wallet}
    return {"kind": "invalid"}


def demo_ids():
    return [p["id"] for p in DEMO_PRESETS]
