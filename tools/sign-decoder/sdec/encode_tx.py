"""Transaction builders used for the built-in demo scenarios and tests (port of web lib/encodeTx.ts)."""
from .base58 import decode_base58, encode_base58
from .decode_tx import encode_compact_u16


def _key_bytes(pubkey):
    b = decode_base58(pubkey)
    if b is None or len(b) != 32:
        raise ValueError("Invalid pubkey %s" % pubkey)
    return b


def _unique_accounts(fee_payer, instructions, extra=None):
    order = []
    table = {}

    def upsert(account):
        existing = table.get(account["pubkey"])
        if existing is None:
            copy = dict(account)
            table[account["pubkey"]] = copy
            order.append(copy)
            return
        existing["signer"] = existing["signer"] or account["signer"]
        existing["writable"] = existing["writable"] or account["writable"]

    upsert({"pubkey": fee_payer, "signer": True, "writable": True})
    for account in extra or []:
        upsert(account)
    for ix in instructions:
        upsert({"pubkey": ix["programId"], "signer": False, "writable": False})
        for account in ix["accounts"]:
            upsert({"pubkey": account["pubkey"], "signer": bool(account.get("signer")),
                    "writable": bool(account.get("writable"))})
    signers_w = [a for a in order if a["signer"] and a["writable"]]
    signers_r = [a for a in order if a["signer"] and not a["writable"]]
    unsigned_w = [a for a in order if not a["signer"] and a["writable"]]
    unsigned_r = [a for a in order if not a["signer"] and not a["writable"]]
    ordered = signers_w + signers_r + unsigned_w + unsigned_r
    fee_index = next(i for i, a in enumerate(ordered) if a["pubkey"] == fee_payer)
    if fee_index > 0:
        fee = ordered.pop(fee_index)
        ordered.insert(0, fee)
    return ordered


def _header_for(accounts):
    return {"numRequiredSignatures": sum(1 for a in accounts if a["signer"]),
            "numReadonlySignedAccounts": sum(1 for a in accounts if a["signer"] and not a["writable"]),
            "numReadonlyUnsignedAccounts": sum(1 for a in accounts if not a["signer"] and not a["writable"])}


def _compile(accounts, instructions, loaded=None):
    keys = [a["pubkey"] for a in accounts] + list(loaded or [])
    out = []
    for ix in instructions:
        idx = []
        for account in ix["accounts"]:
            if account["pubkey"] not in keys:
                raise ValueError("Account %s missing from compiled keys" % account["pubkey"])
            idx.append(keys.index(account["pubkey"]))
        if ix["programId"] not in keys:
            raise ValueError("Account %s missing from compiled keys" % ix["programId"])
        out.append({"programIdIndex": keys.index(ix["programId"]), "accountIndexes": idx, "data": bytes(ix["data"])})
    return out


def _encode_legacy_ix(ix):
    return (bytes([ix["programIdIndex"]]) + encode_compact_u16(len(ix["accountIndexes"])) + bytes(ix["accountIndexes"])
            + encode_compact_u16(len(ix["data"])) + ix["data"])


def _header_bytes(h):
    return bytes([h["numRequiredSignatures"], h["numReadonlySignedAccounts"], h["numReadonlyUnsignedAccounts"]])


def encode_legacy_transaction(fee_payer, recent_blockhash, instructions, extra_accounts=None):
    accounts = _unique_accounts(fee_payer, instructions, extra_accounts)
    header = _header_for(accounts)
    compiled = _compile(accounts, instructions)
    message = (_header_bytes(header) + encode_compact_u16(len(accounts)) + b"".join(_key_bytes(a["pubkey"]) for a in accounts)
               + _key_bytes(recent_blockhash) + encode_compact_u16(len(compiled))
               + b"".join(_encode_legacy_ix(ix) for ix in compiled))
    sigs = encode_compact_u16(header["numRequiredSignatures"]) + bytes(64) * header["numRequiredSignatures"]
    return sigs + message


def encode_v0_transaction(fee_payer, recent_blockhash, instructions, lookups, loaded_writable=None, loaded_readonly=None):
    loaded_writable = list(loaded_writable or [])
    loaded_readonly = list(loaded_readonly or [])
    loaded = set(loaded_writable + loaded_readonly)
    static_instructions = [dict(ix, accounts=[a for a in ix["accounts"] if a["pubkey"] not in loaded])
                           for ix in instructions]
    static_accounts = _unique_accounts(fee_payer, static_instructions + [dict(ix, accounts=[]) for ix in instructions])
    header = _header_for(static_accounts)
    compiled = _compile(static_accounts, instructions, loaded_writable + loaded_readonly)
    lookup_bytes = b"".join(
        _key_bytes(lk["accountKey"]) + encode_compact_u16(len(lk["writableIndexes"])) + bytes(lk["writableIndexes"])
        + encode_compact_u16(len(lk["readonlyIndexes"])) + bytes(lk["readonlyIndexes"]) for lk in lookups)
    message = (bytes([0x80]) + _header_bytes(header) + encode_compact_u16(len(static_accounts))
               + b"".join(_key_bytes(a["pubkey"]) for a in static_accounts) + _key_bytes(recent_blockhash)
               + encode_compact_u16(len(compiled)) + b"".join(_encode_legacy_ix(ix) for ix in compiled)
               + encode_compact_u16(len(lookups)) + lookup_bytes)
    sigs = encode_compact_u16(header["numRequiredSignatures"]) + bytes(64) * header["numRequiredSignatures"]
    return sigs + message


def encode_v1_transaction(fee_payer, recent_blockhash, instructions, config=None):
    config = config or {}
    accounts = _unique_accounts(fee_payer, instructions)
    header = _header_for(accounts)
    compiled = _compile(accounts, instructions)
    mask = 0
    parts = []
    if config.get("priorityFeeLamports") is not None:
        mask |= 0b11
        parts.append(int(config["priorityFeeLamports"]).to_bytes(8, "little"))
    if config.get("computeUnitLimit") is not None:
        mask |= 1 << 2
        parts.append(int(config["computeUnitLimit"]).to_bytes(4, "little"))
    if config.get("loadedAccountsDataSizeLimit") is not None:
        mask |= 1 << 3
        parts.append(int(config["loadedAccountsDataSizeLimit"]).to_bytes(4, "little"))
    if config.get("heapSize") is not None:
        mask |= 1 << 4
        parts.append(int(config["heapSize"]).to_bytes(4, "little"))
    headers = b"".join(bytes([ix["programIdIndex"], len(ix["accountIndexes"])]) + len(ix["data"]).to_bytes(2, "little")
                       for ix in compiled)
    payloads = b"".join(bytes(ix["accountIndexes"]) + ix["data"] for ix in compiled)
    return (bytes([0x81]) + _header_bytes(header) + mask.to_bytes(4, "little") + _key_bytes(recent_blockhash)
            + bytes([len(compiled), len(accounts)]) + b"".join(_key_bytes(a["pubkey"]) for a in accounts)
            + b"".join(parts) + headers + payloads + bytes(64) * header["numRequiredSignatures"])


def fake_pubkey(seed):
    b = bytearray(32)
    b[0] = seed & 0xFF
    b[1] = (seed >> 8) & 0xFF
    b[31] = 0xA5
    if all(x == 0 for x in b):
        b[0] = 1
    return encode_base58(bytes(b))
