"""Durable-nonce instruction parsing (port of nonce-guard web v2 src/lib/nonceParse.ts).

Looks at top-level AND inner instructions for advanceNonce / initializeNonce / authorizeNonce (and the *Account aliases).
"""
from .constants import SYSTEM_PROGRAM_ID

KIND_ALIASES = {
    "advanceNonce": "advanceNonce",
    "advanceNonceAccount": "advanceNonce",
    "initializeNonce": "initializeNonce",
    "initializeNonceAccount": "initializeNonce",
    "authorizeNonce": "authorizeNonce",
    "authorizeNonceAccount": "authorizeNonce",
}


def as_record(value):
    return value if isinstance(value, dict) else None


def as_string(value):
    return value if isinstance(value, str) and len(value) > 0 else None


def is_system_program_instruction(ix):
    record = as_record(ix)
    if not record:
        return False
    program = as_string(record.get("program"))
    program_id = as_string(record.get("programId"))
    return program == "system" or program_id == SYSTEM_PROGRAM_ID


def parse_nonce_instruction(ix, is_first_instruction):
    if not is_system_program_instruction(ix):
        return None
    record = as_record(ix)
    parsed = as_record(record.get("parsed")) if record else None
    if not parsed:
        return None
    type_name = as_string(parsed.get("type"))
    if not type_name:
        return None
    kind = KIND_ALIASES.get(type_name)
    if not kind:
        return None
    info = as_record(parsed.get("info")) or {}
    return {
        "kind": kind,
        "nonceAccount": as_string(info.get("nonceAccount")),
        "nonceAuthority": as_string(info.get("nonceAuthority")),
        "newAuthorized": as_string(info.get("newAuthorized")),
        "isFirstInstruction": is_first_instruction,
    }


def _top_instructions(tx):
    root = as_record(tx)
    transaction = (as_record(root.get("transaction")) if root else None) or root
    message = as_record(transaction.get("message")) if transaction else None
    top = message.get("instructions") if message else None
    return top if isinstance(top, list) else []


def collect_instructions(tx):
    top = _top_instructions(tx)
    root = as_record(tx)
    meta = as_record(root.get("meta")) if root else None
    groups = meta.get("innerInstructions") if meta else None
    inner = []
    if isinstance(groups, list):
        for group in groups:
            gr = as_record(group)
            if gr and isinstance(gr.get("instructions"), list):
                inner.extend(gr["instructions"])
    return list(top) + inner


def _unique(values):
    out = []
    for v in values:
        if v and v not in out:
            out.append(v)
    return out


def parse_nonce_transaction(signature, tx):
    if not tx:
        return None
    top = _top_instructions(tx)
    first = top[0] if top else None
    first_parsed = parse_nonce_instruction(first, True)

    hits = []
    for index, ix in enumerate(collect_instructions(tx)):
        parsed = parse_nonce_instruction(ix, index == 0)
        if parsed:
            hits.append(parsed)
    if not hits:
        return None
    return {
        "signature": signature,
        "kinds": _unique([h["kind"] for h in hits]),
        "firstInstructionIsAdvanceNonce": bool(first_parsed) and first_parsed["kind"] == "advanceNonce",
        "nonceAccounts": _unique([h["nonceAccount"] for h in hits]),
        "authorities": _unique([v for h in hits for v in (h["nonceAuthority"], h["newAuthorized"])]),
    }


def parse_nonce_account_data(account_value):
    value = as_record(account_value)
    data = as_record(value.get("data")) if value else None
    parsed = as_record(data.get("parsed")) if data else None
    info = as_record(parsed.get("info")) if parsed else None
    return {
        "authority": as_string(info.get("authority")) if info else None,
        "blockhash": as_string(info.get("blockhash")) if info else None,
    }
