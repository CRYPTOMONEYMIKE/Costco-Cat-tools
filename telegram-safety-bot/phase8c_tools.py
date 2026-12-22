#!/usr/bin/env python3
"""Costco Cat ($CCAT) Phase 8 Wave 8C Tools:
  1. /walletstory <public wallet>    — Solana Wallet Wrapped / Story (+ 1200x675 PNG card payload)
  2. /tx <signature or Solscan URL>  — Plain-English Solana Transaction Decoder
  3. /pegs                           — Stablecoin De-Peg & Peg Health Monitor (DefiLlama)
  4. /funding [symbol]               — Perp Funding Rate & Overcrowded-Trade Radar (Hyperliquid)
  5. /fees [CA]                      — Live Solana Priority Fees & ETH Gas Check
  6. /sandwich <wallet or signature> — Solana MEV / Sandwich Attack Detector

Free public APIs only; read-only; never asks for private keys or wallet connects.
All timestamps use America/Los_Angeles. Zero banned words in member-facing text.
"""
import datetime as dt
import os
import re
import statistics
import time
from zoneinfo import ZoneInfo

import requests

import safety_tools as ST

PT_TZ = ZoneInfo("America/Los_Angeles")
CCAT_MINT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
NFA_LINE = "Not financial advice. DYOR. Not affiliated with Costco."
_UA = {"User-Agent": "CostcoCatSafetyBot/1.0 (+https://costcocat.com)"}
_BANNED_RE = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")

_SIG_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{64,100}$")
_TX_URL_RE = re.compile(r"(?:solscan\.io|solana\.fm|explorer\.solana\.com)/tx/([1-9A-HJ-NP-Za-km-z]{64,100})", re.I)

DEX_PROGRAMS = {
    "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4": "Jupiter v6",
    "JUP4Fb2cqiRUcaTHdrPC8h2gNsA2ETXiPDD33WcGuJB": "Jupiter v4",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8": "Raydium AMM",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK": "Raydium CLMM",
    "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P": "Pump.fun",
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA": "PumpSwap",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc": "Orca Whirlpool",
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo": "Meteora DLMM",
}

JITO_TIP_ACCOUNTS = {
    "96gYZGLnJYVFmbjzopPSU6QiEV5fGqZNyN9nmNhvrZU5",
    "HFqU5x63VTqvQss8hp11i4wVV8bD44PvwucfZ2bU7gRe",
    "Cw8CFyM9FkoMi7K7Crf6HNQqf4uEMzpKw6QNghXLvLkY",
    "ADaUMid9yfUytqMBgopwjb2DTLSokTSzL1zt6iGPaS49",
    "DfXygSm4jCyNCybVYYK6DwvWqjKee8pbDmJGcLWNDXjh",
    "ADuUkR4vqLUMWXxW9gh6D6L8pMSawimctcNZ5pGwDcEt",
    "DttWaMuVvTiduZRnguLF7jNxTgiMBZ1hyAumKUiL2KRL",
    "3AVi9Tg9Uo68tJfuvoKvqKNWKkC5wPdSSdeBnizKZ6jT",
}

CORE_STABLES = ("USDT", "USDC", "DAI", "USDS", "PYUSD", "FDUSD", "USDe", "USD1")
ETH_RPCS = (
    "https://ethereum-rpc.publicnode.com",
    "https://eth.llamarpc.com",
    "https://cloudflare-eth.com",
)


def _pt_now_str(ts=None):
    d = dt.datetime.fromtimestamp(ts if ts is not None else time.time(), tz=PT_TZ)
    return d.strftime("%b %-d, %Y · %-I:%M %p PT")


def _pt_date_str(ts):
    if ts is None:
        return "unknown"
    d = dt.datetime.fromtimestamp(ts, tz=PT_TZ)
    return d.strftime("%b %-d, %Y")


def _clean(text, fallback=""):
    s = str(text or fallback)
    s = _BANNED_RE.sub("high-risk", s)
    return re.sub(r"\s+", " ", s).strip()


def _short(a, n=4):
    a = str(a or "")
    return f"{a[:n]}…{a[-n:]}" if len(a) > 2 * n + 3 else a


