"""Read-only scan + pattern analysis for the Sweeper-Bot Detector.

Given a PUBLIC Solana wallet:
1. getAccountInfo: current SOL balance, and whether the address is a normal wallet (System Program) or a token
   mint / program-owned account.
2. getSignaturesForAddress: the most recent signatures (newest first, up to SIG_LIMIT).
3. getTransaction (jsonParsed, maxSupportedTransactionVersion 1) for the newest successful transactions, up to MAX_TX.
4. getTokenAccountsByOwner (SPL Token + Token-2022, jsonParsed): token accounts that still have a delegate or a
   different close authority.

Pattern analysis (pure math, no network):
- SOL inflows and outflows of the wallet, with the other side of each transfer.
- A "rapid sweep": SOL arrives, then leaves again within RAPID_SECONDS (or a few slots), sending most of it on.
- Repeated sweeps to the same destination wallet, and sweeps that leave the wallet near empty.
- Outflows the wallet did not start itself (another wallet paid the fee and the wallet signed), a sweeper-bot sign.
- Token accounts with a delegate (someone else allowed to move the tokens) or a foreign close authority.
- Token sweep: tokens arrive and leave again within minutes.
"""
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout

from . import net

LAMPORTS = 1_000_000_000
SYSTEM_PROGRAM = "11111111111111111111111111111111"
TOKEN_PROGRAMS = {"TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"}
SPL_TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"  # noqa: S105  # nosec B105 - public program id
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"  # noqa: S105  # nosec B105 - public program id

SIG_LIMIT = 150
MAX_TX = 60
TIME_BUDGET_S = 75
FETCH_WORKERS = 4                 # parallel read-only getTransaction calls (mainnet-beta first)
DUST_LAMPORTS = 1_000_000          # 0.001 SOL: smaller SOL moves are ignored (fees, dust spam)
NEAR_EMPTY_LAMPORTS = 3_000_000    # 0.003 SOL: "left near empty" after a sweep
DRAIN_SHARE = 0.9                  # or the outflow moved at least 90% of the SOL the wallet had
RAPID_SECONDS = 30                 # outflow this soon after an inflow counts as rapid
RAPID_SLOTS = 300                  # ~2 minutes of slots, used when block times are missing
SWEEP_SHARE = 0.5                  # the outflow must send on at least half of what came in
TOKEN_SWEEP_SECONDS = 600
STABLE_MINTS = {"EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",   # USDC
               "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"}   # USDT

NOW = None  # tests can pin "now"


def _keys(msg, meta):
    out = []
    for item in msg.get("accountKeys") if isinstance(msg.get("accountKeys"), list) else []:
        if isinstance(item, str):
            out.append({"pubkey": item, "signer": None})
        elif isinstance(item, dict):
            out.append({"pubkey": str(item.get("pubkey") or ""), "signer": item.get("signer")})
        else:
            out.append({"pubkey": "", "signer": None})
    loaded = meta.get("loadedAddresses")
    if isinstance(loaded, dict):
        for k in list(loaded.get("writable") or []) + list(loaded.get("readonly") or []):
            out.append({"pubkey": str(k), "signer": False})
    return out


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else 0


def _instructions(tx, meta):
    msg = tx.get("message") or {}
    out = list(msg.get("instructions") or []) if isinstance(msg.get("instructions"), list) else []
    for inner in meta.get("innerInstructions") or [] if isinstance(meta.get("innerInstructions"), list) else []:
        if isinstance(inner, dict) and isinstance(inner.get("instructions"), list):
            out.extend(inner["instructions"])
    return [i for i in out if isinstance(i, dict)]


def _token_owner_by_account(meta, keys):
    m = {}
    for side in ("preTokenBalances", "postTokenBalances"):
        for b in meta.get(side) or [] if isinstance(meta.get(side), list) else []:
            if isinstance(b, dict) and isinstance(b.get("accountIndex"), int):
                i = b["accountIndex"]
                if 0 <= i < len(keys) and b.get("owner"):
                    m[keys[i]["pubkey"]] = b["owner"]
    return m


