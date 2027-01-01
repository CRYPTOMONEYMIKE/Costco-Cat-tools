"""Analysis of decoded transactions and RPC transaction results (port of web lib/analyze.ts).

Telegram hardening added on top of the web logic (documented in README):
- jsonParsed RPC instructions carry no raw "data"; known parsed types (assign, authorizeNonce, approve, setAuthority,
  closeAccount, ...) are mapped back to the same kinds the raw decoder produces, so takeover flags are not lost.
- A durable-nonce advance followed by SOL/token movement is flagged as a possible delayed-drain pattern.
- Hidden inner instructions (from simulation or a landed transaction) are included in the risk check.
"""
import base64

from .base58 import decode_base58, encode_base58
from .balances import compute_sol_changes, compute_token_changes
from .decode_tx import decode_transaction_bytes, instruction_accounts, instruction_program_id, version_label
from .explain import decode_instruction_data, parse_instruction
from .programs import SYSTEM_PROGRAM, TOKEN_2022_PROGRAM, TOKEN_PROGRAM
from .risk import VERDICT_TITLES, analyze_risk


def parsed_instructions_from_decoded(tx):
    return [parse_instruction(index, instruction_program_id(tx, ix), instruction_accounts(tx, ix), ix["data"])
            for index, ix in enumerate(tx["instructions"])]


def hardening_flags(instructions):
    """Extra flags that only ever raise the verdict (never lower it)."""
    flags = []
    advance = next((ix for ix in instructions if ix["kind"] == "system.advanceNonce"), None)
    moves = [ix for ix in instructions if ix["kind"] in ("system.transfer", "system.transferWithSeed", "token.transfer",
                                                        "token.transferChecked", "system.withdrawNonce")]
    has_authorize = any(ix["kind"] == "system.authorizeNonce" for ix in instructions)
    if advance is not None and moves and not has_authorize:
        flags.append({"id": "nonce-advance-move", "severity": "high", "title": "Durable nonce used with a transfer",
                      "detail": "This transaction advances a durable nonce and moves SOL or tokens. Durable nonces let a "
                                "signed transaction be sent much later. Only sign if you set up this offline signing "
                                "yourself.",
                      "instructionIndex": advance["index"]})
    return flags


def _apply(result, instructions, v1_config):
    risk = analyze_risk(instructions, v1_config, hardening_flags(instructions))
    result.update({"instructions": instructions, "flags": risk["flags"], "verdict": risk["verdict"],
                   "verdictTitle": VERDICT_TITLES[risk["verdict"]], "kidSummary": risk["kidSummary"],
                   "technicalSummary": risk["technicalSummary"]})
    return result


def analyze_decoded_transaction(tx, extras=None):
    extras = dict(extras or {})
    instructions = extras.pop("instructions", None)
    if instructions is None:
        instructions = parsed_instructions_from_decoded(tx)
    result = {
        "source": "raw",
        "versionLabel": version_label(tx["version"]),
        "accounts": tx["accounts"],
        "feePayer": tx["feePayer"],
        "signatures": [encode_base58(s) for s in tx["signatures"]],
        "recentBlockhash": tx["recentBlockhash"],
        "addressTableLookups": tx["addressTableLookups"],
        "v1Config": tx["v1Config"],
        "usesAddressLookupTables": len(tx["addressTableLookups"]) > 0,
        "rawBase64": base64.b64encode(tx["serialized"]).decode("ascii"),
    }
    result.update(extras)
    return _apply(result, instructions, tx["v1Config"])


def analyze_raw_bytes(data, extras=None):
    return analyze_decoded_transaction(decode_transaction_bytes(data), extras)


# ------------------------------------------------------------------ RPC (jsonParsed) results
def account_keys_from_rpc(result):
    message = result["transaction"]["message"]
    meta = result.get("meta") or {}
    loaded = meta.get("loadedAddresses") or {}
    accounts = []
    for key in message.get("accountKeys") or []:
        if isinstance(key, str):
            accounts.append({"pubkey": key, "signer": False, "writable": False, "source": "static"})
        else:
            accounts.append({"pubkey": key.get("pubkey"), "signer": bool(key.get("signer")),
                             "writable": bool(key.get("writable")),
                             "source": "lookup-writable" if key.get("source") == "lookupTable" else "static"})
    for pubkey in loaded.get("writable") or []:
        if not any(a["pubkey"] == pubkey for a in accounts):
            accounts.append({"pubkey": pubkey, "signer": False, "writable": True, "source": "lookup-writable"})
    for pubkey in loaded.get("readonly") or []:
        if not any(a["pubkey"] == pubkey for a in accounts):
            accounts.append({"pubkey": pubkey, "signer": False, "writable": False, "source": "lookup-readonly"})
    return accounts


