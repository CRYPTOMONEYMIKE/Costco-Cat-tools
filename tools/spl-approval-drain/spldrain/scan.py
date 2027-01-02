"""SPL Approval & Drain Checker scan logic (read-only).

1. Detox check: getTokenAccountsByOwner for the SPL Token and Token-2022 programs (jsonParsed). A token account with
   a non-null delegate and delegatedAmount > 0 is an active approval: that delegate can move up to that many tokens
   without asking again. A delegate left with 0 approved is listed as info. A close authority that is not the wallet
   is listed too (it can close the token account). Token-2022 mints with a permanent delegate held by someone else
   are listed as a warning the wallet cannot switch off.
2. Drain check: the wallet's last SIG_LIMIT signatures, each read with getTransaction (jsonParsed). For every
   successful transaction the wallet's own balance changes are worked out from pre/post balances (SOL and each token
   mint). Flags:
   - sweep: 2+ different assets (SOL / token mints) left the wallet in ONE transaction and nothing came back
   - burst: 3+ different assets left across several transactions within BURST_WINDOW_S and nothing came back
   - approve / setAuthority instructions that give someone else power over the wallet's tokens or accounts
   - large outbound: SOL or a token left with nothing coming back, and either most of that balance left, or the
     receiver looks new (few transactions of its own)
   Normal swaps, sells and buys (something came back in the same transaction) are not flagged.
"""
import time
from decimal import Decimal, InvalidOperation

from .addresses import is_solana_address
from .net import Client, RpcError, token_account_params

SPL_TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"  # noqa: S105  # nosec B105 - public program id
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"  # noqa: S105  # nosec B105 - public program id
SYSTEM_PROGRAM = "11111111111111111111111111111111"
LAMPORTS = Decimal(1_000_000_000)
SOL = "SOL"

SIG_LIMIT = 40
MAX_TOKEN_ACCOUNTS = 5000
MAX_MINT_LOOKUPS = 40
BURST_WINDOW_S = 600
BURST_MIN_ASSETS = 3
SOL_FEE_NOISE = Decimal("0.002")      # ignore SOL drops that are only fees / rent
SOL_LARGE = Decimal("0.5")            # a SOL outflow this big with nothing back is "large"
MOST_SHARE = Decimal("0.8")           # 80%+ of the balance before the tx left
FRESH_MAX_SIGS = 5                    # receiver with this many or fewer transactions looks new
MAX_FRESH_LOOKUPS = 6
TIME_BUDGET_S = 75

KNOWN_PROGRAMS = {
    SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM, SYSTEM_PROGRAM,
    "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL",
    "ComputeBudget111111111111111111111111111111",
    "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXXgDLGmfcHr",
    "Memo1UhkJRfHyvLMcVucJwxXeuD728EqVDDwQDxFMNo",
}


