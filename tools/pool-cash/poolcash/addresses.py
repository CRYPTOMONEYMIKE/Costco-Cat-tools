"""Port of lib/addresses.ts (Poison Radar web app)."""
import re
import unicodedata

from .base58 import decode_base58, is_base58
from .jsutil import js_len, js_trim

USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
SOL_DUST_THRESHOLD = 0.001
USDC_DUST_THRESHOLD = 0.01
TOKEN_DUST_THRESHOLD = 0.01

_EVM_RE = re.compile(r"\A0x[0-9a-fA-F]{40}\Z")
_INVISIBLE = "\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\u00ad\u180e"
_INVISIBLE_RE = re.compile("[" + _INVISIBLE + "]")
INVISIBLE_CHARS = _INVISIBLE


def strip_invisible(value):
    return _INVISIBLE_RE.sub("", unicodedata.normalize("NFKC", value))


def normalize_address_input(value):
    return js_trim(strip_invisible(value))


def is_evm_address(value):
    return _EVM_RE.match(normalize_address_input(value)) is not None


def is_solana_address(value):
    trimmed = normalize_address_input(value)
    n = js_len(trimmed)
    if n < 32 or n > 44:
        return False
    if not is_base58(trimmed):
        return False
    decoded = decode_base58(trimmed)
    return decoded is not None and len(decoded) == 32


def is_public_address(value):
    return is_solana_address(value) or is_evm_address(value)


def canonicalize_address(value):
    trimmed = normalize_address_input(value)
    if is_evm_address(trimmed):
        return trimmed.lower()
    return trimmed


def detect_chain(value):
    if is_evm_address(value):
        return "evm"
    if is_solana_address(value):
        return "solana"
    return "unknown"


def common_prefix_length(a, b):
    m = min(len(a), len(b))
    i = 0
    while i < m and a[i] == b[i]:
        i += 1
    return i


def common_suffix_length(a, b, prefix_length=0):
    m = min(len(a), len(b)) - prefix_length
    i = 0
    while i < m and a[len(a) - 1 - i] == b[len(b) - 1 - i]:
        i += 1
    return i


def lookalike_match(a_raw, b_raw):
    a = canonicalize_address(a_raw)
    b = canonicalize_address(b_raw)
    if not a or not b or a == b:
        return None
    prefix_length = common_prefix_length(a, b)
    suffix_length = common_suffix_length(a, b, prefix_length)
    ends_match = (prefix_length >= 3 and suffix_length >= 3) or (prefix_length >= 4 and suffix_length >= 4)
    if not ends_match:
        return None
    return {
        "prefixLength": prefix_length,
        "suffixLength": suffix_length,
        "prefix": a[:prefix_length],
        "suffix": a[len(a) - suffix_length:],
    }


def is_lookalike_address(a, b):
    return lookalike_match(a, b) is not None


def is_dust_amount(asset, amount):
    if not _finite(amount) or amount <= 0:
        return True
    if asset == "SOL":
        return amount < SOL_DUST_THRESHOLD
    if asset == "USDC":
        return amount < USDC_DUST_THRESHOLD
    return amount < TOKEN_DUST_THRESHOLD


def _finite(x):
    try:
        return x == x and x not in (float("inf"), float("-inf"))
    except TypeError:
        return False


def shorten_address(address, size=4):
    if len(address) <= size * 2 + 1:
        return address
    # JS address.slice(-size): -0 is 0, so size 0 keeps the whole address as the suffix.
    tail = address if size == 0 else address[len(address) - size:]
    return address[:size] + "\u2026" + tail
