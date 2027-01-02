"""Binary Solana transaction decoder: legacy, v0 (address lookup tables) and v1.

Port of web lib/decodeTx.ts + lib/bytes.ts. Raises DecodeError on malformed input.
"""
from .base58 import encode_base58


class DecodeError(ValueError):
    pass


def read_u8(data, offset):
    if offset >= len(data):
        raise DecodeError("Unexpected end of transaction bytes")
    return data[offset], offset + 1


def read_u16le(data, offset):
    if offset + 2 > len(data):
        raise DecodeError("Unexpected end of transaction bytes")
    return data[offset] | (data[offset + 1] << 8), offset + 2


def read_u32le(data, offset):
    if offset + 4 > len(data):
        raise DecodeError("Unexpected end of transaction bytes")
    return int.from_bytes(data[offset:offset + 4], "little"), offset + 4


def read_u64le(data, offset):
    if offset + 8 > len(data):
        raise DecodeError("Unexpected end of instruction data")
    return int.from_bytes(data[offset:offset + 8], "little"), offset + 8


def read_bytes(data, offset, length):
    if length < 0 or offset + length > len(data):
        raise DecodeError("Unexpected end of transaction bytes")
    return bytes(data[offset:offset + length]), offset + length


def read_compact_u16(data, offset):
    value = 0
    for i in range(3):
        if offset >= len(data):
            raise DecodeError("Unexpected end of compact-u16")
        byte = data[offset]
        offset += 1
        value |= (byte & 0x7F) << (i * 7)
        if (byte & 0x80) == 0:
            return value, offset
    raise DecodeError("Invalid compact-u16")


def encode_compact_u16(value):
    if value < 0 or value > 0xFFFF:
        raise DecodeError("compact-u16 out of range")
    out = bytearray()
    remaining = value
    while True:
        byte = remaining & 0x7F
        remaining >>= 7
        if remaining == 0:
            out.append(byte)
            break
        out.append(byte | 0x80)
    return bytes(out)


def short_key(key, size=4):
    if len(key) <= size * 2 + 1:
        return key
    return key[:size] + "\u2026" + key[-size:]


U64_MAX = 2 ** 64 - 1


def _pubkey_at(data, offset):
    b, nxt = read_bytes(data, offset, 32)
    return encode_base58(b), nxt


def classify_accounts(keys, header, lookups):
    req = header["numRequiredSignatures"]
    ro_signed = header["numReadonlySignedAccounts"]
    ro_unsigned = header["numReadonlyUnsignedAccounts"]
    static_count = len(keys)
    writable_signed = req - ro_signed
    writable_unsigned_end = static_count - ro_unsigned
    accounts = []
    for index, pubkey in enumerate(keys):
        signer = index < req
        writable = index < writable_signed if signer else index < writable_unsigned_end
        accounts.append({"pubkey": pubkey, "signer": signer, "writable": writable, "source": "static"})
    for lookup in lookups:
        for index in lookup["writableIndexes"]:
            accounts.append({"pubkey": "%s[%d]" % (lookup["accountKey"], index), "signer": False, "writable": True,
                             "source": "lookup-writable", "lookupTable": lookup["accountKey"], "lookupIndex": index})
    for lookup in lookups:
        for index in lookup["readonlyIndexes"]:
            accounts.append({"pubkey": "%s[%d]" % (lookup["accountKey"], index), "signer": False, "writable": False,
                             "source": "lookup-readonly", "lookupTable": lookup["accountKey"], "lookupIndex": index})
    return accounts


def _parse_legacy_or_v0_message(data, offset):
    cursor = offset
    version = "legacy"
    if cursor >= len(data):
        raise DecodeError("Missing message header")
    first = data[cursor]
    if (first & 0x80) != 0:
        version = first & 0x7F
        if version != 0:
            raise DecodeError("Unsupported message version %d" % version)
        cursor += 1
    req, o1 = read_u8(data, cursor)
    ro_signed, o2 = read_u8(data, o1)
    ro_unsigned, o3 = read_u8(data, o2)
    cursor = o3
    num_keys, cursor = read_compact_u16(data, cursor)
    keys = []
    for _ in range(num_keys):
        key, cursor = _pubkey_at(data, cursor)
        keys.append(key)
    bh, cursor = read_bytes(data, cursor, 32)
    num_ixs, cursor = read_compact_u16(data, cursor)
    instructions = []
    for _ in range(num_ixs):
        program_id_index, a = read_u8(data, cursor)
        account_count, b = read_compact_u16(data, a)
        account_index_bytes, c = read_bytes(data, b, account_count)
        data_len, d = read_compact_u16(data, c)
        ix_data, e = read_bytes(data, d, data_len)
        instructions.append({"programIdIndex": program_id_index, "accountIndexes": list(account_index_bytes),
                             "data": ix_data})
        cursor = e
    lookups = []
    if version == 0:
        lookup_count, cursor = read_compact_u16(data, cursor)
        for _ in range(lookup_count):
            account_key, a = _pubkey_at(data, cursor)
            writable_count, b = read_compact_u16(data, a)
            writable_bytes, c = read_bytes(data, b, writable_count)
            readonly_count, d = read_compact_u16(data, c)
            readonly_bytes, e = read_bytes(data, d, readonly_count)
            lookups.append({"accountKey": account_key, "writableIndexes": list(writable_bytes),
                            "readonlyIndexes": list(readonly_bytes)})
            cursor = e
    return {"version": version,
            "header": {"numRequiredSignatures": req, "numReadonlySignedAccounts": ro_signed,
                       "numReadonlyUnsignedAccounts": ro_unsigned},
            "staticAccountKeys": keys, "recentBlockhash": encode_base58(bh), "instructions": instructions,
            "addressTableLookups": lookups, "next": cursor}


