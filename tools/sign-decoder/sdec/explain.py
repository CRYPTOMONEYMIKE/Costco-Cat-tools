"""Plain-English instruction explanations (port of web lib/explain.ts)."""
import re

from .base58 import encode_base58
from .decode_tx import U64_MAX, read_u32le, read_u64le, short_key, DecodeError
from .programs import (
    ATA_PROGRAM, COMPUTE_BUDGET_PROGRAM, JUPITER_V6_PROGRAM, KNOWN_MINTS, MEMO_PROGRAM, MEMO_PROGRAM_V1,
    METAPLEX_PROGRAM, PUMPFUN_PROGRAM, RAYDIUM_AMM_PROGRAM, RAYDIUM_CLMM_PROGRAM, RAYDIUM_CPMM_PROGRAM,
    STAKE_PROGRAM, SYSTEM_PROGRAM, TOKEN_2022_PROGRAM, TOKEN_PROGRAM, program_name,
)

SYSTEM_IX = ["CreateAccount", "Assign", "Transfer", "CreateAccountWithSeed", "AdvanceNonceAccount",
             "WithdrawNonceAccount", "InitializeNonceAccount", "AuthorizeNonceAccount", "Allocate",
             "AllocateWithSeed", "AssignWithSeed", "TransferWithSeed", "UpgradeNonceAccount"]

TOKEN_IX = ["InitializeMint", "InitializeAccount", "InitializeMultisig", "Transfer", "Approve", "Revoke",
            "SetAuthority", "MintTo", "Burn", "CloseAccount", "FreezeAccount", "ThawAccount", "TransferChecked",
            "ApproveChecked", "MintToChecked", "BurnChecked", "InitializeAccount2", "SyncNative",
            "InitializeAccount3", "InitializeMultisig2", "InitializeMint2"]

AUTHORITY_TYPES = ["Mint tokens", "Freeze account", "Account owner", "Close account"]


def lamports_to_sol(lamports):
    negative = lamports < 0
    value = -lamports if negative else lamports
    whole = value // 1_000_000_000
    frac = str(value % 1_000_000_000).rjust(9, "0")
    frac = re.sub(r"0+$", "", frac)
    return ("-" if negative else "") + str(whole) + ("." + frac if frac else "") + " SOL"


def format_amount(amount, decimals, symbol=None):
    if amount == U64_MAX:
        return "UNLIMITED" + (" " + symbol if symbol else "")
    base = 10 ** decimals
    whole = amount // base
    frac = str(amount % base).rjust(decimals, "0") if decimals else ""
    frac = re.sub(r"0+$", "", frac)
    qty = str(whole) + ("." + frac if frac else "")
    return qty + " " + symbol if symbol else qty


def _account(accounts, index):
    return accounts[index] if index < len(accounts) else "account[%d]" % index


def _mint_label(mint):
    if not mint:
        return {"decimals": 0}
    return KNOWN_MINTS.get(mint, {"decimals": 0})


def _result(base, kind, title, explanation, risk, fields):
    out = dict(base)
    out.update({"kind": kind, "title": title, "explanation": explanation, "risk": risk, "fields": fields,
                "programName": program_name(base["programId"]), "dataBase58": encode_base58(base["data"])})
    return out


def _u32(data):
    try:
        return read_u32le(data, 0)[0]
    except DecodeError:
        return None


