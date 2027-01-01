#!/usr/bin/env python3
"""Costco Cat ($CCAT) Phase 7B On-Chain Intelligence Tools:
  1. #1 Dev Funding Trace (/fund <CA>)           — RugCheck + free public Solana RPC
  2. #4 Holder Cluster Map (/map <CA>)           — RugCheck topHolders + insiderNetworks + Pillow card
  3. #10 Address Poisoning Check (/poison <addr>) — Read-only public Solana RPC dust/lookalike detector

100% free public APIs, read-only (NEVER wallet connect), zero banned words, plain English first + technical receipts below.
"""
import re
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import safety_tools as ST

LAMPORTS = 1_000_000_000
TOKEN_PROGRAMS = {
    "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
    "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb",
}
SYSTEM_PROGRAMS = {
    "11111111111111111111111111111111",
    "ComputeBudget111111111111111111111111111111",
    "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL",
    "SysvarRent111111111111111111111111111111111",
    "SysvarC1ock11111111111111111111111111111111",
}
DISCLAIMER = "NFA, DYOR. Automated on-chain data only. Not affiliated with Costco."


def _fmt_ts(ts):
    if not ts:
        return "unknown time"
    try:
        return datetime.fromtimestamp(float(ts), ZoneInfo("America/Los_Angeles")).strftime("%b %-d, %Y %-I:%M %p PT")
    except Exception:
        return "unknown time"


def _extract_sol_funder(tx, target_wallet):
    """Given a jsonParsed getTransaction result, return (funder_addr, sol_amount) that funded target_wallet."""
    if not isinstance(tx, dict):
        return None, 0.0
    msg = ((tx.get("transaction") or {}).get("message")) or {}
    meta = tx.get("meta") or {}

    all_ixs = list(msg.get("instructions") or [])
    for inner in (meta.get("innerInstructions") or []):
        if isinstance(inner, dict):
            all_ixs.extend(inner.get("instructions") or [])

    for ix in all_ixs:
        if not isinstance(ix, dict):
            continue
        parsed = ix.get("parsed")
        if not isinstance(parsed, dict):
            continue
        ptype = parsed.get("type")
        info = parsed.get("info") or {}
        if ptype in ("transfer", "createAccount"):
            dest = info.get("destination") or info.get("newAccount")
            src = info.get("source")
            lam = info.get("lamports")
            if dest == target_wallet and src and src != target_wallet and src not in SYSTEM_PROGRAMS:
                sol = round(float(lam or 0) / LAMPORTS, 6)
                if sol > 0:
                    return src, sol

    acct_keys = msg.get("accountKeys") or []
    keys = []
    for k in acct_keys:
        keys.append(k.get("pubkey") if isinstance(k, dict) else str(k))
    pre = meta.get("preBalances") or []
    post = meta.get("postBalances") or []
    if target_wallet in keys and len(pre) == len(keys) and len(post) == len(keys):
        ti = keys.index(target_wallet)
        gain = (post[ti] - pre[ti]) / LAMPORTS
        if gain > 0:
            best_src, best_drop = None, 0.0
            for i, k in enumerate(keys):
                if i == ti or k in SYSTEM_PROGRAMS:
                    continue
                drop = (pre[i] - post[i]) / LAMPORTS
                if drop > best_drop:
                    best_drop = drop
                    best_src = k
            if best_src and best_drop >= gain * 0.5:
                return best_src, round(gain, 6)
    return None, 0.0


def trace_wallet_funder(wallet, max_pages=2):
    """Find who sent wallet its earliest SOL on public Solana RPC (bounded & polite)."""
    if not wallet or not ST.valid_pubkey(wallet):
        return {"ok": False, "error": "invalid_wallet"}

    oldest_sig = None
    oldest_time = None
    before = None
    pages = 0
    truncated = False

    while pages < max_pages:
        params = [wallet, {"limit": 1000}]
        if before:
            params[1]["before"] = before
        sigs, err = ST.rpc2("getSignaturesForAddress", params, timeout=12, tries=2)
        if sigs is None:
            return {"ok": False, "error": err or "rpc_busy"}
        if not sigs:
            break
        oldest_sig = sigs[-1].get("signature")
        oldest_time = sigs[-1].get("blockTime")
        before = oldest_sig
        pages += 1
        if len(sigs) < 1000:
            break
        if pages >= max_pages:
            truncated = True

    if not oldest_sig:
        return {"ok": True, "funder": None, "sol": 0.0, "funded_at": None, "sig": None, "truncated": False}

    tx, err = ST.rpc2(
        "getTransaction",
        [oldest_sig, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}],
        timeout=12,
        tries=2,
    )
    if tx is None:
        return {"ok": False, "error": err or "rpc_busy", "sig": oldest_sig}

    funder, sol = _extract_sol_funder(tx, wallet)
    return {
        "ok": True,
        "funder": funder,
        "sol": sol,
        "funded_at": tx.get("blockTime") or oldest_time,
        "sig": oldest_sig,
        "truncated": truncated,
    }


