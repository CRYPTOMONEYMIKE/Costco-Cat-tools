"""Durable Nonce & Wallet-Takeover Check (Phase 16). Read-only.

Answers two questions for ONE public Solana address:
  1. Is this wallet account still a normal wallet, or was it reassigned to another program?
     (Durable-nonce drainers can pre-sign an "assign wallet to drainer program" transaction that
     stays valid until they submit it. After that, the drainer program controls the wallet.)
  2. Which durable nonce accounts name this wallet as their authority? Who created/funded each one,
     who holds its authority now, and has it been used (advanced) since?

It also lists durable-nonce transactions the wallet SIGNED in its recent history, and who controls
those nonce accounts.

Limits (stated in the output): an already-signed transaction that has NOT been submitted yet is
invisible on-chain. "Nothing found" is never a guarantee.
"""
from __future__ import annotations

import base64
import struct
import time
from concurrent.futures import ThreadPoolExecutor

from .rpc import RpcClient, RpcError, _is_owner, is_readable_transaction
from .safety import (
    NFA_LINE, SYSTEM_PROGRAM, TOKEN_2022_PROGRAM, TOKEN_PROGRAM,
    b58decode, b58encode, clean_text, detect_secret_paste, enforce_telegram_cap,
    extract_address, fmt_pt, is_tx_url, is_valid_solana_address, now_pt_str, short,
)

NONCE_ACCOUNT_SIZE = 80
NONCE_RENT_LAMPORTS = 1_056_640  # minimum for 80 bytes; informational only
DEFAULT_HISTORY = 25
MAX_HISTORY = 60
MAX_NONCE_DETAILS = 5
MAX_NONCE_DETAIL_LOOKUPS = 20
RPC_WORKERS = 2  # gentler on free public RPC rate limits  # Medium #5: fetch details for more accounts, sort by risk, THEN show the top 5
TOTAL_BUDGET_S = 80

STOP_SECRET = (
    "🛑 STOP! That looks like a seed phrase or private key.\n\n"
    "🙅 I did NOT read it, save it, or repeat it. Please delete that message.\n"
    "🔐 If anyone else could see it, move your funds to a brand-new wallet with a new seed phrase.\n\n"
    "✅ /nonce only needs your PUBLIC wallet address (the one you share to receive funds)."
)

USAGE = (
    "🕰️ /nonce <public Solana wallet address>\n\n"
    "Checks if your wallet was taken over by another program, and lists durable nonce accounts "
    "tied to it (the \"sign now, drain later\" trick).\n"
    "👀 Read-only. Public address only. Never paste a seed phrase or private key."
)


# ---------------------------------------------------------------- parsing helpers
def parse_nonce_bytes(raw: bytes) -> dict | None:
    """Decode the 80-byte nonce account layout (works for base64 fallback when jsonParsed is absent)."""
    if len(raw) != NONCE_ACCOUNT_SIZE:
        return None
    version, state = struct.unpack_from("<II", raw, 0)
    if version not in (0, 1):
        return None
    if state == 0:
        return {"initialized": False, "authority": None, "blockhash": None}
    if state != 1:
        return None
    return {
        "initialized": True,
        "authority": b58encode(raw[8:40]),
        "blockhash": b58encode(raw[40:72]),
        "lamports_per_signature": struct.unpack_from("<Q", raw, 72)[0],
    }


def parse_nonce_account(acct: dict | None) -> dict | None:
    """Return nonce info from a getAccountInfo/getProgramAccounts value, or None if not a nonce account."""
    if not isinstance(acct, dict) or not acct or acct.get("owner") != SYSTEM_PROGRAM:
        return None
    data = acct.get("data")
    if isinstance(data, dict):
        if data.get("program") != "nonce":
            return None
        parsed = data.get("parsed") if isinstance(data.get("parsed"), dict) else {}
        info = parsed.get("info") if isinstance(parsed.get("info"), dict) else {}
        if parsed.get("type") == "initialized":
            return {"initialized": True, "authority": info.get("authority"), "blockhash": info.get("blockhash")}
        return {"initialized": False, "authority": None, "blockhash": None}
    if isinstance(data, list) and data and data[0]:
        try:
            return parse_nonce_bytes(base64.b64decode(data[0]))
        except Exception:
            return None
    space = acct.get("space")
    if space == NONCE_ACCOUNT_SIZE and not data:
        return {"initialized": None, "authority": None, "blockhash": None}
    return None


def _dict(x) -> dict:
    return x if isinstance(x, dict) else {}


def _ix_list(x) -> list[dict]:
    return [i for i in x if isinstance(i, dict)] if isinstance(x, list) else []


def _message(tx) -> dict:
    return _dict(_dict(_dict(tx).get("transaction")).get("message"))


def _all_instructions(tx: dict) -> list[dict]:
    if not isinstance(tx, dict) or not tx:
        return []
    out = _ix_list(_message(tx).get("instructions"))
    inner_all = _dict(tx.get("meta")).get("innerInstructions")
    for inner in inner_all if isinstance(inner_all, list) else []:
        out.extend(_ix_list(_dict(inner).get("instructions")))
    return out