def _parse_system(base):
    data = base["data"]
    accounts = base["accounts"]
    if len(data) < 4:
        return _result(base, "unknown", "System instruction",
                       "This System Program instruction is too short to decode.", "info", {})
    ix = _u32(data)
    name = SYSTEM_IX[ix] if ix < len(SYSTEM_IX) else "Unknown(%d)" % ix

    if name == "Transfer" and len(data) >= 12:
        lamports = read_u64le(data, 4)[0]
        return _result(base, "system.transfer", "Transfer SOL",
                       "Moves %s from %s to %s. Check that you meant to send this amount to this address." % (
                           lamports_to_sol(lamports), short_key(_account(accounts, 0)), short_key(_account(accounts, 1))),
                       None, {"from": _account(accounts, 0), "to": _account(accounts, 1),
                              "lamports": str(lamports), "sol": lamports_to_sol(lamports)})

    if name == "Assign" and len(data) >= 36:
        owner = encode_base58(data[4:36])
        return _result(base, "system.assign", "Assign account owner \u2014 TAKEOVER RISK",
                       "Changes who owns account %s to program %s. If this is your wallet, a drainer can take "
                       "control of it. Do not sign." % (short_key(_account(accounts, 0)), short_key(owner)),
                       "critical", {"account": _account(accounts, 0), "newOwner": owner})

    if name == "AssignWithSeed":
        return _result(base, "system.assignWithSeed", "Assign account owner with seed \u2014 TAKEOVER RISK",
                       "AssignWithSeed can change the owner of an account. Treat this like a wallet takeover unless "
                       "you fully understand it.", "critical", {})

    if name == "AuthorizeNonceAccount" and len(data) >= 36:
        authorized = encode_base58(data[4:36])
        return _result(base, "system.authorizeNonce", "Authorize durable nonce \u2014 DELAYED DRAIN TRAP",
                       "Gives %s control of durable nonce %s. A drainer can wait and empty the wallet hours later, "
                       "even after you think the session is over." % (
                           short_key(authorized), short_key(_account(accounts, 0))),
                       "critical", {"nonceAccount": _account(accounts, 0), "newAuthority": authorized})

    if name == "CreateAccount" and len(data) >= 52:
        lamports = read_u64le(data, 4)[0]
        space = read_u64le(data, 12)[0]
        owner = encode_base58(data[20:52])
        return _result(base, "system.createAccount", "Create account",
                       "Creates a new account funded with %s and owned by %s." % (lamports_to_sol(lamports),
                                                                                 short_key(owner)),
                       None, {"from": _account(accounts, 0), "newAccount": _account(accounts, 1),
                              "lamports": str(lamports), "space": str(space), "owner": owner})

    if name == "AdvanceNonceAccount":
        return _result(base, "system.advanceNonce", "Advance durable nonce",
                       "Advances a durable nonce. This is normal for offline signing, but it is also used in "
                       "delayed-drain traps. Check the other instructions.", "info",
                       {"nonceAccount": _account(accounts, 0)})

    if name == "TransferWithSeed" and len(data) >= 12:
        lamports = read_u64le(data, 4)[0]
        return _result(base, "system.transferWithSeed", "Transfer SOL with seed",
                       "Moves %s using a seeded address. Verify the destination." % lamports_to_sol(lamports),
                       None, {"lamports": str(lamports), "sol": lamports_to_sol(lamports)})

    if name == "WithdrawNonceAccount" and len(data) >= 12:
        lamports = read_u64le(data, 4)[0]
        return _result(base, "system.withdrawNonce", "Withdraw from nonce account",
                       "Withdraws %s from a nonce account. Confirm the destination is yours." % lamports_to_sol(lamports),
                       "high", {"lamports": str(lamports)})

    return _result(base, "system." + name, "System: " + name,
                   "System Program instruction %s. Read the accounts carefully before signing." % name,
                   "info" if name == "InitializeNonceAccount" else None, {})