def parse_tx(signature, raw, wallet, sig_row=None):
    """Turn one getTransaction (jsonParsed) result into the wallet's SOL / token flows. None if unreadable."""
    if not isinstance(raw, dict):
        return None
    meta = raw.get("meta")
    tx = raw.get("transaction")
    msg = tx.get("message") if isinstance(tx, dict) else None
    if not isinstance(meta, dict) or not isinstance(msg, dict):
        return None
    keys = _keys(msg, meta)
    pubs = [k["pubkey"] for k in keys]
    try:
        idx = pubs.index(wallet)
    except ValueError:
        return None
    pre, post = meta.get("preBalances") or [], meta.get("postBalances") or []
    if idx >= len(pre) or idx >= len(post):
        return None
    fee = _int(meta.get("fee"))
    fee_payer = pubs[0] if pubs else ""
    delta = _int(post[idx]) - _int(pre[idx])
    flow = delta + (fee if fee_payer == wallet else 0)
    signers = [k["pubkey"] for k in keys if k.get("signer")]
    wallet_signed = wallet in signers if any(k.get("signer") is not None for k in keys) else None
    changes = {}
    for i, p in enumerate(pubs):
        if i < len(pre) and i < len(post) and p != wallet:
            changes[p] = _int(post[i]) - _int(pre[i])
    ins = _instructions(tx, meta)
    programs = set()
    sol_to, sol_from = {}, {}
    tok_owner = _token_owner_by_account(meta, keys)
    tok_to, tok_from = {}, {}
    for ins_ in ins:
        pid = ins_.get("programId")
        if isinstance(pid, str):
            programs.add(pid)
        parsed = ins_.get("parsed")
        if not isinstance(parsed, dict):
            continue
        info = parsed.get("info") if isinstance(parsed.get("info"), dict) else {}
        typ = parsed.get("type")
        if ins_.get("program") == "system" and typ in ("transfer", "transferWithSeed", "createAccount",
                                                        "createAccountWithSeed"):
            src = info.get("source")
            dst = info.get("destination") or info.get("newAccount")
            lam = _int(info.get("lamports"))
            if src == wallet and dst and dst != wallet:
                sol_to[dst] = sol_to.get(dst, 0) + lam
            if dst == wallet and src and src != wallet:
                sol_from[src] = sol_from.get(src, 0) + lam
        elif ins_.get("program") in ("spl-token", "spl-token-2022") and typ in ("transfer", "transferChecked"):
            src, dst = info.get("source"), info.get("destination")
            src_owner = tok_owner.get(src, src)
            dst_owner = tok_owner.get(dst, dst)
            if src_owner == wallet and dst_owner and dst_owner != wallet:
                tok_to[dst_owner] = tok_to.get(dst_owner, 0) + 1
            if dst_owner == wallet and src_owner and src_owner != wallet:
                tok_from[src_owner] = tok_from.get(src_owner, 0) + 1
    token_deltas = {}
    pre_t, post_t = {}, {}
    for b in meta.get("preTokenBalances") or [] if isinstance(meta.get("preTokenBalances"), list) else []:
        if isinstance(b, dict) and b.get("owner") == wallet and b.get("mint"):
            pre_t[b["mint"]] = pre_t.get(b["mint"], 0.0) + _ui(b)
    for b in meta.get("postTokenBalances") or [] if isinstance(meta.get("postTokenBalances"), list) else []:
        if isinstance(b, dict) and b.get("owner") == wallet and b.get("mint"):
            post_t[b["mint"]] = post_t.get(b["mint"], 0.0) + _ui(b)
    for mint in set(pre_t) | set(post_t):
        d = post_t.get(mint, 0.0) - pre_t.get(mint, 0.0)
        if abs(d) > 1e-12:
            token_deltas[mint] = d
    bt = raw.get("blockTime")
    if not isinstance(bt, (int, float)) and sig_row:
        bt = sig_row.get("blockTime")
    slot = raw.get("slot")
    if not isinstance(slot, int) and sig_row:
        slot = sig_row.get("slot")
    return {
        "signature": signature,
        "slot": slot if isinstance(slot, int) else None,
        "time": int(bt) if isinstance(bt, (int, float)) else None,
        "failed": meta.get("err") is not None,
        "fee_payer": fee_payer,
        "wallet_signed": wallet_signed,
        "pre_lamports": _int(pre[idx]),
        "post_lamports": _int(post[idx]),
        "sol_flow": flow,
        "sol_to": sol_to,
        "sol_from": sol_from,
        "changes": changes,
        "token_deltas": token_deltas,
        "tok_to": tok_to,
        "tok_from": tok_from,
        "programs": sorted(programs),
        "dex_like": len(token_deltas) > 0,
    }