def _parsed(ix: dict) -> tuple[str | None, dict]:
    p = ix.get("parsed")
    if isinstance(p, dict):
        info = p.get("info") if isinstance(p.get("info"), dict) else {}
        return p.get("type"), info
    return None, {}


def _account_keys(tx: dict) -> list[dict]:
    raw = _message(tx).get("accountKeys")
    keys = []
    for k in raw if isinstance(raw, list) else []:
        if isinstance(k, dict):
            keys.append(k)
        elif isinstance(k, str):
            keys.append({"pubkey": k, "signer": False})
    return keys


def _signers(tx: dict) -> list[str]:
    return [k["pubkey"] for k in _account_keys(tx) if k.get("signer") and isinstance(k.get("pubkey"), str)]


def _fee_payer(tx: dict) -> str | None:
    keys = _account_keys(tx)
    return keys[0]["pubkey"] if keys and isinstance(keys[0].get("pubkey"), str) else None


def find_nonce_uses(tx: dict) -> list[dict]:
    """Durable-nonce transactions must start with System AdvanceNonceAccount as the FIRST top-level instruction."""
    top = _ix_list(_message(tx).get("instructions"))
    if not top:
        return []
    t, info = _parsed(top[0])
    if ix_is_system(top[0]) and t == "advanceNonce":
        return [{"nonce_account": info.get("nonceAccount"), "nonce_authority": info.get("nonceAuthority")}]
    return []


def ix_is_system(ix: dict) -> bool:
    return ix.get("program") == "system" or ix.get("programId") == SYSTEM_PROGRAM


def find_nonce_events(tx: dict, wallet: str) -> list[dict]:
    """Nonce lifecycle events in a tx that involve the wallet (initialize / authorize / withdraw)."""
    events = []
    for ix in _all_instructions(tx):
        if not ix_is_system(ix):
            continue
        t, info = _parsed(ix)
        if t in ("initializeNonce", "authorizeNonce", "withdrawFromNonce"):
            involved = {info.get("nonceAccount"), info.get("nonceAuthority"), info.get("newAuthorized"),
                        info.get("destination"), _fee_payer(tx)}
            if wallet in involved:
                events.append({"type": t, "nonce_account": info.get("nonceAccount"),
                               "authority": (info.get("newAuthorized") if t == "authorizeNonce" else None)
                                            or info.get("nonceAuthority") or info.get("newAuthorized"),
                               "previous_authority": info.get("nonceAuthority") if t == "authorizeNonce" else None})
    return events


def find_assign_events(tx: dict, wallet: str, success: bool = True) -> list[dict]:
    """Owner-change instructions on the wallet. Also notes Allocate / AllocateWithSeed on the same wallet
    (Medium #8: Allocate + Assign lets a takeover leave data in the account)."""
    out = []
    allocated = False
    ixs = _all_instructions(tx)
    for ix in ixs:
        if not ix_is_system(ix):
            continue
        t, info = _parsed(ix)
        if t in ("allocate", "allocateWithSeed") and (info.get("account") == wallet or info.get("newAccount") == wallet):
            allocated = True
    for ix in ixs:
        if not ix_is_system(ix):
            continue
        t, info = _parsed(ix)
        if t in ("assign", "assignWithSeed") and info.get("account") == wallet:
            out.append({"type": t, "owner": info.get("owner"), "durable": bool(find_nonce_uses(tx)),
                        "success": bool(success), "allocated": allocated})
    return out


