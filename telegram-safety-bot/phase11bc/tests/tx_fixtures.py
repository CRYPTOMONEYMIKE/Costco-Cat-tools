"""Pure-stdlib binary Solana transaction builder for Phase 11B unit & adversarial tests."""

import base64
import struct

from phase11bc.safety import b58decode, b58encode, is_on_ed25519_curve


def encode_compact_u16(val: int) -> bytes:
    if not (0 <= val <= 65535):
        raise ValueError("compact-u16 out of range")
    out = bytearray()
    rem = val
    while True:
        elem = rem & 0x7F
        rem >>= 7
        if rem == 0:
            out.append(elem)
            break
        out.append(elem | 0x80)
    return bytes(out)


def make_on_curve_pubkey(seed_int: int) -> str:
    """Deterministically generate a 32-byte base58 pubkey guaranteed ON the Ed25519 curve."""
    n = seed_int
    while True:
        raw = n.to_bytes(32, "little")
        if is_on_ed25519_curve(raw):
            return b58encode(raw)
        n += 1


def make_off_curve_pubkey(seed_int: int) -> str:
    """Deterministically generate a 32-byte base58 address guaranteed OFF the Ed25519 curve (PDA)."""
    n = seed_int
    while True:
        raw = n.to_bytes(32, "little")
        if not is_on_ed25519_curve(raw):
            return b58encode(raw)
        n += 1


def build_tx_bytes(
    *,
    version: str = "legacy",  # "legacy" | "v0"
    num_signatures: int = 1,
    num_req_sigs: int = 1,
    num_ro_signed: int = 0,
    num_ro_unsigned: int = 1,
    account_keys: list[str],
    instructions: list[tuple[int, list[int], bytes]],
    alts: list[tuple[str, list[int], list[int]]] | None = None,
    blockhash_byte: int = 0x11,
) -> bytes:
    """Build a valid wire-format Solana legacy or v0 transaction."""
    buf = bytearray()
    buf.extend(encode_compact_u16(num_signatures))
    for _ in range(num_signatures):
        buf.extend(b"\x00" * 64)

    if version == "v0":
        buf.append(0x80)

    buf.append(num_req_sigs)
    buf.append(num_ro_signed)
    buf.append(num_ro_unsigned)

    buf.extend(encode_compact_u16(len(account_keys)))
    for k in account_keys:
        raw_k = b58decode(k)
        if len(raw_k) != 32:
            raise ValueError(f"Key {k} is not 32 bytes")
        buf.extend(raw_k)

    buf.extend(bytes([blockhash_byte]) * 32)  # recent blockhash

    buf.extend(encode_compact_u16(len(instructions)))
    for prog_idx, acct_indices, data in instructions:
        buf.append(prog_idx)
        buf.extend(encode_compact_u16(len(acct_indices)))
        buf.extend(bytes(acct_indices))
        buf.extend(encode_compact_u16(len(data)))
        buf.extend(data)

    if version == "v0":
        alt_list = alts or []
        buf.extend(encode_compact_u16(len(alt_list)))
        for table_key, w_idx, ro_idx in alt_list:
            buf.extend(b58decode(table_key))
            buf.extend(encode_compact_u16(len(w_idx)))
            buf.extend(bytes(w_idx))
            buf.extend(encode_compact_u16(len(ro_idx)))
            buf.extend(bytes(ro_idx))

    return bytes(buf)


def to_b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def to_b58(raw: bytes) -> str:
    return b58encode(raw)


def ix_system_transfer(lamports: int) -> bytes:
    return struct.pack("<IQ", 2, lamports)


def ix_system_assign(new_owner_pubkey: str) -> bytes:
    return struct.pack("<I", 1) + b58decode(new_owner_pubkey)


def ix_system_assign_with_seed(base_pubkey: str, seed: str, new_owner_pubkey: str) -> bytes:
    sb = seed.encode("utf-8")
    return struct.pack("<I", 10) + b58decode(base_pubkey) + struct.pack("<Q", len(sb)) + sb + b58decode(new_owner_pubkey)


def ix_system_create_account(lamports: int, space: int, owner_pubkey: str) -> bytes:
    return struct.pack("<IQQ", 0, lamports, space) + b58decode(owner_pubkey)


def ix_system_allocate(space: int) -> bytes:
    return struct.pack("<IQ", 8, space)


def ix_spl_transfer(amount: int) -> bytes:
    return struct.pack("<BQ", 3, amount)


def ix_spl_transfer_checked(amount: int, decimals: int) -> bytes:
    return struct.pack("<BQB", 12, amount, decimals)


def ix_spl_approve(amount: int) -> bytes:
    return struct.pack("<BQ", 4, amount)


def ix_spl_approve_checked(amount: int, decimals: int) -> bytes:
    return struct.pack("<BQB", 13, amount, decimals)


def ix_spl_revoke() -> bytes:
    return struct.pack("<B", 5)


def ix_spl_set_authority(auth_type: int, new_auth_pubkey: str | None) -> bytes:
    if new_auth_pubkey is None:
        return struct.pack("<BBB", 6, auth_type, 0)
    return struct.pack("<BBB", 6, auth_type, 1) + b58decode(new_auth_pubkey)


def ix_spl_burn(amount: int) -> bytes:
    return struct.pack("<BQ", 8, amount)


def ix_spl_close_account() -> bytes:
    return struct.pack("<B", 9)


def ix_compute_unit_limit(units: int) -> bytes:
    return struct.pack("<BI", 2, units)


def ix_compute_unit_price(micro_lamports: int) -> bytes:
    return struct.pack("<BQ", 3, micro_lamports)