def _ui(bal):
    ui = bal.get("uiTokenAmount") if isinstance(bal, dict) else None
    if not isinstance(ui, dict):
        return 0.0
    s = ui.get("uiAmountString")
    if isinstance(s, str):
        try:
            return float(s)
        except ValueError:
            return 0.0
    v = ui.get("uiAmount")
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0


def _best(d, changes, positive):
    if d:
        return max(d, key=lambda k: d[k])
    cands = [(v if positive else -v, k) for k, v in changes.items() if (v > 0 if positive else v < 0)]
    return max(cands)[1] if cands else None


def flows_from_txs(txs):
    """Split parsed transactions into SOL inflows / outflows and token inflows / outflows (oldest first)."""
    sol_in, sol_out, tok_in, tok_out = [], [], [], []
    ordered = sorted(txs, key=lambda t: (t.get("slot") or 0, t.get("time") or 0))
    for t in ordered:
        if t.get("failed"):
            continue
        base = {"signature": t["signature"], "slot": t.get("slot"), "time": t.get("time"),
                "post_lamports": t["post_lamports"], "pre_lamports": t["pre_lamports"]}
        f = t["sol_flow"]
        if f >= DUST_LAMPORTS:
            sol_in.append(dict(base, lamports=f, other=_best(t["sol_from"], t["changes"], False)))
        elif f <= -DUST_LAMPORTS:
            sol_out.append(dict(base, lamports=-f, other=_best(t["sol_to"], t["changes"], True),
                                fee_payer=t["fee_payer"], wallet_signed=t["wallet_signed"],
                                dex_like=t["dex_like"]))
        for mint, d in t["token_deltas"].items():
            if mint in STABLE_MINTS:
                continue
            if d > 0:
                tok_in.append(dict(base, mint=mint, amount=d, other=_best(t["tok_from"], {}, False)))
            else:
                tok_out.append(dict(base, mint=mint, amount=-d, other=_best(t["tok_to"], {}, True),
                                    dex_like=len(t["token_deltas"]) > 1 or t["sol_flow"] > DUST_LAMPORTS))
    return sol_in, sol_out, tok_in, tok_out


def _gap_ok(a, b):
    """b happened after a (or in the same slot) and within the rapid window."""
    if a.get("slot") is not None and b.get("slot") is not None and b["slot"] < a["slot"]:
        return False
    if a.get("time") is not None and b.get("time") is not None:
        dt = b["time"] - a["time"]
        return 0 <= dt <= RAPID_SECONDS
    if a.get("slot") is not None and b.get("slot") is not None:
        return 0 <= b["slot"] - a["slot"] <= RAPID_SLOTS
    return False


def _after(a, b):
    if a.get("slot") is not None and b.get("slot") is not None:
        return b["slot"] >= a["slot"]
    if a.get("time") is not None and b.get("time") is not None:
        return b["time"] >= a["time"]
    return True


def find_sweeps(sol_in, sol_out):
    """Match each SOL inflow with the first later SOL outflow. Rapid ones that send most of it on are sweeps."""
    sweeps, used = [], set()
    for i in sol_in:
        for j, o in enumerate(sol_out):
            if j in used or o["signature"] == i["signature"] or not _after(i, o):
                continue
            used.add(j)
            rapid = _gap_ok(i, o)
            share = o["lamports"] / i["lamports"] if i["lamports"] else 0
            before = o.get("pre_lamports") or 0
            drained = o["post_lamports"] <= NEAR_EMPTY_LAMPORTS or (before > 0 and o["lamports"] >= DRAIN_SHARE * before)
            if rapid and share >= SWEEP_SHARE and drained and not o.get("dex_like"):
                dt = (o["time"] - i["time"]) if (o.get("time") is not None and i.get("time") is not None) else None
                ds = (o["slot"] - i["slot"]) if (o.get("slot") is not None and i.get("slot") is not None) else None
                sweeps.append({
                    "in_sig": i["signature"], "out_sig": o["signature"],
                    "in_time": i.get("time"), "out_time": o.get("time"),
                    "in_slot": i.get("slot"), "out_slot": o.get("slot"),
                    "seconds": dt, "slots": ds,
                    "in_lamports": i["lamports"], "out_lamports": o["lamports"],
                    "from": i.get("other"), "to": o.get("other"),
                    "left_lamports": o["post_lamports"],
                    "near_empty": o["post_lamports"] <= NEAR_EMPTY_LAMPORTS,
                })
            break
    return sweeps