# ---------------------------------------------------------------- analysis
def _analyze(address_arg: str, client: RpcClient | None = None, history: int = DEFAULT_HISTORY,
             raw_input: str | None = None) -> dict:
    """Run the check. Returns a result dict (never raises for user input or RPC failure)."""
    full = raw_input if raw_input is not None else address_arg
    if detect_secret_paste(full or ""):
        return {"status": "secret"}
    arg = (address_arg or "").strip()
    if not arg:
        return {"status": "usage"}
    if is_tx_url(arg):
        return {"status": "tx_url"}
    addr = extract_address(arg)
    if not addr or not is_valid_solana_address(addr):
        # High #4: never echo raw user input back.
        if addr and addr.lower().startswith("0x"):
            return {"status": "evm"}
        return {"status": "invalid"}

    history = max(0, min(int(history), MAX_HISTORY))
    client = client or RpcClient()
    deadline = time.monotonic() + TOTAL_BUDGET_S
    res: dict = {"status": "ok", "address": addr, "errors": [], "partial": False,
                 "nonce_accounts": [], "signed_nonce_txs": [], "nonce_events": [], "assign_events": [],
                 "history_scanned": 0, "history_failed": 0, "checked_at": now_pt_str()}

    # 1. What is this address?
    try:
        ai = client.call("getAccountInfo", [addr, {"encoding": "jsonParsed", "commitment": "confirmed"}], deadline)
        # v3 Medium #2: a malformed reply must never read as "account does not exist" (silent clean).
        if not isinstance(ai, dict) or "value" not in ai or not (ai["value"] is None or isinstance(ai["value"], dict)):
            raise RpcError("bad_response", "malformed getAccountInfo reply")
        value = ai["value"]
        # v4 Medium #2/#3: an existing account must name its owner program as a non-empty string.
        if isinstance(value, dict) and not _is_owner(value.get("owner")):
            raise RpcError("bad_response", "malformed getAccountInfo reply (missing or non-string owner)")
    except RpcError as e:
        res["status"] = "unavailable"
        res["errors"].append(e.message)
        return res

    res["exists"] = value is not None
    res["lamports"] = (value or {}).get("lamports", 0)
    owner = (value or {}).get("owner")
    res["owner_program"] = owner
    nonce_self = parse_nonce_account(value)
    data = (value or {}).get("data")
    ptype = ((data.get("parsed") or {}).get("type") if isinstance(data, dict) else None)
    if value is None or owner == SYSTEM_PROGRAM and nonce_self is None:
        res["kind"] = "wallet"
    elif nonce_self is not None:
        res["kind"] = "nonce_account"
        res["self_nonce"] = nonce_self
    elif owner in (TOKEN_PROGRAM, TOKEN_2022_PROGRAM) and ptype == "mint":
        res["kind"] = "mint"
    elif owner in (TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
        res["kind"] = "token_account"
    elif (value or {}).get("executable"):
        res["kind"] = "program"
    else:
        # Not system-owned. A reassigned (taken-over) wallet keeps 0 bytes of data; program state
        # accounts usually carry data, so only call it a takeover when the data is empty.
        raw_len = None
        if isinstance(data, list) and data:
            try:
                raw_len = len(base64.b64decode(data[0]))
            except Exception:
                raw_len = None
        space = (value or {}).get("space")
        size = space if isinstance(space, int) else raw_len
        res["data_size"] = size
        res["kind"] = "reassigned" if size == 0 else "program_account"
    if res["kind"] in ("mint", "token_account", "program"):
        return res
    # program_account: keep going; history decides whether it is an Allocate+Assign takeover (Medium #8).

    # 2. Nonce accounts that name this address as authority (+ the nonce itself if pasted)
    authority_lookup_ok = True
    found: dict[str, dict] = {}
    if res["kind"] == "nonce_account":
        found[addr] = {"nonce_account": addr, "lamports": res["lamports"], **(nonce_self or {})}
    else:
        try:
            gpa = client.call("getProgramAccounts", [SYSTEM_PROGRAM, {
                "encoding": "base64",
                "commitment": "confirmed",
                "filters": [{"dataSize": NONCE_ACCOUNT_SIZE}, {"memcmp": {"offset": 8, "bytes": addr}}],
            }], deadline)
            if not isinstance(gpa, list):
                raise RpcError("bad_response", "malformed getProgramAccounts reply")
            for a in gpa:
                if (not isinstance(a, dict) or not isinstance(a.get("pubkey"), str)
                        or not isinstance(a.get("account"), dict) or not _is_owner(a["account"].get("owner"))):
                    # Low (v4 #5): empty / owner-less account dicts are malformed (lookup failed -> partial).
                    raise RpcError("bad_response", "malformed getProgramAccounts item")
                info = parse_nonce_account(a.get("account")) or {}
                found[a["pubkey"]] = {"nonce_account": a["pubkey"], "lamports": a["account"].get("lamports"), **info}
        except RpcError as e:
            authority_lookup_ok = False
            res["partial"] = True
            res["errors"].append("nonce-authority lookup: " + e.message)
    res["authority_lookup_ok"] = authority_lookup_ok

    # 3. Recent history of the address
    sigs = []
    try:
        sigs = client.call("getSignaturesForAddress", [addr, {"limit": history, "commitment": "confirmed"}], deadline)
        if not isinstance(sigs, list):
            raise RpcError("bad_response", "malformed getSignaturesForAddress reply")
    except RpcError as e:
        res["partial"] = True
        res["errors"].append("history: " + e.message)
    # v3: drop malformed signature items and count them as unread history (partial), never crash.
    good_sigs = [x for x in sigs if isinstance(x, dict) and isinstance(x.get("signature"), str)]
    if len(good_sigs) != len(sigs):
        res["partial"] = True
        res["errors"].append(f"{len(sigs) - len(good_sigs)} malformed history item(s) skipped")
    sigs = good_sigs[:history]

    def fetch_tx(sig):
        try:
            tx = client.call("getTransaction", [sig, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0,
                                                     "commitment": "confirmed"}], deadline)
            # v4 High #1: a malformed transaction is unread history (failed -> partial), never clean.
            if not is_readable_transaction(tx):
                return sig, None, "transaction not available or malformed"
            return sig, tx, None
        except RpcError as e:
            return sig, None, e.message

    txs: dict[str, dict] = {}
    if sigs:
        with ThreadPoolExecutor(max_workers=RPC_WORKERS) as pool:
            for sig, tx, err in pool.map(fetch_tx, [s["signature"] for s in sigs]):
                if err or tx is None:
                    res["history_failed"] += 1
                    continue
                txs[sig] = tx
    res["history_scanned"] = len(txs)
    if res["history_failed"]:
        res["partial"] = True
        res["errors"].append(f"{res['history_failed']} history transaction(s) could not be read")

    used_nonce_accounts: dict[str, dict] = {}
    for s in sigs:
        tx = txs.get(s["signature"])
        if not tx:
            continue
        ok = s.get("err") is None
        signers = _signers(tx)
        for u in find_nonce_uses(tx):
            if addr in signers:
                res["signed_nonce_txs"].append({
                    "signature": s["signature"], "time": fmt_pt(tx.get("blockTime")), "success": ok,
                    "nonce_account": u["nonce_account"], "nonce_authority": u["nonce_authority"],
                    "fee_payer": _fee_payer(tx),
                })
            if u["nonce_account"]:
                used_nonce_accounts.setdefault(u["nonce_account"], {"nonce_authority": u["nonce_authority"],
                                                                   "advanced": True})
        for e in find_nonce_events(tx, addr):
            res["nonce_events"].append({**e, "signature": s["signature"], "time": fmt_pt(tx.get("blockTime")),
                                        "success": ok})
            # High #1: nonce accounts seen in setup events are checked like used nonce accounts.
            if e.get("nonce_account") and e["nonce_account"] != addr:
                used_nonce_accounts.setdefault(e["nonce_account"], {"nonce_authority": e.get("authority"),
                                                                   "from_event": e.get("type")})
        res["assign_events"].extend({**e, "signature": s["signature"], "time": fmt_pt(tx.get("blockTime"))}
                                    for e in find_assign_events(tx, addr, ok))

    # Medium #8: Allocate + Assign takeover leaves non-zero data. If a SUCCESSFUL assign moved this
    # account to its CURRENT owner program, it is a takeover, not a program's own account.
    if res["kind"] == "program_account":
        if any(a.get("success") and a.get("owner") and a.get("owner") == owner for a in res["assign_events"]):
            res["kind"] = "reassigned"
            res["takeover_via_allocate"] = True
        else:
            return res

    # Nonce accounts this wallet USED but that no longer list it as authority (authority may be someone else)
    extra = [n for n in used_nonce_accounts if n not in found]
    if extra:
        try:
            multi = client.call("getMultipleAccounts", [extra[:60], {"encoding": "jsonParsed", "commitment": "confirmed"}], deadline)
            vals = multi.get("value") if isinstance(multi, dict) else None
            if not isinstance(vals, list) or len(vals) < len(extra[:60]):
                raise RpcError("bad_response", "malformed getMultipleAccounts reply")
            for pk, v in zip(extra[:60], vals):
                src = used_nonce_accounts[pk]
                tags = {"used_by_wallet": bool(src.get("advanced")), "from_event": src.get("from_event")}
                if v is not None and not isinstance(v, dict):
                    found[pk] = {"nonce_account": pk, "used_by_wallet": tags["used_by_wallet"],
                                 "from_event": tags["from_event"], "initialized": None,
                                 "authority": src.get("nonce_authority"), "state_unknown": True}
                    res["partial"] = True
                    res["errors"].append("malformed nonce state item")
                    continue
                info = parse_nonce_account(v)
                if info is not None:
                    found[pk] = {"nonce_account": pk, "lamports": v.get("lamports"), **tags, **info}
                else:
                    found[pk] = {"nonce_account": pk, "closed": v is None, **tags,
                                 "initialized": None, "authority": src.get("nonce_authority")}
            if len(extra) > 60:
                res["partial"] = True
                res["errors"].append(f"{len(extra) - 60} linked nonce account(s) not checked")
        except RpcError as e:
            res["partial"] = True
            res["errors"].append("nonce state lookup: " + e.message)
            for pk in extra[:60]:
                src = used_nonce_accounts[pk]
                found[pk] = {"nonce_account": pk, "used_by_wallet": bool(src.get("advanced")),
                             "from_event": src.get("from_event"), "initialized": None,
                             "authority": src.get("nonce_authority"), "state_unknown": True}

    # 4. Details for each nonce account: creation (oldest signature) and last use
    def detail(n: dict) -> dict:
        pk = n["nonce_account"]
        try:
            ss = client.call("getSignaturesForAddress", [pk, {"limit": 1000, "commitment": "confirmed"}], deadline)
            if not isinstance(ss, list) or not all(isinstance(x, dict) and isinstance(x.get("signature"), str) for x in ss):
                raise RpcError("bad_response", "malformed nonce signature history")
        except RpcError as e:
            n["detail_error"] = e.message
            detail_errors.append(e.message)
            return n
        n["tx_count"] = len(ss)
        n["tx_count_capped"] = len(ss) >= 1000
        if not ss:
            return n
        n["last_activity"] = fmt_pt(ss[0].get("blockTime"))
        oldest = ss[-1]
        try:
            ctx = client.call("getTransaction", [oldest["signature"], {"encoding": "jsonParsed",
                              "maxSupportedTransactionVersion": 0, "commitment": "confirmed"}], deadline)
            if not is_readable_transaction(ctx):
                raise RpcError("bad_response", "creation transaction not available or malformed")
        except RpcError as e:
            n["detail_error"] = e.message
            detail_errors.append(e.message)
            return n
        n["created_sig"] = oldest["signature"]
        n["created_time"] = fmt_pt((ctx or {}).get("blockTime"))
        n["created_history_complete"] = len(ss) < 1000
        funder = None
        init_auth = None
        for ix in _all_instructions(ctx or {}):
            if not ix_is_system(ix):
                continue
            t, info = _parsed(ix)
            if t in ("createAccount", "createAccountWithSeed") and info.get("newAccount") == pk:
                funder = info.get("source")
            if t == "initializeNonce" and info.get("nonceAccount") == pk:
                init_auth = info.get("nonceAuthority")
        n["funder"] = funder or _fee_payer(ctx or {})
        n["initial_authority"] = init_auth
        return n

    detail_errors: list[str] = []
    nonce_list = list(found.values())
    # Medium #5: look up details for up to MAX_NONCE_DETAIL_LOOKUPS accounts (suspicious-looking first),
    # then sort by risk, then show only the top MAX_NONCE_DETAILS.
    nonce_list.sort(key=lambda n: (0 if (n.get("authority") and n.get("authority") != addr) else 1,))
    todo = nonce_list[:MAX_NONCE_DETAIL_LOOKUPS]
    res["detail_lookups_skipped"] = max(0, len(nonce_list) - len(todo))
    # Skipped detail lookups only hide creator info; authority is already known from the account state,
    # so this is noted in the technical section but does not make the result partial.
    if todo:
        with ThreadPoolExecutor(max_workers=RPC_WORKERS) as pool:
            list(pool.map(detail, todo))
    res["nonce_accounts_total"] = len(nonce_list)
    for n in nonce_list:
        auth = n.get("authority")
        n["authority_is_wallet"] = (auth == addr) if auth else None
        funder = n.get("funder")
        n["created_by_other"] = (funder != addr) if (funder and n.get("created_history_complete") is not False) else None
        if n.get("initial_authority") and auth and n["initial_authority"] != auth:
            n["authority_changed"] = True
    # Sort: most suspicious first (other authority, created by someone else), then others
    def rank(n):
        return (0 if n.get("authority_is_wallet") is False else 1,
                0 if n.get("created_by_other") else 1,
                0 if n.get("authority_changed") else 1)
    nonce_list.sort(key=rank)
    if detail_errors:
        # Medium #9
        res["partial"] = True
        res["errors"].append(f"{len(detail_errors)} nonce detail lookup(s) failed")
    res["nonce_accounts"] = nonce_list
    res["successful_assign_events"] = [a for a in res["assign_events"] if a.get("success")]
    res["failed_assign_events"] = [a for a in res["assign_events"] if not a.get("success")]
    res["verdict"] = verdict(res)
    return res


