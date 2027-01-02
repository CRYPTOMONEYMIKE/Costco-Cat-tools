"""Read-only mint analysis (port of web v2 src/lib/analyze.ts).

Secret-looking input returns before any network call. Invalid mints also return before any network call.
"""
import time

from . import rpc
from .base58 import decode_base58, encode_base58, is_solana_pubkey
from .bytesutil import read_pubkey, read_u64_le
from .constants import (JUPITER_HOLDERS_URL, JUPITER_LOCK_PROGRAM_ID, STREAMFLOW_PROGRAM_ID, SYSTEM_PROGRAM_ID,
                        TOKEN_2022_PROGRAM_ID, TOKEN_PROGRAM_ID, UNAVAILABLE_HEADLINE)
from .jupiter_lock import (decode_jupiter_lock, jupiter_next_unlock, jupiter_schedule_record, jupiter_unlocked_at,
                           jupiter_upcoming_events)
from .secret_guard import guard_mint_input
from .streamflow import (STREAMFLOW_SYSTEM_PDA_CAVEAT, decode_streamflow, streamflow_next_unlock,
                         streamflow_schedule_record, streamflow_unlocked_at)

TOKEN_PROGRAMS = (TOKEN_PROGRAM_ID, TOKEN_2022_PROGRAM_ID)


def unavailable(mint, reason):
    return {"status": "unavailable", "mint": mint, "replay": False, "reason": reason or UNAVAILABLE_HEADLINE}


def token_account_authority(account, mint):
    if account["owner"] not in TOKEN_PROGRAMS:
        return None
    data = account["data"]
    if len(data) < 72:
        return None
    if decode_base58(mint) is None:
        return None
    if encode_base58(read_pubkey(data, 0)) != mint:
        return None
    # Amount lives at offset 64; a zero balance is not a vault worth showing.
    if read_u64_le(data, 64) == 0:
        return None
    return encode_base58(read_pubkey(data, 32))


def _undecoded(address, rank, balance_ui, program):
    jup = program == "jupiter-lock"
    return {
        "address": address,
        "program": program,
        "programId": JUPITER_LOCK_PROGRAM_ID if jup else STREAMFLOW_PROGRAM_ID,
        "holderRank": rank,
        "balanceUi": balance_ui,
        "decoded": False,
        "scheduleNote": ("This holder is owned by Jupiter Lock, but the vesting schedule bytes did not match the known "
                         "layout.") if jup else
                        ("Detected Streamflow vesting vault. The account is owned by Streamflow, but the binary layout "
                         "did not match the schedule fields this app knows how to read."),
        "recipient": None,
        "cancelable": None,
        "cancelled": False,
        "totalLockedRaw": None,
        "claimedRaw": None,
        "stillTimeLockedRaw": None,
        "claimableNowRaw": None,
        "nextUnlock": None,
        "upcomingEvents": [],
        "rawSchedule": None,
        "escrowTokens": None,
        "forensicCaveat": None if jup else
        "This Streamflow account did not decode, so the escrow_tokens authority could not be checked.",
        "synthetic": False,
    }


def build_jupiter_vault(address, rank, balance_ui, account, mint, decimals, now_sec):
    s = decode_jupiter_lock(account["data"])
    if not s or s["tokenMint"] != mint:
        return _undecoded(address, rank, balance_ui, "jupiter-lock")
    unlocked = jupiter_unlocked_at(s, now_sec)
    still = s["totalLocked"] - unlocked if s["totalLocked"] > unlocked else 0
    claimable = unlocked - s["totalClaimedAmount"] if unlocked > s["totalClaimedAmount"] else 0
    rec = dict(jupiter_schedule_record(s))
    rec["stillTimeLockedUi"] = repr_js_number(float(still) / 10 ** decimals)
    rec["claimableNowUi"] = repr_js_number(float(claimable) / 10 ** decimals)
    return {
        "address": address,
        "program": "jupiter-lock",
        "programId": JUPITER_LOCK_PROGRAM_ID,
        "holderRank": rank,
        "balanceUi": balance_ui,
        "decoded": True,
        "scheduleNote": "This Jupiter Lock vault is marked cancelled." if s["cancelledAt"]
        else "Jupiter Lock vesting schedule decoded from the escrow account.",
        "recipient": s["recipient"],
        "cancelable": s["cancelable"],
        "cancelled": s["cancelledAt"] > 0,
        "totalLockedRaw": s["totalLocked"],
        "claimedRaw": s["totalClaimedAmount"],
        "stillTimeLockedRaw": still,
        "claimableNowRaw": claimable,
        "nextUnlock": jupiter_next_unlock(s, now_sec),
        "upcomingEvents": jupiter_upcoming_events(s, now_sec),
        "rawSchedule": rec,
        "escrowTokens": None,
        "forensicCaveat": None,
        "synthetic": False,
    }


