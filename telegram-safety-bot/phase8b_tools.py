#!/usr/bin/env python3
"""Costco Cat ($CCAT) Phase 8 Wave 8B Tool:
  /early <CA or ticker> — Early Buyers: Who Stayed, Who Left (+ 1200x675 Dot PNG Card payload)

Uses free public Solana RPC + RugCheck + DexScreener + local state.db early_buys (when tracked).
Reports partial coverage honestly ("checked N of M") under free public RPC rate limits.
All timestamps use America/Los_Angeles. Zero banned words in member-facing text.
"""
import datetime as dt
import os
import re
import sqlite3
import statistics
import time
from zoneinfo import ZoneInfo

import requests

import safety_tools as ST

PT_TZ = ZoneInfo("America/Los_Angeles")
CCAT_MINT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
STATE_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prepump_system", "data", "state.db")

_UA = {"User-Agent": "CostcoCatSafetyBot/1.0 (+https://costcocat.com)"}
_BANNED_RE = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")
NFA_LINE = "Not financial advice. DYOR. Not affiliated with Costco."

MAX_DISCOVER_BUYERS = 60
MAX_CHECK_BALANCES = 50
MAX_TX_SAMPLE = 28


def _pt_now_str(ts=None):
    d = dt.datetime.fromtimestamp(ts if ts is not None else time.time(), tz=PT_TZ)
    return d.strftime("%b %-d, %Y · %-I:%M %p PT")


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
    if v >= 1_000_000:
        return "$" + f"{v / 1_000_000:.2f}M"
    if v >= 1_000:
        return "$" + f"{v / 1_000:.1f}K"
    return "$" + f"{v:,.0f}"


def _fetch_dex_solana(mint):
    try:
        r = requests.get(f"https://api.dexscreener.com/tokens/v1/solana/{mint}", timeout=8, headers=_UA)
        if r.status_code == 200:
            arr = r.json()
            if isinstance(arr, list) and arr:
                return max(arr, key=lambda p: float(((p.get("liquidity") or {}).get("usd") or 0)))
    except Exception:
        pass
    return None


def _lookup_local_early_buys(mint, state_db_path=None, limit=MAX_DISCOVER_BUYERS):
    """Read-only lookup of early_buys in state.db for a mint."""
    path = state_db_path or STATE_DB_PATH
    if not path or not os.path.exists(path):
        return []
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2.0)
        cur = con.cursor()
        rows = cur.execute(
            """
            SELECT wallet, delay_s, usd, ts
            FROM early_buys
            WHERE mint = ?
            ORDER BY COALESCE(ts, 0) ASC, COALESCE(delay_s, 0) ASC
            LIMIT ?
            """,
            (mint, int(limit) * 2),
        ).fetchall()
        con.close()
        out = []
        seen = set()
        for w, delay_s, usd, ts in rows:
            w = str(w or "").strip()
            if not w or w in seen or not ST.valid_pubkey(w):
                continue
            seen.add(w)
            out.append({"wallet": w, "bought_raw": None, "usd": float(usd) if usd else None, "delay_s": delay_s, "ts": ts, "src": "collector"})
            if len(out) >= limit:
                break
        return out
    except Exception:
        return []


def _lp_exclusions_from_rc(rc):
    ex = set()
    if not isinstance(rc, dict):
        return ex
    known = rc.get("knownAccounts") or {}
    for k, v in known.items():
        if (v or {}).get("type") in ("AMM", "LOCKER", "LP", "DEX"):
            ex.add(k)
    for m in rc.get("markets") or []:
        if isinstance(m, dict):
            for k in ("pubkey", "liquidityA", "liquidityB"):
                if m.get(k):
                    ex.add(m[k])
    return ex


def _discover_rpc_early_buyers(mint, exclude_addrs, deadline):
    """Walk launch signatures via ST._sig_walk and extract early positive token deltas."""
    walk = ST._sig_walk(mint, min(deadline, time.time() + 4.5))
    sigs = walk.get("sigs") or []
    if not sigs:
        return [], walk.get("reached_launch", False), walk.get("error")

    oldest = list(reversed(sigs))[:MAX_TX_SAMPLE]
    futs = []
    for s in oldest:
        if time.time() >= deadline - 1.5:
            break
        if s.get("err") is not None:
            continue
        sig = s.get("signature")
        if not sig:
            continue
        futs.append((s, ST._pool2.submit(
            ST.rpc2,
            "getTransaction",
            [sig, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 1}],
            5,
            deadline - 1.0,
            2,
        )))

    buyers = []
    seen = set()
    for s, fut in futs:
        try:
            tx, err = fut.result(timeout=6)
        except Exception:
            continue
        if not isinstance(tx, dict):
            continue
        deltas = ST._tx_deltas(tx, mint)
        for owner, delta in deltas.items():
            if delta <= 0 or owner in exclude_addrs or owner in seen:
                continue
            seen.add(owner)
            buyers.append({
                "wallet": owner,
                "bought_raw": int(delta),
                "usd": None,
                "delay_s": None,
                "ts": s.get("blockTime"),
                "src": "rpc",
            })
            if len(buyers) >= MAX_DISCOVER_BUYERS:
                break
        if len(buyers) >= MAX_DISCOVER_BUYERS:
            break

    return buyers, walk.get("reached_launch", False), walk.get("error")


