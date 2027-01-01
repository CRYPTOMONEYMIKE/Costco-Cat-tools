"""Stake Check lookups (port of stake-check web v3 src/lib/lookup.ts) plus Telegram wallet / identity handling.

Auto mode (default): the pasted address is read once and routed by what it is:
  stake account -> stake report (v3 checkStakeAccount)
  vote account  -> validator report (v3 checkValidator)
  wallet        -> lists the wallet's native stake accounts and checks each one (Telegram addition, since members
                   usually know their wallet address, not their stake account address)
  missing       -> if it is a validator identity (node) address, shows that validator; otherwise "missing"
  other program -> "other" (v1 fix 4: not treated as a wallet)
"/stake validator <addr>" and "/stake wallet <addr>" force a view.
"""
import time

from .guard import inspect_stake_input
from .net import NetworkUnavailableError
from .stake import (VOTE_PROGRAM_ID, authorities_match, classify_account_kind, classify_stake_state,
                    parse_stake_account, with_lockup_status)
from .validator import (concentration_notes, find_by_node_identity, find_vote_account, rank_by_stake,
                        to_validator_snapshot, total_activated_stake)
from .verdict import (build_stake_verdict, build_validator_verdict, missing_account_verdict, other_program_verdict,
                      rpc_unavailable_verdict, validator_not_found_verdict, wallet_address_verdict)

MAX_WALLET_STAKES_SHOWN = 10


def _price(client, include_price):
    if not include_price:
        return None
    try:
        return client.get_sol_usd()
    except Exception:  # price is optional; never fail the check because of it
        return None


def _stake_report(client, address, account, epoch, vote_cache, sol_usd, now):
    parsed = parse_stake_account(account)
    lockup = with_lockup_status(parsed["lockup"] if parsed else None, epoch, now)
    state = classify_stake_state(parsed, epoch)
    vote = parsed["votePubkey"] if parsed else None
    validator = None
    validator_missing = False
    network_total = None
    if vote:
        if vote not in vote_cache:
            vote_cache[vote] = client.get_vote_accounts(vote)
        va = vote_cache[vote]
        found = find_vote_account(va, vote)
        if found:
            # Network share needs the full list; load it once, and skip the share if that fails.
            if "__all__" not in vote_cache:
                try:
                    vote_cache["__all__"] = client.get_vote_accounts()
                except NetworkUnavailableError:
                    vote_cache["__all__"] = None
            allv = vote_cache["__all__"]
            network_total = total_activated_stake(allv) if allv else None
            validator = to_validator_snapshot(found["record"], found["delinquent"], network_total)
        else:
            validator_missing = True
    try:
        lamports = int(account.get("lamports") or 0)
    except (TypeError, ValueError):
        lamports = 0
    draft = {
        "kind": "stake",
        "source": "live",
        "address": address,
        "currentEpoch": epoch,
        "stakeState": state,
        "accountLamports": lamports,
        "rentExemptReserveLamports": parsed["rentExemptReserveLamports"] if parsed else 0,
        "stakedLamports": parsed["stakedLamports"] if parsed else 0,
        "votePubkey": vote,
        "staker": parsed["staker"] if parsed else None,
        "withdrawer": parsed["withdrawer"] if parsed else None,
        "authoritiesMatch": authorities_match(parsed["staker"] if parsed else None,
                                              parsed["withdrawer"] if parsed else None),
        "lockup": lockup,
        "validator": validator,
        "validatorMissing": validator_missing,
        "solUsd": sol_usd,
    }
    draft["verdict"] = build_stake_verdict(draft)
    return draft


def _validator_report(client, vote_accounts, found, epoch, sol_usd, matched_identity=None):
    snap = to_validator_snapshot(found["record"], found["delinquent"], total_activated_stake(vote_accounts))
    rank, total = rank_by_stake(vote_accounts, snap["votePubkey"])
    snap["rank"] = rank
    snap["validatorCount"] = total
    return {
        "kind": "validator",
        "source": "live",
        "currentEpoch": epoch,
        "validator": snap,
        "solUsd": sol_usd,
        "matchedIdentity": matched_identity,
        "concentration": concentration_notes(snap),
        "verdict": build_validator_verdict(snap),
    }


def _identity_report(client, address, epoch, sol_usd):
    """A validator identity (node) address is a normal system account; show its validator if it is one."""
    try:
        va = client.get_vote_accounts()
    except NetworkUnavailableError:
        return None
    found = find_by_node_identity(va, address)
    return _validator_report(client, va, found, epoch, sol_usd, address) if found else None


