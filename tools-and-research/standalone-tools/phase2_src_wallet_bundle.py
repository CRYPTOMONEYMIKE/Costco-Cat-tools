
# ================= Phase 2 (Dec 18 2026): #4 Wallet Health Check + #5 Launch Bundle X-Ray =================
import base64
from concurrent.futures import ThreadPoolExecutor

TOKEN_CLASSIC = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
SYSTEM_PROGRAM = "11111111111111111111111111111111"
LAMPORTS = 1_000_000_000
_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_pool2 = ThreadPoolExecutor(max_workers=6, thread_name_prefix="p2")

def b58decode(s):
    n = 0
    for ch in s:
        i = _B58.find(ch)
        if i < 0: return None
        n = n * 58 + i
    b = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    pad = len(s) - len(s.lstrip("1"))
    return b"\x00" * pad + b

def valid_pubkey(s):
    if not s or not SOL_MINT.match(s): return False
    b = b58decode(s)
    return b is not None and len(b) == 32

def rpc2(method, params, timeout=8, deadline=None, tries=3):
    """JSON-RPC with retry/backoff on 429/5xx. Returns (result, error_text). Never raises."""
    err = "no answer"
    for i in range(tries):
        if deadline and now() > deadline: return None, "time limit"
        to = timeout
        if deadline: to = max(1.0, min(timeout, deadline - now()))
        try:
            r = S.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=to)
            if r.status_code == 200:
                d = r.json()
                if "result" in d: return d["result"], None
                e = d.get("error") or {}
                err = f"rpc error {e.get('code')}"
                if e.get("code") in (429, -32429) and i + 1 < tries:
                    time.sleep(1.0 * (i + 1)); continue
                return None, err
            err = f"http {r.status_code}"
            if r.status_code in (429, 500, 502, 503, 504) and i + 1 < tries:
                wait = 0.8 * (i + 1) * (1.5 if r.status_code == 429 else 1)
                if deadline and now() + wait > deadline: return None, err + " (rate limited)"
                time.sleep(wait); continue
            return None, err
        except Exception as e:
            err = type(e).__name__
            if i + 1 < tries and not (deadline and now() + 0.7 > deadline):
                time.sleep(0.7); continue
            return None, err
    return None, err

def sol(lamports):
    return f"{(lamports or 0) / LAMPORTS:.6f}".rstrip("0").rstrip(".") if lamports else "0"

def jup_tokens_batch(mints):
    """{mint: jupiter token info}. Jupiter search accepts comma-separated mints (tested up to 100)."""
    out = {}
    mints = [m for m in dict.fromkeys(mints) if m]
    for k in range(0, min(len(mints), 300), 100):
        d = get_json("https://lite-api.jup.ag/tokens/v2/search?query=" + ",".join(mints[k:k + 100]), timeout=10, tries=2)
        if isinstance(d, list):
            for x in d:
                if x.get("id"): out[x["id"]] = x
    return out

# ---------------- #4 Wallet Health Check ----------------
SPAM_WORDS = re.compile(r"(?i)(https?:|www\.|\.com|\.io|\.xyz|\.net|\.app|\.gift|\.live|\.top|\.site|\.fun|\.club|\.org|t\.me|claim|reward|airdrop|voucher|bonus|visit|redeem|\$ ?\d[\d,.]*|free )")
RECLAIM_WARNING = ("⚠️ Safety first: NEVER connect your main wallet to a random \"free SOL reclaim\" or \"clean your wallet\" site. "
                   "Fake reclaim sites are wallet drainers: one approval and your SOL and tokens are gone. "
                   "Only close empty accounts inside your own wallet app (Phantom or Solflare have a built-in close/clean-up option) "
                   "or with an open-source tool you already trust. Never type your seed phrase anywhere.")

def wallet_usage():
    return ("👛 Wallet Health Check: add a PUBLIC Solana wallet address.\n"
            "Use it in 🔎 Contract Scans: /wallet <public wallet address>\n"
            "Only ever paste a public address. Never share your seed phrase or private key with anyone, including this bot.")

