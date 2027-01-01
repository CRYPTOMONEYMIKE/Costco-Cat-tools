"""Read-only scan + analysis for the Token-Account Hijack Check.

Given a PUBLIC Solana wallet:
1. getAccountInfo: is the address a normal wallet (owned by the System Program), or was the wallet account itself
   handed to another program (System Assign takeover)? Token mints / token accounts / programs are reported as
   "not a wallet".
2. getTokenAccountsByOwner (SPL Token + Token-2022, jsonParsed): token accounts the wallet still owns. A delegate
   (someone else allowed to move the tokens) is a warning. A foreign close authority is listed as evidence only
   (it is common on purpose: rent-reclaim services, launchpad / vesting locks).
3. getSignaturesForAddress (newest SIG_LIMIT) + getTransaction (jsonParsed) in parallel: look for
   - SPL Token / Token-2022 SetAuthority with authorityType = AccountOwner, signed by this wallet, handing one of
     its token accounts to another owner (a no-op change back to the same owner is ignored)
   - System Assign / AssignWithSeed on the wallet itself
   - token accounts closed after an authority change
4. getMultipleAccounts: current state of every reassigned token account (still exists? who owns it now? balance?)
   and of every new owner (a program-owned new owner is a program / PDA, e.g. staking, escrow, vesting, LP).

Verdicts: hijacked | watch | clean | unknown (data missing: never green when the data is missing).
"""
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout

from . import net

SYSTEM_PROGRAM = "11111111111111111111111111111111"
SPL_TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"  # noqa: S105  # nosec B105 - public program id
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"  # noqa: S105  # nosec B105 - public program id
TOKEN_PROGRAMS = {SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM}

SIG_LIMIT = 200
MAX_TX = 200
TIME_BUDGET_S = 80
FETCH_WORKERS = 6

# Programs that legitimately become the owner of accounts they create (token accounts, bonding curves, pools).
KNOWN_PROGRAMS = {
    SPL_TOKEN_PROGRAM: "SPL Token program",
    TOKEN_2022_PROGRAM: "Token-2022 program",
    "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL": "Associated Token Account program",
    "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P": "pump.fun program",
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA": "PumpSwap program",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8": "Raydium AMM program",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK": "Raydium CLMM program",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc": "Orca Whirlpool program",
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo": "Meteora DLMM program",
    "Stake11111111111111111111111111111111111111": "Stake program",
    "StakeConfig11111111111111111111111111111111": "Stake config program",
    "Vote111111111111111111111111111111111111111": "Vote program",
    "AddressLookupTab1e1111111111111111111111111": "Address Lookup Table program",
    "ComputeBudget111111111111111111111111111111": "Compute Budget program",
    "metaqbxxUerdq28cj1RbAWkYQm3ybzjb6a8bt518x1s": "Metaplex Token Metadata program",
    "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4": "Jupiter program",
    "BPFLoaderUpgradeab1e11111111111111111111111": "BPF Upgradeable Loader",
}


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else 0


def _keys(msg, meta):
    out = []
    for item in msg.get("accountKeys") if isinstance(msg.get("accountKeys"), list) else []:
        out.append(str(item.get("pubkey") or "") if isinstance(item, dict) else str(item or ""))
    loaded = meta.get("loadedAddresses")
    if isinstance(loaded, dict):
        for k in list(loaded.get("writable") or []) + list(loaded.get("readonly") or []):
            out.append(str(k))
    return out


def _instructions(tx, meta):
    msg = tx.get("message") or {}
    out = list(msg.get("instructions") or []) if isinstance(msg.get("instructions"), list) else []
    for inner in meta.get("innerInstructions") or [] if isinstance(meta.get("innerInstructions"), list) else []:
        if isinstance(inner, dict) and isinstance(inner.get("instructions"), list):
            out.extend(inner["instructions"])
    return [i for i in out if isinstance(i, dict)]


def _ui(amount):
    if not isinstance(amount, dict):
        return 0.0
    s = amount.get("uiAmountString")
    if isinstance(s, str):
        try:
            return float(s)
        except ValueError:
            return 0.0
    v = amount.get("uiAmount")
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0