def _check_buyer_balances(mint, buyers, deadline, balance_fn=None):
    """Fetch current token balance for up to MAX_CHECK_BALANCES buyers."""
    fn = balance_fn or (lambda owner, m, dl: ST._holder_now(owner, m, dl))
    todo = buyers[:MAX_CHECK_BALANCES]
    futs = []
    for b in todo:
        if time.time() >= deadline:
            futs.append((b, None))
            continue
        futs.append((b, ST._pool2.submit(fn, b["wallet"], mint, deadline)))

    results = []
    for b, fut in futs:
        cur = None
        if fut is not None:
            try:
                cur = fut.result(timeout=5)
            except Exception:
                cur = None
        item = dict(b)
        item["current_raw"] = cur
        if cur is None:
            item["status"] = "unchecked"
            item["rem_pct"] = None
        elif cur <= 0:
            item["status"] = "exited"
            item["rem_pct"] = 0.0
        elif not item.get("bought_raw") or item.get("bought_raw") <= 0:
            # K2 review fix (High): without the original buy amount we can't tell how much is left,
            # so a positive balance is "unchecked", never "holding 100%".
            item["status"] = "unchecked"
            item["rem_pct"] = None
        else:
            bought = item.get("bought_raw")
            if bought and bought > 0:
                pct = min(100.0, (cur / bought) * 100.0)
                item["rem_pct"] = round(pct, 1)
                if pct < 1.0:
                    item["status"] = "exited"
                elif pct < 75.0:
                    item["status"] = "trimmed"
                else:
                    item["status"] = "holding"
            else:
                item["status"] = "holding"
                item["rem_pct"] = 100.0
        results.append(item)
    return results