def _token_accounts(owner, program, deadline):
    res, err = rpc2("getTokenAccountsByOwner", [owner, {"programId": program}, {"encoding": "jsonParsed"}], timeout=10, deadline=deadline)
    if res is None: return None, err
    return res.get("value") or [], None

def wallet_info(addr):
    deadline = now() + 20
    out = {"addr": addr}
    f_bal = _pool2.submit(rpc2, "getBalance", [addr], 8, deadline)
    f_acc = _pool2.submit(rpc2, "getAccountInfo", [addr, {"encoding": "jsonParsed"}], 8, deadline)
    f_spl = _pool2.submit(_token_accounts, addr, TOKEN_CLASSIC, deadline)
    f_t22 = _pool2.submit(_token_accounts, addr, TOKEN_2022, deadline)
    bal, bal_err = f_bal.result()
    acc, acc_err = f_acc.result()
    spl, spl_err = f_spl.result()
    t22, t22_err = f_t22.result()
    out.update(balance_ok=bal is not None, lamports=(bal or {}).get("value") if isinstance(bal, dict) else None,
               spl_ok=spl is not None, t22_ok=t22 is not None, errors=[e for e in (bal_err, spl_err, t22_err) if e])
    kind = "wallet"
    if isinstance(acc, dict):
        v = acc.get("value")
        if v:
            data = v.get("data")
            ptype = ((data.get("parsed") or {}).get("type") if isinstance(data, dict) else None)
            if v.get("owner") in (TOKEN_CLASSIC, TOKEN_2022) and ptype == "mint": kind = "mint"
            elif v.get("owner") in (TOKEN_CLASSIC, TOKEN_2022) and ptype == "account": kind = "token_account"
            elif v.get("executable"): kind = "program"
            out["owner_program"] = v.get("owner")
    elif acc is None:
        kind = "unknown"
    out["kind"] = kind
    rows = []
    for prog, lst in (("SPL", spl or []), ("Token-2022", t22 or [])):
        for a in lst:
            try:
                info = a["account"]["data"]["parsed"]["info"]
                ta = info.get("tokenAmount") or {}
                rows.append({"pubkey": a.get("pubkey"), "program": prog, "mint": info.get("mint"),
                             "lamports": int(a["account"].get("lamports") or 0),
                             "amount": int(ta.get("amount") or 0), "ui": fnum(ta.get("uiAmount"), 0) or 0,
                             "delegate": info.get("delegate"),
                             "delegated": int(((info.get("delegatedAmount") or {}).get("amount")) or 0),
                             "delegated_ui": fnum((info.get("delegatedAmount") or {}).get("uiAmount"), 0) or 0,
                             "state": info.get("state"), "native": bool(info.get("isNative")),
                             "close_authority": info.get("closeAuthority")})
            except Exception:
                continue
    out["spl_count"] = len(spl or []) if spl is not None else None
    out["t22_count"] = len(t22 or []) if t22 is not None else None
    empty = [r for r in rows if r["amount"] == 0 and not r["native"]]
    out["accounts"] = len(rows)
    out["empty_count"] = len(empty)
    out["empty_lamports"] = sum(r["lamports"] for r in empty)
    out["empty_other_closer"] = sum(1 for r in empty if r["close_authority"] and r["close_authority"] != addr)
    dels = [r for r in rows if r["delegate"]]
    out["delegates"] = dels
    held = [r for r in rows if r["amount"] > 0 and not r["native"]]
    jp = jup_tokens_batch([r["mint"] for r in held]) if held else {}
    out["jup_ok"] = bool(jp) or not held
    dust, spam, good = [], [], []
    for r in held:
        t = jp.get(r["mint"])
        name = f"{(t or {}).get('name') or ''} {(t or {}).get('symbol') or ''}"
        tags = (t or {}).get("tags") or []
        verified = bool((t or {}).get("isVerified")) or "verified" in tags or "strict" in tags
        liq = fnum((t or {}).get("liquidity"))
        why = None
        if SPAM_WORDS.search(name):
            why = "name looks like an ad or link"
        elif r["state"] == "frozen":
            why = "frozen by the token's creator"
        elif t is None and jp:
            why = "unknown token (not listed on Jupiter)"
        elif t is not None and not verified and (liq is None or liq < 100):
            why = "no real trading market"
        if why:
            r["why"] = why; r["label"] = clean_label((t or {}).get("symbol") or short(r["mint"], 4), 16); spam.append(r)
        elif r["ui"] < 1 and not verified:
            r["label"] = clean_label((t or {}).get("symbol") or short(r["mint"], 4), 16); dust.append(r)
        else:
            good.append(r)
    out.update(held=len(held), dust=dust, spam=spam, normal=len(good), native_accounts=sum(1 for r in rows if r["native"]))
    return out

