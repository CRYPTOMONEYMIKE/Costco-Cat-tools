"""Phase 13C /locks — Solana Token Locks & Unlocks Checker.

Free public data sources only:
  * RugCheck public report (api.rugcheck.xyz/v1/tokens/{mint}/report)
  * Optional public Solana RPC Streamflow program (strmRqUCoQUgGUan5YhzUZa6KqdzwX5L6FpUxfmKg5m)
    getProgramAccounts check with graceful timeout/429 fallback.
"""

from __future__ import annotations

import time
import urllib.parse
from typing import Any, Optional, Sequence

from . import net
from .safety import (
    NFA_LINE,
    SECRET_WARNING,
    cap_reply,
    format_ts_utc_pt,
    is_evm_address,
    is_valid_solana_mint,
    looks_like_secret,
    now_utc_pt_str,
    sanitize_untrusted,
    short_addr,
    strip_command,
)

RUGCHECK_HOSTS = ("api.rugcheck.xyz",)
RUGCHECK_MAX_BYTES = 10 * 1024 * 1024
STREAMFLOW_PROGRAM_ID = "strmRqUCoQUgGUan5YhzUZa6KqdzwX5L6FpUxfmKg5m"
STREAMFLOW_MINT_OFFSET = 177

DEFAULT_SOLANA_RPCS = ("https://api.mainnet-beta.solana.com",)
SOLANA_RPC_HOSTS = ("api.mainnet-beta.solana.com", "solana-rpc.publicnode.com")

MAX_LOCKS_INPUT_CHARS = 300
CACHE_TTL = 180.0

_LOCKER_LABELS = {
    "raydium_locker": "Raydium Locker",
    "jupiter_locker": "Jupiter Lock",
    "streamflow": "Streamflow",
    "streamflow_locker": "Streamflow",
    "pinklock": "PinkLock",
    "unicrypt": "UniCrypt",
    "team_finance": "Team Finance",
    "genesis_vesting": "Genesis Vesting",
    "meteora_locker": "Meteora Locker",
}


def _friendly_locker_name(raw_type: str) -> str:
    k = str(raw_type or "").strip().lower()
    if k in _LOCKER_LABELS:
        return _LOCKER_LABELS[k]
    if not k:
        return "Token Locker"
    return sanitize_untrusted(k.replace("_", " ").title(), 40)


def _fmt_usd(val: float) -> str:
    if val >= 1_000_000:
        return "$" + f"{val / 1_000_000:.2f}M"
    if val >= 1_000:
        return "$" + f"{val / 1_000:.1f}K"
    if val >= 1:
        return "$" + f"{val:,.2f}"
    if val > 0:
        return "$" + f"{val:.4f}"
    return "$0"