def _lp_addresses_from_rc(rc):
    lps = set()
    for m in ((rc or {}).get("markets") or []):
        if not isinstance(m, dict):
            continue
        for k in ("pubkey", "marketAuthority"):
            if m.get(k):
                lps.add(m[k])
        lp = m.get("lp") or {}
        if isinstance(lp, dict):
            for k in ("base", "quote", "lpMint"):
                if lp.get(k):
                    lps.add(lp[k])
    for acc_k, acc_v in (((rc or {}).get("knownAccounts") or {})).items():
        if isinstance(acc_v, dict):
            t = str(acc_v.get("type") or "").upper()
            nm = str(acc_v.get("name") or "").lower()
            if t in ("AMM", "LP", "DEX", "POOL", "LOCKER") or any(w in nm for w in ("raydium", "meteora", "orca", "pump", "pool", "amm", "vault", "curve")):
                lps.add(acc_k)
    return lps


# ==============================================================================
# Wave 7B #1: Dev Funding Trace (/fund <CA>)
# ==============================================================================
def fund_info(mint):
    """Trace who funded a Solana token's creator and whether that same wallet funded top/early buyers."""
    try:   # full audit Jan 1 2027: pause switch while a safety fix is in progress
        import fullaudit_pause as _FAP
        if _FAP.paused("fund"):
            return {"ok": False, "mint": mint, "error": "paused"}
    except ImportError:
        pass
    def _fetch():
        rc = ST.rugcheck(mint)
        if not rc:
            return {"ok": False, "mint": mint, "error": "rugcheck_unavailable"}

        meta = rc.get("tokenMeta") or {}
        sym = ST.clean_label(meta.get("symbol") or rc.get("symbol") or "?", 20)
        creator = rc.get("creator") or ""
        lps = _lp_addresses_from_rc(rc)

        if not creator or not ST.valid_pubkey(creator):
            return {
                "ok": True,
                "mint": mint,
                "symbol": sym,
                "creator": None,
                "funder": None,
                "funder_sol": 0.0,
                "funded_at": None,
                "creator_sig": None,
                "checked_buyers": 0,
                "shared_funder_buyers": [],
                "creator_funded_buyers": [],
                "rpc_limited": False,
                "note": "Creator address not listed on RugCheck for this token.",
            }

        c_trace = trace_wallet_funder(creator, max_pages=2)
        if not c_trace.get("ok"):
            return {
                "ok": False,
                "mint": mint,
                "symbol": sym,
                "creator": creator,
                "error": c_trace.get("error") or "rpc_busy",
            }

        funder = c_trace.get("funder")
        # K2 review fix: a traced transfer that is missing or rounds to 0.000 SOL is not a real funding trail.
        if funder and round(float(c_trace.get("sol") or 0.0), 3) <= 0.0:
            funder = None
        candidates = []
        seen_owners = {creator}
        for h in (rc.get("topHolders") or []):
            if not isinstance(h, dict):
                continue
            owner = h.get("owner") or h.get("address") or ""
            addr = h.get("address") or ""
            if not owner or owner in seen_owners or owner in lps or addr in lps:
                continue
            if not ST.valid_pubkey(owner):
                continue
            seen_owners.add(owner)
            pct = ST.fnum(h.get("pct"), 0.0)
            candidates.append({"wallet": owner, "pct": pct})
            if len(candidates) >= 5:
                break

        shared_funder_buyers = []
        creator_funded_buyers = []
        checked = 0
        unresolved = 0
        rpc_limited = False

        for cand in candidates:
            b_trace = trace_wallet_funder(cand["wallet"], max_pages=1)
            if not b_trace.get("ok"):
                rpc_limited = True
                if "429" in str(b_trace.get("error") or ""):
                    break
                continue
            bf = b_trace.get("funder")
            if bf and bf == creator and b_trace.get("truncated"):   # FULLAUDIT_R6: still evidence of a link
                creator_funded_buyers.append({"wallet": cand["wallet"], "pct": cand["pct"],
                                              "sol": b_trace.get("sol") or 0.0, "funded_at": b_trace.get("funded_at")})
                unresolved += 1
                continue
            if not bf or b_trace.get("truncated"):   # FULLAUDIT_FUND: funder not resolved / trace cut short = NOT checked
                unresolved += 1
                continue
            checked += 1
            if bf and funder and bf == funder:
                shared_funder_buyers.append({
                    "wallet": cand["wallet"],
                    "pct": cand["pct"],
                    "sol": b_trace.get("sol") or 0.0,
                    "funded_at": b_trace.get("funded_at"),
                })
            elif bf and bf == creator:
                creator_funded_buyers.append({
                    "wallet": cand["wallet"],
                    "pct": cand["pct"],
                    "sol": b_trace.get("sol") or 0.0,
                    "funded_at": b_trace.get("funded_at"),
                })

        return {
            "ok": True,
            "mint": mint,
            "symbol": sym,
            "creator": creator,
            "funder": funder,
            "funder_sol": c_trace.get("sol") or 0.0,
            "funded_at": c_trace.get("funded_at"),
            "creator_sig": c_trace.get("sig"),
            "creator_truncated": bool(c_trace.get("truncated")),
            "checked_buyers": checked,
            "unresolved_buyers": unresolved,
            "candidate_buyers": len(candidates),
            "shared_funder_buyers": shared_funder_buyers,
            "creator_funded_buyers": creator_funded_buyers,
            "rpc_limited": rpc_limited,
        }

    return ST.cached(f"fund:{mint}", _fetch)