def parse_tx(signature, raw, wallet, sig_row=None):
    """Pull authority-change, assign, close and token-move events out of one jsonParsed transaction."""
    if not isinstance(raw, dict):
        return None
    meta = raw.get("meta")
    tx = raw.get("transaction")
    msg = tx.get("message") if isinstance(tx, dict) else None
    if not isinstance(meta, dict) or not isinstance(msg, dict):
        return None
    keys = _keys(msg, meta)
    owners = {}
    amounts = {}
    mints = {}
    for side in ("preTokenBalances", "postTokenBalances"):
        for b in meta.get(side) or [] if isinstance(meta.get(side), list) else []:
            if isinstance(b, dict) and isinstance(b.get("accountIndex"), int):
                i = b["accountIndex"]
                if 0 <= i < len(keys):
                    if b.get("owner"):
                        owners.setdefault(keys[i], b["owner"])
                    if b.get("mint"):
                        mints.setdefault(keys[i], b["mint"])
    for b in meta.get("postTokenBalances") or [] if isinstance(meta.get("postTokenBalances"), list) else []:
        if isinstance(b, dict) and isinstance(b.get("accountIndex"), int) and 0 <= b["accountIndex"] < len(keys):
            amounts[keys[b["accountIndex"]]] = _ui(b.get("uiTokenAmount"))
    pre_amt = {}
    for b in meta.get("preTokenBalances") or [] if isinstance(meta.get("preTokenBalances"), list) else []:
        if isinstance(b, dict) and isinstance(b.get("accountIndex"), int) and 0 <= b["accountIndex"] < len(keys):
            pre_amt[keys[b["accountIndex"]]] = _ui(b.get("uiTokenAmount"))
    bt = raw.get("blockTime")
    if not isinstance(bt, (int, float)) and sig_row:
        bt = sig_row.get("blockTime")
    slot = raw.get("slot")
    if not isinstance(slot, int) and sig_row:
        slot = sig_row.get("slot")
    ev = {"signature": signature, "slot": slot if isinstance(slot, int) else 0,
          "time": int(bt) if isinstance(bt, (int, float)) else None, "failed": meta.get("err") is not None,
          "set_owner": [], "set_close": [], "assign": [], "close": [], "moves": [], "created": []}
    if ev["failed"]:
        return ev
    for ins in _instructions(tx, meta):
        parsed = ins.get("parsed")
        if not isinstance(parsed, dict):
            continue
        info = parsed.get("info") if isinstance(parsed.get("info"), dict) else {}
        typ = parsed.get("type")
        prog = ins.get("program")
        if prog in ("spl-token", "spl-token-2022"):
            if typ == "setAuthority":
                at = str(info.get("authorityType") or "").lower()
                acc = info.get("account")
                row = {"account": acc, "authority": info.get("authority"), "new": info.get("newAuthority"),
                       "before_owner": owners.get(acc)}
                if at == "accountowner":
                    ev["set_owner"].append(row)
                elif at == "closeaccount":
                    ev["set_close"].append(row)
            elif typ == "closeAccount":
                ev["close"].append({"account": info.get("account"), "by": info.get("owner") or info.get("authority"),
                                    "destination": info.get("destination")})
            elif typ in ("transfer", "transferChecked"):
                src = info.get("source")
                ev["moves"].append({"account": src, "owner_before": owners.get(src),
                                    "authority": info.get("authority") or info.get("multisigAuthority")})
            elif typ in ("initializeAccount", "initializeAccount2", "initializeAccount3"):
                ev["created"].append({"account": info.get("account"), "owner": info.get("owner")})
        elif prog == "system" and typ in ("assign", "assignWithSeed"):
            ev["assign"].append({"account": info.get("account"), "new_owner": info.get("owner")})
    ev["pre_amounts"] = pre_amt
    ev["post_amounts"] = amounts
    ev["mints"] = mints
    ev["owners"] = owners
    return ev


def current_token_flags(token_accounts, wallet):
    """Delegates / foreign close authorities on token accounts the wallet still owns."""
    delegates, closes = [], []
    count = 0
    for acc in token_accounts:
        try:
            info = acc["account"]["data"]["parsed"]["info"]
        except (KeyError, TypeError):
            continue
        if not isinstance(info, dict):
            continue
        count += 1
        amt = _ui(info.get("tokenAmount"))
        row = {"account": acc.get("pubkey"), "mint": info.get("mint"), "amount": amt,
               "state": info.get("state"), "owner_is_wallet": info.get("owner") in (None, wallet)}
        d = info.get("delegate")
        delegated = _ui(info.get("delegatedAmount")) if isinstance(info.get("delegatedAmount"), dict) else None
        if isinstance(d, str) and d and d != wallet and (delegated is None or delegated > 0):
            delegates.append(dict(row, who=d))
        ca = info.get("closeAuthority")
        if isinstance(ca, str) and ca and ca != wallet:
            closes.append(dict(row, who=ca))
    return count, delegates, closes