class NotWallet(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


def _dec(v):
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return d if d.is_finite() else None


def fmt_amount(d):
    if d is None:
        return "?"
    d = abs(d)
    if d == d.to_integral_value():
        return format(int(d), ",")
    s = format(d.normalize(), "f")
    if "." in s:
        whole, frac = s.split(".")
        frac = frac[:6].rstrip("0")
        s = format(int(whole), ",") + ("." + frac if frac else "")
    return s


def short(a, n=4):
    a = str(a or "")
    return a if len(a) <= n * 2 + 1 else a[:n] + "\u2026" + a[-n:]


# ---------------------------------------------------------------- delegates

def parse_token_accounts(result, owner, program):
    value = result.get("value") if isinstance(result, dict) else None
    out = []
    for entry in value if isinstance(value, list) else []:
        try:
            data = entry["account"]["data"]
            info = data["parsed"]["info"]
        except (KeyError, TypeError):
            continue
        if not isinstance(info, dict):
            continue
        ta = info.get("tokenAmount") if isinstance(info.get("tokenAmount"), dict) else {}
        da = info.get("delegatedAmount") if isinstance(info.get("delegatedAmount"), dict) else None
        out.append({
            "account": entry.get("pubkey"),
            "mint": info.get("mint") or "unknown",
            "owner": info.get("owner") or owner,
            "program": "token-2022" if program == TOKEN_2022_PROGRAM else "spl-token",
            "balance": ta.get("uiAmountString") or "0",
            "delegate": info.get("delegate") if isinstance(info.get("delegate"), str) and info.get("delegate") else None,
            "delegated_raw": (da.get("amount") if da else None),
            "delegated_ui": (da.get("uiAmountString") if da else None),
            "close_authority": info.get("closeAuthority") if isinstance(info.get("closeAuthority"), str) else None,
            "state": info.get("state"),
        })
    return out


def _positive(raw, ui):
    d = _dec(raw) if raw is not None else None
    if d is None and ui is not None:
        d = _dec(ui)
    return d is not None and d > 0


def find_delegates(accounts, wallet):
    active, zero, close = [], [], []
    for a in accounts:
        if a["owner"] != wallet:
            continue
        if a["delegate"]:
            item = {
                "account": a["account"], "mint": a["mint"], "delegate": a["delegate"], "program": a["program"],
                "delegated": a["delegated_ui"] if a["delegated_ui"] is not None else (a["delegated_raw"] or "0"),
                "unlimited": str(a["delegated_raw"] or "") == "18446744073709551615",
                "balance": a["balance"],
            }
            (active if _positive(a["delegated_raw"], a["delegated_ui"]) else zero).append(item)
        ca = a["close_authority"]
        if ca and ca != wallet:
            close.append({"account": a["account"], "mint": a["mint"], "close_authority": ca, "program": a["program"]})
    return active, zero, close


def parse_mint_extensions(value):
    try:
        info = value["data"]["parsed"]["info"]
    except (KeyError, TypeError):
        return None
    perm, mint_close = None, None
    for ext in info.get("extensions") or []:
        if not isinstance(ext, dict):
            continue
        st = ext.get("state") if isinstance(ext.get("state"), dict) else {}
        if ext.get("extension") == "permanentDelegate":
            perm = st.get("delegate")
        elif ext.get("extension") == "mintCloseAuthority":
            mint_close = st.get("closeAuthority")
    return {"permanent_delegate": perm, "mint_close_authority": mint_close}


# ---------------------------------------------------------------- transactions

def _keys(tx):
    msg = ((tx.get("transaction") or {}).get("message") or {})
    keys = []
    for k in msg.get("accountKeys") or []:
        if isinstance(k, dict):
            keys.append(k.get("pubkey"))
        elif isinstance(k, str):
            keys.append(k)
    loaded = (tx.get("meta") or {}).get("loadedAddresses") or {}
    for part in ("writable", "readonly"):
        for k in loaded.get(part) or []:
            if isinstance(k, str):
                keys.append(k)
    return keys


def _all_instructions(tx):
    msg = ((tx.get("transaction") or {}).get("message") or {})
    ixs = list(msg.get("instructions") or [])
    for group in (tx.get("meta") or {}).get("innerInstructions") or []:
        if isinstance(group, dict):
            ixs.extend(group.get("instructions") or [])
    return [ix for ix in ixs if isinstance(ix, dict)]


def _token_ui(b):
    ui = b.get("uiTokenAmount") if isinstance(b.get("uiTokenAmount"), dict) else {}
    d = _dec(ui.get("uiAmountString"))
    if d is None:
        amt, dec = _dec(ui.get("amount")), ui.get("decimals")
        if amt is not None and isinstance(dec, int):
            d = amt / (Decimal(10) ** dec)
    return d if d is not None else Decimal(0)


SWAP_PROGRAMS = {
    "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4", "JUP4Fb2cqiRUcaTHdrPC8h2gNsA2ETXiPDD33WcGuJB",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc", "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK", "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo",
    "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB", "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG",
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA", "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P",
    "PhoeNiXZ8ByJGLkxNfZRnkUfjvmuYqLR89jjFHGqdXY", "2wT8Yq49kHgDzXuPxZSaeLaH1qbmGXtEyPy64bL7aD3c",
}


def is_swap(tx):
    """True when the transaction ran a swap / route. Router swaps can send the output to another account (for
    example a trading bot paying for someone else), which otherwise looks like tokens leaving with nothing back."""
    logs = (tx.get("meta") or {}).get("logMessages") or []
    for line in logs:
        if isinstance(line, str) and ("Instruction: Swap" in line or "Instruction: Route" in line
                                      or "Instruction: SharedAccountsRoute" in line):
            return True
    for ix in _all_instructions(tx):
        if ix.get("programId") in SWAP_PROGRAMS:
            return True
    return False


def wallet_deltas(tx, wallet):
    """Return {asset: Decimal change} for the wallet: 'SOL' and each token mint it owns balances of."""
    meta = tx.get("meta") or {}
    keys = _keys(tx)
    deltas = {}
    pre, post = meta.get("preBalances") or [], meta.get("postBalances") or []
    if wallet in keys:
        i = keys.index(wallet)
        if i < len(pre) and i < len(post):
            deltas[SOL] = (Decimal(post[i]) - Decimal(pre[i])) / LAMPORTS
    # Rent the wallet paid to create token accounts is a deposit it can reclaim by closing them, not a payment
    # to someone. Add it back so account creation does not look like SOL leaving (seen on router swaps).
    if SOL in deltas:
        created_prog = {}
        for ix in _all_instructions(tx):
            p = ix.get("parsed")
            if isinstance(p, dict) and ix.get("program") == "system" and p.get("type") in ("createAccount",
                                                                                        "createAccountWithSeed"):
                info = p.get("info") if isinstance(p.get("info"), dict) else {}
                if info.get("source") == wallet and isinstance(info.get("newAccount"), str):
                    created_prog[info["newAccount"]] = (info.get("owner"), info.get("lamports"))
        rent = Decimal(0)
        for prog, lamports in created_prog.values():
            if prog in (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
                lam = _dec(lamports)
                if lam is not None:
                    rent += lam / LAMPORTS
        deltas[SOL] = deltas[SOL] + rent
    tok = {}
    for side, sign in (("preTokenBalances", -1), ("postTokenBalances", 1)):
        for b in meta.get(side) or []:
            if not isinstance(b, dict) or b.get("owner") != wallet:
                continue
            mint = b.get("mint")
            if not mint:
                continue
            tok[mint] = tok.get(mint, Decimal(0)) + sign * _token_ui(b)
    for mint, d in tok.items():
        deltas[mint] = d
    return deltas


def _token_account_owner_map(tx):
    """token account pubkey -> (owner, mint) from pre/post token balances."""
    meta = tx.get("meta") or {}
    keys = _keys(tx)
    out = {}
    for side in ("preTokenBalances", "postTokenBalances"):
        for b in meta.get(side) or []:
            if isinstance(b, dict) and isinstance(b.get("accountIndex"), int) and b["accountIndex"] < len(keys):
                out[keys[b["accountIndex"]]] = (b.get("owner"), b.get("mint"))
    return out


def _balance_before(tx, wallet, asset):
    meta = tx.get("meta") or {}
    if asset == SOL:
        keys = _keys(tx)
        pre = meta.get("preBalances") or []
        if wallet in keys and keys.index(wallet) < len(pre):
            return Decimal(pre[keys.index(wallet)]) / LAMPORTS
        return None
    total, seen = Decimal(0), False
    for b in meta.get("preTokenBalances") or []:
        if isinstance(b, dict) and b.get("owner") == wallet and b.get("mint") == asset:
            total += _token_ui(b)
            seen = True
    return total if seen else None


def receivers_of(tx, wallet, assets_out):
    """Best-effort receivers of the wallet's outgoing assets, as wallet owners (not token accounts)."""
    owners = _token_account_owner_map(tx)
    got = []
    for ix in _all_instructions(tx):
        p = ix.get("parsed")
        if not isinstance(p, dict):
            continue
        info = p.get("info") if isinstance(p.get("info"), dict) else {}
        typ = p.get("type")
        prog = ix.get("program")
        if prog == "system" and typ in ("transfer", "transferWithSeed", "createAccount") and SOL in assets_out:
            if info.get("source") == wallet and isinstance(info.get("newAccount", info.get("destination")), str):
                got.append(info.get("destination") or info.get("newAccount"))
        elif prog in ("spl-token", "spl-token-2022") and typ in ("transfer", "transferChecked"):
            src, dst = info.get("source"), info.get("destination")
            auth = info.get("authority") or info.get("multisigAuthority")
            src_owner = owners.get(src, (None, None))[0]
            if auth == wallet or src_owner == wallet or src == wallet:
                dst_owner = owners.get(dst, (dst, None))[0] or dst
                if dst_owner and dst_owner != wallet:
                    got.append(dst_owner)
    out = []
    for g in got:
        if isinstance(g, str) and g != wallet and g not in out and g not in KNOWN_PROGRAMS:
            out.append(g)
    return out


def authority_events(tx, wallet):
    """Approve / SetAuthority instructions that touch the wallet's tokens or accounts."""
    owners = _token_account_owner_map(tx)
    keys = _keys(tx)
    signers = set()
    msg = ((tx.get("transaction") or {}).get("message") or {})
    for k in msg.get("accountKeys") or []:
        if isinstance(k, dict) and k.get("signer"):
            signers.add(k.get("pubkey"))
    events = []
    for ix in _all_instructions(tx):
        p = ix.get("parsed")
        if not isinstance(p, dict):
            continue
        info = p.get("info") if isinstance(p.get("info"), dict) else {}
        typ = str(p.get("type") or "")
        prog = ix.get("program")
        if prog in ("spl-token", "spl-token-2022") and typ in ("approve", "approveChecked"):
            acct = info.get("source")
            owner = info.get("owner") or info.get("multisigOwner")
            acct_owner = owners.get(acct, (None, None))[0]
            if owner == wallet or acct_owner == wallet:
                amt = info.get("amount")
                ta = info.get("tokenAmount") if isinstance(info.get("tokenAmount"), dict) else {}
                events.append({"kind": "approve", "delegate": info.get("delegate"),
                               "mint": info.get("mint") or owners.get(acct, (None, None))[1],
                               "amount": ta.get("uiAmountString") or amt, "account": acct})
        elif typ in ("setAuthority",) and prog in ("spl-token", "spl-token-2022", "system"):
            auth = info.get("authority") or info.get("multisigAuthority")
            acct = info.get("account")
            atype = str(info.get("authorityType") or "")
            new = info.get("newAuthority")
            owned = owners.get(acct, (None, None))[0] == wallet or acct == wallet or auth == wallet
            if owned and auth == wallet:
                events.append({"kind": "setAuthority", "authority_type": atype, "new_authority": new,
                               "account": acct, "mint": owners.get(acct, (None, None))[1]})
        elif prog == "system" and typ in ("assign", "assignWithSeed") and info.get("account") == wallet \
                and wallet in signers:
            events.append({"kind": "setAuthority", "authority_type": "accountOwner",
                           "new_authority": info.get("owner"), "account": wallet, "mint": None})
    _ = keys
    return events


def analyze_transactions(wallet, txs):
    """txs: list of {"signature", "blockTime", "tx"} newest first. Returns per-tx summaries + flags."""
    rows = []
    for t in txs:
        tx = t.get("tx")
        if not isinstance(tx, dict):
            continue
        meta = tx.get("meta") or {}
        if meta.get("err") is not None:
            continue
        deltas = wallet_deltas(tx, wallet)
        out_assets, in_assets = [], []
        for asset, d in deltas.items():
            if asset == SOL:
                if d < -SOL_FEE_NOISE:
                    out_assets.append(asset)
                elif d > SOL_FEE_NOISE:
                    in_assets.append(asset)
            elif d < 0:
                out_assets.append(asset)
            elif d > 0:
                in_assets.append(asset)
        rows.append({
            "signature": t.get("signature"), "time": t.get("blockTime") or tx.get("blockTime"),
            "deltas": deltas, "out": out_assets, "in": in_assets,
            "receivers": receivers_of(tx, wallet, out_assets) if out_assets else [],
            "events": authority_events(tx, wallet),
            "swap": is_swap(tx),
            "tx": tx,
        })
    flags = []
    for r in rows:
        if len(r["out"]) >= 2 and not r["in"] and not r["swap"]:
            flags.append({"kind": "sweep", "rows": [r], "assets": list(r["out"]), "receivers": r["receivers"]})
        for ev in r["events"]:
            flags.append({"kind": ev["kind"], "rows": [r], "event": ev})
    swept = {id(f["rows"][0]) for f in flags if f["kind"] == "sweep"}
    # burst: outgoing-only transactions close together in time that together move 3+ different assets
    cand = [r for r in rows if r["out"] and not r["in"] and not r["swap"] and id(r) not in swept and r["time"]]
    cand.sort(key=lambda r: r["time"])
    used = set()
    for i, start in enumerate(cand):
        if id(start) in used:
            continue
        group = [r for r in cand[i:] if 0 <= r["time"] - start["time"] <= BURST_WINDOW_S and id(r) not in used]
        assets = []
        for r in group:
            for a in r["out"]:
                if a not in assets:
                    assets.append(a)
        if len(group) >= 2 and len(assets) >= BURST_MIN_ASSETS:
            recv = []
            for r in group:
                for x in r["receivers"]:
                    if x not in recv:
                        recv.append(x)
            flags.append({"kind": "burst", "rows": group, "assets": assets, "receivers": recv,
                          "span_s": group[-1]["time"] - group[0]["time"]})
            for r in group:
                used.add(id(r))
    grouped = swept | used
    for r in rows:
        if id(r) in grouped or not r["out"] or r["in"] or r["swap"]:
            continue
        for asset in r["out"]:
            amt = -r["deltas"][asset]
            before = _balance_before(r["tx"], wallet, asset)
            share = (amt / before) if before and before > 0 else None
            big = (asset == SOL and amt >= SOL_LARGE) or (share is not None and share >= MOST_SHARE
                                                          and (asset != SOL or amt >= Decimal("0.05")))
            flags.append({"kind": "outbound", "rows": [r], "asset": asset, "amount": amt, "share": share,
                          "big": big, "receivers": r["receivers"]})
    return rows, flags


# ---------------------------------------------------------------- live scan

def _account_kind(client, wallet):
    res = client.call("getAccountInfo", [wallet, {"encoding": "base64", "dataSlice": {"offset": 0, "length": 0}}])
    val = res.get("value") if isinstance(res, dict) else None
    if val is None:
        return "empty"
    owner = val.get("owner")
    if val.get("executable"):
        return "program"
    if owner == SYSTEM_PROGRAM:
        return "wallet"
    if owner in (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
        return "token-account"
    return "program-owned"


def scan_wallet(wallet, transport=None, now=None, sleep=time.sleep):
    started = time.time()
    client = Client(transport)
    kind = _account_kind(client, wallet)
    if kind in ("program", "token-account", "program-owned"):
        raise NotWallet(kind)
    notes = []
    partial = False

    accounts = []
    prog_ok = {}
    for prog in (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
        try:
            res = client.call("getTokenAccountsByOwner", token_account_params(wallet, prog))
            accounts.extend(parse_token_accounts(res, wallet, prog))
            prog_ok[prog] = True
        except RpcError:
            prog_ok[prog] = False
            partial = True
            notes.append("Could not read %s token accounts, so approvals there were not checked."
                         % ("Token-2022" if prog == TOKEN_2022_PROGRAM else "SPL Token"))
    if not any(prog_ok.values()):
        raise RpcError("token accounts unavailable")
    if len(accounts) > MAX_TOKEN_ACCOUNTS:
        partial = True
        notes.append("This address holds %s token accounts (it may be an exchange or program wallet); only the first "
                     "%s were checked." % (format(len(accounts), ","), format(MAX_TOKEN_ACCOUNTS, ",")))
        accounts = accounts[:MAX_TOKEN_ACCOUNTS]
    active, zero, close = find_delegates(accounts, wallet)

    # Token-2022 permanent delegates on mints the wallet holds
    permanent = []
    t22_mints = []
    for a in accounts:
        if a["program"] == "token-2022" and a["owner"] == wallet and a["mint"] not in t22_mints:
            t22_mints.append(a["mint"])
    if len(t22_mints) > MAX_MINT_LOOKUPS:
        partial = True
        notes.append("Permanent-delegate check covered the first %d of %d Token-2022 tokens."
                     % (MAX_MINT_LOOKUPS, len(t22_mints)))
    for mint in t22_mints[:MAX_MINT_LOOKUPS]:
        try:
            res = client.call("getAccountInfo", [mint, {"encoding": "jsonParsed"}])
        except RpcError:
            partial = True
            continue
        ext = parse_mint_extensions(res.get("value") if isinstance(res, dict) else None)
        if ext and ext.get("permanent_delegate") and ext["permanent_delegate"] != wallet:
            bal = next((a["balance"] for a in accounts if a["mint"] == mint), "0")
            permanent.append({"mint": mint, "permanent_delegate": ext["permanent_delegate"], "balance": bal})

    # recent history
    sigs = client.call("getSignaturesForAddress", [wallet, {"limit": SIG_LIMIT}])
    sigs = [s for s in (sigs if isinstance(sigs, list) else []) if isinstance(s, dict) and s.get("signature")]
    txs, missed = [], 0
    for s in sigs:
        if time.time() - started > TIME_BUDGET_S:
            missed += len(sigs) - len(txs) - missed
            break
        tx = None
        for ver in (1, 0):
            try:
                tx = client.call("getTransaction", [s["signature"], {"encoding": "jsonParsed",
                                                                     "maxSupportedTransactionVersion": ver}])
                break
            except RpcError as e:
                if "version" in str(e).lower() and ver == 1:
                    continue
                break
        if isinstance(tx, dict):
            txs.append({"signature": s["signature"], "blockTime": s.get("blockTime"), "tx": tx})
        else:
            missed += 1
    if missed:
        partial = True
        notes.append("%d of the last %d transactions could not be read, so the drain check may be incomplete."
                     % (missed, len(sigs)))
    rows, flags = analyze_transactions(wallet, txs)

    # fresh-receiver check for plain outbound transfers
    lookups = 0
    fresh_cache = {}
    for f in flags:
        if f["kind"] not in ("outbound", "sweep", "burst"):
            continue
        f["fresh"] = []
        for rcv in f["receivers"][:3]:
            if not is_solana_address(rcv):
                continue
            if rcv not in fresh_cache:
                if lookups >= MAX_FRESH_LOOKUPS or time.time() - started > TIME_BUDGET_S + 20:
                    fresh_cache[rcv] = None
                else:
                    lookups += 1
                    try:
                        rs = client.call("getSignaturesForAddress", [rcv, {"limit": 25}])
                        fresh_cache[rcv] = len(rs) if isinstance(rs, list) else None
                    except RpcError:
                        fresh_cache[rcv] = None
            n = fresh_cache[rcv]
            f.setdefault("receiver_counts", {})[rcv] = n
            if n is not None and n <= FRESH_MAX_SIGS:
                f["fresh"].append(rcv)
    kept = []
    for f in flags:
        if f["kind"] == "outbound" and not (f["big"] or f.get("fresh")):
            continue
        kept.append(f)

    times = [s.get("blockTime") for s in sigs if s.get("blockTime")]
    danger = bool(active) or any(f["kind"] in ("sweep", "burst") for f in kept) or any(
        f["kind"] == "setAuthority" and f["event"].get("new_authority") not in (None, wallet) for f in kept)
    caution = bool(close) or bool(permanent) or bool(kept) or bool(zero)
    if danger:
        verdict = "RISK FOUND"
    elif caution:
        verdict = "CHECK THIS"
    elif partial:
        verdict = "PARTIAL CHECK"
    else:
        verdict = "NO APPROVALS OR DRAINS FOUND"
    return {
        "wallet": wallet, "kind": kind, "verdict": verdict, "partial": partial, "notes": notes,
        "token_accounts": len(accounts),
        "active": active, "zero": zero, "close": close, "permanent": permanent,
        "flags": kept, "tx_checked": len(rows), "tx_listed": len(sigs),
        "oldest": min(times) if times else None, "newest": max(times) if times else None,
        "rpc_hosts": client.used,
    }