def _parse_token(base, token2022):
    data = base["data"]
    accounts = base["accounts"]
    label = "Token-2022" if token2022 else "SPL Token"
    if len(data) < 1:
        return _result(base, "unknown", label + " instruction", "This token instruction is empty.", "info", {})
    ix = data[0]
    name = TOKEN_IX[ix] if ix < len(TOKEN_IX) else "Unknown(%d)" % ix

    if (name == "Transfer" and len(data) >= 9) or (name == "TransferChecked" and len(data) >= 10):
        amount = read_u64le(data, 1)[0]
        decimals = data[9] if name == "TransferChecked" else 0
        mint = _account(accounts, 1) if name == "TransferChecked" else None
        known = _mint_label(mint)
        dest = _account(accounts, 2) if name == "TransferChecked" else _account(accounts, 1)
        source = _account(accounts, 0)
        return _result(base, "token.transferChecked" if name == "TransferChecked" else "token.transfer",
                       "Transfer " + label,
                       "Moves %s tokens from %s to %s." % (
                           format_amount(amount, decimals if name == "TransferChecked" else known["decimals"],
                                         known.get("symbol")), short_key(source), short_key(dest)),
                       None, {"source": source, "destination": dest, "amount": str(amount), "mint": mint or ""})

    if (name == "Approve" and len(data) >= 9) or (name == "ApproveChecked" and len(data) >= 10):
        amount = read_u64le(data, 1)[0]
        decimals = data[9] if name == "ApproveChecked" else 0
        mint = _account(accounts, 1) if name == "ApproveChecked" else None
        known = _mint_label(mint)
        delegate = _account(accounts, 2) if name == "ApproveChecked" else _account(accounts, 1)
        unlimited = amount == U64_MAX
        return _result(base, "token.approveChecked" if name == "ApproveChecked" else "token.approve",
                       "Unlimited token delegate \u2014 HIGH RISK" if unlimited else "Token delegate \u2014 HIGH RISK",
                       "Lets %s spend %s from token account %s later, without asking you again. Drainers use this to "
                       "empty USDC and other tokens after you leave the site." % (
                           short_key(delegate),
                           format_amount(amount, decimals if name == "ApproveChecked" else known["decimals"],
                                         known.get("symbol")),
                           short_key(_account(accounts, 0))),
                       "high", {"source": _account(accounts, 0), "delegate": delegate, "amount": str(amount),
                                "unlimited": "yes" if unlimited else "no", "mint": mint or ""})

    if name == "SetAuthority" and len(data) >= 2:
        authority_type = data[1]
        has_new = len(data) >= 3 and data[2] == 1
        new_authority = encode_base58(data[3:35]) if has_new and len(data) >= 35 else "(cleared)"
        type_label = AUTHORITY_TYPES[authority_type] if authority_type < len(AUTHORITY_TYPES) else "type %d" % authority_type
        return _result(base, "token.setAuthority", "Set token authority \u2014 TAKEOVER RISK",
                       "Changes the %s of %s to %s. This can hand your tokens or mint to someone else. Do not sign "
                       "unless you started this change yourself." % (
                           type_label.lower(), short_key(_account(accounts, 0)), short_key(new_authority)),
                       "critical", {"target": _account(accounts, 0), "authorityType": type_label,
                                    "newAuthority": new_authority})

    if name == "CloseAccount":
        return _result(base, "token.closeAccount", "Close token account \u2014 HIGH RISK",
                       "Closes token account %s and sends leftover rent SOL to %s. If the destination is not your "
                       "wallet, this can steal funds." % (short_key(_account(accounts, 0)), short_key(_account(accounts, 1))),
                       "high", {"account": _account(accounts, 0), "destination": _account(accounts, 1),
                                "owner": _account(accounts, 2)})

    if (name == "Burn" and len(data) >= 9) or (name == "BurnChecked" and len(data) >= 10):
        amount = read_u64le(data, 1)[0]
        return _result(base, "token.burn", "Burn tokens",
                       "Destroys %s tokens from %s. Burned tokens cannot be recovered." % (
                           str(amount), short_key(_account(accounts, 0))),
                       "high", {"account": _account(accounts, 0), "amount": str(amount)})

    return _result(base, "token." + name, "%s: %s" % (label, name), "%s instruction %s." % (label, name), None, {})


def _parse_compute(base):
    data = base["data"]
    ix = data[0] if data else -1
    if ix == 2 and len(data) >= 5:
        units = int.from_bytes(data[1:5], "little")
        return _result(base, "compute.unitLimit", "Set compute unit limit",
                       "Asks the network for up to %d compute units. This is a fee setting, not a transfer." % units,
                       None, {"units": str(units)})
    if ix == 3 and len(data) >= 9:
        price = read_u64le(data, 1)[0]
        extreme = price >= 1_000_000
        return _result(base, "compute.unitPrice", "Extreme priority fee" if extreme else "Set priority fee",
                       ("Sets a very high priority fee of %d micro-lamports per compute unit. You could overpay a lot "
                        "just to land this transaction." % price) if extreme else
                       ("Sets a priority fee of %d micro-lamports per compute unit." % price),
                       "high" if extreme else None, {"microLamports": str(price)})
    return _result(base, "compute.other", "Compute budget", "Adjusts compute budget settings for this transaction.",
                   None, {})


