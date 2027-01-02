"""Pure-integer Ed25519 on-curve check (reused from the Program Guard build, originally program-guard web v2 src/lib/ed25519.ts).

Kepler #2 v1 review BLOCKER fix: an upgrade authority that is off the Ed25519 curve cannot have a private key,
so it is a Program Derived Address (PDA, e.g. a Squads multisig vault or governance treasury), not a single wallet.
A point is on the curve when x^2 = (y^2 - 1) / (d*y^2 + 1) mod p has a square root (Euler's criterion).
"""
from .base58 import decode_base58  # noqa: F401

P = (1 << 255) - 19
D = (-121665 * pow(121666, P - 2, P)) % P


def is_on_curve(data):
    data = bytes(data)
    if len(data) != 32:
        return False
    buf = bytearray(data)
    buf[31] &= 0x7F  # clear the sign bit; y is the low 255 bits
    y = int.from_bytes(buf, "little")
    if y >= P:
        return False
    y2 = (y * y) % P
    u = (y2 - 1) % P
    v = (D * y2 + 1) % P
    if v == 0:
        return False
    x2 = (u * pow(v, P - 2, P)) % P
    if x2 == 0:
        return True
    return pow(x2, (P - 1) // 2, P) == 1


def is_on_curve_address(address):
    decoded = decode_base58((address or "").strip())
    if not decoded or len(decoded) > 32:
        return False
    return is_on_curve(b"\x00" * (32 - len(decoded)) + decoded)