def _fmt_usd(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "n/a"
    if v >= 1_000_000_000:
        return "$" + f"{v / 1_000_000_000:.2f}B"
    if v >= 1_000_000:
        return "$" + f"{v / 1_000_000:.2f}M"
    if v >= 1_000:
        return "$" + f"{v / 1_000:.1f}K"
    return "$" + f"{v:,.2f}"


def _extract_sig(raw):
    s = (raw or "").strip()
    if not s:
        return None
    m = _TX_URL_RE.search(s)
    if m:
        return m.group(1)
    tok = s.split()[0].strip()
    if _SIG_RE.match(tok):
        return tok
    return None


def _account_keys_list(tx):
    msg = ((tx.get("transaction") or {}).get("message") or {})
    keys = msg.get("accountKeys") or []
    out = []
    for k in keys:
        out.append(k.get("pubkey") if isinstance(k, dict) else str(k))
    return out


# ==============================================================================
# 1. /walletstory <public wallet> — Solana Wallet Wrapped / Story
# ==============================================================================

def _walletstory_info_uncached(wallet):
    t0 = time.time()
    deadline = t0 + 10.5
    sources_ok = 0

    f_bal = ST._pool2.submit(ST.rpc2, "getBalance", [wallet], 6, deadline, 2)
    f_sigs = ST._pool2.submit(ST.rpc2, "getSignaturesForAddress", [wallet, {"limit": 120}], 7, deadline, 2)
    f_tok1 = ST._pool2.submit(
        ST.rpc2, "getTokenAccountsByOwner",
        [wallet, {"programId": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"}, {"encoding": "jsonParsed"}],
        7, deadline, 2,
    )
    f_tok2 = ST._pool2.submit(
        ST.rpc2, "getTokenAccountsByOwner",
        [wallet, {"programId": "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"}, {"encoding": "jsonParsed"}],
        7, deadline, 2,
    )

    bal_res, _ = f_bal.result()
    sigs_res, _ = f_sigs.result()
    tok1_res, _ = f_tok1.result()
    tok2_res, _ = f_tok2.result()

    sol_bal = None
    if isinstance(bal_res, dict) and bal_res.get("value") is not None:
        sol_bal = float(bal_res["value"]) / 1e9
        sources_ok += 1

    sigs = sigs_res if isinstance(sigs_res, list) else []
    if sigs_res is not None:
        sources_ok += 1

    held_tokens = 0
    empty_accounts = 0
    if isinstance(tok1_res, dict) or isinstance(tok2_res, dict):
        sources_ok += 1
        for tr in (tok1_res, tok2_res):
            for acc in (tr or {}).get("value") or []:
                try:
                    amt = float(acc["account"]["data"]["parsed"]["info"]["tokenAmount"]["uiAmount"] or 0)
                    if amt > 0:
                        held_tokens += 1
                    else:
                        empty_accounts += 1
                except Exception:
                    pass

    if sources_ok == 0:
        return {
            "ok": False,
            "wallet": wallet,
            "error": "Couldn't reach Solana RPC right now to read this wallet. Please try again in a minute.",
            "checked_at": _pt_now_str(),
        }

    times = [int(s["blockTime"]) for s in sigs if s.get("blockTime")]
    failed_txs = sum(1 for s in sigs if s.get("err") is not None)
    active_days = len({dt.datetime.fromtimestamp(ts, tz=PT_TZ).date() for ts in times}) if times else 0
    oldest_ts = min(times) if times else None
    newest_ts = max(times) if times else None
    span_days = max(1, int((newest_ts - oldest_ts) / 86400) + 1) if (oldest_ts and newest_ts) else 0

    sample_sigs = [s["signature"] for s in sigs if s.get("err") is None and s.get("signature")][:12]
    tx_futs = []
    for sig in sample_sigs:
        if time.time() >= deadline - 1.2:
            break
        tx_futs.append(ST._pool2.submit(
            ST.rpc2, "getTransaction",
            [sig, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 1}],
            5, deadline - 0.5, 1,
        ))

    swaps_sampled = 0
    unique_mints = set()
    dex_used = set()
    sampled_ok = 0
    for fut in tx_futs:
        try:
            tx, _ = fut.result(timeout=5)
        except Exception:
            continue
        if not isinstance(tx, dict):
            continue
        sampled_ok += 1
        akeys = _account_keys_list(tx)
        for k in akeys:
            if k in DEX_PROGRAMS:
                dex_used.add(DEX_PROGRAMS[k])
        if any(k in DEX_PROGRAMS for k in akeys):
            swaps_sampled += 1
        meta = tx.get("meta") or {}
        for tb in (meta.get("postTokenBalances") or []):
            if tb.get("owner") == wallet and tb.get("mint"):
                unique_mints.add(tb["mint"])

    tx_count = len(sigs)
    if tx_count == 0:
        archetype = "FRESH / QUIET WALLET"
        arch_color = "cyan"
        plain = "This public wallet has no recent Solana transactions yet — it looks brand new or unused."
    elif swaps_sampled >= 8 and len(unique_mints) >= 5 and span_days <= 7:
        archetype = "FAST FLIPPER"
        arch_color = "amber"
        plain = (
            f"Very fast recent turnover: {tx_count} recent transactions across {span_days} day(s) with "
            f"{swaps_sampled}/{sampled_ok} sampled txs hitting DEXs across {len(unique_mints)} tokens."
        )
    elif swaps_sampled >= 4:
        archetype = "ACTIVE TRADER"
        arch_color = "gold"
        plain = (
            f"Active Solana trader: {tx_count} recent transactions across {active_days} active day(s), "
            f"holding {held_tokens} token(s) and trading on {', '.join(sorted(dex_used)[:2]) or 'Solana DEXs'}."
        )
    elif held_tokens >= 3 and swaps_sampled <= 3:
        archetype = "PATIENT HOLDER"
        arch_color = "green"
        plain = (
            f"Calm holder profile: holding {held_tokens} token(s) with {tx_count} recent transactions "
            f"spread over {span_days or 1} day(s) and light recent swap churn."
        )
    else:
        archetype = "CASUAL EXPLORER"
        arch_color = "cyan"
        plain = (
            f"Light recent activity: {tx_count} recent transaction(s) across {active_days} day(s) "
            f"with {held_tokens} token(s) currently held."
        )

    return {
        "ok": True,
        "wallet": wallet,
        "sol_balance": round(sol_bal, 4) if sol_bal is not None else None,
        "held_tokens": held_tokens,
        "empty_accounts": empty_accounts,
        "recent_tx_count": tx_count,
        "failed_tx_count": failed_txs,
        "active_days": active_days,
        "span_days": span_days,
        "oldest_ts": oldest_ts,
        "newest_ts": newest_ts,
        "sampled_txs": sampled_ok,
        "swaps_sampled": swaps_sampled,
        "unique_mints_sampled": len(unique_mints),
        "dex_used": sorted(dex_used),
        "archetype": archetype,
        "arch_color": arch_color,
        "plain": plain,
        "checked_at": _pt_now_str(),
    }


def walletstory_info(wallet):
    return ST.cached(f"walletstory:{wallet}", lambda: _walletstory_info_uncached(wallet))


def format_walletstory_report(info):
    if not info or not info.get("ok"):
        err = _clean((info or {}).get("error") or "Couldn't build Wallet Story right now.")
        return f"🟡 Wallet Story unavailable\n{err}\n\n{NFA_LINE}"

    sol_s = f"{info['sol_balance']:.4f} SOL" if info.get("sol_balance") is not None else "n/a"
    lines = [
        f"📖 Solana Wallet Story · {_short(info['wallet'], 5)}",
        f"🏷️ Profile: {info['archetype']}",
        "",
        f"Plain English: {info['plain']}",
        "",
        "── Technical Details (Recent Activity Window) ──",
        f"• Balance: {sol_s} · Held Tokens: {info['held_tokens']} · Empty Token Accounts: {info['empty_accounts']}",
        f"• Recent Txs Inspected: {info['recent_tx_count']} ({info['failed_tx_count']} failed) across {info['active_days']} active day(s)",
    ]
    if info.get("oldest_ts"):
        lines.append(f"• Recent Window: {_pt_date_str(info['oldest_ts'])} -> {_pt_date_str(info['newest_ts'])} ({info['span_days']}d span)")
    if info.get("sampled_txs"):
        lines.append(
            f"• Deep Tx Sample: {info['swaps_sampled']}/{info['sampled_txs']} DEX swaps · "
            f"{info['unique_mints_sampled']} unique mint(s)"
            + (f" · Venues: {', '.join(info['dex_used'][:3])}" if info.get("dex_used") else "")
        )
    lines.append(f"• Public Wallet: {info['wallet']}")
    lines.append(f"• Checked: {info['checked_at']}")
    lines.append("")
    lines.append("Read-only public wallet check. Never share your seed phrase. " + NFA_LINE)
    return "\n".join(lines)[:4000]


def walletstory_full(raw):
    a = (raw or "").strip()
    if len(a.split()) >= 11:
        return (
            "🛑 NEVER paste a seed phrase or private key! Only paste a public Solana wallet address.\n"
            "Usage: /walletstory <public wallet>",
            None,
        )
    if not a:
        return (
            "📖 Wallet Story (Wallet Wrapped): see any public Solana wallet's trading style & recent history.\n"
            "Usage: /walletstory <public Solana wallet>\n"
            "Only ever paste a PUBLIC address, never your seed phrase.\n\n" + NFA_LINE
        ), None
    tok = a.split()[0].strip()
    if not ST.valid_pubkey(tok):
        return "❌ That doesn't look like a valid Solana public wallet address.\nUsage: /walletstory <public wallet>", None
    info = walletstory_info(tok)
    txt = format_walletstory_report(info)
    return txt, (info if info and info.get("ok") else None)


def walletstory_reply(raw):
    txt, _ = walletstory_full(raw)
    return txt


# ==============================================================================
# 2. /tx <signature or Solscan URL> — Plain-English Solana Transaction Decoder
# ==============================================================================

def _tx_info_uncached(sig):
    tx, err = ST.rpc2(
        "getTransaction",
        [sig, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 1}],
        timeout=9,
        deadline=time.time() + 10,
        tries=2,
    )
    if not isinstance(tx, dict):
        return {
            "ok": False,
            "sig": sig,
            "error": f"Couldn't find or load transaction {_short(sig, 6)} on Solana RPC right now.",
            "checked_at": _pt_now_str(),
        }

    meta = tx.get("meta") or {}
    succeeded = meta.get("err") is None
    fee_sol = float(meta.get("fee") or 0) / 1e9
    slot = tx.get("slot")
    block_time = tx.get("blockTime")

    akeys = _account_keys_list(tx)
    pre_sol = meta.get("preBalances") or []
    post_sol = meta.get("postBalances") or []
    sol_moves = []
    for i in range(min(len(akeys), len(pre_sol), len(post_sol))):
        diff = (post_sol[i] - pre_sol[i]) / 1e9
        if abs(diff) >= 0.0001:
            sol_moves.append((akeys[i], round(diff, 6)))
    sol_moves.sort(key=lambda x: abs(x[1]), reverse=True)

    def _tb_map(arr):
        m = {}
        for x in arr or []:
            k = (x.get("owner") or "", x.get("mint") or "")
            try:
                v = float((x.get("uiTokenAmount") or {}).get("uiAmount") or 0)
            except (TypeError, ValueError):
                v = 0.0
            m[k] = m.get(k, 0.0) + v
        return m

    pre_tb = _tb_map(meta.get("preTokenBalances"))
    post_tb = _tb_map(meta.get("postTokenBalances"))
    tok_moves = []
    for k in set(pre_tb) | set(post_tb):
        diff = post_tb.get(k, 0.0) - pre_tb.get(k, 0.0)
        if abs(diff) > 1e-9:
            tok_moves.append({"owner": k[0], "mint": k[1], "delta": diff})
    tok_moves.sort(key=lambda x: abs(x["delta"]), reverse=True)

    ixs = ((tx.get("transaction") or {}).get("message") or {}).get("instructions") or []
    inner = []
    for grp in (meta.get("innerInstructions") or []):
        inner.extend(grp.get("instructions") or [])

    approvals = []
    auth_changes = []
    closures = 0
    dex_names = sorted({DEX_PROGRAMS[k] for k in akeys if k in DEX_PROGRAMS})
    jito_tip = any(k in JITO_TIP_ACCOUNTS for k in akeys)

    for ix in ixs + inner:
        if not isinstance(ix, dict):
            continue
        parsed = ix.get("parsed")
        if isinstance(parsed, dict):
            itype = str(parsed.get("type") or "").lower()
            pinfo = parsed.get("info") if isinstance(parsed.get("info"), dict) else {}
            if itype in ("approve", "approvechecked"):
                approvals.append(pinfo.get("delegate") or "unknown")
            elif itype == "setauthority":
                auth_changes.append(str(pinfo.get("authorityType") or "authority"))
            elif itype == "closeaccount":
                closures += 1

    warnings = []
    if approvals:
        warnings.append(f"Granted token spending approval to {len(approvals)} delegate(s) — double-check you meant to allow that.")
    if auth_changes:
        warnings.append(f"Changed account/token authority ({', '.join(auth_changes[:2])}).")

    if not succeeded:
        verdict = "FAILED TRANSACTION"
        plain = f"This transaction FAILED on-chain (nothing moved, though you still paid {fee_sol:.6f} SOL in network fee)."
    elif warnings:
        verdict = "SENSITIVE ACTION"
        plain = " ".join(warnings)
    elif dex_names:
        verdict = "DEX SWAP"
        plain = f"This was a token swap using {', '.join(dex_names[:2])} that succeeded on-chain (fee: {fee_sol:.6f} SOL)."
    elif tok_moves:
        verdict = "TOKEN TRANSFER"
        plain = f"This transaction moved SPL tokens across {len(tok_moves)} balance change(s) and succeeded."
    elif closures:
        verdict = "ACCOUNT CLOSURE"
        plain = f"This transaction closed {closures} empty token account(s) to reclaim locked SOL rent."
    else:
        verdict = "SOL TRANSFER / CALL"
        plain = f"This transaction succeeded on Solana with {len(sol_moves)} SOL balance change(s) (fee: {fee_sol:.6f} SOL)."

    return {
        "ok": True,
        "sig": sig,
        "succeeded": succeeded,
        "err_detail": str(meta.get("err"))[:120] if meta.get("err") is not None else None,
        "slot": slot,
        "block_time": block_time,
        "fee_sol": fee_sol,
        "dex_names": dex_names,
        "jito_tip": jito_tip,
        "sol_moves": sol_moves[:5],
        "tok_moves": tok_moves[:5],
        "approvals": approvals,
        "auth_changes": auth_changes,
        "closures": closures,
        "warnings": warnings,
        "verdict": verdict,
        "plain": plain,
        "checked_at": _pt_now_str(),
    }


def tx_info(sig):
    return ST.cached(f"tx:{sig}", lambda: _tx_info_uncached(sig))


def format_tx_report(info):
    if not info or not info.get("ok"):
        err = _clean((info or {}).get("error") or "Couldn't decode that transaction right now.")
        return f"🟡 Transaction Decoder unavailable\n{err}\n\n{NFA_LINE}"

    badge = "🔴" if (not info["succeeded"] or info["warnings"]) else "🟢"
    lines = [
        f"🔎 Solana Transaction Decoder · {_short(info['sig'], 6)}",
        f"{badge} Type: {info['verdict']}",
        "",
        f"Plain English: {info['plain']}",
        "",
        "── Technical Details ──",
        f"• Status: {'Success' if info['succeeded'] else 'Failed'} · Fee: {info['fee_sol']:.6f} SOL · Slot: {info.get('slot') or 'n/a'}",
    ]
    if info.get("block_time"):
        lines.append(f"• Time: {_pt_now_str(info['block_time'])}")
    if info.get("dex_names"):
        lines.append(f"• Programs / DEXs: {', '.join(info['dex_names'])}")
    if info.get("jito_tip"):
        lines.append("• Jito Bundle Tip: Yes (priority bundle tip account included)")
    if info.get("sol_moves"):
        mv_s = ", ".join(f"{_short(w, 4)} ({d:+.4f} SOL)" for w, d in info["sol_moves"][:3])
        lines.append(f"• Top SOL Moves: {mv_s}")
    if info.get("tok_moves"):
        tm_s = ", ".join(f"{_short(m['mint'], 4)} ({m['delta']:+.4g})" for m in info["tok_moves"][:3])
        lines.append(f"• Token Moves: {tm_s}")
    if info.get("closures"):
        lines.append(f"• Accounts Closed: {info['closures']}")
    if info.get("err_detail"):
        lines.append(f"• Error Info: {_clean(info['err_detail'])}")
    lines.append(f"• Checked: {info['checked_at']}")
    lines.append("")
    lines.append(NFA_LINE)
    return "\n".join(lines)[:4000]


def tx_reply(raw):
    sig = _extract_sig(raw)
    if not sig:
        return (
            "🔎 Transaction Decoder: paste any Solana tx signature or Solscan link to see what happened in plain English.\n"
            "Usage: /tx <signature or Solscan URL>\n\n" + NFA_LINE
        )
    return format_tx_report(tx_info(sig))


# ==============================================================================
# 3. /pegs — Stablecoin De-Peg & Peg Health Monitor
# ==============================================================================

def _pegs_info_uncached():
    try:
        r = requests.get("https://stablecoins.llama.fi/stablecoins?includePrices=true", timeout=10, headers=_UA)
        if r.status_code != 200:
            return {"ok": False, "error": f"DefiLlama stablecoins API returned HTTP {r.status_code}.", "checked_at": _pt_now_str()}
        assets = (r.json() or {}).get("peggedAssets") or []
    except Exception:
        return {"ok": False, "error": "Couldn't reach DefiLlama stablecoins API right now.", "checked_at": _pt_now_str()}

    by_sym = {}
    alerts = []
    for a in assets:
        sym = str(a.get("symbol") or "").strip()
        px = a.get("price")
        if px is None:
            continue
        try:
            px_f = float(px)
        except (TypeError, ValueError):
            continue
        circ = float(((a.get("circulating") or {}).get("peggedUSD")) or 0)
        entry = {
            "symbol": sym,
            "name": _clean(a.get("name") or sym),
            "price": px_f,
            "dev_pct": round((px_f - 1.0) * 100.0, 3),
            "abs_dev": abs(px_f - 1.0) * 100.0,
            "circ_usd": circ,
        }
        if sym in CORE_STABLES and (sym not in by_sym or circ > by_sym[sym]["circ_usd"]):
            by_sym[sym] = entry
        if str(a.get("pegType") or "") == "peggedUSD" and circ >= 100_000_000 and entry["abs_dev"] >= 1.0:
            alerts.append(entry)

    core_rows = [by_sym[s] for s in CORE_STABLES if s in by_sym]
    if not core_rows:
        return {"ok": False, "error": "No priced USD stablecoins returned right now.", "checked_at": _pt_now_str()}

    max_dev = max(x["abs_dev"] for x in core_rows)
    if max_dev >= 1.5 or any(x["abs_dev"] >= 2.0 for x in alerts):
        level, label = "depeg", "DE-PEG WARNING"
        worst = max(core_rows + alerts, key=lambda x: x["abs_dev"])
        plain = f"Heads up: {worst['symbol']} is trading at $" + f"{worst['price']:.4f} ({worst['dev_pct']:+.2f}% off $1.00). Watch liquidity before swapping."
    elif max_dev >= 0.5 or alerts:
        level, label = "wobble", "SLIGHT WOBBLE"
        worst = max(core_rows, key=lambda x: x["abs_dev"])
        plain = f"Most major dollar stablecoins are near $1.00, with a small wobble on {worst['symbol']} ($" + f"{worst['price']:.4f})."
    else:
        level, label = "healthy", "ALL MAJOR PEGS HEALTHY"
        plain = f"All {len(core_rows)} major dollar stablecoins checked (USDT, USDC, DAI, PYUSD, etc.) are holding right around $1.00."

    return {
        "ok": True,
        "level": level,
        "label": label,
        "plain": plain,
        "core": core_rows,
        "alerts": sorted(alerts, key=lambda x: x["abs_dev"], reverse=True)[:5],
        "checked_at": _pt_now_str(),
    }


def pegs_info():
    return ST.cached("p8c:pegs", _pegs_info_uncached)


def format_pegs_report(info):
    if not info or not info.get("ok"):
        err = _clean((info or {}).get("error") or "Couldn't check stablecoin pegs right now.")
        return f"🟡 Stablecoin Peg Monitor unavailable\n{err}\n\n{NFA_LINE}"

    badge = {"healthy": "🟢", "wobble": "🟡", "depeg": "🔴"}.get(info["level"], "🟡")
    lines = [
        "💵 Stablecoin Peg Health Monitor",
        f"{badge} Status: {info['label']}",
        "",
        f"Plain English: {info['plain']}",
        "",
        "── Technical Details (DefiLlama Live Prices) ──",
    ]
    for c in info["core"]:
        dot = "🟢" if c["abs_dev"] < 0.5 else ("🟡" if c["abs_dev"] < 1.5 else "🔴")
        lines.append(f"• {dot} {c['symbol']}: $" + f"{c['price']:.4f} ({c['dev_pct']:+.2f}%) · Supply {_fmt_usd(c['circ_usd'])}")
    if info.get("alerts"):
        lines.append("• Other $100M+ USD stables >=1% off peg:")
        for a in info["alerts"][:3]:
            lines.append(f"  - 🔴 {a['symbol']}: $" + f"{a['price']:.4f} ({a['dev_pct']:+.2f}%)")
    lines.append(f"• Checked: {info['checked_at']}")
    lines.append("")
    lines.append(NFA_LINE)
    return "\n".join(lines)[:4000]


def pegs_reply():
    return format_pegs_report(pegs_info())


# ==============================================================================
# 4. /funding [symbol] — Perp Funding Rate & Overcrowded-Trade Radar
# ==============================================================================

def _funding_info_uncached():
    try:
        r = requests.post("https://api.hyperliquid.xyz/info", json={"type": "metaAndAssetCtxs"}, timeout=10, headers=_UA)
        if r.status_code != 200:
            return {"ok": False, "error": f"Hyperliquid API returned HTTP {r.status_code}.", "checked_at": _pt_now_str()}
        js = r.json()
        if not isinstance(js, list) or len(js) < 2:
            return {"ok": False, "error": "Unexpected Hyperliquid response shape.", "checked_at": _pt_now_str()}
        universe = (js[0] or {}).get("universe") or []
        ctxs = js[1] or []
    except Exception:
        return {"ok": False, "error": "Couldn't reach Hyperliquid public API right now.", "checked_at": _pt_now_str()}

    markets = []
    for u, c in zip(universe, ctxs):
        sym = str(u.get("name") or "").strip().upper()
        if not sym:
            continue
        try:
            hr = float(c.get("funding") or 0)
            mark = float(c.get("markPx") or 0)
            oi_coins = float(c.get("openInterest") or 0)
            oi_usd = oi_coins * mark
            vol_24h = float(c.get("dayNtlVlm") or 0)
        except (TypeError, ValueError):
            continue
        markets.append({
            "symbol": sym,
            "funding_1h_pct": hr * 100.0,
            "funding_8h_pct": hr * 8.0 * 100.0,
            "apr_pct": hr * 24.0 * 365.0 * 100.0,
            "mark_px": mark,
            "oi_usd": oi_usd,
            "vol_24h": vol_24h,
        })

    if not markets:
        return {"ok": False, "error": "No perpetual markets returned right now.", "checked_at": _pt_now_str()}

    return {"ok": True, "markets": markets, "checked_at": _pt_now_str()}


def funding_info():
    return ST.cached("p8c:funding", _funding_info_uncached)


def format_funding_report(info, symbol_query=None):
    if not info or not info.get("ok"):
        err = _clean((info or {}).get("error") or "Couldn't check funding rates right now.")
        return f"🟡 Perp Funding Radar unavailable\n{err}\n\n{NFA_LINE}"

    markets = info["markets"]
    q = (symbol_query or "").strip().upper().lstrip("$")

    if q:
        hit = next((m for m in markets if m["symbol"] == q), None)
        if not hit:
            return f"🟡 Couldn't find perpetual market {_clean(q)} on Hyperliquid.\nTry: /funding BTC, /funding SOL, or /funding\n\n{NFA_LINE}"
        apr = hit["apr_pct"]
        if apr >= 35:
            badge, plain = "🔴", f"Longs are heavily crowded on {q} (paying ~{apr:+.1f}%/yr to shorts). Crowded longs can get squeezed fast on a dip."
        elif apr <= -20:
            badge, plain = "🟡", f"Shorts are crowded on {q} (paying ~{abs(apr):.1f}%/yr to longs). Crowded shorts can spark sharp short-squeezes."
        else:
            badge, plain = "🟢", f"Funding on {q} looks fairly balanced right now ({apr:+.1f}%/yr annualized) — neither side is overly crowded."
        lines = [
            f"⚡ Perp Funding Radar · {q} (Hyperliquid)",
            f"{badge} Rate: {hit['funding_8h_pct']:+.4f}% per 8h  ({apr:+.1f}% APR)",
            "",
            f"Plain English: {plain}",
            "",
            "── Technical Details ──",
            f"• 1h Funding: {hit['funding_1h_pct']:+.5f}% · 8h Equiv: {hit['funding_8h_pct']:+.4f}% · APR: {apr:+.1f}%",
            f"• Mark Price: {_fmt_usd(hit['mark_px'])} · Open Interest: {_fmt_usd(hit['oi_usd'])} · 24h Vol: {_fmt_usd(hit['vol_24h'])}",
            f"• Checked: {info['checked_at']}",
            "",
            NFA_LINE,
        ]
        return "\n".join(lines)[:4000]

    by_sym = {m["symbol"]: m for m in markets}
    majors = [by_sym[s] for s in ("BTC", "ETH", "SOL") if s in by_sym]
    liquid = [m for m in markets if m["oi_usd"] >= 5_000_000] or markets
    top_long = sorted(liquid, key=lambda x: x["apr_pct"], reverse=True)[:3]
    top_short = sorted(liquid, key=lambda x: x["apr_pct"])[:3]

    max_apr = top_long[0]["apr_pct"] if top_long else 0
    min_apr = top_short[0]["apr_pct"] if top_short else 0
    if max_apr >= 50 or min_apr <= -40:
        badge = "🟡"
        plain = "Some altcoin perp markets have crowded funding right now — positive means longs pay shorts, negative means shorts pay longs."
    else:
        badge = "🟢"
        plain = "Major perp funding rates look calm right now — no extreme leverage crowding across BTC, ETH, and SOL."

    lines = [
        "⚡ Perp Funding & Crowded-Trade Radar (Hyperliquid)",
        f"{badge} Overview: {len(markets)} live markets scanned",
        "",
        f"Plain English: {plain}",
        "",
        "── Majors (8h equiv / APR) ──",
    ]
    for m in majors:
        lines.append(f"• {m['symbol']}: {m['funding_8h_pct']:+.4f}% / 8h ({m['apr_pct']:+.1f}% APR) · OI {_fmt_usd(m['oi_usd'])}")
    lines.append("── Most Crowded Longs (Longs Paying) ──")
    for m in top_long:
        lines.append(f"• {m['symbol']}: {m['apr_pct']:+.1f}% APR · OI {_fmt_usd(m['oi_usd'])}")
    lines.append("── Most Crowded Shorts (Shorts Paying) ──")
    for m in top_short:
        lines.append(f"• {m['symbol']}: {m['apr_pct']:+.1f}% APR · OI {_fmt_usd(m['oi_usd'])}")
    lines.append(f"• Tip: /funding SOL for one coin · Checked: {info['checked_at']}")
    lines.append("")
    lines.append(NFA_LINE)
    return "\n".join(lines)[:4000]


def funding_reply(raw=""):
    sym = (raw or "").strip().split()[0] if (raw or "").strip() else None
    return format_funding_report(funding_info(), symbol_query=sym)


# ==============================================================================
# 5. /fees — Live Solana & ETH Gas / Priority Fee Check
# ==============================================================================

def _fetch_sol_priority_fees():
    res, _ = ST.rpc2("getRecentPrioritizationFees", [], timeout=7, deadline=time.time() + 8, tries=2)
    if not isinstance(res, list) or not res:
        return None
    vals = sorted(int(x.get("prioritizationFee") or 0) for x in res if isinstance(x, dict))
    if not vals:
        return None
    med = int(statistics.median(vals))
    p75 = vals[int(len(vals) * 0.75)]
    est_swap_sol = 0.000005 + (p75 * 200_000) / 1e15
    return {"median_ul": med, "p75_ul": p75, "est_swap_sol": est_swap_sol, "slots": len(vals)}


def _fetch_eth_gas_gwei():
    for url in ETH_RPCS:
        try:
            r = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_gasPrice", "params": []}, timeout=6, headers=_UA)
            if r.status_code == 200:
                hx = (r.json() or {}).get("result")
                if isinstance(hx, str) and hx.startswith("0x"):
                    wei = int(hx, 16)
                    gwei = wei / 1e9
                    return {"gwei": round(gwei, 2), "est_transfer_eth": round((wei * 21000) / 1e18, 6), "est_swap_eth": round((wei * 150000) / 1e18, 6)}
        except Exception:
            continue
    return None


def _fees_info_uncached():
    f_sol = ST._pool2.submit(_fetch_sol_priority_fees)
    f_eth = ST._pool2.submit(_fetch_eth_gas_gwei)
    sol = f_sol.result()
    eth = f_eth.result()

    if sol is None and eth is None:
        return {"ok": False, "error": "Couldn't read Solana or Ethereum network fees right now.", "checked_at": _pt_now_str()}

    sol_busy = bool(sol and sol["p75_ul"] > 200_000)
    eth_busy = bool(eth and eth["gwei"] > 25.0)
    if sol_busy or eth_busy:
        level, label = "busy", "ELEVATED FEES"
        plain = "Network fees are elevated right now on at least one chain. If your trade isn't urgent, waiting a bit can save gas."
    elif (sol and sol["p75_ul"] > 50_000) or (eth and eth["gwei"] > 10.0):
        level, label = "normal", "NORMAL FEES"
        plain = "Network fees are moderate right now — fine for normal transfers and swaps."
    else:
        level, label = "cheap", "CHEAP TIME TO TRANSACT"
        plain = "Both Solana priority fees and Ethereum gas are very cheap right now — great time for routine swaps or transfers."

    return {
        "ok": True,
        "level": level,
        "label": label,
        "plain": plain,
        "sol": sol,
        "eth": eth,
        "checked_at": _pt_now_str(),
    }


def fees_info():
    return ST.cached("p8c:fees", _fees_info_uncached)


def format_fees_report(info):
    if not info or not info.get("ok"):
        err = _clean((info or {}).get("error") or "Couldn't check live network fees right now.")
        return f"🟡 Network Fees Check unavailable\n{err}\n\n{NFA_LINE}"

    badge = {"cheap": "🟢", "normal": "🟡", "busy": "🔴"}.get(info["level"], "🟡")
    lines = [
        "⛽ Live Network Gas & Priority Fees (SOL + ETH)",
        f"{badge} Verdict: {info['label']}",
        "",
        f"Plain English: {info['plain']}",
        "",
        "── Technical Details ──",
    ]
    if info.get("sol"):
        s = info["sol"]
        lines.append(f"• Solana Priority Fee: median {s['median_ul']:,} · p75 {s['p75_ul']:,} micro-lamports/CU ({s['slots']} slots)")
        lines.append(f"  - Est. Solana swap total fee: ~{s['est_swap_sol']:.6f} SOL (base 0.000005 SOL + priority)")
    else:
        lines.append("• Solana Priority Fee: unavailable right now")

    if info.get("eth"):
        e = info["eth"]
        lines.append(f"• Ethereum Gas: {e['gwei']:.2f} gwei")
        lines.append(f"  - Est. ETH send: ~{e['est_transfer_eth']:.6f} ETH · Est. DEX swap: ~{e['est_swap_eth']:.6f} ETH")
    else:
        lines.append("• Ethereum Gas: unavailable right now")

    lines.append(f"• Checked: {info['checked_at']}")
    lines.append("")
    lines.append(NFA_LINE)
    return "\n".join(lines)[:4000]


def fees_reply(raw="", resolver=None):
    return format_fees_report(fees_info())


# ==============================================================================
# 6. /sandwich <wallet or signature> — MEV / Sandwich Attack Detector
# ==============================================================================

def _analyze_tx_for_sandwich(tx, sig, block_txs=None):
    """Analyze one parsed Solana transaction (+ optional same-slot block txs) for sandwich signals."""
    akeys = _account_keys_list(tx)
    is_swap = any(k in DEX_PROGRAMS for k in akeys)
    uses_jito = any(k in JITO_TIP_ACCOUNTS for k in akeys)
    slot = tx.get("slot")
    meta = tx.get("meta") or {}

    wsol = "So11111111111111111111111111111111111111112"
    mints = set()
    for tb in (meta.get("postTokenBalances") or []):
        m = tb.get("mint")
        if m and m != wsol:
            mints.add(m)

    sandwiched = False
    evidence = []
    if is_swap and block_txs and mints:
        idx = None
        for i, btx in enumerate(block_txs):
            sigs = ((btx.get("transaction") or {}).get("signatures") or [])
            if sig in sigs:
                idx = i
                break
        if idx is not None:
            before_signers = set()
            after_signers = set()
            for j in range(max(0, idx - 3), idx):
                btx = block_txs[j]
                bmints = {tb.get("mint") for tb in ((btx.get("meta") or {}).get("postTokenBalances") or []) if tb.get("mint")}
                if bmints & mints:
                    bk = _account_keys_list(btx)
                    if bk:
                        before_signers.add(bk[0])
            for j in range(idx + 1, min(len(block_txs), idx + 4)):
                btx = block_txs[j]
                bmints = {tb.get("mint") for tb in ((btx.get("meta") or {}).get("postTokenBalances") or []) if tb.get("mint")}
                if bmints & mints:
                    bk = _account_keys_list(btx)
                    if bk:
                        after_signers.add(bk[0])
            overlap = before_signers & after_signers
            if overlap:
                sandwiched = True
                evidence.append(f"Same wallet ({_short(next(iter(overlap)), 4)}) traded the same token immediately before AND after your tx in slot {slot}")

    return {
        "sig": sig,
        "slot": slot,
        "is_swap": is_swap,
        "uses_jito": uses_jito,
        "sandwiched": sandwiched,
        "evidence": evidence,
        "mints": sorted(mints)[:3],
    }


def _sandwich_info_uncached(target, is_sig=False):
    deadline = time.time() + 10.5
    if is_sig:
        tx, _ = ST.rpc2("getTransaction", [target, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 1}], 8, deadline, 2)
        if not isinstance(tx, dict):
            return {"ok": False, "target": target, "error": "Couldn't load that transaction from Solana RPC right now.", "checked_at": _pt_now_str()}
        slot = tx.get("slot")
        block_txs = None
        if slot and time.time() < deadline - 2.0:
            blk, _ = ST.rpc2("getBlock", [slot, {"encoding": "jsonParsed", "transactionDetails": "full", "rewards": False, "maxSupportedTransactionVersion": 1}], 6, deadline, 1)
            if isinstance(blk, dict):
                block_txs = blk.get("transactions") or []
        res = _analyze_tx_for_sandwich(tx, target, block_txs=block_txs)
        swaps = [res] if res["is_swap"] else []
        inspected = 1
        slot_checked = block_txs is not None
    else:
        sigs, _ = ST.rpc2("getSignaturesForAddress", [target, {"limit": 20}], 7, deadline, 2)
        if not isinstance(sigs, list):
            return {"ok": False, "target": target, "error": "Couldn't read recent wallet signatures from Solana RPC right now.", "checked_at": _pt_now_str()}
        cand = [s["signature"] for s in sigs if s.get("err") is None and s.get("signature")][:6]
        swaps = []
        inspected = 0
        slot_checked = False
        for sig in cand:
            if time.time() >= deadline - 1.5:
                break
            tx, _ = ST.rpc2("getTransaction", [sig, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 1}], 5, deadline, 1)
            if not isinstance(tx, dict):
                continue
            inspected += 1
            r = _analyze_tx_for_sandwich(tx, sig, block_txs=None)
            if r["is_swap"]:
                swaps.append(r)

    if inspected == 0:
        return {"ok": False, "target": target, "error": "0 transactions could be inspected right now (RPC rate-limited or empty wallet).", "checked_at": _pt_now_str()}

    hits = [s for s in swaps if s["sandwiched"]]
    if hits:
        level, label = "sandwiched", "SANDWICH PATTERN DETECTED"
        plain = f"Detected {len(hits)} likely sandwich attack(s) where the same bot traded right before and right after your swap in the same slot. Lower your slippage setting to reduce MEV loss."
    elif not swaps:
        level, label = "no_swaps", "NO RECENT DEX SWAPS"
        plain = f"Checked {inspected} recent transaction(s) and none were DEX swaps, so no swap sandwich pattern applied."
    elif is_sig and slot_checked:
        level, label = "clean", "NO SANDWICH SEEN IN SLOT"
        plain = "Checked neighboring transactions in the exact same Solana slot — no bot traded immediately before and after this swap."
    else:
        level, label = "partial", "PARTIAL CHECK — NO OBVIOUS HIT"
        plain = (
            f"Inspected {inspected} recent tx(s) ({len(swaps)} DEX swap(s)). Full slot-neighbor checks work best when you pass a single tx signature: /sandwich <tx signature>. "
            "Tip: keeping slippage tight (0.5%–1%) limits how much a sandwich bot can take."
        )

    return {
        "ok": True,
        "target": target,
        "is_sig": is_sig,
        "inspected": inspected,
        "swaps_found": len(swaps),
        "sandwich_hits": hits,
        "slot_checked": slot_checked,
        "level": level,
        "label": label,
        "plain": plain,
        "checked_at": _pt_now_str(),
    }


