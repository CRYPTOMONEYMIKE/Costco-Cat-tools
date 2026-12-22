"""Minimal pure-Python base58 + Solana PDA derivation (no third-party deps)."""
import hashlib

_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_INDEX = {c: i for i, c in enumerate(_ALPHABET)}

# ed25519 field / curve constants
_P = 2 ** 255 - 19
_D = (-121665 * pow(121666, _P - 2, _P)) % _P


def b58decode(s):
    if not isinstance(s, str) or not s:
        raise ValueError("empty base58 string")
    n = 0
    for ch in s:
        if ch not in _INDEX:
            raise ValueError("invalid base58 character %r" % ch)
        n = n * 58 + _INDEX[ch]
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    pad = len(s) - len(s.lstrip("1"))
    return b"\x00" * pad + raw


def b58encode(b):
    n = int.from_bytes(b, "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = _ALPHABET[r] + out
    pad = len(b) - len(b.lstrip(b"\x00"))
    return "1" * pad + out


def is_on_curve(b):
    """True if the 32-byte value decompresses to a valid ed25519 point."""
    if len(b) != 32:
        return False
    y = int.from_bytes(b, "little") & ((1 << 255) - 1)
    if y >= _P:
        return False
    u = (y * y - 1) % _P
    v = (_D * y * y + 1) % _P
    x2 = (u * pow(v, _P - 2, _P)) % _P
    if x2 == 0:
        return True
    return pow(x2, (_P - 1) // 2, _P) == 1


def find_program_address(seeds, program_id):
    prog = b58decode(program_id)
    for bump in range(255, -1, -1):
        h = hashlib.sha256(b"".join(seeds) + bytes([bump]) + prog + b"ProgramDerivedAddress").digest()
        if not is_on_curve(h):
            return b58encode(h), bump
    raise ValueError("no PDA found")


def is_valid_pubkey(s):
    try:
        return len(b58decode(s)) == 32
    except ValueError:
        return False


def short(addr, n=4):
    if not addr:
        return "?"
    return addr if len(addr) <= 2 * n + 1 else addr[:n] + "…" + addr[-n:]