def analyze(address_arg: str, client: RpcClient | None = None, history: int = DEFAULT_HISTORY,
            raw_input: str | None = None) -> dict:
    """v3: never let unexpected data shapes crash the caller; report the check as unavailable instead."""
    try:
        return _analyze(address_arg, client=client, history=history, raw_input=raw_input)
    except (TypeError, KeyError, AttributeError, IndexError, ValueError) as e:
        return {"status": "unavailable", "errors": [f"unexpected reply format ({type(e).__name__})"],
                "checked_at": now_pt_str()}


def verdict(res: dict) -> str:
    if res.get("kind") == "reassigned":
        return "TAKEOVER"
    if res.get("kind") == "nonce_account":
        return "IS_NONCE"
    addr = res.get("address")
    accts = res.get("nonce_accounts") or []
    events = [e for e in (res.get("nonce_events") or []) if e.get("success", True)]
    # Someone else controls a nonce this wallet USED (advanced / signed with). Nonces this wallet merely
    # created or funded for another authority are listed and raise a WARNING instead (not proof of a drain).
    if any(n.get("authority_is_wallet") is False and n.get("used_by_wallet") for n in accts):
        return "DANGER"
    # High #1: wallet handed nonce authority to someone else (drainer setup before advanceNonce)
    if any(e.get("type") == "authorizeNonce" and e.get("authority") and e.get("authority") != addr
           and e.get("previous_authority") == addr for e in events):
        return "DANGER"
    # Medium #7: a successful owner change in recent history (even if the wallet looks normal now)
    if res.get("successful_assign_events"):
        return "WARNING"
    if any(n.get("created_by_other") or n.get("authority_changed") for n in accts):
        return "WARNING"
    if any(n.get("authority_is_wallet") is False for n in accts):
        return "WARNING"
    if accts or res.get("signed_nonce_txs") or events or res.get("failed_assign_events"):
        return "NOTICE"
    if res.get("partial") or not res.get("authority_lookup_ok", True):
        return "PARTIAL"
    return "NONE_FOUND"


