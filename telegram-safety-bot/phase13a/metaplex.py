"""Pure-stdlib Borsh parser for Metaplex Token Metadata accounts (key == 4).

Layout (Metaplex Token Metadata v1.x):
  u8   key (4 = MetadataV1)
  [32] update_authority
  [32] mint
  Data:
    string name   (u32 LE len + utf8, often null-padded to 32 bytes)
    string symbol (u32 LE len + utf8, often null-padded to 10 bytes)
    string uri    (u32 LE len + utf8, often null-padded to 200 bytes)
    u16    seller_fee_basis_points
    Option<Vec<Creator>> creators:
      u8 some (0 or 1); if 1: u32 count, then count * (32B addr + u8 verified + u8 share)
  u8   primary_sale_happened (bool)
  u8   is_mutable (bool)
  Option<u8> edition_nonce
  Option<u8> token_standard
  Option<Collection> collection (u8 verified + 32B key)

Never raises on truncated or malformed accounts — returns partial fields safely.
"""

import base64
import struct

from .safety import b58encode


def _read_u8(buf, off):
    if off + 1 > len(buf):
        return None, off
    return buf[off], off + 1


def _read_u16(buf, off):
    if off + 2 > len(buf):
        return None, off
    return struct.unpack_from("<H", buf, off)[0], off + 2


def _read_u32(buf, off):
    if off + 4 > len(buf):
        return None, off
    return struct.unpack_from("<I", buf, off)[0], off + 4


def _read_pubkey(buf, off):
    if off + 32 > len(buf):
        return None, off
    return b58encode(buf[off : off + 32]), off + 32


def _read_borsh_string(buf, off, max_len=1024):
    n, off2 = _read_u32(buf, off)
    if n is None or n > max_len or off2 + n > len(buf):
        return None, off
    raw = buf[off2 : off2 + n]
    text = raw.decode("utf-8", errors="replace").rstrip("\x00").strip()
    return text, off2 + n


def parse_metaplex_metadata(raw_bytes):
    """Parse raw Metaplex Token Metadata account bytes into a clean dict.

    Returns None if raw_bytes is not a valid MetadataV1 (key == 4) account.
    """
    if isinstance(raw_bytes, str):
        try:
            raw_bytes = base64.b64decode(raw_bytes)
        except Exception:
            return None
    if not isinstance(raw_bytes, (bytes, bytearray)) or len(raw_bytes) < 69:
        return None
    buf = bytes(raw_bytes)
    key, off = _read_u8(buf, 0)
    if key != 4:
        return None

    update_authority, off = _read_pubkey(buf, off)
    mint, off = _read_pubkey(buf, off)
    name, off = _read_borsh_string(buf, off, max_len=256)
    if name is None:
        return None
    symbol, off = _read_borsh_string(buf, off, max_len=128)
    if symbol is None:
        return None
    uri, off = _read_borsh_string(buf, off, max_len=1024)
    if uri is None:
        return None

    out = {
        "update_authority": update_authority,
        "mint": mint,
        "name": name,
        "symbol": symbol,
        "uri": uri,
        "seller_fee_basis_points": None,
        "creators": [],
        "primary_sale_happened": None,
        "is_mutable": None,
        "collection_verified": None,
        "collection_key": None,
    }

    sfbp, off = _read_u16(buf, off)
    if sfbp is None:
        return out
    out["seller_fee_basis_points"] = sfbp

    has_creators, off = _read_u8(buf, off)
    if has_creators is None:
        return out
    if has_creators == 1:
        count, off = _read_u32(buf, off)
        if count is None or count > 20:
            return out
        creators = []
        for _ in range(count):
            addr, off = _read_pubkey(buf, off)
            ver, off = _read_u8(buf, off)
            share, off = _read_u8(buf, off)
            if addr is None or ver is None or share is None:
                break
            creators.append({"address": addr, "verified": bool(ver), "share": share})
        out["creators"] = creators

    psh, off = _read_u8(buf, off)
    if psh is None:
        return out
    out["primary_sale_happened"] = bool(psh)

    mut, off = _read_u8(buf, off)
    if mut is None:
        return out
    out["is_mutable"] = bool(mut)

    # Option<u8> edition_nonce
    has_en, off = _read_u8(buf, off)
    if has_en is None:
        return out
    if has_en == 1:
        _en, off = _read_u8(buf, off)
        if _en is None:
            return out

    # Option<u8> token_standard
    has_ts, off = _read_u8(buf, off)
    if has_ts is None:
        return out
    if has_ts == 1:
        _ts, off = _read_u8(buf, off)
        if _ts is None:
            return out

    # Option<Collection> (verified: bool, key: Pubkey)
    has_col, off = _read_u8(buf, off)
    if has_col == 1:
        col_ver, off = _read_u8(buf, off)
        col_key, off = _read_pubkey(buf, off)
        if col_ver is not None and col_key is not None:
            out["collection_verified"] = bool(col_ver)
            out["collection_key"] = col_key

    return out