def _parse_stake(base):
    if len(base["data"]) < 4:
        return _result(base, "stake.unknown", "Stake instruction", "Could not decode this stake instruction.", "info", {})
    ix = _u32(base["data"])
    if ix in (1, 8, 10, 11):
        return _result(base, "stake.authorize", "Stake authorize \u2014 HIGH RISK",
                       "Changes who can control a stake account. If this is your stake, a stranger could take it over.",
                       "high", {"stakeAccount": _account(base["accounts"], 0)})
    if ix == 4:
        lamports = read_u64le(base["data"], 4)[0] if len(base["data"]) >= 12 else 0
        return _result(base, "stake.withdraw", "Stake withdraw \u2014 HIGH RISK",
                       "Withdraws %s from a stake account. Confirm the destination is yours." % lamports_to_sol(lamports),
                       "high", {"lamports": str(lamports)})
    return _result(base, "stake.%d" % ix, "Stake instruction",
                   "This instruction talks to the Stake Program. Check amounts and authorities.", None, {})


def _parse_memo(base):
    text = base["data"].decode("utf-8", errors="replace")
    return _result(base, "memo", "Memo note",
                   "On-chain note: \u201c%s\u201d. A memo cannot give you tokens by itself. Scams often hide a drain "
                   "behind a friendly memo." % text, None, {"memo": text})


def _known(base, title, explanation, kind):
    return _result(base, kind, title, explanation, None, {"dataHex": base["data"][:16].hex()})


def parse_instruction(index, program_id, accounts, data, inner=False, parent_index=None):
    base = {"index": index, "inner": bool(inner), "parentIndex": parent_index, "programId": program_id,
            "accounts": list(accounts), "data": bytes(data)}
    if program_id == SYSTEM_PROGRAM:
        return _parse_system(base)
    if program_id == TOKEN_PROGRAM:
        return _parse_token(base, False)
    if program_id == TOKEN_2022_PROGRAM:
        return _parse_token(base, True)
    if program_id == COMPUTE_BUDGET_PROGRAM:
        return _parse_compute(base)
    if program_id == STAKE_PROGRAM:
        return _parse_stake(base)
    if program_id in (MEMO_PROGRAM, MEMO_PROGRAM_V1):
        return _parse_memo(base)
    if program_id == ATA_PROGRAM:
        return _known(base, "Associated token account",
                      "Creates or recovers a token account so a wallet can hold a token. This is common and usually "
                      "low risk.", "ata")
    if program_id == JUPITER_V6_PROGRAM:
        return _known(base, "Jupiter swap",
                      "Jupiter route instruction. A normal swap still moves tokens, so check the amounts you send and "
                      "receive. Watch for hidden approve or set-authority instructions next to the swap.", "jupiter.swap")
    if program_id in (RAYDIUM_AMM_PROGRAM, RAYDIUM_CLMM_PROGRAM, RAYDIUM_CPMM_PROGRAM):
        return _known(base, "Raydium swap or liquidity",
                      "Raydium program instruction. Confirm the tokens and amounts before signing.", "raydium")
    if program_id == PUMPFUN_PROGRAM:
        return _known(base, "Pump.fun trade",
                      "Pump.fun buy or sell instruction. Meme-coin trades can move fast; check the token mint and "
                      "spend amount.", "pumpfun")
    if program_id == METAPLEX_PROGRAM:
        return _known(base, "Metaplex NFT instruction",
                      "Metaplex metadata instruction. NFT sales should not change your wallet owner or token "
                      "authorities.", "metaplex")
    return _result(base, "unknown", program_name(program_id),
                   "Calls program %s. This decoder does not fully know this program, so read every account and any "
                   "inner token instructions." % short_key(program_id), "info", {"dataHex": base["data"][:24].hex()})


def decode_instruction_data(data_base58):
    from .base58 import decode_base58
    decoded = decode_base58(data_base58) if isinstance(data_base58, str) else None
    return decoded if decoded is not None else b""


format_token_amount = format_amount
format_sol = lamports_to_sol
