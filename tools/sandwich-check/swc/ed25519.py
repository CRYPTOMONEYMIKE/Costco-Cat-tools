"""True when 64 bytes are a Solana secret key: seed || matching public key (port of web v2 src/lib/ed25519.ts)."""
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def is_solana_secret_key_bytes(data):
    data = bytes(data)
    if len(data) != 64:
        return False
    seed, public_key = data[:32], data[32:]
    derived = Ed25519PrivateKey.from_private_bytes(seed).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return derived == public_key