def format_fund_report(info):
    """Format plain-English + technical Dev Funding Trace report."""
    if not info or not info.get("ok"):
        err = (info or {}).get("error") or "unavailable"
        if err == "paused":
            return "💸 Dev Funding Trace is paused for a safety fix and will be back soon. 🛡️"
        if "429" in str(err) or "rpc" in str(err).lower():
            return "💸 Free public Solana RPC is busy right now — please retry /fund in ~30 seconds. 🛡️"
        return "💸 Couldn't load creator funding data for that contract right now. Please check the CA and try again. 🛡️"

    mint = info["mint"]
    sym = ST.clean_label(info.get("symbol") or "?", 20)
    creator = info.get("creator")
    funder = info.get("funder")
    fsol = info.get("funder_sol") or 0.0
    ftime = _fmt_ts(info.get("funded_at"))
    shared = info.get("shared_funder_buyers") or []
    cfunded = info.get("creator_funded_buyers") or []
    checked = int(info.get("checked_buyers") or 0)

    if not creator:
        lines = [
            f"💸 Dev Funding Trace · ${sym}",
            "",
            f"🔎 RugCheck didn't list a creator wallet for ${sym}, so we couldn't trace initial dev funding. 🛡️",
            f"💡 Try /scan {mint} or /map {mint} to inspect holders and contract settings.",
            "",
            f"🔎 Verify: solscan.io/token/{mint}",
            f"⚠️ Checked {ST.pt_time()}. {DISCLAIMER}",
        ]
        return ST.safe_reply("\n".join(lines), f"💸 Couldn't format funding trace safely. Verify: solscan.io/token/{mint}")

    if shared or cfunded:
        n_hit = len(shared) + len(cfunded)
        verdict = (
            f"🚩 Heads up! The same funding trail behind the creator ALSO funded {n_hit} of the {checked} top holder(s) we checked! "
            f"👀 When one wallet pays for both the dev and early buyers, it often means the same person or tight group controls multiple wallets. "
            f"💸 Be extra careful before buying."
        )
    elif funder and info.get("creator_truncated"):   # FULLAUDIT_FUND: not the creator's real first funding
        verdict = (
            f"🟡 Partial check: the creator wallet has more history than our free trace can reach, so the earliest "
            f"transfer we found ({fsol:.3f} SOL) may NOT be its real starting SOL. We can't say who funded the dev. "
            f"🔍 Check the creator on Solscan directly below. 🛡️"
        )
    elif funder and (checked < 3 or info.get("rpc_limited")
                     or checked < 0.6 * int(info.get("candidate_buyers") or checked)):   # FULLAUDIT_R6   # FULLAUDIT_FUND: too few holders resolved for a green
        verdict = (
            f"🟡 Partial check: we found who sent the creator its starting SOL ({fsol:.3f} SOL), but we could only "
            f"confirm the funder of {checked} of the {int(info.get('candidate_buyers') or checked)} top holder(s) "
            f"(very active wallets or busy public data). None of those matched, but that's not enough for a clean result. "
            f"🔍 Check the holders on Solscan. 🛡️"
        )
    elif funder and checked == 0:
        verdict = (
            f"🟡 Partial check: we found who sent the creator its starting SOL ({fsol:.3f} SOL), "
            f"but we couldn't check any top holders for the same funder (none listed yet, or data unavailable). "
            f"🔍 Check the creator on Solscan directly below. 🛡️"
        )
    elif funder:
        verdict = (
            f"🟢 Good news on the quick trace: we found who sent the creator its starting SOL ({fsol:.3f} SOL), "
            f"and NONE of the {checked} top holder(s) we checked were funded by that same wallet or the creator. "
            f"🛡️ Still check /bundle and /map to see the full holder picture!"
        )
    else:
        verdict = (
            f"🟡 We found the creator wallet, but couldn't pinpoint a single SOL funder in its earliest checked transaction "
            f"(older or very active wallet). 🔍 Check the creator on Solscan directly below. 🛡️"
        )

    lines = [
        f"💸 Dev Funding Trace · ${sym}",
        "",
        verdict,
        "",
        "── Technical Breakdown ──",
        f"• Token CA: {mint}",
        f"• Creator wallet: {creator}",
        f"• Initial SOL funder: {funder if funder else 'not resolved in earliest checked tx'}"
        + (f" ({fsol:.4f} SOL · {ftime})" if funder else ""),
        f"• Top non-LP holders traced: {checked}",
    ]
    if info.get("unresolved_buyers"):
        lines.append(f"• Holders whose funder couldn't be resolved (very active wallets): {int(info.get('unresolved_buyers') or 0)}")
    if info.get("creator_truncated"):
        lines.append("• Note: creator has >2,000 transactions; checked the oldest signature within our 2,000-tx free-RPC cap.")
    if shared:
        lines.append(f"• 🚩 Same funder as creator ({len(shared)}):")
        for b in shared:
            lines.append(f"   - {ST.short(b['wallet'], 6)} ({b['pct']:.2f}% supply · funded {b['sol']:.3f} SOL · {_fmt_ts(b.get('funded_at'))})")
    if cfunded:
        lines.append(f"• 🚩 Directly funded by creator ({len(cfunded)}):")
        for b in cfunded:
            lines.append(f"   - {ST.short(b['wallet'], 6)} ({b['pct']:.2f}% supply · funded {b['sol']:.3f} SOL · {_fmt_ts(b.get('funded_at'))})")
    if info.get("rpc_limited"):
        lines.append("• ℹ️ Public Solana RPC rate-limited part of the buyer trace; partial results shown.")

    lines += [
        "",
        "🔎 Verify on-chain:",
        f"• solscan.io/account/{creator}",
    ]
    if funder:
        lines.append(f"• solscan.io/account/{funder}")
    lines.append(f"⚠️ Checked {ST.pt_time()}. {DISCLAIMER}")
    return ST.safe_reply("\n".join(lines), f"💸 Couldn't format funding trace safely. Verify: solscan.io/token/{mint}")