def find_token_sweeps(tok_in, tok_out):
    out, used = [], set()
    for i in tok_in:
        for j, o in enumerate(tok_out):
            if j in used or o["mint"] != i["mint"] or o["signature"] == i["signature"] or not _after(i, o):
                continue
            used.add(j)
            dt = (o["time"] - i["time"]) if (o.get("time") is not None and i.get("time") is not None) else None
            if dt is not None and 0 <= dt <= TOKEN_SWEEP_SECONDS and not o.get("dex_like") \
                    and o["amount"] >= 0.5 * i["amount"]:
                out.append({"mint": i["mint"], "in_time": i["time"], "out_time": o["time"], "seconds": dt,
                            "to": o.get("other"), "in_sig": i["signature"], "out_sig": o["signature"]})
            break
    return out


def delegate_flags(token_accounts, wallet):
    """token_accounts: list of jsonParsed token account entries from getTokenAccountsByOwner."""
    flags = []
    for acc in token_accounts:
        try:
            info = acc["account"]["data"]["parsed"]["info"]
        except (KeyError, TypeError):
            continue
        if not isinstance(info, dict):
            continue
        amt = _ui({"uiTokenAmount": info.get("tokenAmount")})
        delegate = info.get("delegate")
        close_auth = info.get("closeAuthority")
        if amt <= 0:
            continue  # an empty token account holds nothing that a delegate or close authority could take
        row = {"account": acc.get("pubkey"), "mint": info.get("mint"), "amount": amt}
        if isinstance(delegate, str) and delegate and delegate != wallet:
            flags.append(dict(row, kind="delegate", who=delegate))
        if isinstance(close_auth, str) and close_auth and close_auth != wallet:
            flags.append(dict(row, kind="close_authority", who=close_auth))
    return flags


def analyze(wallet, txs, balance_lamports, delegates, meta=None):
    """Return the report dict used by the renderer."""
    for t in txs:
        t["wallet"] = wallet
    sol_in, sol_out, tok_in, tok_out = flows_from_txs(txs)
    sweeps = find_sweeps(sol_in, sol_out)
    token_sweeps = find_token_sweeps(tok_in, tok_out)
    dest_counts = {}
    for s in sweeps:
        if s.get("to"):
            dest_counts[s["to"]] = dest_counts.get(s["to"], 0) + 1
    top_dest, top_dest_n = (max(dest_counts.items(), key=lambda kv: (kv[1], kv[0])) if dest_counts else (None, 0))
    out_dest = {}
    for o in sol_out:
        if o.get("other") and not o.get("dex_like"):
            out_dest[o["other"]] = out_dest.get(o["other"], 0) + 1
    top_out, top_out_n = (max(out_dest.items(), key=lambda kv: (kv[1], kv[0])) if out_dest else (None, 0))
    near_empty = sum(1 for s in sweeps if s["near_empty"])
    other_paid = sum(1 for o in sol_out if o.get("fee_payer") and o["fee_payer"] != wallet and not o.get("dex_like"))
    empty_to_top = sum(1 for o in sol_out if o.get("other") == top_out and o["post_lamports"] <= NEAR_EMPTY_LAMPORTS
                       and not o.get("dex_like"))
    n = len(sweeps)
    score = 0
    reasons = []
    if n >= 3:
        score += 3
        reasons.append("rapid")
    elif n >= 1:
        score += 1
        reasons.append("rapid")
    if top_dest_n >= 2:
        score += 2
        reasons.append("same_destination")
    if near_empty >= 2:
        score += 1
        reasons.append("near_empty")
    if other_paid >= 2:
        score += 2
        reasons.append("other_paid_fee")
    elif other_paid == 1:
        score += 1
        reasons.append("other_paid_fee")
    if top_out_n >= 3 and empty_to_top >= 2 and n == 0:
        score += 1
        reasons.append("repeat_drain")
    if any(d.get("kind") == "delegate" for d in delegates):
        score += 1
        reasons.append("delegate")
    elif delegates:
        reasons.append("close_authority")
    if score >= 3 and (n >= 2 or other_paid >= 2 or (n >= 1 and top_dest_n >= 2)):
        verdict = "compromised"
    elif score >= 1:
        verdict = "watch"
    else:
        verdict = "clean"
    times = [t["time"] for t in txs if t.get("time") is not None]
    rep = {
        "wallet": wallet,
        "balance_lamports": balance_lamports,
        "txs_read": len(txs),
        "failed_txs": sum(1 for t in txs if t.get("failed")),
        "sol_in": sol_in, "sol_out": sol_out,
        "sweeps": sweeps, "token_sweeps": token_sweeps,
        "top_dest": top_dest, "top_dest_n": top_dest_n,
        "top_out": top_out, "top_out_n": top_out_n, "empty_to_top": empty_to_top,
        "near_empty": near_empty, "other_paid": other_paid,
        "delegates": delegates,
        "score": score, "reasons": reasons, "verdict": verdict,
        "oldest": min(times) if times else None, "newest": max(times) if times else None,
    }
    rep.update(meta or {})
    return rep