def analyze(wallet, events, current, meta=None):
    """events: parsed txs (any order). current: dict with wallet account info + token account flags +
    current state of reassigned accounts + new-owner account info. Pure logic, no network."""
    meta = dict(meta or {})
    ordered = sorted(events, key=lambda e: e.get("slot") or 0)
    changes = []          # owner changes away from the wallet
    returned = []         # owner changes that gave an account back to the wallet
    assigns = []
    close_auth_hist = []
    self_closed = 0
    closed_after = {}
    moved_after = {}
    last_owner = {}
    for e in ordered:
        for c in e["created"]:
            if c.get("account") and c.get("owner"):
                last_owner.setdefault(c["account"], c["owner"])
        for s in e["set_owner"]:
            acc = s.get("account")
            if not acc:
                continue
            before = s.get("authority") or s.get("before_owner") or last_owner.get(acc)
            new = s.get("new")
            if new == before or (new == wallet and before == wallet):
                continue  # no-op: set to the same owner
            if before == wallet and new and new != wallet:
                changes.append({"account": acc, "new_owner": new, "slot": e["slot"], "time": e["time"],
                                "signature": e["signature"], "mint": e["mints"].get(acc),
                                "amount_before": e["pre_amounts"].get(acc)})
                last_owner[acc] = new
            elif new == wallet and before and before != wallet:
                returned.append({"account": acc, "from": before, "slot": e["slot"], "time": e["time"]})
                last_owner[acc] = wallet
            elif before and new:
                last_owner[acc] = new
        for s in e["set_close"]:
            if s.get("authority") == wallet and s.get("new") and s.get("new") != wallet:
                close_auth_hist.append({"account": s.get("account"), "who": s.get("new")})
        for a in e["assign"]:
            if a.get("account") == wallet:
                assigns.append({"new_owner": a.get("new_owner"), "slot": e["slot"], "time": e["time"],
                                "signature": e["signature"]})
        for c in e["close"]:
            acc = c.get("account")
            if acc in last_owner and last_owner[acc] != wallet:
                closed_after.setdefault(acc, {"by": c.get("by"), "slot": e["slot"], "time": e["time"]})
            elif c.get("by") == wallet:
                self_closed += 1
        for m in e["moves"]:
            acc = m.get("account")
            if acc in last_owner and last_owner[acc] != wallet:
                moved_after[acc] = moved_after.get(acc, 0) + 1

    states = current.get("states") or {}
    new_owner_info = current.get("new_owner_info") or {}
    hijacked, recovered, program_owned = [], [], []
    by_account = {}
    for ch in changes:
        by_account[ch["account"]] = ch  # latest change away from the wallet wins
    for acc, ch in by_account.items():
        st = states.get(acc)
        row = dict(ch)
        row["closed_after"] = closed_after.get(acc)
        row["moved_after"] = moved_after.get(acc, 0)
        if st is None:
            row["now"] = "unknown"
        elif st.get("exists") is False:
            row["now"] = "closed"
        else:
            row["now"] = "exists"
            row["owner_now"] = st.get("token_owner")
            row["amount_now"] = st.get("amount")
            row["mint"] = row.get("mint") or st.get("mint")
        owner_now = row.get("owner_now")
        if row["now"] == "exists" and owner_now == wallet:
            row["status"] = "returned"
            recovered.append(row)
            continue
        if any(r["account"] == acc and r["slot"] >= ch["slot"] for r in returned) and row["now"] != "exists":
            row["status"] = "returned"
            recovered.append(row)
            continue
        target = owner_now if row["now"] == "exists" and owner_now else ch["new_owner"]
        info = new_owner_info.get(target)
        label = KNOWN_PROGRAMS.get(target)
        if not label and isinstance(info, dict) and info.get("exists") and (
                info.get("program_owner") not in (None, SYSTEM_PROGRAM) or info.get("executable")):
            label = "a program / PDA (" + (KNOWN_PROGRAMS.get(info.get("program_owner")) or "program-owned account") + ")"
        row["new_owner_now"] = target
        if label:
            row["status"] = "program"
            row["program_label"] = label
            program_owned.append(row)
        else:
            row["status"] = "hijacked" if row["now"] != "closed" else "hijacked_closed"
            hijacked.append(row)

    # wallet-level assign
    w_owner = current.get("wallet_program_owner")
    w_exists = current.get("wallet_exists", True)
    wallet_takeover = None
    wallet_program_note = None
    if w_exists and w_owner and w_owner != SYSTEM_PROGRAM:
        real_assign = [a for a in assigns if a.get("new_owner") == w_owner]
        if real_assign or not current.get("wallet_has_data"):
            wallet_takeover = {"owner": w_owner, "label": KNOWN_PROGRAMS.get(w_owner), "seen_in_history": bool(real_assign)}
        else:
            wallet_program_note = w_owner
    past_assign = [a for a in assigns if a.get("new_owner") != SYSTEM_PROGRAM]
    assign_recovered = bool(past_assign) and not wallet_takeover and w_owner == SYSTEM_PROGRAM

    delegates = current.get("delegates") or []
    closes = current.get("closes") or []
    close_nonzero = [c for c in closes if (c.get("amount") or 0) > 0]

    incomplete = bool(meta.get("incomplete"))
    if wallet_takeover or hijacked:
        verdict = "hijacked"
    elif delegates or recovered or program_owned or assign_recovered:
        verdict = "watch"
    elif incomplete:
        verdict = "unknown"
    else:
        verdict = "clean"

    new_owner_counts = {}
    for h in hijacked:
        k = h.get("new_owner_now")
        new_owner_counts[k] = new_owner_counts.get(k, 0) + 1
    rep = {
        "wallet": wallet, "verdict": verdict,
        "hijacked": hijacked, "recovered": recovered, "program_owned": program_owned,
        "wallet_takeover": wallet_takeover, "wallet_program_note": wallet_program_note,
        "assign_recovered": assign_recovered, "past_assigns": past_assign,
        "delegates": delegates, "closes": closes, "close_nonzero": close_nonzero,
        "close_auth_hist": close_auth_hist, "self_closed": self_closed,
        "owner_changes": len(changes), "same_new_owner": max(new_owner_counts.values()) if new_owner_counts else 0,
        "token_accounts_now": current.get("token_accounts_now"),
        "wallet_program_owner": w_owner, "wallet_exists": w_exists,
        "balance_lamports": current.get("balance_lamports"),
    }
    times = [e["time"] for e in ordered if e.get("time") is not None]
    rep["oldest"] = min(times) if times else None
    rep["newest"] = max(times) if times else None
    rep["txs_read"] = len(ordered)
    rep.update(meta)
    return rep