def _parse_v1_config(data, offset, mask):
    cursor = offset
    priority_fee = cu_limit = loaded_limit = heap = None
    bits01 = mask & 0b11
    if bits01 == 0b11:
        priority_fee, cursor = read_u64le(data, cursor)
    elif bits01 != 0:
        raise DecodeError("Invalid v1 priority-fee config bits")
    if mask & (1 << 2):
        cu_limit, cursor = read_u32le(data, cursor)
    if mask & (1 << 3):
        loaded_limit, cursor = read_u32le(data, cursor)
    if mask & (1 << 4):
        heap, cursor = read_u32le(data, cursor)
    return {"priorityFeeLamports": priority_fee, "computeUnitLimit": cu_limit,
            "loadedAccountsDataSizeLimit": loaded_limit, "heapSize": heap, "mask": mask}, cursor


def _decode_v1(data):
    cursor = 1
    req, o1 = read_u8(data, cursor)
    ro_signed, o2 = read_u8(data, o1)
    ro_unsigned, o3 = read_u8(data, o2)
    mask, o4 = read_u32le(data, o3)
    bh, o5 = read_bytes(data, o4, 32)
    num_instructions, o6 = read_u8(data, o5)
    num_addresses, cursor = read_u8(data, o6)
    keys = []
    for _ in range(num_addresses):
        key, cursor = _pubkey_at(data, cursor)
        keys.append(key)
    v1_config, cursor = _parse_v1_config(data, cursor, mask)
    headers = []
    for _ in range(num_instructions):
        program_id_index, a = read_u8(data, cursor)
        account_count, b = read_u8(data, a)
        data_len, c = read_u16le(data, b)
        headers.append((program_id_index, account_count, data_len))
        cursor = c
    instructions = []
    for program_id_index, account_count, data_len in headers:
        account_index_bytes, a = read_bytes(data, cursor, account_count)
        ix_data, b = read_bytes(data, a, data_len)
        instructions.append({"programIdIndex": program_id_index, "accountIndexes": list(account_index_bytes),
                             "data": ix_data})
        cursor = b
    signatures = []
    remaining = len(data) - cursor
    if remaining == req * 64:
        for _ in range(req):
            sig, cursor = read_bytes(data, cursor, 64)
            signatures.append(sig)
    elif remaining != 0:
        raise DecodeError("Unexpected trailing bytes in v1 transaction")
    header = {"numRequiredSignatures": req, "numReadonlySignedAccounts": ro_signed,
              "numReadonlyUnsignedAccounts": ro_unsigned}
    return {"version": 1, "signatures": signatures, "header": header, "staticAccountKeys": keys,
            "accounts": classify_accounts(keys, header, []), "recentBlockhash": encode_base58(bh),
            "instructions": instructions, "addressTableLookups": [], "v1Config": v1_config,
            "feePayer": keys[0] if keys else "", "serialized": bytes(data)}


def _decode_legacy_or_v0(data):
    sig_count, cursor = read_compact_u16(data, 0)
    signatures = []
    for _ in range(sig_count):
        sig, cursor = read_bytes(data, cursor, 64)
        signatures.append(sig)
    message = _parse_legacy_or_v0_message(data, cursor)
    if message["next"] != len(data):
        raise DecodeError("Unexpected trailing bytes in transaction")
    header = message["header"]
    keys = message["staticAccountKeys"]
    return {"version": message["version"], "signatures": signatures, "header": header, "staticAccountKeys": keys,
            "accounts": classify_accounts(keys, header, message["addressTableLookups"]),
            "recentBlockhash": message["recentBlockhash"], "instructions": message["instructions"],
            "addressTableLookups": message["addressTableLookups"], "v1Config": None,
            "feePayer": keys[0] if keys else "", "serialized": bytes(data)}


def decode_transaction_bytes(data):
    data = bytes(data)
    if len(data) < 4:
        raise DecodeError("Transaction is too short")
    if data[0] == 0x81:
        return _decode_v1(data)
    return _decode_legacy_or_v0(data)


def try_decode_transaction_bytes(data):
    try:
        decoded = decode_transaction_bytes(data)
        if not decoded["staticAccountKeys"]:
            return None
        if decoded["header"]["numRequiredSignatures"] < 1:
            return None
        return decoded
    except (DecodeError, IndexError, ValueError):
        return None


def instruction_program_id(tx, ix):
    i = ix["programIdIndex"]
    if i < len(tx["accounts"]):
        return tx["accounts"][i]["pubkey"]
    return "unknown-program-%d" % i


def instruction_accounts(tx, ix):
    out = []
    for i in ix["accountIndexes"]:
        out.append(tx["accounts"][i]["pubkey"] if i < len(tx["accounts"]) else "account-%d" % i)
    return out


def version_label(version):
    if version == "legacy" or version is None:
        return "Legacy"
    return "Versioned v%s" % version