def sandwich_info(target, is_sig=False):
    return ST.cached(f"sandwich:{target}", lambda: _sandwich_info_uncached(target, is_sig=is_sig))


def format_sandwich_report(info):
    if not info or not info.get("ok"):
        err = _clean((info or {}).get("error") or "Couldn't run MEV / Sandwich check right now.")
        return f"🟡 Sandwich / MEV Check unavailable\n{err}\n\n{NFA_LINE}"

    badge = {"clean": "🟢", "sandwiched": "🔴", "partial": "🟡", "no_swaps": "🟡"}.get(info["level"], "🟡")
    lines = [
        f"🥪 MEV / Sandwich Check · {_short(info['target'], 6)}",
        f"{badge} Verdict: {info['label']}",
        "",
        f"Plain English: {info['plain']}",
        "",
        "── Technical Details ──",
        f"• Transactions Inspected: {info['inspected']} · DEX Swaps Found: {info['swaps_found']} · Slot-Block Scan: {'Yes' if info.get('slot_checked') else 'Partial'}",
    ]
    for h in (info.get("sandwich_hits") or [])[:3]:
        lines.append(f"• 🔴 Slot {h.get('slot')} ({_short(h['sig'], 5)}): {'; '.join(h.get('evidence') or [])}")
    lines.append("• Protection Tip: A high slippage setting (e.g. 5–15%) is roughly the maximum a sandwich bot can extract.")
    lines.append(f"• Checked: {info['checked_at']}")
    lines.append("")
    lines.append(NFA_LINE)
    return "\n".join(lines)[:4000]


def sandwich_reply(raw):
    a = (raw or "").strip()
    if not a:
        return (
            "🥪 MEV / Sandwich Check: see if a swap transaction was sandwiched by a frontrun/backrun bot.\n"
            "Usage: /sandwich <tx signature, Solscan URL, or public wallet>\n\n" + NFA_LINE
        )
    sig = _extract_sig(a)
    if sig:
        return format_sandwich_report(sandwich_info(sig, is_sig=True))
    tok = a.split()[0].strip()
    if ST.valid_pubkey(tok):
        return format_sandwich_report(sandwich_info(tok, is_sig=False))
    return "❌ Please pass a valid Solana transaction signature, Solscan tx link, or public wallet address.\nUsage: /sandwich <tx signature or public wallet>"