# ---------------------------------------------------------------- formatting
def _sol(lamports) -> str:
    try:
        return f"{int(lamports) / 1e9:.4f} SOL"
    except (TypeError, ValueError):
        return "? SOL"


def _nonce_lines(res: dict, kind: str | None = None) -> list[str]:
    addr = res["address"]
    lines = []
    accts = res.get("nonce_accounts") or []
    shown = accts[:MAX_NONCE_DETAILS]
    for i, n in enumerate(shown, 1):
        pk = n["nonce_account"]
        flags = []
        auth = n.get("authority")
        if n.get("closed"):
            head = f"{i}. 🪦 {short(pk, 5)} (closed or emptied)"
        else:
            head = f"{i}. 🕰️ {short(pk, 5)}"
        lines.append(head)
        if auth and kind == "nonce_account":
            lines.append(f"   🔑 Authority: {short(auth, 5)}" + (" (this nonce account itself)" if auth == addr else ""))
        elif auth:
            if auth == addr:
                lines.append("   🔑 Authority: this wallet ✅")
            else:
                lines.append(f"   🚨 Authority: {short(auth, 5)} (SOMEONE ELSE controls it)")
        elif n.get("initialized") is False:
            lines.append("   ⚪ Not initialized")
        if n.get("funder"):
            if n.get("created_history_complete") is False:
                lines.append(f"   🏗️ Oldest visible transaction paid by: {short(n['funder'], 5)} (1000+ txs, creation not visible) ❔")
            elif n["funder"] == addr:
                lines.append(f"   🏗️ Created by: this wallet ✅ · {n.get('created_time', 'unknown time')}")
            else:
                lines.append(f"   🏗️ Created & funded by: {short(n['funder'], 5)} (not this wallet) ⚠️ · {n.get('created_time', 'unknown time')}")
        elif n.get("detail_error"):
            lines.append("   🏗️ Creator: couldn't read ❔")
        if n.get("authority_changed"):
            lines.append(f"   🔁 Authority was changed (started as {short(n.get('initial_authority'), 5)})")
        if n.get("tx_count") is not None:
            uses = max(0, n["tx_count"] - 1)
            cap = "+" if n.get("tx_count_capped") else ""
            lines.append(f"   📜 Times used after creation: {uses}{cap}" + (f" · last activity {n['last_activity']}" if n.get("last_activity") else ""))
        if n.get("lamports") is not None and not n.get("closed"):
            lines.append(f"   💰 Holds {_sol(n['lamports'])} of rent")
    total = res.get("nonce_accounts_total", len(accts))
    if total > len(shown):
        lines.append(f"   … plus {total - len(shown)} more nonce account(s) not shown.")
    return lines