def repr_js_number(x):
    """JS String(number): integral values print without a trailing .0."""
    if x == int(x) and abs(x) < 1e21:
        return str(int(x))
    return repr(x)


def build_streamflow_vault(address, rank, balance_ui, account, mint, now_sec):
    s = decode_streamflow(account["data"])
    if not s or s["mint"] != mint:
        return _undecoded(address, rank, balance_ui, "streamflow")
    unlocked = streamflow_unlocked_at(s, now_sec)
    still = s["depositedAmount"] - unlocked if s["depositedAmount"] > unlocked else 0
    claimable = unlocked - s["withdrawnAmount"] if unlocked > s["withdrawnAmount"] else 0
    nxt = streamflow_next_unlock(s, now_sec)
    return {
        "address": address,
        "program": "streamflow",
        "programId": STREAMFLOW_PROGRAM_ID,
        "holderRank": rank,
        "balanceUi": balance_ui,
        "decoded": True,
        "scheduleNote": "Streamflow stream decoded and marked closed." if s["closed"]
        else "Streamflow vesting schedule decoded from the stream account.",
        "recipient": s["recipient"],
        "cancelable": s["cancelableBySender"] or s["cancelableByRecipient"],
        "cancelled": s["canceledAt"] > 0,
        "totalLockedRaw": s["depositedAmount"],
        "claimedRaw": s["withdrawnAmount"],
        "stillTimeLockedRaw": still,
        "claimableNowRaw": claimable,
        "nextUnlock": nxt,
        "upcomingEvents": [nxt] if nxt else [],
        "rawSchedule": streamflow_schedule_record(s),
        "escrowTokens": s["escrowTokens"],
        "forensicCaveat": None,
        "synthetic": False,
    }


def token_account_owner(account):
    if account["owner"] not in TOKEN_PROGRAMS:
        return None
    if len(account["data"]) < 64:
        return None
    return encode_base58(read_pubkey(account["data"], 32))


def vault_from_account(address, rank, balance_ui, account, mint, decimals, now_sec):
    if account["owner"] == JUPITER_LOCK_PROGRAM_ID:
        return build_jupiter_vault(address, rank, balance_ui, account, mint, decimals, now_sec)
    if account["owner"] == STREAMFLOW_PROGRAM_ID:
        return build_streamflow_vault(address, rank, balance_ui, account, mint, now_sec)
    return None