def _wallet_report(client, address, epoch, sol_usd, now):
    try:
        rows = client.get_wallet_stake_accounts(address)
    except NetworkUnavailableError:
        v = wallet_address_verdict()
        return {"kind": "wallet", "address": address, "stakeListUnavailable": True, "verdict": v}
    if not rows:
        ident = _identity_report(client, address, epoch, sol_usd)
        if ident:
            return ident
        return {"kind": "wallet", "address": address, "stakeListUnavailable": False,
                "verdict": wallet_address_verdict()}
    vote_cache = {}
    reports = []
    for row in rows:
        acct = row["account"]
        if classify_account_kind(acct) != "stake":
            continue
        reports.append(_stake_report(client, row["pubkey"], acct, epoch, vote_cache, sol_usd, now))
    order = {"action": 0, "caution": 1, "unavailable": 2, "healthy": 3}
    reports.sort(key=lambda r: (order.get(r["verdict"]["level"], 9), -r["accountLamports"]))
    if not reports:
        return {"kind": "wallet", "address": address, "stakeListUnavailable": False,
                "verdict": wallet_address_verdict()}
    return {"kind": "wallet-stakes", "address": address, "currentEpoch": epoch, "solUsd": sol_usd,
            "stakes": reports, "total": len(reports), "shown": min(len(reports), MAX_WALLET_STAKES_SHOWN)}


def run_check(raw, client, include_price=True, now_unix_seconds=None):
    """Main entry. Returns a report dict. Never raises for network problems; never touches the network for secrets."""
    g = inspect_stake_input(raw)
    if not g["ok"]:
        return {"kind": "secret-blocked" if g["refused_private"] else "invalid", "reason": g["reason"]}
    if g["address"] is None:
        return {"kind": "usage", "mode": g["mode"]}
    address, mode = g["address"], g["mode"]
    now = int(now_unix_seconds if now_unix_seconds is not None else time.time())
    try:
        if mode == "validator":
            va = client.get_vote_accounts()
            epoch = client.get_epoch()
            found = find_vote_account(va, address)
            ident = None
            if not found:
                found = find_by_node_identity(va, address)
                ident = address if found else None
            if not found:
                return {"kind": "missing", "address": address, "verdict": validator_not_found_verdict()}
            return _validator_report(client, va, found, epoch, _price(client, include_price), ident)

        account = client.get_account(address)
        epoch = client.get_epoch()
        kind = classify_account_kind(account)

        if mode == "wallet":
            if kind == "stake":
                return _stake_report(client, address, account, epoch, {}, _price(client, include_price), now)
            return _wallet_report(client, address, epoch, _price(client, include_price), now)

        if kind == "stake":
            return _stake_report(client, address, account, epoch, {}, _price(client, include_price), now)

        if mode == "auto" and kind == "other" and account.get("owner") == VOTE_PROGRAM_ID:
            va = client.get_vote_accounts()
            found = find_vote_account(va, address)
            if not found:
                return {"kind": "missing", "address": address, "verdict": validator_not_found_verdict()}
            return _validator_report(client, va, found, epoch, _price(client, include_price))

        if mode == "stake":
            if kind == "missing":
                return {"kind": "missing", "address": address, "verdict": missing_account_verdict()}
            if kind == "wallet":
                return {"kind": "wallet", "address": address, "stakeListUnavailable": False,
                        "verdict": wallet_address_verdict()}
            owner = account.get("owner") or "unknown"
            return {"kind": "other", "address": address, "owner": owner,
                    "isVoteAccount": owner == VOTE_PROGRAM_ID, "verdict": other_program_verdict(owner)}

        if kind == "wallet":
            return _wallet_report(client, address, epoch, _price(client, include_price), now)

        if kind == "missing":
            va = client.get_vote_accounts()
            found = find_by_node_identity(va, address)
            if found:
                return _validator_report(client, va, found, epoch, _price(client, include_price), address)
            return {"kind": "missing", "address": address, "verdict": missing_account_verdict()}

        owner = account.get("owner") or "unknown"
        return {"kind": "other", "address": address, "owner": owner, "isVoteAccount": False,
                "verdict": other_program_verdict(owner)}
    except NetworkUnavailableError:
        return {"kind": "rpc-unavailable", "verdict": rpc_unavailable_verdict()}
