"""Port of src/lib/secrets.ts (Safety Hub web STOP guard)."""
import json
import re

from .base58 import is_solana_secret_key, is_wif_private_key
from .bip39_english import BIP39_ENGLISH as BIP39
from .jsutil import JS_S, js_lower, js_trim
from .whatwg import parse_url

EVM_PRIVKEY = re.compile(r"(?:^|[^a-fA-F0-9])0x[a-fA-F0-9]{64}(?:$|[^a-fA-F0-9])")
BARE_HEX_64 = re.compile(r"(?:^|[^a-fA-F0-9])[a-fA-F0-9]{64}(?:$|[^a-fA-F0-9])")
JSON_ARRAY = re.compile(r"\[[^\[\]]{8,400}\]")
BASE58_TOKEN = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,90}")
_SPLIT_WS = re.compile(JS_S + "+")
_NOT_AZ_WS = re.compile("[^a-z" + JS_S[1:-1] + "]")
_TX_PATH = re.compile("/(tx|transaction)/", re.I | re.A)
_INT_1_3 = re.compile(r"^\d{1,3}$", re.A)

EXPLORER_HOSTS = [
    "etherscan.io",
    "basescan.org",
    "arbiscan.io",
    "polygonscan.com",
    "bscscan.com",
    "optimistic.etherscan.io",
    "snowtrace.io",
    "solscan.io",
    "explorer.solana.com",
    "solana.fm",
]


def words_of(text):
    s = _NOT_AZ_WS.sub(" ", js_lower(text))
    return [w for w in _SPLIT_WS.split(s) if w]


def has_bip39_phrase(text):
    words = words_of(text)
    if len(words) < 12:
        return False
    if len(words) in (12, 24) and all(w in BIP39 for w in words):
        return True
    for size in (24, 12):
        if len(words) < size:
            continue
        for i in range(0, len(words) - size + 1):
            if all(w in BIP39 for w in words[i:i + size]):
                return True
    return False


def _is_byte_array(values):
    if len(values) != 64:
        return False
    for v in values:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return False
        if isinstance(v, float) and (v != v or v in (float("inf"), float("-inf")) or not v.is_integer()):
            return False
        if v < 0 or v > 255:
            return False
    return True


def _reject_constant(_c):
    raise ValueError("non-JSON constant")


def parse_json_keypair(candidate):
    trimmed = js_trim(candidate)
    if not trimmed.startswith("[") or not trimmed.endswith("]"):
        return False
    try:
        parsed = json.loads(trimmed, parse_constant=_reject_constant)
        return isinstance(parsed, list) and _is_byte_array(parsed)
    except (ValueError, RecursionError):
        parts = [p.strip("".join([])) for p in trimmed[1:-1].split(",")]
        parts = [js_trim(p) for p in parts]
        parts = [p for p in parts if p]
        if len(parts) != 64:
            return False
        for part in parts:
            if not _INT_1_3.match(part):
                return False
            value = int(part)
            if value < 0 or value > 255:
                return False
        return True


def find_json_keypair(text):
    if parse_json_keypair(text):
        return True
    matches = JSON_ARRAY.findall(text)
    return any(parse_json_keypair(m) for m in matches)


def is_explorer_tx_url(text):
    u = parse_url(js_trim(text))
    if not u.get("ok"):
        return False
    host = js_lower(u.get("hostname") or "")
    known = any(host == e or host.endswith("." + e) for e in EXPLORER_HOSTS)
    return known and bool(_TX_PATH.search(u.get("pathname") or ""))


def find_base58_secret(text):
    tokens = BASE58_TOKEN.findall(text)
    return any(is_solana_secret_key(t) or is_wif_private_key(t) for t in tokens)


def find_wif(text):
    tokens = BASE58_TOKEN.findall(text)
    return any(is_wif_private_key(t) for t in tokens)


def detect_secret(text):
    text = "" if text is None else text
    if not js_trim(text):
        return None
    if has_bip39_phrase(text):
        return {"kind": "bip39", "label": "12/24-word recovery phrase"}
    explorer_tx = is_explorer_tx_url(text)
    if not explorer_tx and (EVM_PRIVKEY.search(" " + text + " ") or BARE_HEX_64.search(" " + text + " ")):
        return {"kind": "evm-privkey", "label": "EVM private key or 64-hex secret"}
    if find_json_keypair(text):
        return {"kind": "json-keypair", "label": "JSON keypair array"}
    if find_wif(text):
        return {"kind": "wif", "label": "WIF private key"}
    if find_base58_secret(text):
        return {"kind": "solana-secret", "label": "Solana secret key"}
    return None


STOP_MESSAGE = ("STOP. That looks like a seed phrase or private key. The hub cleared the box and did not send "
                "anything. Real tools never need your secret words or keys. A 64-hex EVM transaction hash can trigger "
                "this safely \u2014 paste the explorer URL instead.")