def _early_info_uncached(mint, state_db_path=None, balance_fn=None):
    is_ccat = (mint == CCAT_MINT)
    t0 = time.time()
    deadline = t0 + 11.0

    f_dex = ST._pool2.submit(_fetch_dex_solana, mint)
    f_rc = ST._pool2.submit(ST.rugcheck, mint)
    local_buyers = _lookup_local_early_buys(mint, state_db_path=state_db_path)

    dex = f_dex.result()
    rc = f_rc.result() or {}
    ex = _lp_exclusions_from_rc(rc)
    creator = rc.get("creator")
    if creator:
        ex.add(creator)

    rpc_buyers = []
    reached_launch = False
    rpc_err = None
    if len(local_buyers) < 20:
        rpc_buyers, reached_launch, rpc_err = _discover_rpc_early_buyers(mint, ex, t0 + 6.5)

    merged = []
    seen = set()
    for b in local_buyers + rpc_buyers:
        w = b["wallet"]
        if w in seen or w in ex:
            continue
        seen.add(w)
        merged.append(b)
        if len(merged) >= MAX_DISCOVER_BUYERS:
            break

    data_sources = []
    if local_buyers:
        data_sources.append("Costco Cat collector")
    if rpc_buyers:
        data_sources.append("Solana RPC")

    checked_rows = _check_buyer_balances(mint, merged, deadline, balance_fn=balance_fn) if merged else []
    holding = sum(1 for r in checked_rows if r["status"] == "holding")
    trimmed = sum(1 for r in checked_rows if r["status"] == "trimmed")
    exited = sum(1 for r in checked_rows if r["status"] == "exited")
    checked_n = holding + trimmed + exited
    discovered_n = len(merged)
    # K2 review fix: buyers whose balance was read but whose original buy amount is unknown.
    unknown_base_n = sum(1 for r in checked_rows if r["status"] == "unchecked" and r.get("current_raw") is not None and r.get("current_raw") > 0)
    unchecked_n = discovered_n - checked_n

    if checked_n == 0 and not is_ccat:
        why = (
            f"We found {discovered_n} early buyer wallet(s), but {unknown_base_n} still hold some tokens and we couldn't see "
            "how many they originally bought, so we can't tell who stayed and who sold. Not counted as holding."
            if unknown_base_n else
            "Couldn't read early-buyer balances from free public Solana RPC right now "
            f"(discovered {discovered_n} wallet(s); RPC may be rate-limited). Please try again in a minute."
        )
        return {
            "ok": False,
            "ca": mint,
            "error": why,
            "discovered_count": discovered_n,
            "unknown_baseline_count": unknown_base_n,
            "checked_at": _pt_now_str(),
        }

    base_tok = (dex or {}).get("baseToken") or {}
    rc_tok = (rc.get("tokenMeta") or {})
    symbol = _clean(base_tok.get("symbol") or rc_tok.get("symbol") or ("CCAT" if is_ccat else _short(mint)))
    name = _clean(base_tok.get("name") or rc_tok.get("name") or ("Costco Cat" if is_ccat else symbol))
    mc_usd = float((dex or {}).get("marketCap") or (dex or {}).get("fdv") or 0)
    liq_usd = float(((dex or {}).get("liquidity") or {}).get("usd") or 0)

    exited_pct = round((exited / checked_n) * 100.0, 1) if checked_n else 0.0
    holding_pct = round((holding / checked_n) * 100.0, 1) if checked_n else 0.0
    trimmed_pct = round((trimmed / checked_n) * 100.0, 1) if checked_n else 0.0

    rem_vals = [r["rem_pct"] for r in checked_rows if r["rem_pct"] is not None]
    median_rem = round(statistics.median(rem_vals), 1) if rem_vals else None

    if is_ccat:
        verdict_level = "official"
        verdict_label = "OFFICIAL $CCAT"
        plain = (
            f"Official Costco Cat ($CCAT) contract. Checked {checked_n} of {discovered_n} early buyer(s): "
            f"{holding} still holding, {trimmed} trimmed, {exited} exited."
            if checked_n else
            "Official Costco Cat ($CCAT) contract. Early launch history is beyond free RPC's recent window, so live early-buyer counts aren't available right now."
        )
    elif checked_n < 5 or (unknown_base_n > 0 and checked_n < 0.5 * discovered_n):
        verdict_level = "partial"
        verdict_label = "SMALL SAMPLE"
        plain = (
            f"We could only inspect {checked_n} of {discovered_n} early buyer(s) under free RPC limits "
            f"({exited} exited, {holding} still holding, {trimmed} trimmed). Sample is too small for a strong call."
        )
    elif exited_pct >= 70.0:
        verdict_level = "exited"
        verdict_label = "MOST EARLY BUYERS EXITED"
        plain = (
            f"{exited} of the {checked_n} early buyers checked ({exited_pct:.0f}%) already sold everything. "
            f"Only {holding} still hold their full bag ({trimmed} trimmed). Early money has mostly left."
        )
    elif exited_pct >= 40.0:
        verdict_level = "mixed"
        verdict_label = "MIXED — SOME STAYED"
        plain = (
            f"{exited} of the {checked_n} early buyers checked ({exited_pct:.0f}%) exited fully, "
            f"while {holding} ({holding_pct:.0f}%) still hold and {trimmed} trimmed. Turnover is noticeable."
        )
    else:
        verdict_level = "holding"
        verdict_label = "EARLY BUYERS HOLDING"
        plain = (
            f"Most early buyers checked are still in: {holding} of {checked_n} ({holding_pct:.0f}%) still hold "
            f"and {trimmed} trimmed, with only {exited} ({exited_pct:.0f}%) fully exited."
        )

    if unknown_base_n and not is_ccat:
        plain += (f" {unknown_base_n} more early buyer(s) still hold some tokens, but their original buy amount is unknown, "
                  "so they are not counted as holding.")
    if not is_ccat and verdict_level == "holding" and unchecked_n > 0 and checked_n < 0.8 * discovered_n:
        verdict_level = "partial"
        verdict_label = "PARTIAL CHECK"
        plain += f" Only {checked_n} of {discovered_n} early buyers could be fully checked, so this is a partial result."

    # FULLAUDIT_EARLY: the RPC walk did not reach launch, so "early" RPC buyers may be recent traders
    if not is_ccat and rpc_buyers and not reached_launch:
        note = (" We couldn't reach this coin's launch in the public transaction history (too busy), so the wallets "
                "checked may be recent buyers, not the real launch buyers.")
        if verdict_level in ("holding", "mixed", "partial"):
            verdict_level = "partial"
            verdict_label = "LAUNCH BUYERS NOT FOUND"
            plain = ("Partial check only." + note + " Recent buyers usually still hold, so this can't show whether "
                     "early money stayed. Check /bundle and /map too.")
        else:
            plain += note

    dots = [r["status"] for r in checked_rows[:50]]

    return {
        "ok": True,
        "ca": mint,
        "chain": "solana",
        "symbol": symbol,
        "name": name,
        "is_ccat": is_ccat,
        "discovered_count": discovered_n,
        "checked_count": checked_n,
        "unchecked_count": unchecked_n,
        "unknown_baseline_count": unknown_base_n,
        "holding_count": holding,
        "trimmed_count": trimmed,
        "exited_count": exited,
        "holding_pct": holding_pct,
        "trimmed_pct": trimmed_pct,
        "exited_pct": exited_pct,
        "median_remaining_pct": median_rem,
        "reached_launch": reached_launch,
        "data_sources": data_sources or ["Solana RPC"],
        "dots": dots,
        "mc_usd": mc_usd,
        "liq_usd": liq_usd,
        "verdict_level": verdict_level,
        "verdict_label": verdict_label,
        "plain": plain,
        "checked_at": _pt_now_str(),
    }


