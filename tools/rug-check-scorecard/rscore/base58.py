"""Faithful port of the Rug-Check Scorecard web app src/lib/base58.ts (mint validation, web STOP guard, link parsing)."""
import re
from urllib.parse import parse_qsl, urlsplit

from .jsutil import js_trim

BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
BASE58_MAP = {ch: i for i, ch in enumerate(BASE58_ALPHABET)}

USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"

SECRET_STOP_MESSAGE = (  # noqa: S105  # nosec B105 - user-facing STOP message, not a password
    "STOP. That looks like a seed phrase or private key. This app never asks for wallet secrets. "  # noqa: S105
                       "Paste only a public token mint address.")

KNOWN_EXPLORER_HOSTS = (
    "rugcheck.xyz", "www.rugcheck.xyz", "dexscreener.com", "www.dexscreener.com",
    "solscan.io", "www.solscan.io", "birdeye.so", "www.birdeye.so",
)

_JS_WS_RE = re.compile("[\\s\\ufeff]")
_SEED_WORD_RE = re.compile(r"^[a-z]+$", re.I | re.ASCII)
_BYTE_ARRAY_RE = re.compile(r"^\s*\[\s*\d+(?:\s*,\s*\d+){31,}\s*\]\s*$", re.ASCII)
_HEX_RE = re.compile(r"^(?:0x)?[0-9a-fA-F]{64,128}$", re.ASCII)
_URL_RE = re.compile(r"^https?://", re.I | re.ASCII)
_BARE_URL_RE = re.compile(r"^[a-z0-9.-]+\.[a-z]{2,}/", re.I | re.ASCII)
_PATH_MINT_RE = re.compile(r"/(?:tokens|token|solana)/([1-9A-HJ-NP-Za-km-z]{32,44})", re.I | re.ASCII)
_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:")


def _js_split_ws(value):
    return [w for w in _JS_WS_RE.split(value) if w]


def _u16_len(s):
    return len(s.encode("utf-16-le", "surrogatepass")) // 2


def decode_base58(value):
    if not value:
        return None
    zeros = 0
    while zeros < len(value) and value[zeros] == "1":
        zeros += 1
    num = 0
    for ch in value:
        digit = BASE58_MAP.get(ch)
        if digit is None:
            return None
        num = num * 58 + digit
    body = num.to_bytes((num.bit_length() + 7) // 8, "big") if num else b""
    return b"\x00" * zeros + body


def is_valid_solana_mint(value):
    trimmed = js_trim(value)
    n = _u16_len(trimmed)
    if n < 32 or n > 44:
        return False
    decoded = decode_base58(trimmed)
    return decoded is not None and len(decoded) == 32


def is_valid_solana_ca(value):
    """Alias used by the shared Telegram Secret Guard: a valid public 32-byte Solana address."""
    return is_valid_solana_mint(value)


def looks_like_wallet_secret(raw):
    trimmed = js_trim(raw)
    if not trimmed:
        return False
    words = _js_split_ws(trimmed)
    if len(words) in (12, 15, 18, 21, 24) and all(_SEED_WORD_RE.match(w) for w in words):
        return True
    if _BYTE_ARRAY_RE.match(trimmed):
        return True
    compact = _JS_WS_RE.sub("", trimmed)
    if _HEX_RE.match(compact):
        return True
    decoded = decode_base58(compact)
    if decoded and (len(decoded) == 64 or (len(decoded) > 32 and _u16_len(compact) >= 80)):
        return True
    return False


def _parse_local_url(raw):
    """Approximate the browser URL parser for the fields used here (hostname, pathname, query)."""
    candidate = raw if _SCHEME_RE.match(raw) else "https://" + raw
    m = re.match(r"^([a-zA-Z][a-zA-Z0-9+.\-]*):(.*)$", candidate, re.S)
    if not m:
        return None
    scheme = m.group(1).lower()
    rest = m.group(2)
    if scheme in ("http", "https", "ws", "wss", "ftp"):
        rest = rest.lstrip("/\\")
        if not rest or rest[0] in "/?#":
            return None
        try:
            parts = urlsplit("https://" + rest.replace("\\", "/"))
            host = parts.hostname
        except ValueError:
            return None
        if not host:
            return None
        path = parts.path or "/"
        return {"hostname": host.lower(), "pathname": path, "query": parts.query}
    return {"hostname": "", "pathname": rest, "query": ""}


def _search_param(query, key):
    for k, v in parse_qsl(query, keep_blank_values=True):
        if k == key:
            return v
    return None


def extract_mint_candidate(raw):
    trimmed = js_trim(raw)
    if not trimmed:
        return ""
    looks_like_url = bool(_URL_RE.match(trimmed)) or bool(_BARE_URL_RE.match(trimmed))
    if looks_like_url:
        parsed = _parse_local_url(trimmed)
        if not parsed:
            return ""
        if parsed["hostname"] not in KNOWN_EXPLORER_HOSTS:
            return ""
        path_match = _PATH_MINT_RE.search(parsed["pathname"])
        if path_match and path_match.group(1):
            return path_match.group(1)
        for key in ("mint", "token", "address"):
            value = _search_param(parsed["query"], key)
            if value and is_valid_solana_mint(value):
                return value
        return ""
    return _JS_WS_RE.sub("", trimmed)


def shorten_mint(mint, size=4):
    if _u16_len(mint) <= size * 2 + 1:
        return mint
    b = mint.encode("utf-16-le", "surrogatepass")
    units = [b[i:i + 2] for i in range(0, len(b), 2)]
    head = b"".join(units[:size]).decode("utf-16-le", "surrogatepass")
    tail = b"".join(units[len(units) - size:]).decode("utf-16-le", "surrogatepass") if size else ""
    return head + "\u2026" + tail


def validate_mint_input(raw):
    if looks_like_wallet_secret(raw):
        return {"ok": False, "error": SECRET_STOP_MESSAGE}
    mint = extract_mint_candidate(raw)
    if not mint:
        trimmed = js_trim(raw)
        if _URL_RE.match(trimmed) or _BARE_URL_RE.match(trimmed):
            return {"ok": False, "error": "Paste a mint address, or a RugCheck / DexScreener / Solscan / Birdeye link. "
                                          "Links are read locally and never fetched."}
        return {"ok": False, "error": "Paste a Solana token mint address, or tap a demo button."}
    if not is_valid_solana_mint(mint):
        return {"ok": False, "error": "That does not look like a Solana mint. Use the long token address "
                                      "(usually 32\u201344 characters)."}
    return {"ok": True, "mint": mint}
