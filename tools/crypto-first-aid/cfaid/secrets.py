"""STOP guard (faithful port of crypto-first-aid web src/secrets.ts).

detect_secret(text, field, chain) returns {"kind": ...} or None, exactly like the web detectSecret."""
import re

from .base58 import decode_base58
from .bip39_english import BIP39_ENGLISH as BIP39_WORDS

RE_SOL_KEYPAIR = re.compile(r"\[\s*(?:\d{1,3}\s*,\s*){60,63}\d{1,3}\s*\]")
RE_WIF = re.compile(r"(^|[^1-9A-HJ-NP-Za-km-z])[5KL][1-9A-HJ-NP-Za-km-z]{50,51}(?![1-9A-HJ-NP-Za-km-z])")
RE_XPRV = re.compile(r"\b(?:xprv|yprv|zprv|tprv)[1-9A-HJ-NP-Za-km-z]{100,112}\b", re.ASCII)
RE_PEM = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")
RE_HEX64 = re.compile(r"(^|[^0-9a-fA-F])(0x)?([0-9a-fA-F]{64})(?![0-9a-fA-F])")
RE_MNEMONIC_FIELD = re.compile(
    r"[\"']?(?:mnemonic|seed[ _-]?phrase|seedPhrase|secretKey|private[ _-]?key)[\"']?\s*[:=]\s*[\"']?\s*"
    r"(?:[a-z]{3,8}[\s,]+){11,23}[a-z]{3,8}", re.IGNORECASE)
RE_SOL_SECRET = re.compile(r"(^|[^1-9A-HJ-NP-Za-km-z])([1-9A-HJ-NP-Za-km-z]{86,90})(?![1-9A-HJ-NP-Za-km-z])")

B58_LONG = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def _b58_class(ch):
    return ch in B58_LONG


def is_valid_wif(candidate):
    data = decode_base58(candidate)
    if data is None or len(data) not in (37, 38):
        return False
    return data[0] == 0x80


def looks_like_solana_secret(text):
    for m in RE_SOL_SECRET.finditer(text):
        candidate = m.group(2)
        if not candidate:
            continue
        data = decode_base58(candidate)
        if data is not None and len(data) == 64:
            return True
    return False


def looks_like_hex64(text):
    return RE_HEX64.search(text) is not None


def looks_like_seed_phrase(text, field):
    words = re.findall(r"[a-z]+", text.lower(), re.ASCII)
    if len(words) < 12:
        return False

    def all_bip39(sl):
        return all(w in BIP39_WORDS for w in sl)

    if len(words) in (12, 15, 18, 21, 24) and all_bip39(words):
        return True

    for win in (24, 21, 18, 15, 12):
        if len(words) < win:
            continue
        for i in range(0, len(words) - win + 1):
            sl = words[i:i + win]
            if all_bip39(sl):
                uniq = set(sl)
                if field != "notes" or len(words) <= win + 2 or len(uniq) >= (8 if win == 12 else 12):
                    return True
            uniq = set(sl)
            unique_need = 8 if win == 12 else (12 if win <= 18 else 14)
            if len(uniq) < unique_need:
                continue
            hits = 0
            uniq_bip = set()
            for w in sl:
                if w in BIP39_WORDS:
                    hits += 1
                    uniq_bip.add(w)
            need = {12: 10, 15: 12, 18: 15, 21: 17, 24: 20}[win]
            if hits >= need and len(uniq_bip) >= unique_need:
                return True
    return False


def is_evm_chain(chain):
    return chain in ("ethereum", "base")


def detect_secret(text, field="notes", chain=None):
    if not text:
        return None
    s = text.strip()
    if not s:
        return None

    if RE_SOL_KEYPAIR.search(s):
        return {"kind": "keypair"}
    if RE_PEM.search(s):
        return {"kind": "pem"}
    if RE_XPRV.search(s) or RE_MNEMONIC_FIELD.search(s):
        return {"kind": "xprv"}

    for m in RE_WIF.finditer(s):
        raw = m.group(0)
        key = raw if raw[0] in "5KL" else raw[1:]
        if is_valid_wif(key):
            return {"kind": "wif"}

    if looks_like_seed_phrase(s, field):
        return {"kind": "seed"}

    if field == "txHash":
        compact = re.sub(r"\s+", "", s)
        if re.fullmatch(r"[0-9a-fA-F]{64}", compact):
            return {"kind": "hex64"}
        evm_tx = re.fullmatch(r"0x[0-9a-fA-F]{64}", compact) is not None
        base58_long = re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{86,90}", compact) is not None

        if chain == "solana":
            if evm_tx or looks_like_hex64(s):
                return {"kind": "hex64"}
            if re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{64,90}", compact):
                return None
            if looks_like_solana_secret(s):
                return {"kind": "solana-secret"}
            return None

        if is_evm_chain(chain):
            if evm_tx:
                return None
            if base58_long or looks_like_solana_secret(s):
                return {"kind": "solana-secret"}
            if looks_like_hex64(s):
                return {"kind": "hex64"}
            return None

        if evm_tx or looks_like_hex64(s):
            return {"kind": "hex64"}
        if base58_long or looks_like_solana_secret(s):
            return {"kind": "solana-secret"}
        return None

    if looks_like_hex64(s):
        return {"kind": "hex64"}
    if looks_like_solana_secret(s):
        return {"kind": "solana-secret"}
    return None


def is_secret_paste(text, field="notes", chain=None):
    return detect_secret(text, field, chain) is not None


def paste_contains_secret(pasted, current_value, field, chain):
    return (is_secret_paste(pasted, field, chain)
            or is_secret_paste("%s%s" % (current_value, pasted), field, chain))