def fund_reply(raw, resolver=None):
    raw = (raw or "").strip()
    if not raw:
        return "💸 Dev Funding Trace: add a Solana contract address.\nExample: /fund EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
    tok = raw.split()[0]
    if tok.upper().lstrip("$") == "CCAT":
        mint = ST.CA
    elif ST.SOL_MINT.match(tok):
        mint = tok
    elif resolver:
        mint = resolver(tok)
        if isinstance(mint, tuple):
            mint = mint[0]
    else:
        mint = None
    if not mint or not ST.valid_pubkey(mint):
        return "💸 Please pass a valid Solana token contract address. Example: /fund <CA>"
    return format_fund_report(fund_info(mint))


# ==============================================================================
# Wave 7B #4: Holder Cluster Map (/map <CA>)
# ==============================================================================
def map_info(mint):
    """Build normalized holder & insider-cluster graph from RugCheck for /map <CA>."""
    def _fetch():
        rc = ST.rugcheck(mint)
        if not rc:
            return {"ok": False, "mint": mint, "error": "rugcheck_unavailable"}

        meta = rc.get("tokenMeta") or {}
        sym = ST.clean_label(meta.get("symbol") or rc.get("symbol") or "?", 20)
        creator = rc.get("creator") or ""
        lps = _lp_addresses_from_rc(rc)

        networks = rc.get("insiderNetworks") or []
        wallet_to_cluster = {}
        cluster_pct_total = 0.0
        for cid, net in enumerate(networks):
            if not isinstance(net, dict):
                continue
            nodes = net.get("nodes") or net.get("accounts") or []
            if isinstance(nodes, list):
                for n in nodes:
                    addr = n.get("id") if isinstance(n, dict) else str(n)
                    if addr and addr not in wallet_to_cluster:
                        wallet_to_cluster[addr] = cid
            npct = ST.fnum(net.get("pct"), None)
            if npct is not None:
                cluster_pct_total += npct

        raw_holders = rc.get("topHolders") or []
        holders = []
        non_lp_pcts = []
        for h in raw_holders[:20]:
            if not isinstance(h, dict):
                continue
            owner = h.get("owner") or h.get("address") or ""
            addr = h.get("address") or owner
            pct = ST.fnum(h.get("pct"), 0.0)
            is_lp = (owner in lps) or (addr in lps)
            is_creator = bool(creator and (owner == creator or addr == creator))
            cid = wallet_to_cluster.get(owner)
            if cid is None:
                cid = wallet_to_cluster.get(addr)
            if cid is None and h.get("insider"):
                cid = len(networks)
            holders.append({
                "addr": owner or addr,
                "pct": round(pct, 2),
                "is_lp": is_lp,
                "is_creator": is_creator,
                "cluster_id": cid,
            })
            if not is_lp:
                non_lp_pcts.append(pct)

        edges = []
        by_cid = {}
        for idx, h in enumerate(holders[:14]):
            cid = h.get("cluster_id")
            if cid is not None and not h.get("is_lp"):
                by_cid.setdefault(cid, []).append(idx)
        for cid, idxs in by_cid.items():
            for i in range(len(idxs)):
                for j in range(i + 1, len(idxs)):
                    edges.append((idxs[i], idxs[j], cid))

        top10_pct = round(sum(non_lp_pcts[:10]), 1) if non_lp_pcts else 0.0
        biggest_pct = round(non_lp_pcts[0], 1) if non_lp_pcts else 0.0
        n_clusters = len(networks) if networks else len(by_cid)
        if cluster_pct_total <= 0 and by_cid:
            cluster_pct_total = round(sum(h["pct"] for h in holders if h.get("cluster_id") is not None and not h.get("is_lp")), 1)
        else:
            cluster_pct_total = round(cluster_pct_total, 1)

        if mint == ST.CA:
            verdict_level, verdict_label = "clean", "OFFICIAL $CCAT"
            plain = "Official Costco Cat ($CCAT) contract. Bubbles show live on-chain top holders and pool accounts from RugCheck."
        elif not non_lp_pcts:   # full code audit (Jan 1 2027): no holder list is "unknown", never green
            verdict_level, verdict_label = "warn", "HOLDER DATA MISSING"
            plain = ("RugCheck didn't return a holder list for this coin yet, so we can't tell how spread out it is. "
                     "Don't treat this as safe. Try again later.")
        elif n_clusters >= 2 or cluster_pct_total >= 15 or biggest_pct >= 25 or top10_pct >= 65:
            verdict_level, verdict_label = "danger", "CLUSTER / WHALE WARNING"
            plain = (
                f"Heavy concentration! Top-10 non-LP wallets hold {top10_pct:.1f}% "
                + (f"and RugCheck flagged {n_clusters} linked insider cluster(s) (~{cluster_pct_total:.1f}%). " if n_clusters else ". ")
                + "A few connected wallets could move the price hard."
            )
        elif n_clusters == 1 or top10_pct >= 35 or biggest_pct >= 12:
            verdict_level, verdict_label = "warn", "MODERATE CONCENTRATION"
            plain = (
                f"Top-10 non-LP wallets hold {top10_pct:.1f}% (biggest: {biggest_pct:.1f}%). "
                + (f"{n_clusters} linked cluster flagged. " if n_clusters else "No large insider clusters flagged, ")
                + "Worth watching whale wallets before sizing in."
            )
        else:
            verdict_level, verdict_label = "clean", "WELL-SPREAD HOLDERS"
            plain = f"Supply looks reasonably spread out: top-10 non-LP holders own {top10_pct:.1f}%, biggest single wallet is {biggest_pct:.1f}%, and 0 linked clusters flagged."

        return {
            "ok": True,
            "mint": mint,
            "symbol": sym,
            "creator": creator,
            "holders": holders[:14],
            "edges": edges,
            "top10_pct": top10_pct,
            "biggest_pct": biggest_pct,
            "cluster_count": n_clusters,
            "cluster_pct": cluster_pct_total,
            "verdict_level": verdict_level,
            "verdict_label": verdict_label,
            "plain_summary": plain,
        }

    return ST.cached(f"map:{mint}", _fetch)