def wallet_reply(arg):
    a = (arg or "").strip().split()[0] if (arg or "").strip() else ""
    if not a: return wallet_usage()
    if re.search(r"(?i)^(seed|private|secret)", a) or len((arg or "").split()) >= 6:
        return "🛑 Stop! That looks like secret words. NEVER share a seed phrase or private key with anyone. /wallet only needs your PUBLIC address. If you typed a seed phrase anywhere online, move your funds to a new wallet."
    if not valid_pubkey(a):
        return ("❌ That doesn't look like a valid Solana address.\n"
                "A Solana address is 32 to 44 letters and numbers (no spaces, no 0, O, I or l).\n"
                "Try: /wallet <public wallet address>. Only use a PUBLIC address, never a seed phrase.")
    try:
        w = wallet_info(a)
    except Exception:
        return "Couldn't read that wallet right now (public Solana data didn't answer). Please try again in a minute."
    if w["kind"] == "mint":
        return (f"ℹ️ {a} is a token contract (CA), not a wallet.\n"
                "/wallet checks a PUBLIC wallet address. To scan a coin, use /check <CA> in 🔎 Contract Scans.")
    if w["kind"] == "token_account":
        return (f"ℹ️ {a} is a token account, not a wallet address.\n"
                "/wallet needs the PUBLIC wallet address (the one you copy from Phantom or Solflare with Receive).")
    if w["kind"] == "program":
        return f"ℹ️ {a} is a program account, not a wallet. /wallet needs a PUBLIC wallet address."
    if not w["balance_ok"] and not w["spl_ok"] and not w["t22_ok"]:
        return "Couldn't read that wallet right now (public Solana data is busy or rate limited). Please try again in a minute."
    lines = [f"👛 Wallet Health Check", f"Wallet: {a}", ""]
    # plain-English summary
    summ = []
    if w["balance_ok"]:
        summ.append(f"This wallet holds {sol(w['lamports'])} SOL.")
    if w["empty_count"]:
        summ.append(f"It has {w['empty_count']} empty token account{'s' if w['empty_count'] != 1 else ''} holding about {sol(w['empty_lamports'])} SOL of locked rent. "
                    "That SOL comes back to you if the empty accounts are closed safely.")
    elif w["spl_ok"] and w["t22_ok"]:
        summ.append("No empty token accounts, so no SOL is stuck in locked rent.")
    nd = len(w["delegates"])
    if nd:
        summ.append(f"⚠️ {nd} token approval{'s' if nd != 1 else ''} (delegate{'s' if nd != 1 else ''}) {'are' if nd != 1 else 'is'} still active. "
                    "That means another address is allowed to move those tokens. If you don't know who it is, revoke it in your wallet app.")
    else:
        summ.append("No active token approvals (delegates) found. Good.")
    ns = len(w["spam"]); ndust = len(w["dust"])
    if ns or ndust:
        summ.append(f"{ns} token{'s look' if ns != 1 else ' looks'} like spam or junk, and {ndust} {'are' if ndust != 1 else 'is'} tiny dust leftover{'s' if ndust != 1 else ''}. "
                    "Don't open links or scan codes inside spam tokens.")
    icon = "⚠️" if nd else ("🟡" if (ns or w["empty_count"]) else "✅")
    lines.append(icon + " " + " ".join(summ))
    lines += ["", RECLAIM_WARNING, "", "Details:"]
    lines.append(f"• SOL balance: {sol(w['lamports']) + ' SOL' if w['balance_ok'] else 'could not load'}")
    lines.append(f"• Token accounts: classic SPL {w['spl_count'] if w['spl_ok'] else 'could not load'} · Token-2022 {w['t22_count'] if w['t22_ok'] else 'could not load'}"
                 + (f" · holding tokens: {w['held']}" if (w['spl_ok'] or w['t22_ok']) else ""))
    if w["spl_ok"] or w["t22_ok"]:
        lines.append(f"• Empty token accounts: {w['empty_count']} · locked rent in them: {sol(w['empty_lamports'])} SOL (sum of the actual lamports on those accounts)")
        if w["empty_other_closer"]:
            lines.append(f"• ⚠️ {w['empty_other_closer']} empty account(s) have a close authority that is NOT this wallet. Leave those alone and don't sign anything for them.")
        lines.append(f"• Active token approvals (delegates): {nd}")
        for r in w["delegates"][:5]:
            lines.append(f"   - token {short(r['mint'], 5)}: delegate {short(r['delegate'], 5)} can move up to {r['delegated_ui']:g}")
        labs = ", ".join(r["label"] for r in w["spam"][:5]) + (", …" if ns > 5 else "")
        lines.append(f"• Likely spam/junk tokens: {ns}" + (f" ({labs})" if ns else ""))
        for why in sorted({r["why"] for r in w["spam"]}):
            lines.append(f"   - {sum(1 for r in w['spam'] if r['why'] == why)}: {why}")
        lines.append(f"• Tiny dust leftovers (under 1 token, unverified): {ndust}")
        if w["native_accounts"]:
            lines.append(f"• Wrapped SOL accounts: {w['native_accounts']} (not counted as empty)")
    if not (w["spl_ok"] and w["t22_ok"]):
        lines.append("• Note: one token list didn't load (public RPC busy), so counts may be incomplete. Try again in a minute.")
    lines += ["", f"solscan.io/account/{a}",
              "Read-only check: only the public address was used, nothing was connected or signed.",
              f"Checked {pt_time()}. Public on-chain data, not a guarantee. NFA, DYOR."]
    return safe_reply("\n".join(lines), "Couldn't format that wallet check safely. Verify: solscan.io/account/" + a)