def account_kind(addr, rpc_transport=None):
    """Return (kind, value). kind: wallet | mint | token_account | program | missing."""
    res = net.try_endpoints("getAccountInfo", [addr, {"encoding": "jsonParsed"}], rpc_transport)
    val = res.get("value") if isinstance(res, dict) else None
    if not isinstance(val, dict):
        return "missing", None
    owner = val.get("owner")
    data = val.get("data")
    if owner in TOKEN_PROGRAMS and isinstance(data, dict):
        typ = (data.get("parsed") or {}).get("type")
        if typ == "mint":
            return "mint", val
        if typ == "account":
            return "token_account", val
    if val.get("executable"):
        return "program", val
    return "wallet", val


def _has_data(val):
    data = val.get("data") if isinstance(val, dict) else None
    if isinstance(data, list):
        return bool(data and data[0])
    if isinstance(data, dict):
        return True
    return bool(data)


def token_accounts(wallet, rpc_transport=None):
    out, failed = [], 0
    for prog in (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
        try:
            res = net.try_endpoints("getTokenAccountsByOwner", net.token_account_params(wallet, prog), rpc_transport)
        except net.RpcError:
            failed += 1
            continue
        vals = res.get("value") if isinstance(res, dict) else None
        out.extend(v for v in (vals or []) if isinstance(v, dict))
    return out, failed


def _multiple(addrs, rpc_transport=None):
    out = {}
    addrs = list(dict.fromkeys(a for a in addrs if a))
    for i in range(0, len(addrs), 100):
        chunk = addrs[i:i + 100]
        res = net.try_endpoints("getMultipleAccounts", [chunk, {"encoding": "jsonParsed"}], rpc_transport)
        vals = res.get("value") if isinstance(res, dict) else None
        for a, v in zip(chunk, vals or [], strict=False):
            out[a] = v
    return out


def _token_state(v):
    if not isinstance(v, dict):
        return {"exists": False}
    data = v.get("data")
    info = {}
    if isinstance(data, dict):
        info = (data.get("parsed") or {}).get("info") or {}
    return {"exists": True, "token_owner": info.get("owner"), "amount": _ui(info.get("tokenAmount")),
            "mint": info.get("mint"), "program_owner": v.get("owner")}


def _owner_info(v):
    if not isinstance(v, dict):
        return {"exists": False}
    return {"exists": True, "program_owner": v.get("owner"), "executable": bool(v.get("executable"))}


def scan_wallet(wallet, rpc_transport=None):
    kind, val = account_kind(wallet, rpc_transport)
    if kind in ("mint", "token_account", "program"):
        return {"wallet": wallet, "kind": kind}
    current = {"wallet_exists": kind != "missing",
               "wallet_program_owner": val.get("owner") if isinstance(val, dict) else None,
               "wallet_has_data": _has_data(val) if isinstance(val, dict) else False,
               "balance_lamports": _int(val.get("lamports")) if isinstance(val, dict) else 0}
    incomplete = False
    notes = []
    try:
        sigs = net.try_endpoints("getSignaturesForAddress", [wallet, {"limit": SIG_LIMIT}], rpc_transport)
    except net.RpcError:
        sigs = None
    if sigs is None:
        incomplete = True
        notes.append("history")
        sigs = []
    sigs = [r for r in sigs if isinstance(r, dict) and r.get("signature")]
    ok = [r for r in sigs if not r.get("err")]
    rows = ok[:MAX_TX]
    events, unreadable = [], 0
    started = time.time()
    timed_out = False

    def fetch(row):
        raw = net.try_endpoints("getTransaction", [row["signature"], {
            "encoding": "jsonParsed", "maxSupportedTransactionVersion": 1, "commitment": "confirmed"}], rpc_transport)
        return parse_tx(row["signature"], raw, wallet, row)

    workers = 1 if rpc_transport is not None else FETCH_WORKERS
    pool = ThreadPoolExecutor(max_workers=workers)
    try:
        futures = [pool.submit(fetch, row) for row in rows]
        for fut in futures:
            left = TIME_BUDGET_S - (time.time() - started)
            if left <= 0:
                timed_out = True
                break
            try:
                p = fut.result(timeout=left)
            except FuturesTimeout:
                timed_out = True
                break
            except net.RpcError:
                unreadable += 1
                continue
            if p is None:
                unreadable += 1
                continue
            events.append(p)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    if timed_out or (rows and unreadable > max(2, len(rows) // 10)):
        incomplete = True
        notes.append("transactions")

    tas, ta_failed = token_accounts(wallet, rpc_transport)
    if ta_failed == 2:
        incomplete = True
        notes.append("token accounts")
    count, delegates, closes = current_token_flags(tas, wallet)
    current["token_accounts_now"] = count if ta_failed < 2 else None
    current["delegates"] = delegates
    current["closes"] = closes

    cand = []
    for e in events:
        for s in e["set_owner"]:
            if s.get("account"):
                cand.append(s["account"])
    states = {}
    new_owner_info = {}
    if cand:
        try:
            got = _multiple(cand, rpc_transport)
            states = {a: _token_state(v) for a, v in got.items()}
            targets = []
            for st in states.values():
                if st.get("token_owner"):
                    targets.append(st["token_owner"])
            for e in events:
                for s in e["set_owner"]:
                    if s.get("new"):
                        targets.append(s["new"])
            got2 = _multiple(targets, rpc_transport)
            new_owner_info = {a: _owner_info(v) for a, v in got2.items()}
        except net.RpcError:
            incomplete = True
            notes.append("account states")
    current["states"] = states
    current["new_owner_info"] = new_owner_info
    return analyze(wallet, events, current, {
        "kind": "wallet", "signatures_seen": len(sigs), "failed_sigs": len(sigs) - len(ok),
        "unreadable": unreadable, "timed_out": timed_out, "incomplete": incomplete, "missing_parts": notes,
        "partial": len(sigs) >= SIG_LIMIT, "history_failed": "history" in notes,
    })