def _countdown_label(unlock_ts: int, now_ts: int) -> str:
    if unlock_ts <= 0:
        return "permanent / no unlock date"
    diff = unlock_ts - now_ts
    if diff <= 0:
        days_ago = abs(diff) / 86400.0
        if days_ago < 1:
            return "expired today"
        return f"already expired ({days_ago:.0f}d ago)"
    days = diff / 86400.0
    if days < 1:
        hrs = max(1, int(diff // 3600))
        return f"in ~{hrs}h"
    return f"in {days:.0f}d"


def _parse_rugcheck_lockers(report: dict[str, Any], now_ts: int) -> list[dict[str, Any]]:
    raw_lockers = report.get("lockers")
    items: list[tuple[str, dict[str, Any]]] = []
    if isinstance(raw_lockers, dict):
        for k, v in raw_lockers.items():
            if isinstance(v, dict):
                items.append((str(k), v))
    elif isinstance(raw_lockers, list):
        for idx, v in enumerate(raw_lockers):
            if isinstance(v, dict):
                items.append((str(v.get("pubkey") or v.get("tokenAccount") or idx), v))

    parsed: list[dict[str, Any]] = []
    for key, v in items:
        usd = float(v.get("usdcLocked") or v.get("usdLocked") or 0.0)
        unlock_ts = int(v.get("unlockDate") or 0)
        if unlock_ts > 10**12:
            unlock_ts //= 1000
        ltype = _friendly_locker_name(str(v.get("type") or ""))
        if unlock_ts <= 0:
            status = "permanent"
        elif unlock_ts <= now_ts:
            status = "expired"
        elif unlock_ts <= now_ts + 7 * 86400:
            status = "unlocking_7d"
        elif unlock_ts <= now_ts + 30 * 86400:
            status = "unlocking_30d"
        else:
            status = "locked"
        parsed.append({
            "id": key,
            "type": ltype,
            "usd_locked": usd,
            "unlock_ts": unlock_ts,
            "status": status,
            "countdown": _countdown_label(unlock_ts, now_ts),
            "unlock_str": format_ts_utc_pt(unlock_ts),
        })

    parsed.sort(key=lambda x: (-x["usd_locked"], x["unlock_ts"] if x["unlock_ts"] > 0 else 10**15))
    return parsed


def _summarize_markets_lp(report: dict[str, Any]) -> dict[str, Any]:
    markets = report.get("markets")
    if not isinstance(markets, list):
        return {"pool_count": 0, "pools_with_lock": 0, "lp_locked_usd": 0.0, "max_lp_locked_pct": 0.0}
    total_lp_locked_usd = 0.0
    max_pct = 0.0
    pools_with_lock = 0
    for m in markets:
        if not isinstance(m, dict):
            continue
        lp = m.get("lp")
        if not isinstance(lp, dict):
            continue
        usd = float(lp.get("lpLockedUSD") or 0.0)
        pct = float(lp.get("lpLockedPct") or 0.0)
        if usd > 0 or pct > 0:
            pools_with_lock += 1
            total_lp_locked_usd += usd
            if pct > max_pct:
                max_pct = pct
    return {
        "pool_count": len(markets),
        "pools_with_lock": pools_with_lock,
        "lp_locked_usd": total_lp_locked_usd,
        "max_lp_locked_pct": max_pct,
    }


def _check_streamflow_rpc(
    mint: str,
    rpc_urls: Sequence[str] = DEFAULT_SOLANA_RPCS,
) -> dict[str, Any]:
    """Optional public Solana RPC Streamflow check with graceful timeout/429 fallback."""
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "getProgramAccounts",
        "params": [
            STREAMFLOW_PROGRAM_ID,
            {
                "encoding": "base64",
                "dataSlice": {"offset": 0, "length": 0},
                "filters": [
                    {"memcmp": {"offset": STREAMFLOW_MINT_OFFSET, "bytes": mint}},
                ],
            },
        ],
    }
    last_err = "no RPC configured"
    for rpc_url in rpc_urls:
        try:
            data = net.fetch_json(
                rpc_url,
                json_body=payload,
                timeout=6.0,
                max_bytes=512 * 1024,
                allowed_hosts=SOLANA_RPC_HOSTS,
                cache_ttl=CACHE_TTL,
            )
            if isinstance(data, dict) and data.get("error"):
                err = data["error"]
                msg = err.get("message") if isinstance(err, dict) else str(err)
                last_err = f"RPC error ({sanitize_untrusted(str(msg), 60)})"
                continue
            accounts = data.get("result") if isinstance(data, dict) else None
            if isinstance(accounts, list):
                return {"ok": True, "count": len(accounts), "status": f"{len(accounts)} Streamflow vault account(s) matched on-chain"}
            last_err = "unexpected RPC response"
        except net.HttpError as e:
            last_err = f"{e.code}"
            continue
    return {"ok": False, "count": None, "status": f"skipped / unavailable on public RPC ({last_err})"}


def check_solana_locks(
    raw_text: str,
    *,
    now_ts: Optional[int] = None,
    check_streamflow_rpc: bool = True,
    rpc_urls: Sequence[str] = DEFAULT_SOLANA_RPCS,
) -> dict[str, Any]:
    """Run /locks on raw user text and return a structured result dict."""
    if looks_like_secret(raw_text):
        return {"ok": False, "kind": "secret", "reply": SECRET_WARNING}

    body = strip_command(raw_text)
    if not body:
        return {
            "ok": False,
            "kind": "empty",
            "error": (
                "Send a Solana token mint (contract address) to check its locks and unlock dates.\n"
                "Example: /locks JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
            ),
        }

    if len(body) > MAX_LOCKS_INPUT_CHARS:
        return {
            "ok": False,
            "kind": "oversized",
            "error": (
                f"Input is too long ({len(body)} chars; max {MAX_LOCKS_INPUT_CHARS}) — NOT scanned.\n"
                "Paste just one public Solana token mint address (32-44 base58 characters)."
            ),
        }

    token = body.split()[0].strip("<>\"'(),")

    if is_evm_address(token):
        return {
            "ok": False,
            "kind": "evm_address",
            "error": (
                "That looks like an EVM (0x...) address, not a Solana token mint. 🔄\n"
                "/locks is for Solana tokens. For EVM tokens or wallets, use /evm (or /sweeper and /approvals) instead!"
            ),
        }

    if not is_valid_solana_mint(token):
        return {
            "ok": False,
            "kind": "invalid_mint",
            "error": (
                "That is not a valid Solana token mint address (must be a 32-byte base58 address, 32-44 chars, "
                "no 0/O/I/l). Double-check the contract address and try again."
            ),
        }

    ref_now = int(now_ts if now_ts is not None else time.time())
    url = f"https://api.rugcheck.xyz/v1/tokens/{urllib.parse.quote(token)}/report"

    try:
        report = net.fetch_json(
            url,
            timeout=15.0,
            max_bytes=RUGCHECK_MAX_BYTES,
            allowed_hosts=RUGCHECK_HOSTS,
            cache_ttl=CACHE_TTL,
        )
    except net.HttpError as e:
        if e.code == "not_found":
            return {
                "ok": False,
                "kind": "not_found",
                "mint": token,
                "error": "RugCheck does not have a report for that Solana mint yet (too new or invalid mint).",
            }
        return {
            "ok": True,
            "kind": "locks",
            "mint": token,
            "partial": True,
            "partial_reasons": [f"RugCheck API unavailable ({e.message})"],
            "verdict": "PARTIAL",
            "token_name": "Unknown",
            "token_symbol": "?",
            "total_liquidity_usd": 0.0,
            "total_locker_usd": 0.0,
            "locked_pct_of_liq": None,
            "lockers": [],
            "active_lockers_count": 0,
            "next_cliff": None,
            "lp_summary": {"pool_count": 0, "pools_with_lock": 0, "lp_locked_usd": 0.0, "max_lp_locked_pct": 0.0},
            "streamflow_rpc": {"ok": False, "count": None, "status": "not run"},
            "risks": [],
            "insiders_detected": 0,
            "flags": [],
        }

    if not isinstance(report, dict):
        return {
            "ok": True,
            "kind": "locks",
            "mint": token,
            "partial": True,
            "partial_reasons": ["RugCheck returned unexpected response shape"],
            "verdict": "PARTIAL",
            "token_name": "Unknown",
            "token_symbol": "?",
            "total_liquidity_usd": 0.0,
            "total_locker_usd": 0.0,
            "locked_pct_of_liq": None,
            "lockers": [],
            "active_lockers_count": 0,
            "next_cliff": None,
            "lp_summary": {"pool_count": 0, "pools_with_lock": 0, "lp_locked_usd": 0.0, "max_lp_locked_pct": 0.0},
            "streamflow_rpc": {"ok": False, "count": None, "status": "not run"},
            "risks": [],
            "insiders_detected": 0,
            "flags": [],
        }

    meta = report.get("tokenMeta") if isinstance(report.get("tokenMeta"), dict) else {}
    token_name = sanitize_untrusted(str(meta.get("name") or "Unknown Token"), 50)
    token_symbol = sanitize_untrusted(str(meta.get("symbol") or "?"), 20)
    total_liq = float(report.get("totalMarketLiquidity") or 0.0)
    rugged = bool(report.get("rugged"))
    insiders = int(report.get("graphInsidersDetected") or 0)

    lockers = _parse_rugcheck_lockers(report, ref_now)
    lp_summary = _summarize_markets_lp(report)

    sf_rpc = _check_streamflow_rpc(token, rpc_urls=rpc_urls) if check_streamflow_rpc else {
        "ok": False, "count": None, "status": "disabled",
    }

    raw_risks = report.get("risks") if isinstance(report.get("risks"), list) else []
    risks: list[str] = []
    for r in raw_risks[:6]:
        if isinstance(r, dict):
            rname = sanitize_untrusted(str(r.get("name") or ""), 60)
            rlevel = str(r.get("level") or "").upper()
            rval = sanitize_untrusted(str(r.get("value") or ""), 30)
            if rname:
                risks.append(f"[{rlevel}] {rname}" + (f" ({rval})" if rval else ""))

    total_locker_usd = sum(lk["usd_locked"] for lk in lockers)
    active_lockers = [lk for lk in lockers if lk["status"] in ("permanent", "locked", "unlocking_7d", "unlocking_30d")]
    unlocking_7d = [lk for lk in lockers if lk["status"] == "unlocking_7d"]
    expired_lockers = [lk for lk in lockers if lk["status"] == "expired"]
    future_timed = sorted(
        [lk for lk in lockers if lk["unlock_ts"] > ref_now],
        key=lambda x: x["unlock_ts"],
    )
    next_cliff = future_timed[0] if future_timed else None

    flags: list[str] = []
    if rugged:
        flags.append("RugCheck marks this token as RUGGED / drained.")
    if unlocking_7d:
        usd_7d = sum(lk["usd_locked"] for lk in unlocking_7d)
        flags.append(f"UNLOCKING WITHIN 7 DAYS: {len(unlocking_7d)} lock(s) totaling {_fmt_usd(usd_7d)} unlock soon!")
    if expired_lockers:
        usd_exp = sum(lk["usd_locked"] for lk in expired_lockers)
        flags.append(f"LOCK ALREADY EXPIRED: {len(expired_lockers)} lock(s) ({_fmt_usd(usd_exp)}) already passed their unlock date.")
    if not active_lockers and lp_summary["lp_locked_usd"] < 1.0 and lp_summary["max_lp_locked_pct"] < 1.0:
        flags.append("NO ACTIVE LOCKS FOUND — liquidity or team tokens may be completely unlocked (no locks found is NOT safe).")
    if insiders > 0:
        flags.append(f"RugCheck detected {insiders} insider-graph account(s).")

    if rugged or unlocking_7d:
        verdict = "ALERT"
    elif not active_lockers and lp_summary["lp_locked_usd"] < 1.0 and lp_summary["max_lp_locked_pct"] < 1.0:
        verdict = "NO_LOCKS"
    elif expired_lockers:
        verdict = "CAUTION"
    else:
        verdict = "LOCKED_INFO"

    locked_pct_of_liq = (total_locker_usd / total_liq * 100.0) if total_liq > 0 else None

    return {
        "ok": True,
        "kind": "locks",
        "mint": token,
        "partial": False,
        "partial_reasons": [],
        "verdict": verdict,
        "token_name": token_name,
        "token_symbol": token_symbol,
        "total_liquidity_usd": total_liq,
        "total_locker_usd": total_locker_usd,
        "locked_pct_of_liq": locked_pct_of_liq,
        "lockers": lockers,
        "active_lockers_count": len(active_lockers),
        "next_cliff": next_cliff,
        "lp_summary": lp_summary,
        "streamflow_rpc": sf_rpc,
        "risks": risks,
        "insiders_detected": insiders,
        "flags": flags,
    }


def format_locks_reply(result: dict[str, Any]) -> str:
    """Format /locks result: plain-English unlock cliff summary at top, Technical Details below."""
    if result.get("kind") == "secret":
        return result["reply"]

    if not result.get("ok"):
        err = result.get("error") or "Could not check token locks."
        return cap_reply(f"⚠️ Solana Token Locks Check 🔒\n\n{err}\n\n{NFA_LINE}")

    verdict = result["verdict"]
    mint = result["mint"]
    name = result["token_name"]
    sym = result["token_symbol"]
    total_liq = float(result.get("total_liquidity_usd") or 0.0)
    total_locker_usd = float(result.get("total_locker_usd") or 0.0)
    lockers: list[dict[str, Any]] = result.get("lockers") or []
    next_cliff = result.get("next_cliff")
    lp_summary = result.get("lp_summary") or {}
    sf_rpc = result.get("streamflow_rpc") or {}
    flags: list[str] = result.get("flags") or []
    risks: list[str] = result.get("risks") or []
    partial = bool(result.get("partial"))
    partial_reasons: list[str] = result.get("partial_reasons") or []

    if verdict == "PARTIAL":
        headline = "⚠️ PARTIAL CHECK — Could not load lock data ⏳"
        plain = (
            "RugCheck could not be reached right now, so we could not verify whether liquidity or "
            "team tokens are locked. Never treat a failed lookup as safe! 🛡️"
        )
    elif verdict == "ALERT":
        headline = "🚨 UNLOCK ALERT — Watch out for near-term unlock or high risk! ⏰"
        plain = (
            "Tokens or liquidity are unlocking very soon (within 7 days) or flagged as high risk. "
            "Big unlocks often bring heavy selling pressure — check the exact date below before buying. 📉"
        )
    elif verdict == "NO_LOCKS":
        headline = "⚠️ NO LOCKS FOUND — Assume tokens/LP may be unlocked 🔓"
        plain = (
            "We found zero active token lockers and virtually no locked LP on RugCheck. "
            "\"No locks found\" does NOT mean safe — it means holders should check who controls the liquidity and team supply. 🧐"
        )
    elif verdict == "CAUTION":
        headline = "⚠️ MIXED LOCK STATUS — Some locks already expired 🔓"
        plain = (
            "There are lock records on-chain, including one or more that already passed their unlock date. "
            "Check how much is still locked vs. unlocked below. 👀"
        )
    else:
        headline = "🔒 ACTIVE LOCKS FOUND — Check amounts & dates below 📊"
        plain = (
            "We found active lock records for this token. Remember: locked LP or vesting vaults reduce "
            "one risk, but always compare the locked dollar value against total liquidity and top holders! 🧠"
        )

    lines = [
        "🔒 /locks — " + f"{name} ($" + f"{sym})",
        headline,
        "",
        plain,
    ]

    if partial and partial_reasons:
        lines.append("")
        lines.append(f"⚠️ Partial coverage: {', '.join(partial_reasons[:3])}.")
    else:
        pct_str = ""
        if result.get("locked_pct_of_liq") is not None and total_liq > 0:
            pct_str = f" (~{min(result['locked_pct_of_liq'], 100.0):.1f}% of total market liquidity)"
        lines.append("")
        lines.append(f"💰 Summary: {_fmt_usd(total_locker_usd)} across {len(lockers)} locker record(s){pct_str} | Total market liquidity: {_fmt_usd(total_liq)}")
        if next_cliff:
            lines.append(
                f"⏰ Next Unlock Cliff: {_fmt_usd(next_cliff['usd_locked'])} on {next_cliff['type']} "
                f"({next_cliff['countdown']}) — {next_cliff['unlock_str']}"
            )
        elif lockers:
            lines.append("⏰ Next Unlock Cliff: No future timed unlock found (locks are either permanent or already expired).")

    if flags:
        lines.append("")
        lines.append("🚩 Key Flags:")
        for fl in flags[:6]:
            lines.append(f"• {fl}")

    lines.append("")
    lines.append("📋 Technical Details:")
    lines.append(f"• Mint: {mint} ({short_addr(mint)})")
    if lockers:
        lines.append(f"• Top Lockers ({len(lockers)} total):")
        for lk in lockers[:5]:
            lines.append(
                f"  - {lk['type']}: {_fmt_usd(lk['usd_locked'])} | {lk['countdown']} | {lk['unlock_str']}"
            )
    else:
        lines.append("• RugCheck Lockers: 0 entries")

    lp_usd = float(lp_summary.get("lp_locked_usd") or 0.0)
    lp_pct = float(lp_summary.get("max_lp_locked_pct") or 0.0)
    pool_cnt = int(lp_summary.get("pool_count") or 0)
    lines.append(f"• Market Pools LP Lock: {_fmt_usd(lp_usd)} locked across {pool_cnt} pool(s) (max pool LP locked: {lp_pct:.1f}%)")
    lines.append(f"• Streamflow RPC Check: {sf_rpc.get('status', 'unavailable')}")

    if risks:
        lines.append("• RugCheck Risks:")
        for rk in risks[:4]:
            lines.append(f"  - {rk}")

    lines.append(f"• Checked: {now_utc_pt_str()}")
    lines.append("")
    lines.append(NFA_LINE)

    return cap_reply("\n".join(lines))
