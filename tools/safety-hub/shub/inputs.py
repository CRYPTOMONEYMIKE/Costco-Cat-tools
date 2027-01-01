"""Telegram input handling for /safetyhub.

Accepts whatever a member pastes: a Solana CA, a 0x wallet, a $TICKER, a crypto URL / domain, or a demo name.
Secrets are checked on the FULL text first (web STOP guard + shared Telegram guard), before anything is parsed or
logged. Nothing is ever fetched: the hub is local-only, exactly like the web app."""
import re
import unicodedata

from . import demos, secret_guard

MAX_INPUT = 2000

DEMO_ALIASES = {
    "phishing": "phishing", "phish": "phishing", "url": "phishing", "link": "phishing", "phishing url": "phishing",
    "solana": "solana", "sol": "solana", "mint": "solana", "solana mint": "solana", "ca": "solana",
    "evm": "evm", "eth": "evm", "wallet": "evm", "evm wallet": "evm", "0x": "evm",
}
DEMO_VALUES = {d["id"]: d["value"] for d in demos.DEMOS}


def normalize(text):
    return unicodedata.normalize("NFKC", str(text or "")).replace("\u00a0", " ")


def is_secret(text):
    return secret_guard.is_secret(text)


def parse_input(rest):
    """kinds: empty | secret | demo_list | demo | demo_unknown | checklist | tools | input | too_long"""
    raw = str(rest or "")
    norm = normalize(raw)
    text = norm.strip()
    if not text:
        return {"kind": "empty"}
    if is_secret(raw) or is_secret(norm):
        return {"kind": "secret"}
    low = re.sub(r"\s+", " ", text.lower())
    if low in ("demo", "demos", "demo list", "samples"):
        return {"kind": "demo_list"}
    if re.match(r"^demo[\s:\-=]", low):
        word = low[4:].strip(" :-=")
        if word in ("", "list"):
            return {"kind": "demo_list"}
        if word in DEMO_ALIASES:
            demo = DEMO_ALIASES[word]
            return {"kind": "demo", "demo": demo, "value": DEMO_VALUES[demo]}
        return {"kind": "demo_unknown"}
    if low in ("checklist", "check list"):
        return {"kind": "checklist"}
    if low in ("tools", "tool list", "launchpad"):
        return {"kind": "tools"}
    if len(text) > MAX_INPUT:
        return {"kind": "too_long"}
    return {"kind": "input", "value": text}