def annotate_streamflow_escrows(vaults, transport):
    targets = [v for v in vaults if v["program"] == "streamflow" and v["escrowTokens"]]
    if not targets:
        return
    could_not = ("Could not confirm whether the Streamflow escrow_tokens authority is the Contract account or a "
                 "System-owned PDA.")
    try:
        escrows = rpc.get_multiple_accounts_chunked([v["escrowTokens"] for v in targets], transport)
    except Exception:
        for v in targets:
            v["forensicCaveat"] = could_not
        return
    lookups = []
    for v, escrow in zip(targets, escrows, strict=False):
        if not escrow:
            v["forensicCaveat"] = ("The Streamflow escrow_tokens account had no on-chain account data, so its authority "
                                   "could not be confirmed.")
            continue
        authority = token_account_owner(escrow)
        if not authority:
            v["forensicCaveat"] = ("The Streamflow escrow_tokens account was not a token account, so its authority "
                                   "could not be confirmed.")
            continue
        if authority == v["address"]:
            continue
        lookups.append((v, authority))
    if not lookups:
        return
    try:
        accounts = rpc.get_multiple_accounts_chunked([a for _v, a in lookups], transport)
    except Exception:
        for v, _a in lookups:
            v["forensicCaveat"] = could_not
        return
    for (v, authority), acc in zip(lookups, accounts, strict=False):
        if not acc or acc["owner"] == SYSTEM_PROGRAM_ID:
            v["forensicCaveat"] = STREAMFLOW_SYSTEM_PDA_CAVEAT
            continue
        v["forensicCaveat"] = "Streamflow escrow_tokens authority %s is not the Contract account %s." % (
            authority, v["address"])


def analyze_mint(raw_input, transport=None, now_sec=None):
    transport = transport or rpc.http_json
    g = guard_mint_input(raw_input)
    if not g["ok"]:
        if g["kind"] != "invalid":
            return {"status": "blocked", "message": g["message"]}
        return {"status": "invalid",
                "message": "That is not a Solana token mint. Send the mint address only - a base58 public key, not a "
                           "wallet secret."}
    mint = g["mint"]
    if not is_solana_pubkey(mint):
        return {"status": "invalid", "message": "That is not a Solana token mint."}
    if now_sec is None:
        now_sec = int(time.time())

    try:
        holders = rpc.fetch_holders(mint, transport)
        supply = rpc.fetch_token_supply(mint, transport)
        holder_accounts = rpc.get_multiple_accounts_chunked([h["address"] for h in holders], transport)

        vaults = []
        follow_ups = []
        accounts_missing = 0
        program_owned = 0
        for index, holder in enumerate(holders):
            account = holder_accounts[index] if index < len(holder_accounts) else None
            if not account:
                accounts_missing += 1
                continue
            if account["owner"] not in (SYSTEM_PROGRAM_ID,) + TOKEN_PROGRAMS:
                program_owned += 1
            direct = vault_from_account(holder["address"], index + 1, holder["amount"], account, mint,
                                        supply["decimals"], now_sec)
            if direct:
                vaults.append(direct)
                continue
            authority = token_account_authority(account, mint)
            if authority:
                follow_ups.append({"rank": index + 1, "balanceUi": holder["amount"], "authority": authority})

        if follow_ups:
            authority_accounts = rpc.get_multiple_accounts_chunked([f["authority"] for f in follow_ups], transport)
            for item, account in zip(follow_ups, authority_accounts, strict=False):
                if not account:
                    continue
                vault = vault_from_account(item["authority"], item["rank"], item["balanceUi"], account, mint,
                                           supply["decimals"], now_sec)
                if vault and not any(v["address"] == vault["address"] for v in vaults):
                    vaults.append(vault)

        annotate_streamflow_escrows(vaults, transport)

        vaults.sort(key=lambda v: (v["nextUnlock"]["timestamp"] if v["nextUnlock"] else 2 ** 53 - 1, -v["balanceUi"]))

        coverage = {
            "holdersReturned": len(holders),
            "holdersChecked": len(holders) - accounts_missing,
            "accountsMissing": accounts_missing,
            "programOwnedHolders": program_owned,
            "supplyRaw": str(supply["amountRaw"]),
            "supplyUi": supply["uiAmount"],
            "decimals": supply["decimals"],
            "supplySource": supply["source"],
            "holdersSource": JUPITER_HOLDERS_URL + "/" + mint,
        }
        return {"status": "success", "mint": mint, "replay": False, "replayLabel": None, "vaults": vaults,
                "coverage": coverage, "checkedAt": now_sec}
    except Exception as e:  # any read failure is "unavailable", never a clean result
        reason = str(e) if isinstance(e, rpc.RpcUnavailableError) and str(e) else "The public lookup failed."
        return unavailable(mint, reason)