# ---------------- #5 Launch Bundle X-Ray ----------------
LAUNCH_WINDOW_SLOTS = 2          # launch slot + next 2 slots = "first blocks"
MAX_SIG_PAGES = 3               # 3 x 1000 signatures max
MAX_EARLY_TX = 14               # getTransaction calls max
MAX_HOLD_LOOKUPS = 10

def bundle_usage():
    return ("📦 Launch Bundle X-Ray: add the contract address.\n"
            "Use it in 🔎 Contract Scans: /bundle <CA>\nExample: /bundle " + CA)

def _pct(part, whole):
    try:
        return 100.0 * float(part) / float(whole) if whole else None
    except Exception:
        return None

def _fp(x):
    if x is None: return "n/a"
    if x >= 10: return f"{x:.1f}%"
    if x >= 0.01: return f"{x:.2f}%"
    return "under 0.01%" if x > 0 else "0%"

def _owner_balances(mint, tx):
    def side(lst):
        o = {}
        for b in lst or []:
            if b.get("mint") != mint: continue
            try: o[b.get("owner")] = o.get(b.get("owner"), 0) + int(b["uiTokenAmount"]["amount"])
            except Exception: pass
        return o
    pre = side((tx.get("meta") or {}).get("preTokenBalances"))
    post = side((tx.get("meta") or {}).get("postTokenBalances"))
    return {k: post.get(k, 0) - pre.get(k, 0) for k in set(pre) | set(post)}