def format_map_report(info):
    """Format short companion text for /map <CA>."""
    if not info or not info.get("ok"):
        return "🫧 Couldn't fetch holder cluster data from RugCheck right now. Please try again in a minute. 🛡️"
    mint = info["mint"]
    sym = ST.clean_label(info.get("symbol") or "?", 20)
    icon = "🟢" if info["verdict_level"] == "clean" else ("🔴" if info["verdict_level"] == "danger" else "🟡")
    lines = [
        f"🫧 Holder Cluster Map · ${sym} · {icon} {info['verdict_label']}",
        "",
        f"👀 {info['plain_summary']}",
        "",
        "── Technical Breakdown ──",
        f"• Top-10 non-LP holders: {info['top10_pct']:.1f}%",
        f"• Biggest non-LP wallet: {info['biggest_pct']:.1f}%",
        f"• Linked insider clusters: {info['cluster_count']}" + (f" (~{info['cluster_pct']:.1f}% supply)" if info["cluster_count"] else " detected"),
        f"• Verify: rugcheck.xyz/tokens/{mint}",
        f"⚠️ Checked {ST.pt_time()}. {DISCLAIMER}",
    ]
    return ST.safe_reply("\n".join(lines), f"🫧 Holder Cluster Map ready. Verify: rugcheck.xyz/tokens/{mint}")