def _resolve_ix_accounts(ix, accounts):
    out = []
    for entry in ix.get("accounts") or []:
        if isinstance(entry, str):
            out.append(entry)
        else:
            out.append(accounts[entry]["pubkey"] if isinstance(entry, int) and entry < len(accounts)
                       else "account-%s" % entry)
    return out


def _program_id_of(ix, accounts):
    if ix.get("programId"):
        return ix["programId"]
    i = ix.get("programIdIndex")
    if isinstance(i, int):
        return accounts[i]["pubkey"] if i < len(accounts) else ""
    return ""


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def parsed_to_raw(program_id, parsed):
    """Turn an RPC jsonParsed instruction (no raw data) back into (accounts, data) the raw decoder understands.

    Returns None when the parsed type is not one we rebuild."""
    if not isinstance(parsed, dict):
        return None
    ptype = parsed.get("type")
    info = parsed.get("info") if isinstance(parsed.get("info"), dict) else {}

    def u32(n):
        return int(n).to_bytes(4, "little")

    def u64(n):
        n = _int(n)
        if n is None or n < 0 or n >= 2 ** 64:
            return None
        return n.to_bytes(8, "little")

    def key(name):
        v = info.get(name)
        return v if isinstance(v, str) else None

    if program_id == SYSTEM_PROGRAM:
        if ptype == "transfer":
            amt = u64(info.get("lamports"))
            if amt is None:
                return None
            return [key("source"), key("destination")], u32(2) + amt
        if ptype == "transferWithSeed":
            amt = u64(info.get("lamports"))
            return ([key("source"), key("destination")], u32(11) + amt) if amt is not None else None
        if ptype == "assign":
            owner = key("owner")
            ob = decode_base58(owner) if owner else None
            if not ob or len(ob) != 32:
                return None
            return [key("account")], u32(1) + ob
        if ptype == "authorizeNonce":
            new_auth = key("newAuthorized")
            nb = decode_base58(new_auth) if new_auth else None
            if not nb or len(nb) != 32:
                return None
            return [key("nonceAccount"), None, key("nonceAuthority")], u32(7) + nb
        if ptype == "advanceNonce":
            return [key("nonceAccount")], u32(4)
        if ptype == "withdrawFromNonce":
            amt = u64(info.get("lamports"))
            return ([key("nonceAccount"), key("destination")], u32(5) + amt) if amt is not None else None
        if ptype == "createAccount":
            amt = u64(info.get("lamports"))
            space = u64(info.get("space"))
            owner = key("owner")
            ob = decode_base58(owner) if owner else None
            if amt is None or space is None or not ob or len(ob) != 32:
                return None
            return [key("source"), key("newAccount")], u32(0) + amt + space + ob
        if ptype == "initializeNonce":
            return [key("nonceAccount")], u32(6)
        return None

    if program_id in (TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
        def token_amount():
            if "amount" in info:
                return _int(info.get("amount"))
            ta = info.get("tokenAmount")
            if isinstance(ta, dict):
                return _int(ta.get("amount"))
            return None

        def decimals():
            ta = info.get("tokenAmount")
            if isinstance(ta, dict) and isinstance(ta.get("decimals"), int):
                return ta["decimals"] & 0xFF
            d = info.get("decimals")
            return d & 0xFF if isinstance(d, int) else 0

        if ptype in ("transfer", "transferChecked"):
            amt = token_amount()
            if amt is None or not (0 <= amt < 2 ** 64):
                return None
            if ptype == "transfer":
                return [key("source"), key("destination"), key("authority")], bytes([3]) + amt.to_bytes(8, "little")
            return ([key("source"), key("mint"), key("destination"), key("authority")],
                    bytes([12]) + amt.to_bytes(8, "little") + bytes([decimals()]))
        if ptype in ("approve", "approveChecked"):
            amt = token_amount()
            if amt is None or not (0 <= amt < 2 ** 64):
                return None
            if ptype == "approve":
                return [key("source"), key("delegate"), key("owner")], bytes([4]) + amt.to_bytes(8, "little")
            return ([key("source"), key("mint"), key("delegate"), key("owner")],
                    bytes([13]) + amt.to_bytes(8, "little") + bytes([decimals()]))
        if ptype == "setAuthority":
            atype = info.get("authorityType")
            names = {"mintTokens": 0, "freezeAccount": 1, "accountOwner": 2, "closeAccount": 3}
            code = names.get(atype, atype if isinstance(atype, int) else 9)
            new_auth = info.get("newAuthority")
            nb = decode_base58(new_auth) if isinstance(new_auth, str) else None
            body = bytes([6, code & 0xFF])
            body += (bytes([1]) + nb) if nb and len(nb) == 32 else bytes([0])
            return [key("account") or key("mint"), key("authority")], body
        if ptype == "closeAccount":
            return [key("account"), key("destination"), key("owner")], bytes([9])
        if ptype in ("burn", "burnChecked"):
            amt = token_amount()
            if amt is None or not (0 <= amt < 2 ** 64):
                return None
            if ptype == "burn":
                return [key("account"), key("mint"), key("authority")], bytes([8]) + amt.to_bytes(8, "little")
            return ([key("account"), key("mint"), key("authority")],
                    bytes([15]) + amt.to_bytes(8, "little") + bytes([decimals()]))
        if ptype == "revoke":
            return [key("source"), key("owner")], bytes([5])
    return None


def parse_rpc_instruction(ix, accounts, index, inner, parent_index=None):
    program_id = _program_id_of(ix, accounts)
    ix_accounts = _resolve_ix_accounts(ix, accounts)
    data = decode_instruction_data(ix["data"]) if ix.get("data") else b""
    rebuilt = False
    if not data and ix.get("parsed"):
        raw = parsed_to_raw(program_id, ix.get("parsed"))
        if raw is not None:
            rebuilt_accounts, data = raw
            if not ix_accounts:
                ix_accounts = [a if a is not None else "account[?]" for a in rebuilt_accounts]
            rebuilt = True
    parsed = parse_instruction(index, program_id, ix_accounts, data, inner=inner, parent_index=parent_index)
    parsed["rebuiltFromParsed"] = rebuilt
    p = ix.get("parsed")
    if isinstance(p, dict) and p.get("type") and parsed["kind"] == "unknown":
        parsed["kind"] = "%s.%s" % (ix.get("program") or "parsed", p.get("type"))
        parsed["title"] = "%s: %s" % (parsed["programName"], p.get("type"))
        parsed["explanation"] = "RPC parsed this as %s. %s" % (p.get("type"), parsed["explanation"])
    return parsed


def analyze_rpc_transaction(signature, result):
    accounts = account_keys_from_rpc(result)
    message = result["transaction"]["message"]
    meta = result.get("meta")
    top = [parse_rpc_instruction(ix, accounts, i, False) for i, ix in enumerate(message.get("instructions") or [])]
    inner = []
    for group in ((meta or {}).get("innerInstructions") or []):
        for inner_index, ix in enumerate(group.get("instructions") or []):
            inner.append(parse_rpc_instruction(ix, accounts, inner_index, True, group.get("index")))
    instructions = top + inner
    version = result.get("version")
    if version is None:
        version = "legacy"
    config = message.get("transactionConfig")
    v1_config = None
    if version == 1:
        config = config or {}
        v1_config = {"priorityFeeLamports": None if config.get("priorityFee") is None else int(config["priorityFee"]),
                     "computeUnitLimit": config.get("computeUnitLimit"),
                     "loadedAccountsDataSizeLimit": config.get("loadedAccountsDataSizeLimit"),
                     "heapSize": config.get("heapSize"), "mask": 0}
    loaded = (meta or {}).get("loadedAddresses") or {}
    account_pubkeys = [a["pubkey"] for a in accounts]
    result_out = {
        "source": "signature",
        "versionLabel": version_label(version),
        "accounts": accounts,
        "feePayer": accounts[0]["pubkey"] if accounts else "",
        "signatures": result["transaction"].get("signatures") or [],
        "recentBlockhash": message.get("recentBlockhash"),
        "addressTableLookups": message.get("addressTableLookups") or [],
        "v1Config": v1_config,
        "usesAddressLookupTables": len(message.get("addressTableLookups") or []) > 0
        or bool(loaded.get("writable") or loaded.get("readonly")),
        "signature": signature,
        "slot": result.get("slot"),
    }
    if meta:
        result_out["feeLamports"] = int(meta.get("fee") or 0)
        result_out["success"] = meta.get("err") is None
        result_out["solChanges"] = compute_sol_changes(account_pubkeys, meta.get("preBalances") or [],
                                                      meta.get("postBalances") or [])
        result_out["tokenChanges"] = compute_token_changes(account_pubkeys, meta.get("preTokenBalances"),
                                                          meta.get("postTokenBalances"))
    return _apply(result_out, instructions, v1_config)


def inner_instructions_from_simulation(sim_value, accounts):
    """Parse inner instructions returned by simulateTransaction (compiled form, base58 data)."""
    out = []
    for group in (sim_value or {}).get("innerInstructions") or []:
        for inner_index, ix in enumerate(group.get("instructions") or []):
            out.append(parse_rpc_instruction(ix, accounts, inner_index, True, group.get("index")))
    return out