def _sig_walk(mint, deadline):
    """Walk signatures newest -> oldest, bounded. Returns dict."""
    out = {"reached_launch": False, "sigs": [], "pages": 0, "error": None, "total_seen": 0}
    before = None
    allt = []
    while out["pages"] < MAX_SIG_PAGES:
        p = {"limit": 1000}
        if before: p["before"] = before
        res, err = rpc2("getSignaturesForAddress", [mint, p], timeout=8, deadline=deadline, tries=3)
        if res is None:
            out["error"] = err; break
        out["pages"] += 1
        allt.extend(res)
        if len(res) < 1000:
            out["reached_launch"] = True; break
        before = res[-1]["signature"]
    out["total_seen"] = len(allt)
    out["sigs"] = allt
    return out

def _holder_now(owner, mint, deadline):
    res, err = rpc2("getTokenAccountsByOwner", [owner, {"mint": mint}, {"encoding": "jsonParsed"}], timeout=6, deadline=deadline, tries=2)
    if res is None: return None
    tot = 0
    for a in res.get("value") or []:
        try: tot += int(a["account"]["data"]["parsed"]["info"]["tokenAmount"]["amount"])
        except Exception: pass
    return tot

def bundle_info(mint):
    t0 = now()
    deadline = t0 + 7.5
    f_rc = _pool2.submit(rugcheck, mint)
    f_jup = _pool2.submit(jup_token, mint)
    f_walk = _pool2.submit(_sig_walk, mint, t0 + 5.0)
    rc = f_rc.result() or {}
    jp = f_jup.result() or {}
    walk = f_walk.result()
    tok = rc.get("token") or {}
    supply = fnum(tok.get("supply")) or (fnum(jp.get("totalSupply"), 0) or 0) * (10 ** int(jp.get("decimals") or 0))
    creator = rc.get("creator") or jp.get("dev")
    known = rc.get("knownAccounts") or {}
    pools = {k for k, v in known.items() if (v or {}).get("type") in ("AMM", "LOCKER")}
    for m in rc.get("markets") or []:
        for k in ("pubkey", "liquidityA", "liquidityB"):
            if m.get(k): pools.add(m[k])
    info = {
        "mint": mint, "rc_ok": bool(rc), "jup_ok": bool(jp), "supply": supply, "creator": creator,
        "symbol": (rc.get("tokenMeta") or {}).get("symbol") or jp.get("symbol"),
        "launchpad": ((rc.get("launchpad") or {}).get("name") if isinstance(rc.get("launchpad"), dict) else None) or jp.get("launchpad"),
        "created": parse_iso(jp.get("createdAt")) or parse_iso((jp.get("firstPool") or {}).get("createdAt")),
        "holders": rc.get("totalHolders") or jp.get("holderCount"),
    }
    # holders now (excluding pools / lockers)
    tops = rc.get("topHolders") or []
    real = [h for h in tops if h.get("owner") not in pools and h.get("address") not in pools]
    info["top_holders_listed"] = len(tops)
    info["top10_pct"] = sum(fnum(h.get("pct"), 0) or 0 for h in real[:10]) if real else None
    info["top10_incl_pools_pct"] = sum(fnum(h.get("pct"), 0) or 0 for h in tops[:10]) if tops else None
    info["biggest"] = real[0] if real else None
    info["pool_pct"] = sum(fnum(h.get("pct"), 0) or 0 for h in tops if h.get("owner") in pools or h.get("address") in pools)
    cb = fnum(rc.get("creatorBalance"))
    info["creator_pct"] = _pct(cb, supply) if cb is not None and supply else None
    if info["creator_pct"] is None and creator:
        for h in tops:
            if h.get("owner") == creator: info["creator_pct"] = fnum(h.get("pct"))
    nets = rc.get("insiderNetworks") or []
    info["insider_networks"] = len(nets)
    info["insider_wallets"] = sum(int(fnum(n.get("size"), 0) or 0) for n in nets)
    info["graph_insiders"] = rc.get("graphInsidersDetected")
    info["insider_now_pct"] = _pct(sum(fnum(n.get("currentHolding"), 0) or 0 for n in nets), supply) if nets and supply else (0.0 if rc else None)
    info["insider_start_pct"] = _pct(sum(fnum(n.get("tokenAmount"), 0) or 0 for n in nets), supply) if nets and supply else (0.0 if rc else None)
    top_ins = [h for h in real if h.get("insider")]
    info["top_insiders"] = len(top_ins)
    info["risk_names"] = [r.get("name") or "" for r in (rc.get("risks") or [])]

    # launch walk
    info["launch_checked"] = False
    info["walk_pages"] = walk.get("pages")
    info["walk_sigs"] = walk.get("total_seen")
    info["walk_error"] = walk.get("error")
    info["reached_launch"] = walk.get("reached_launch")
    if walk.get("reached_launch") and walk.get("sigs"):
        sigs = [s for s in walk["sigs"] if not s.get("err")]
        sigs.sort(key=lambda s: (s.get("slot") or 0, s.get("transactionIndex") if s.get("transactionIndex") is not None else 0))
        if sigs:
            slot0 = sigs[0]["slot"]
            info["launch_time"] = sigs[0].get("blockTime")
            window = [s for s in sigs if (s.get("slot") or 0) <= slot0 + LAUNCH_WINDOW_SLOTS]
            info["window_txs"] = len(window)
            buyers = {}
            fetched = 0; failed = 0
            todo = window[:MAX_EARLY_TX]
            futs = [(s, _pool2.submit(rpc2, "getTransaction", [s["signature"], {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 1}], 6, deadline, 2)) for s in todo]
            launch_supply_to_pool = None
            for idx, (s, f) in enumerate(futs):
                tx, err = f.result()
                if not tx: failed += 1; continue
                fetched += 1
                ch = _owner_balances(mint, tx)
                for owner, d in ch.items():
                    if d <= 0 or not owner or owner in pools or owner == mint: continue
                    b = buyers.setdefault(owner, {"owner": owner, "got": 0, "slot": s["slot"], "first_tx": idx})
                    b["got"] += d
            info["early_tx_read"] = fetched
            info["early_tx_failed"] = failed
            info["window_truncated"] = len(window) > MAX_EARLY_TX
            bl = sorted(buyers.values(), key=lambda b: -b["got"])
            for b in bl:
                b["got_pct"] = _pct(b["got"], supply)
                b["is_creator"] = b["owner"] == creator
                b["slot_offset"] = b["slot"] - slot0
            # current holdings
            top_map = {h.get("owner"): fnum(h.get("pct")) for h in tops}
            lookups = 0
            for b in bl[:MAX_HOLD_LOOKUPS]:
                if b["owner"] in top_map and top_map[b["owner"]] is not None:
                    b["now_pct"] = top_map[b["owner"]]
                elif now() < deadline and lookups < MAX_HOLD_LOOKUPS:
                    lookups += 1
                    amt = _holder_now(b["owner"], mint, deadline)
                    b["now_pct"] = _pct(amt, supply) if amt is not None else None
                else:
                    b["now_pct"] = None
            info["early_buyers"] = bl
            info["launch_checked"] = fetched > 0
            noncreator = [b for b in bl if not b["is_creator"]]
            info["early_count"] = len(bl)
            info["early_pct"] = sum(b["got_pct"] or 0 for b in bl)
            info["early_noncreator_pct"] = sum(b["got_pct"] or 0 for b in noncreator)
            info["early_biggest"] = bl[0] if bl else None
            known_now = [b for b in bl if b.get("now_pct") is not None]
            info["early_now_pct"] = sum(b["now_pct"] for b in known_now) if known_now else None
            info["early_now_known"] = len(known_now)
            info["same_slot_buyers"] = sum(1 for b in bl if b["slot_offset"] == 0)
    info["elapsed"] = round(now() - t0, 2)
    return info