def map_full(raw, resolver=None):
    """Return (text, info_or_None) so bot can render & attach the 1200x675 Holder Cluster Map PNG."""
    raw = (raw or "").strip()
    if not raw:
        return "🫧 Holder Cluster Map: add a Solana contract address.\nExample: /map EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH", None
    tok = raw.split()[0]
    if tok.upper().lstrip("$") == "CCAT":
        mint = ST.CA
    elif ST.SOL_MINT.match(tok):
        mint = tok
    elif resolver:
        mint = resolver(tok)
        if isinstance(mint, tuple):
            mint = mint[0]
    else:
        mint = None
    if not mint or not ST.valid_pubkey(mint):
        return "🫧 Please pass a valid Solana token contract address. Example: /map <CA>", None
    info = map_info(mint)
    txt = format_map_report(info)
    return txt, (info if (info and info.get("ok")) else None)


def map_reply(raw, resolver=None):
    return map_full(raw, resolver)[0]


# ==============================================================================
# Wave 7B #10: Address Poisoning Check (/poison <public Solana wallet>)
# ==============================================================================
def lookalike_match(a, b):
    """Return (is_lookalike, pre_len, suf_len) comparing two different Solana addresses."""
    if not a or not b or a == b:
        return False, 0, 0
    pre = 0
    for ca, cb in zip(a, b):
        if ca == cb:
            pre += 1
        else:
            break
    suf = 0
    for ca, cb in zip(reversed(a), reversed(b)):
        if ca == cb:
            suf += 1
        else:
            break
    hit = (pre >= 3 and suf >= 3) or (pre >= 4) or (suf >= 4)
    return hit, pre, suf


def _extract_tx_transfers(tx, wallet):
    """Extract list of {counterparty, direction, amount, asset, is_dust} from a jsonParsed Solana tx."""
    out = []
    if not isinstance(tx, dict):
        return out
    msg = ((tx.get("transaction") or {}).get("message")) or {}
    meta = tx.get("meta") or {}
    all_ixs = list(msg.get("instructions") or [])
    for inner in (meta.get("innerInstructions") or []):
        if isinstance(inner, dict):
            all_ixs.extend(inner.get("instructions") or [])

    # Review fix: SPL transfers name token accounts (ATAs), not wallet owners. Map each token
    # account -> owner from the transaction's pre/post token balances.
    keys = []
    for k in (msg.get("accountKeys") or []):
        keys.append(k.get("pubkey") if isinstance(k, dict) else k)
    for k in ((meta.get("loadedAddresses") or {}).get("writable") or []) + ((meta.get("loadedAddresses") or {}).get("readonly") or []):
        if k not in keys:
            keys.append(k)
    ata_owner, ata_dec = {}, {}
    for bal in (meta.get("preTokenBalances") or []) + (meta.get("postTokenBalances") or []):
        if not isinstance(bal, dict):
            continue
        idx = bal.get("accountIndex")
        if not isinstance(idx, int) or idx < 0 or idx >= len(keys):
            continue
        if bal.get("owner"):
            ata_owner[keys[idx]] = bal["owner"]
        dec = (bal.get("uiTokenAmount") or {}).get("decimals")
        if isinstance(dec, int):
            ata_dec[keys[idx]] = dec
            if bal.get("mint"):
                ata_dec.setdefault("mint:" + bal["mint"], dec)

    for ix in all_ixs:
        if not isinstance(ix, dict):
            continue
        parsed = ix.get("parsed")
        if not isinstance(parsed, dict):
            continue
        ptype = parsed.get("type")
        info = parsed.get("info") or {}
        if ptype == "transfer" and "lamports" in info:
            src = info.get("source")
            dst = info.get("destination")
            sol = float(info.get("lamports") or 0) / LAMPORTS
            if dst == wallet and src and src != wallet and src not in SYSTEM_PROGRAMS:
                out.append({"counterparty": src, "direction": "in", "amount": sol, "asset": "SOL", "is_dust": sol <= 0.0001})
            elif src == wallet and dst and dst != wallet and dst not in SYSTEM_PROGRAMS:
                out.append({"counterparty": dst, "direction": "out", "amount": sol, "asset": "SOL", "is_dust": sol <= 0.0001})
        elif ptype in ("transfer", "transferChecked"):
            src_acct = info.get("source")
            dst_acct = info.get("destination")
            tok_amt = info.get("tokenAmount") or {}
            amt = ST.fnum(tok_amt.get("uiAmount"), None)
            if amt is None:
                raw = ST.fnum(info.get("amount"), None)
                if raw is None:
                    raw = ST.fnum(tok_amt.get("amount"), None)
                dec = tok_amt.get("decimals")
                if not isinstance(dec, int):
                    dec = ata_dec.get(dst_acct, ata_dec.get(src_acct))
                if not isinstance(dec, int) and info.get("mint"):
                    dec = ata_dec.get("mint:" + info["mint"])
                if raw is None:
                    amt = 0.0
                elif isinstance(dec, int):
                    amt = raw / (10 ** dec)
                else:
                    amt = raw
            dst = ata_owner.get(dst_acct, dst_acct)
            src_owner = ata_owner.get(src_acct)
            authority = info.get("authority") or info.get("multisigAuthority")
            if dst == wallet:
                sender = authority or src_owner or src_acct
                if sender and sender != wallet and sender not in SYSTEM_PROGRAMS:
                    out.append({"counterparty": sender, "direction": "in", "amount": amt, "asset": "SPL", "is_dust": amt <= 0.01})
            else:
                sender_is_wallet = (authority == wallet) or (src_owner == wallet) or (src_acct == wallet)
                if sender_is_wallet and dst and dst != wallet and dst not in SYSTEM_PROGRAMS:
                    out.append({"counterparty": dst, "direction": "out", "amount": amt, "asset": "SPL", "is_dust": amt <= 0.01})
    return out