def early_info(mint, state_db_path=None):
    try:   # full audit Jan 1 2027: pause switch while a safety fix is in progress
        import fullaudit_pause as _FAP
        if _FAP.paused("early"):
            return {"ok": False, "error": _FAP.MSG}
    except ImportError:
        pass
    return ST.cached(f"early:{mint}", lambda: _early_info_uncached(mint, state_db_path=state_db_path))


def format_early_report(info, note=None):
    if not info or not info.get("ok"):
        err = _clean((info or {}).get("error") or "Couldn't check early buyers right now. Please try again in a minute.")
        return f"🟡 Early Buyers Check unavailable\n{err}\n\n{NFA_LINE}"

    badge = {
        "official": "🛡️",
        "exited": "🔴",
        "mixed": "🟡",
        "partial": "🟡",
        "holding": "🟢",
    }.get(info["verdict_level"], "🟡")

    lines = [
        "👀 Early Buyers · $" + f"{info['symbol']} (SOLANA)",
        f"{badge} Verdict: {info['verdict_label']}",
        "",
        f"Plain English: {info['plain']}",
        "",
        "── Technical Details ──",
    ]
    if note:
        lines.append(f"• Note: {_clean(note)}")
    lines.append(
        f"• Coverage: checked {info['checked_count']} of {info['discovered_count']} early buyer(s)"
        + (" (reached launch slot)" if info.get("reached_launch") else " (partial RPC window)")
    )
    lines.append(
        f"• 🟢 Still Holding (>=75%): {info['holding_count']} ({info['holding_pct']:.0f}%)"
    )
    lines.append(
        f"• 🟡 Trimmed (1–74% left): {info['trimmed_count']} ({info['trimmed_pct']:.0f}%)"
    )
    lines.append(
        f"• 🔴 Exited Fully (0% left): {info['exited_count']} ({info['exited_pct']:.0f}%)"
    )
    if info.get("median_remaining_pct") is not None:
        lines.append(f"• Median Bag Remaining: {info['median_remaining_pct']:.0f}%")
    lines.append(f"• Sources: {', '.join(info.get('data_sources') or ['Solana RPC'])}")
    lines.append(f"• Market: MC {_fmt_usd(info.get('mc_usd'))} · Liq {_fmt_usd(info.get('liq_usd'))}")
    lines.append(f"• CA: {info['ca']}")
    lines.append(f"• Checked: {info['checked_at']}")
    lines.append("")
    lines.append(NFA_LINE)
    return "\n".join(lines)[:4000]


def early_full(raw, resolver=None):
    a = (raw or "").strip()
    if not a:
        return (
            "👀 Early Buyers: see how many of the first ~50 buyers still hold vs already sold.\n"
            "Usage: /early <CA or $TICKER>  (e.g. /early $CCAT)\n\n" + NFA_LINE
        ), None
    tok = a.split()[0].strip()
    if tok.upper().lstrip("$") == "CCAT" or tok == CCAT_MINT:
        mint, note = CCAT_MINT, None
    else:
        mint, note = ST.resolve(a, resolver)
        if not mint:
            return (note or "❌ Couldn't find that token. Try the full Solana contract address."), None
        if not ST.valid_pubkey(mint):
            return "❌ /early currently supports Solana contract addresses.\nUsage: /early <CA or $TICKER>", None
    info = early_info(mint)
    txt = format_early_report(info, note=note)
    return txt, (info if info and info.get("ok") else None)


def early_reply(raw, resolver=None):
    txt, _ = early_full(raw, resolver)
    return txt