def bundle_verdict(d):
    if not d["rc_ok"] and not d["jup_ok"] and not d.get("walk_sigs"):
        return "❓", "Couldn't load data for this coin right now. Try again in a few minutes."
    if d.get("launch_checked"):
        bl = d.get("early_buyers") or []
        big = d.get("early_biggest")
        early = d.get("early_pct") or 0
        nowp = d.get("early_now_pct")
        if not bl:
            return "✅", "No wallet grabbed tokens in the first blocks. The supply went to the launch pool, which is normal."
        held = ""
        if nowp is not None and early > 0:
            ratio = nowp / early
            if ratio >= 0.7: held = f" Those wallets still hold most of it (about {_fp(nowp)} of supply now)."
            elif ratio >= 0.25: held = f" Those wallets have sold part of it (about {_fp(nowp)} of supply left now)."
            else: held = f" Those wallets have already sold most of it (about {_fp(nowp)} of supply left now)."
        bigtxt = f" The biggest one took {_fp(big['got_pct'])}" + (" (the creator)" if big.get("is_creator") else "") + "." if big else ""
        n = len(bl)
        who = f"{n} wallet{'s' if n != 1 else ''}"
        if early >= 30 or (big and (big["got_pct"] or 0) >= 20):
            return "🚩", f"Careful! {who} grabbed about {_fp(early)} of the supply in the first blocks after launch.{bigtxt}{held}"
        if early >= 10 or (big and (big["got_pct"] or 0) >= 5) or n >= 5:
            return "⚠️", f"Heads up: {who} took about {_fp(early)} of the supply in the first blocks after launch.{bigtxt}{held}"
        return "✅", f"No big early grab seen: {who} got about {_fp(early)} of the supply in the first blocks.{bigtxt}{held}"
    # launch not reachable: use holder + insider picture
    ins = d.get("insider_now_pct") or 0
    top10 = d.get("top10_pct")
    big = d.get("biggest")
    bits = []
    if big and (fnum(big.get("pct"), 0) or 0) >= 20:
        bits.append(f"one wallet holds {_fp(fnum(big.get('pct')))} of supply")
    if ins >= 10:
        bits.append(f"linked insider wallets hold about {_fp(ins)}")
    if top10 is not None and top10 >= 50:
        bits.append(f"the top 10 wallets hold about {_fp(top10)}")
    if bits:
        icon = "🚩" if (ins >= 25 or (big and (fnum(big.get('pct'), 0) or 0) >= 30)) else "⚠️"
        return icon, "Heads up: " + ", and ".join(bits) + ". That is a concentration warning, even though the launch itself couldn't be replayed."
    if d["rc_ok"]:
        return "🟡", "No big holder concentration or linked insider group shows up right now. The launch itself couldn't be replayed (see note below)."
    return "❓", "Not enough data to judge this launch right now."