def format_result(res: dict) -> str:
    """v4 Medium #3: formatting never raises; odd data becomes the 'could not check' reply."""
    try:
        return _format_result(res)
    except (TypeError, KeyError, AttributeError, IndexError, ValueError):
        return _format_result({"status": "unavailable"})


def _format_result(res: dict) -> str:
    if not isinstance(res, dict):
        res = {"status": "unavailable"}
    st = res.get("status")
    if st == "secret":
        return STOP_SECRET
    if st == "usage":
        return USAGE
    if st == "invalid":
        # High #4: never echo raw user input.
        return ("🤔 That doesn't look like a Solana wallet address.\n\n" + USAGE)
    if st == "tx_url":
        return ("🔗 That looks like a TRANSACTION link, not a wallet address.\n"
                "👉 /nonce checks a wallet. Paste the wallet's PUBLIC address. To read a transaction use /tx <signature>.")
    if st == "evm":
        return ("🤔 That looks like an EVM (0x…) address. /nonce is for Solana wallets.\n"
                "👉 For EVM approvals use /approvals <0x wallet>.")
    if st == "unavailable":
        return ("😕 I couldn't read the Solana blockchain right now (public RPC busy or blocked).\n"
                "🔁 Please try again in a minute.\n"
                "❔ This is NOT a clean result. Nothing was checked.")
    addr = res["address"]
    kind = res.get("kind")
    if kind == "mint":
        return (f"🪙 {short(addr, 5)} is a TOKEN address, not a wallet.\n"
                "👉 Paste the wallet address you want to check. To scan the token itself use /check <CA>.")
    if kind == "token_account":
        return (f"📦 {short(addr, 5)} is a token account, not a wallet.\n"
                "👉 Paste the wallet that owns it.")
    if kind == "program":
        return f"🧩 {short(addr, 5)} is a program, not a wallet.\n👉 Paste a normal wallet address."
    if kind == "program_account":
        return (f"🧩 {short(addr, 5)} is an account owned by program {short(res.get('owner_program'), 5)} and it holds data, "
                "so it looks like a program's own account, not a wallet.\n👉 Paste a normal wallet address.")

    L: list[str] = []
    v = res.get("verdict")
    L.append(f"🕰️ Durable Nonce & Wallet-Takeover Check")
    L.append(f"👛 {short(addr, 6)}")
    L.append("")

    # Plain-English verdict first
    if kind == "reassigned":
        L.append("🚨 DANGER: THIS WALLET WAS TAKEN OVER! 🚨")
        L.append(f"😱 This account is no longer controlled by the normal System Program. It is now owned by program {short(res.get('owner_program'), 5)}.")
        L.append("🧨 This is the durable-nonce wallet-takeover drainer pattern: a pre-signed transaction handed the wallet to another program, which can move its SOL whenever it wants.")
        L.append("🏃 Do NOT send more funds to this wallet. Treat it as lost and use a brand-new wallet with a new seed phrase.")
    elif kind == "nonce_account":
        sn = res.get("self_nonce") or {}
        L.append("🕰️ This address is a DURABLE NONCE ACCOUNT, not a normal wallet.")
        if sn.get("authority"):
            L.append(f"🔑 Its authority (who can use it) is {short(sn['authority'], 5)}.")
        L.append("👇 Details about who created it and how it was used are below.")
    elif v == "DANGER":
        # Low (v3): only say "used" when the wallet actually signed with / advanced the nonce.
        _accts = res.get("nonce_accounts") or []
        _used_other = any(n.get("authority_is_wallet") is False and n.get("used_by_wallet") for n in _accts)
        _changed = any(n.get("authority_changed") for n in _accts)
        _auth_events = [e for e in (res.get("nonce_events") or []) if e.get("success", True)
                        and e.get("type") == "authorizeNonce" and e.get("authority") and e.get("authority") != addr
                        and e.get("previous_authority") == addr]
        if _used_other:
            L.append("🚨 DANGER: a durable nonce account this wallet used is controlled by SOMEONE ELSE!")
        elif _auth_events or _changed:
            L.append("🚨 DANGER: this wallet HANDED CONTROL of a durable nonce account to SOMEONE ELSE!")
            L.append("🔑 In its recent history, the authority (who controls the nonce) was changed away from this wallet to another address.")
        else:
            L.append("🚨 DANGER: a durable nonce account linked to this wallet is controlled by SOMEONE ELSE!")
        L.append("⏳ Transactions signed with a nonce account don't expire. Whoever controls the nonce decides when they land.")
        L.append("🏃 If you don't recognize this, move your funds to a brand-new wallet with a new seed phrase.")
    elif v == "WARNING":
        if any(n.get("created_by_other") for n in (res.get("nonce_accounts") or [])):
            L.append("⚠️ HEADS UP: this wallet has durable nonce account(s) that were paid for by a different wallet.")
        elif any(n.get("authority_is_wallet") is False for n in (res.get("nonce_accounts") or [])):
            L.append("⚠️ HEADS UP: this wallet is linked to durable nonce account(s) controlled by a DIFFERENT wallet.")
            L.append("🧾 Check the nonce setup steps below. If you did not create these for someone you trust, be careful.")
        elif res.get("successful_assign_events"):
            L.append("⚠️ HEADS UP: recent history shows an owner-change (Assign) on this wallet.")
        else:
            L.append("⚠️ HEADS UP: this wallet has durable nonce account(s) whose authority was changed after creation.")
        L.append("🕵️ Nonce accounts let a signed transaction wait and be sent later. That's handy for offline signing, but drainers use the same trick to \"sign now, drain later\".")
        L.append("👉 If you don't remember setting these up, treat it as suspicious and move funds to a fresh wallet.")
    elif v == "NOTICE":
        L.append("🔎 FYI: this wallet has durable nonce activity (nonce accounts, signed nonce transactions, nonce setup steps, or a failed owner change).")
        L.append("✅ Nothing obviously wrong was found, but check that you recognize them below.")
    elif v == "PARTIAL":
        L.append("❔ COULDN'T FULLY CHECK this wallet.")
        L.append("😕 Part of the lookup failed, so this is NOT a clean result. Please try again in a minute.")
    else:
        L.append("✅ No durable nonce accounts or wallet takeover found. 👍")
        L.append("🙂 This wallet is still a normal wallet, and no nonce account names it as authority.")

    if res.get("partial") and v not in ("PARTIAL",):
        L.append("⚠️ Some data couldn't be read, so this result may be incomplete.")

    # Wallet status line
    L.append("")
    if kind == "reassigned":
        L.append(f"🏦 Wallet owner program: {res.get('owner_program')} ❌")
    elif kind == "wallet":
        L.append("🏦 Wallet owner: normal System Program ✅" if res.get("exists") else "🏦 Wallet account: no SOL on it right now (empty or closed). Nothing shows a takeover ✅")
    if res.get("lamports") is not None and kind != "nonce_account":
        L.append(f"💰 Balance: {_sol(res.get('lamports'))}")

    # Nonce accounts
    L.append("")
    if res.get("authority_lookup_ok", True) or kind == "nonce_account":
        total = res.get("nonce_accounts_total", 0)
        L.append(f"🕰️ Durable nonce accounts linked to this wallet: {total}")
    else:
        L.append("🕰️ Durable nonce accounts linked to this wallet: couldn't look up ❔")
    L.extend(_nonce_lines(res, kind))

    signed = res.get("signed_nonce_txs") or []
    L.append("")
    if kind == "nonce_account":
        L.append(f"📜 Transactions on this nonce account read: {res.get('history_scanned', 0)}")
    else:
        L.append(f"✍️ Durable-nonce transactions signed by this wallet (last {res.get('history_scanned', 0)} transactions read): {len(signed)}")
        for s in signed[:5]:
            who = s.get("nonce_authority")
            tag = "authority: this wallet" if who == addr else f"authority: {short(who, 5)} ⚠️"
            L.append(f"   • {s['time']} · nonce {short(s.get('nonce_account'), 4)} · {tag}" + ("" if s.get("success") else " · failed tx"))
        if len(signed) > 5:
            L.append(f"   … plus {len(signed) - 5} more.")

    events = res.get("nonce_events") or []
    if events and kind != "nonce_account":
        labels = {"initializeNonce": "nonce account created", "authorizeNonce": "nonce authority changed",
                  "withdrawFromNonce": "SOL withdrawn from nonce"}
        L.append("")
        L.append(f"🧾 Nonce setup steps involving this wallet in recent history: {len(events)}")
        for e in events[:5]:
            who = e.get("authority")
            tag = ""
            if who:
                tag = " · authority: this wallet" if who == addr else f" · authority: {short(who, 5)} ⚠️"
            L.append(f"   • {e['time']} · {labels.get(e.get('type'), e.get('type'))} · nonce {short(e.get('nonce_account'), 4)}{tag}"
                     + ("" if e.get("success", True) else " · failed tx"))
        if len(events) > 5:
            L.append(f"   … plus {len(events) - 5} more.")

    assigns = res.get("assign_events") or []
    if assigns:
        L.append("")
        L.append(f"🧨 Owner-change (Assign) instructions on this wallet in recent history: {len(assigns)}")
        for a in assigns[:3]:
            L.append(f"   • {a['time']} → new owner {short(a.get('owner'), 5)}"
                     + (" · inside a durable-nonce tx ⚠️" if a.get("durable") else "")
                     + (" · with Allocate ⚠️" if a.get("allocated") else "")
                     + ("" if a.get("success", True) else " · failed tx (did not go through)"))
    if res.get("takeover_via_allocate"):
        L.append("🧨 The takeover used Allocate + Assign, which leaves data in the account.")

    # Safety tips
    L.append("")
    L.append("🛡️ Remember:")
    L.append("• ⏳ A normal Solana signature expires in about a minute. A durable-nonce signature can wait days or weeks.")
    L.append("• 🙈 You can't see a signed transaction that hasn't been sent yet, so \"nothing found\" is not a 100% guarantee.")
    L.append("• 🙅 Never sign a transaction you don't fully understand, especially one that mentions a \"nonce\".")
    L.append("• 🔐 Never share your seed phrase or private key with anyone.")

    # Technical breakdown
    L.append("")
    L.append("🔬 Technical details")
    L.append(f"• Address: {addr}")
    L.append(f"• Account owner program: {res.get('owner_program') or '(account does not exist)'}")
    L.append(f"• Address type: {kind}")
    L.append(f"• Nonce authority lookup (getProgramAccounts, System Program, dataSize 80, memcmp offset 8): "
             + ("ok" if res.get("authority_lookup_ok", True) or kind == "nonce_account" else "failed"))
    for n in (res.get("nonce_accounts") or [])[:3]:
        L.append(f"• Nonce {n['nonce_account']}: authority={n.get('authority')} funder={n.get('funder')} "
                 f"txs={n.get('tx_count')}"
                 + ("" if n.get("created_history_complete") is not False else " (oldest visible, not creation)"))
    for s in signed[:5]:
        L.append(f"• Signed nonce tx {s['signature']}: nonce={s.get('nonce_account')} nonce_authority={s.get('nonce_authority')} fee_payer={s.get('fee_payer')}")
    L.append(f"• History transactions read: {res.get('history_scanned', 0)}; failed: {res.get('history_failed', 0)}")
    L.append("• Method: read-only public RPC (getAccountInfo, getProgramAccounts, getSignaturesForAddress, getTransaction). No signing, no wallet connect.")
    if res.get("detail_lookups_skipped"):
        L.append(f"• Nonce detail lookups skipped (limit {MAX_NONCE_DETAIL_LOOKUPS}): {res['detail_lookups_skipped']}")
    if res.get("errors"):
        L.append("• Lookup notes: " + "; ".join(clean_text(e, 140) for e in res["errors"][:4]))
    L.append(f"• Checked: {res.get('checked_at')}")
    L.append("")
    L.append(NFA_LINE)
    return enforce_telegram_cap("\n".join(L))


def run_check(arg: str, client: RpcClient | None = None, history: int = DEFAULT_HISTORY, raw_input: str | None = None) -> str:
    return format_result(analyze(arg, client=client, history=history, raw_input=raw_input))
