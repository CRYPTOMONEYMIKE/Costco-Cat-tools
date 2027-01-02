"""Pure-Python Solana key helpers for sol-name-check (no third-party packages).

base58 encode/decode, the ed25519 on-curve check, and find_program_address (PDA derivation),
matching @solana/web3.js behaviour.
"""
import hashlib

B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_IDX = {c: i for i, c in enumerate(B58)}

P = 2 ** 255 - 19
D = (-121665 * pow(121666, P - 2, P)) % P
PDA_MARKER = b"ProgramDerivedAddress"


def b58decode(s):
    n = 0
    for ch in s:
        if ch not in _IDX:
            raise ValueError("invalid base58 character")
        n = n * 58 + _IDX[ch]
    body = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    pad = len(s) - len(s.lstrip("1"))
    return b"\0" * pad + body


def b58encode(b):
    n = int.from_bytes(b, "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = B58[r] + out
    pad = len(b) - len(b.lstrip(b"\0"))
    return "1" * pad + out


def is_pubkey(s):
    """True if s is a base58 string that decodes to exactly 32 bytes."""
    if not isinstance(s, str) or not (32 <= len(s) <= 44):
        return False
    try:
        return len(b58decode(s)) == 32
    except ValueError:
        return False


def on_curve(b):
    """True if the 32 bytes decompress to a point on ed25519 (i.e. could be a normal wallet key)."""
    if len(b) != 32:
        return False
    y = int.from_bytes(b, "little") & ((1 << 255) - 1)
    if y >= P:
        return False
    y2 = y * y % P
    u = (y2 - 1) % P
    v = (D * y2 + 1) % P
    x = (u * pow(v, 3, P)) % P * pow((u * pow(v, 7, P)) % P, (P - 5) // 8, P) % P
    vx2 = v * x * x % P
    return vx2 == u or vx2 == (-u) % P


def create_program_address(seeds, program_id):
    """Return the address bytes, or None if the result lands on the curve (not a valid PDA)."""
    buf = b""
    for s in seeds:
        if len(s) > 32:
            raise ValueError("seed too long")
        buf += bytes(s)
    h = hashlib.sha256(buf + bytes(program_id) + PDA_MARKER).digest()
    return None if on_curve(h) else h


def find_program_address(seeds, program_id):
    for bump in range(255, -1, -1):
        addr = create_program_address(list(seeds) + [bytes([bump])], program_id)
        if addr is not None:
            return addr, bump
    raise ValueError("no PDA found")