def scan_parse(row, raw, wallet):
    return parse_tx(row["signature"], raw, wallet, row)


def account_kind(addr, rpc_transport=None):
    """Return (kind, lamports, owner). kind: wallet | mint | token_account | program | missing."""
    res = net.try_endpoints("getAccountInfo", [addr, {"encoding": "jsonParsed"}], rpc_transport)
    val = res.get("value") if isinstance(res, dict) else None
    if not isinstance(val, dict):
        return "missing", 0, None
    owner = val.get("owner")
    lamports = _int(val.get("lamports"))
    data = val.get("data")
    if owner in TOKEN_PROGRAMS and isinstance(data, dict):
        typ = (data.get("parsed") or {}).get("type")
        if typ == "mint":
            return "mint", lamports, owner
        if typ == "account":
            return "token_account", lamports, owner
    if val.get("executable"):
        return "program", lamports, owner
    return "wallet", lamports, owner


def token_accounts(wallet, rpc_transport=None):
    out = []
    for prog in (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
        try:
            res = net.try_endpoints("getTokenAccountsByOwner", net.token_account_params(wallet, prog), rpc_transport)
        except net.RpcError:
            continue
        vals = res.get("value") if isinstance(res, dict) else None
        out.extend(v for v in (vals or []) if isinstance(v, dict))
    return out


def scan_wallet(wallet, rpc_transport=None, sleep=time.sleep):
    kind, balance, owner = account_kind(wallet, rpc_transport)
    if kind != "wallet" and kind != "missing":
        return {"wallet": wallet, "kind": kind}
    sigs = net.try_endpoints("getSignaturesForAddress", [wallet, {"limit": SIG_LIMIT}], rpc_transport)
    sigs = [r for r in sigs if isinstance(r, dict) and r.get("signature")] if isinstance(sigs, list) else []
    ok = [r for r in sigs if not r.get("err")]
    txs, unreadable = [], 0
    started = time.time()
    timed_out = False
    rows = ok[:MAX_TX]

    def fetch(row):
        raw = net.try_endpoints("getTransaction", [row["signature"], {
            "encoding": "jsonParsed", "maxSupportedTransactionVersion": 1, "commitment": "confirmed"}],
            rpc_transport)
        return scan_parse(row, raw, wallet)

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
            txs.append(p)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    flags = delegate_flags(token_accounts(wallet, rpc_transport), wallet)
    rep = analyze(wallet, txs, balance, flags, {
        "kind": "wallet", "account_owner": owner, "account_missing": kind == "missing",
        "signatures_seen": len(sigs), "failed_sigs": len(sigs) - len(ok), "unreadable": unreadable,
        "timed_out": timed_out, "partial": len(ok) > MAX_TX or timed_out,
        "history_exhausted": len(sigs) < SIG_LIMIT,
    })
    return rep