def bundle_reply(arg, features_resolve=None):
    a = (arg or "").strip()
    if not a: return bundle_usage()
    mint, note = resolve(a, features_resolve)
    if not mint: return note
    if not valid_pubkey(mint):
        return "❌ That doesn't look like a valid Solana contract address.\nUse: /bundle <CA>"
    try:
        d = bundle_info(mint)
    except Exception:
        return "Couldn't run the launch check right now. Please try again in a minute."
    icon, verdict = bundle_verdict(d)
    label = clean_label(d.get("symbol") or "?")
    lines = [f"📦 Launch Bundle X-Ray: ${label}", f"CA: {mint}", ""]
    if note and mint != CA: lines.append("ℹ️ " + note)
    lines += [f"{icon} {verdict}", "", "Details:"]
    if d.get("launch_checked"):
        lines.append(f"• Launch found on-chain: {date_str(d.get('launch_time'))}. First blocks checked: launch slot + {LAUNCH_WINDOW_SLOTS} slots ({d.get('window_txs')} transactions)"
                     + (f", first {MAX_EARLY_TX} read" if d.get("window_truncated") else ""))
        bl = d.get("early_buyers") or []
        lines.append(f"• Wallets that received tokens in the first blocks (not counting the pool): {len(bl)} · same slot as launch: {d.get('same_slot_buyers', 0)}")
        lines.append(f"• Supply they took in the first blocks: {_fp(d.get('early_pct'))}" + (f" · still held by them now: {_fp(d.get('early_now_pct'))}" if d.get("early_now_pct") is not None else ""))
        for b in bl[:5]:
            tag = " (creator)" if b.get("is_creator") else ""
            lines.append(f"   - {short(b['owner'], 4)}{tag}: got {_fp(b['got_pct'])} at slot +{b['slot_offset']} · holds now {_fp(b.get('now_pct'))}")
        if len(bl) > 5: lines.append(f"   - and {len(bl) - 5} more")
        if d.get("early_tx_failed"):
            lines.append(f"• Note: {d['early_tx_failed']} early transaction(s) couldn't be read (public RPC busy), so early buys may be undercounted.")
    else:
        if d.get("reached_launch") is False and not d.get("walk_error"):
            lines.append(f"• Launch replay: not possible on free public RPC. This coin has more than {d.get('walk_sigs') or 0:,} transactions on its mint, too many to walk back to the first block quickly.")
        elif d.get("walk_error"):
            lines.append(f"• Launch replay: public Solana RPC didn't answer in time ({d['walk_error']}). Holder and insider data below still apply.")
        else:
            lines.append("• Launch replay: no transactions found for this mint.")
    if d["top10_pct"] is not None:
        lines.append(f"• Top 10 wallets now (not counting pools/lockers): {_fp(d['top10_pct'])} of supply")
    big = d.get("biggest")
    if big:
        lines.append(f"• Biggest single wallet now: {_fp(fnum(big.get('pct')))} ({short(big.get('owner'), 4)})")
    if d.get("pool_pct"):
        lines.append(f"• Held by pools/lockers (top holders list): {_fp(d['pool_pct'])}")
    if d["creator_pct"] is not None:
        lines.append(f"• Creator wallet holds now: {_fp(d['creator_pct'])}")
    if d["rc_ok"]:
        gi = d.get("graph_insiders")
        lines.append(f"• Linked insider groups (RugCheck): {d['insider_networks']} groups, {d['insider_wallets']} wallets"
                     + (f" · insiders flagged: {gi}" if gi is not None else "")
                     + (f" · they hold about {_fp(d['insider_now_pct'])} now" if d["insider_networks"] else ""))
    if d.get("holders"):
        lines.append(f"• Holders: {int(d['holders']):,}")
    if d.get("launchpad"):
        lines.append(f"• Launchpad: {clean_label(d['launchpad'], 20)}" + (f" · created {age_str(d['created'])}" if d.get("created") else ""))
    risky = [clean_label(r, 40) for r in d["risk_names"] if re.search(r"(?i)holder|insider|bundle", r)]
    if risky:
        lines.append("• RugCheck holder warnings: " + "; ".join(risky[:4]))
    if mint == CA:
        lines.append("• This is the official Costco Cat ($CCAT) CA.")
    lines += ["", f"rugcheck.xyz/tokens/{mint}",
              f"Checked {pt_time()} in {d.get('elapsed')}s. Bundles can be hidden across fresh wallets, so a clean result is not a guarantee. NFA, DYOR."]
    return safe_reply("\n".join(lines), "Couldn't format that launch check safely. Verify: rugcheck.xyz/tokens/" + mint)