def poison_info(wallet):
    """Read-only scan of recent Solana wallet history for lookalike dust / address poisoning. Cached briefly;
    failed results (ok: False) are not cached (see ST.cached)."""
    if not wallet or not ST.valid_pubkey(wallet):
        return {"ok": False, "error": "invalid_wallet"}
    return ST.cached("poison:" + wallet, lambda: _poison_info_uncached(wallet))


def _poison_info_uncached(wallet):

    acc, err_acc = ST.rpc2("getAccountInfo", [wallet, {"encoding": "jsonParsed"}], timeout=10, tries=2)
    if isinstance(acc, dict) and isinstance(acc.get("value"), dict):
        v = acc["value"]
        ptype = ((v.get("data") or {}).get("parsed") or {}).get("type") if isinstance(v.get("data"), dict) else None
        if v.get("owner") in TOKEN_PROGRAMS and ptype == "mint":
            return {"ok": False, "error": "is_token_mint", "wallet": wallet}

    sigs, err = ST.rpc2("getSignaturesForAddress", [wallet, {"limit": 20}], timeout=12, tries=2)
    if sigs is None:
        return {"ok": False, "error": err or "rpc_busy", "wallet": wallet}

    real_counterparties = set()
    dust_events = []
    inspected = 0
    rpc_limited = False

    # Review fix: failed transactions move nothing, so skip them before taking the latest 12.
    good_sigs = [s for s in sigs if isinstance(s, dict) and s.get("err") is None]
    for s in good_sigs[:12]:
        sig = s.get("signature")
        if not sig:
            continue
        tx, terr = ST.rpc2(
            "getTransaction",
            [sig, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}],
            timeout=10,
            tries=2,
        )
        if tx is None:
            rpc_limited = True
            if "429" in str(terr or ""):
                break
            continue
        inspected += 1
        bt = tx.get("blockTime") or s.get("blockTime")
        for tr in _extract_tx_transfers(tx, wallet):
            cp = tr["counterparty"]
            if tr["direction"] == "in" and tr["is_dust"]:
                dust_events.append({
                    "sender": cp,
                    "amount": tr["amount"],
                    "asset": tr["asset"],
                    "sig": sig,
                    "blockTime": bt,
                })
            elif not tr["is_dust"]:
                real_counterparties.add(cp)

    targets = [(wallet, "your own wallet")] + [(cp, "a real recent counterparty") for cp in sorted(real_counterparties)]
    suspicious = []
    seen_pairs = set()
    for d in dust_events:
        sender = d["sender"]
        for tgt, tgt_role in targets:
            hit, pre, suf = lookalike_match(sender, tgt)
            if hit and (sender, tgt) not in seen_pairs:
                seen_pairs.add((sender, tgt))
                suspicious.append({
                    "sender": sender,
                    "mimics": tgt,
                    "mimics_role": tgt_role,
                    "pre_match": pre,
                    "suf_match": suf,
                    "amount": d["amount"],
                    "asset": d["asset"],
                    "sig": d["sig"],
                    "blockTime": d["blockTime"],
                })

    return {
        "ok": True,
        "wallet": wallet,
        "sigs_found": len(sigs),
        "txs_inspected": inspected,
        "real_counterparties": len(real_counterparties),
        "dust_count": len(dust_events),
        "suspicious": suspicious,
        "rpc_limited": rpc_limited,
    }


def format_poison_report(info):
    """Format plain-English + technical Address Poisoning Check report."""
    if not info or not info.get("ok"):
        err = (info or {}).get("error") or "unavailable"
        if err == "is_token_mint":
            return (
                "🧪 That looks like a token contract address, not a wallet!\n"
                "Try /scan <CA> for tokens, or paste a PUBLIC Solana wallet address for /poison <wallet>."
            )
        if err == "invalid_wallet":
            return (
                "🧪 Address Poisoning Check (/poison)\n"
                "Send a PUBLIC Solana wallet address: /poison <public wallet>\n"
                "🛡️ Read-only check — NEVER connect your wallet or share your seed phrase."
            )
        return "🧪 Free public Solana RPC is busy right now — please retry /poison in ~30 seconds. 🛡️"

    w = info["wallet"]
    sus = info.get("suspicious") or []
    dust_n = int(info.get("dust_count") or 0)
    insp = int(info.get("txs_inspected") or 0)

    if sus:
        plain = (
            f"🚩 DANGER: Found {len(sus)} lookalike address-poisoning attempt(s) in your recent history! "
            f"👀 Someone sent tiny dust from a fake address that copies the start/end characters of a real address you use, "
            f"hoping you'll accidentally copy-paste it from your transaction history! "
            f"🛡️ NEVER copy addresses from your wallet history — always use your saved address book."
        )
    elif dust_n > 0:
        plain = (
            f"🟡 No lookalike poisoning matches found across {insp} recent transaction(s), "
            f"though {dust_n} tiny inbound dust transfer(s) showed up. "
            f"🛡️ Ignore random dust transfers and never copy wallet addresses from transaction history!"
        )
    elif insp == 0:
        plain = (
            f"🟡 Couldn't read any recent transactions for {ST.short(w, 6)} "
            + ("(the public Solana RPC was busy)" if int(info.get('sigs_found') or 0) > 0 else "(no recent history found)")
            + ", so this is NOT a clean result. Please try again in a minute. "
            f"🛡️ Golden rule: never copy a send address from your transaction history!"
        )
    else:
        plain = (
            f"🟢 Clean! No lookalike address-poisoning dust found across {insp} recent transaction(s) for {ST.short(w, 6)}. "
            f"🛡️ Still, keep the golden rule: never copy a send address from your transaction history!"
        )

    lines = [
        f"🧪 Address Poisoning Check · {ST.short(w, 6)}",
        "",
        plain,
        "",
        "── Technical Breakdown ──",
        f"• Public wallet scanned (read-only): {w}",
        f"• Recent transactions inspected: {insp} (of {info.get('sigs_found', 0)} latest sigs)",
        f"• Tiny inbound dust transfers seen: {dust_n}",
        f"• Lookalike poisoning matches: {len(sus)}",
    ]
    if sus:
        lines.append("• 🚩 Suspicious lookalike senders:")
        for s in sus[:5]:
            amt_s = f"{s['amount']:.6f} {s['asset']}" if s["asset"] == "SOL" else f"{s['amount']} {s['asset']}"
            lines.append(
                f"   - Fake sender: {s['sender']}\n"
                f"     Mimics {s['mimics_role']} ({ST.short(s['mimics'], 6)}) · matches {s['pre_match']} start / {s['suf_match']} end chars · sent {amt_s}"
            )
    if info.get("rpc_limited"):
        lines.append("• ℹ️ Public Solana RPC rate-limited part of the history scan; partial results shown.")

    lines += [
        "",
        "🔒 Safety rule: read-only public address check ONLY — never connect your wallet or share your seed phrase. Always double-check ALL characters (not just the first/last 4) before sending.",
        f"🔎 Verify: solscan.io/account/{w}",
        f"⚠️ Checked {ST.pt_time()}. {DISCLAIMER}",
    ]
    return ST.safe_reply("\n".join(lines), f"🧪 Couldn't format poisoning check safely. Verify: solscan.io/account/{w}")


def poison_reply(raw):
    raw = (raw or "").strip()
    if not raw:
        return (
            "🧪 Address Poisoning Check (/poison)\n"
            "Paste a PUBLIC Solana wallet address to scan recent history for lookalike dust traps.\n"
            "Example: /poison <public Solana wallet>\n"
            "🛡️ Read-only — NEVER connect your wallet or share your seed phrase."
        )
    tok = raw.split()[0]
    return format_poison_report(poison_info(tok))
