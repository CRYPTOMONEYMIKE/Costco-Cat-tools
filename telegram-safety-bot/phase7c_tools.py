#!/usr/bin/env python3
"""Costco Cat ($CCAT) Phase 7C tools (Wave 7C, Dec 19 2026).

  #3  Dev-sell alerts          dev_sell_check(mint) -> events for watched tokens (called by watch_bot.run_cycle)
  #7  Daily Launch Check       launchcheck_info() / launchcheck_reply()  (/launchcheck, CLI)
  #11 Sell & Exit Check        exit_info(mint) / exit_reply()           (/exit <CA>)
  #12 Fresh-Wallet Radar       fresh_info(mint) / fresh_reply()         (/fresh <CA>)

Free public APIs only (RugCheck, Jupiter lite-api, DexScreener, public Solana RPC). Read-only.
Plain English first, technical details below. Zero banned words. NFA.

CLI:
  python3 phase7c_tools.py launchcheck [--save]     # daily Launch Check report (saved under /workspace/costco_cat_tools/launchcheck/)
  python3 phase7c_tools.py exit <CA|$TICKER>
  python3 phase7c_tools.py fresh <CA|$TICKER>
  python3 phase7c_tools.py devsell <CA>
"""
import json
import os
import sys
import time
from datetime import datetime, timezone

import safety_tools as ST
import phase7_tools as P7

HERE = os.path.dirname(os.path.abspath(__file__))
SOL = "So11111111111111111111111111111111111111112"
JUP_QUOTE = "https://lite-api.jup.ag/swap/v1/quote"
JUP_RECENT = "https://lite-api.jup.ag/tokens/v2/recent"
RC_NEW = "https://api.rugcheck.xyz/v1/stats/new_tokens"
DEVSELL_STATE = os.path.join(HERE, "dev_sell_state.json")
LAUNCHCHECK_DIR = "/workspace/costco_cat_tools/launchcheck"
DISCLAIMER = "NFA, DYOR. Automated on-chain data only. Not affiliated with Costco."
OFFICIAL = ST.CA

# Shared launchpad-side vault seen holding ~50% of supply on most brand-new pump.fun launches
# (3M+ Token-2022 accounts, ~88k SOL, not a signer on its trades, paired with the Pump Fun AMM holder).
# RugCheck does not label it, so treat it like a pool account: never a "bundled" holder, never a dev/top holder.
INFRA_HOLDERS = {"BwWK17cbHxwWBKZkUYvzxLcNQ1YVyaFezduWbtm2de6s"}


def _pool_like(rc):
    return set(P7._lp_addresses_from_rc(rc)) | INFRA_HOLDERS


# ---------------------------------------------------------------- helpers
def resolve_mint(raw, resolver=None):
    """Accept a Solana CA, $CCAT or a $TICKER. Returns mint or None."""
    tok = (raw or "").strip().split()[0] if (raw or "").strip() else ""
    if not tok:
        return None
    if tok.upper().lstrip("$") == "CCAT":
        return OFFICIAL
    if ST.SOL_MINT.match(tok) and ST.valid_pubkey(tok):
        return tok
    if resolver:
        try:
            res = resolver(tok)
        except Exception:
            res = None
        if isinstance(res, tuple):
            res = res[0]
        if isinstance(res, str) and ST.valid_pubkey(res):
            return res
    try:
        m, _ = ST.resolve(tok)
        return m if (m and ST.valid_pubkey(m)) else None
    except Exception:
        return None


def _iso_ts(s):
    if not s or not isinstance(s, str):
        return None
    try:
        s2 = s.replace("Z", "+00:00")
        if "." in s2:
            head, rest = s2.split(".", 1)
            frac = ""
            tz = ""
            for i, ch in enumerate(rest):
                if ch.isdigit():
                    frac += ch
                else:
                    tz = rest[i:]
                    break
            s2 = head + "." + (frac[:6] or "0") + tz
        return datetime.fromisoformat(s2).timestamp()
    except Exception:
        return None


def _pt(ts):
    if not ts:
        return "unknown time"
    try:
        from zoneinfo import ZoneInfo
        return datetime.fromtimestamp(float(ts), ZoneInfo("America/Los_Angeles")).strftime("%b %-d, %-I:%M %p PT")
    except Exception:
        return time.strftime("%b %-d, %-I:%M %p PT", time.localtime(float(ts)))


def _age(seconds):
    if seconds is None:
        return "unknown"
    seconds = max(0, float(seconds))
    if seconds < 3600:
        return f"{seconds / 60:.0f} min"
    if seconds < 86400:
        return f"{seconds / 3600:.1f} h"
    return f"{seconds / 86400:.1f} days"


def _sym(rc, fallback="?"):
    rc = rc or {}
    return ST.clean_label(((rc.get("tokenMeta") or {}).get("symbol")) or rc.get("symbol") or fallback, 20)


def _supply_ui(rc):
    tok = (rc or {}).get("token") or {}
    sup = ST.fnum(tok.get("supply"))
    dec = int(ST.fnum(tok.get("decimals"), 0) or 0)
    if not sup:
        return None, dec
    return sup / (10 ** dec), dec


# ================================================================ #3 Dev-sell alerts
DEV_DROP_CREATOR_PCT = 20.0     # creator sold/moved >= 20% of what it held at the last check
DEV_DROP_TOP_PCT = 30.0         # top holder sold/moved >= 30% of what it held
DEV_MIN_SUPPLY_PCT = 0.5        # ...and the moved amount is >= 0.5% of total supply
TOP_HOLDERS_TRACKED = 3


def _devsell_load():
    try:
        with open(DEVSELL_STATE, encoding="utf-8") as fh:
            d = json.load(fh)
            return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _devsell_save(d):
    try:
        if len(d) > 300:
            d = dict(sorted(d.items(), key=lambda kv: kv[1].get("at", 0), reverse=True)[:300])
        tmp = DEVSELL_STATE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(d, fh)
        os.replace(tmp, DEVSELL_STATE)
    except Exception:
        pass


def _tracked_wallets(rc):
    """{wallet: {role, pct, amount_ui}} for the creator + up to 3 biggest non-LP holders."""
    out = {}
    supply_ui, dec = _supply_ui(rc)
    creator = (rc or {}).get("creator") or ""
    lps = _pool_like(rc)
    if creator:
        cb = ST.fnum((rc or {}).get("creatorBalance"), 0.0) or 0.0
        amt = cb / (10 ** dec)
        pct = (amt / supply_ui * 100.0) if supply_ui else 0.0
        out[creator] = {"role": "creator", "pct": round(pct, 3), "amount": amt}
    n_top = 0
    for h in ((rc or {}).get("topHolders") or []):
        if n_top >= TOP_HOLDERS_TRACKED:
            break
        if not isinstance(h, dict):
            continue
        owner = h.get("owner") or h.get("address") or ""
        if not owner or owner in lps or (h.get("address") or "") in lps:
            continue
        if owner == creator:
            continue
        n_top += 1
        out[owner] = {"role": f"top holder #{n_top}", "pct": round(ST.fnum(h.get("pct"), 0.0) or 0.0, 3),
                      "amount": ST.fnum(h.get("uiAmount"), 0.0) or 0.0}
    return out


def detect_dev_sells(prev, cur):
    """Pure comparison. prev/cur: {wallet: {role, pct, amount}}. Returns list of event dicts."""
    events = []
    for w, c in (cur or {}).items():
        p = (prev or {}).get(w)
        if not p:
            continue
        p_amt = float(p.get("amount") or 0.0)
        c_amt = float(c.get("amount") or 0.0)
        if p_amt <= 0 or c_amt >= p_amt:
            continue
        drop_pct = (p_amt - c_amt) / p_amt * 100.0
        supply_moved = max(0.0, float(p.get("pct") or 0.0) - float(c.get("pct") or 0.0))
        role = c.get("role") or p.get("role") or "holder"
        need = DEV_DROP_CREATOR_PCT if role == "creator" else DEV_DROP_TOP_PCT
        if drop_pct >= need and supply_moved >= DEV_MIN_SUPPLY_PCT:
            events.append({"wallet": w, "role": role, "drop_pct": round(drop_pct, 1),
                           "supply_moved_pct": round(supply_moved, 2),
                           "before_pct": round(float(p.get("pct") or 0.0), 2),
                           "after_pct": round(float(c.get("pct") or 0.0), 2),
                           "sold_out": c_amt <= p_amt * 0.01})
    return events


def dev_sell_check(mint, rc=None, state=None, persist=True):
    """Check a watched mint for creator / top-holder sells since the last check.
    Returns list of (kind, text) alert events. First sighting only records a baseline."""
    if not mint or mint == OFFICIAL:
        return []                      # official $CCAT is never used as a dev-sell warning example
    if rc is None or (not rc.get("creator") and not rc.get("topHolders")):
        rc = ST.rugcheck(mint)
    rc = _rc_holders(mint, rc) if isinstance(rc, dict) else rc
    if not isinstance(rc, dict) or not rc:
        return []
    cur = _tracked_wallets(rc)
    if not cur:
        return []
    own_state = state is None
    st = _devsell_load() if own_state else state
    prev = (st.get(mint) or {}).get("wallets")
    found = detect_dev_sells(prev, cur) if prev else []
    st[mint] = {"wallets": dict(cur), "at": time.time()}
    if persist and own_state:
        _devsell_save(st)
    events = []
    for e in found:
        who = "The creator (dev) wallet" if e["role"] == "creator" else f"A {e['role']}"
        verb = "sold or moved almost ALL of its tokens" if e["sold_out"] else f"sold or moved {e['drop_pct']:.0f}% of its tokens"
        icon = "🚨" if e["role"] == "creator" or e["sold_out"] else "⚠️"
        kind = "dev_sell" if e["role"] == "creator" else "top_sell"
        events.append((kind,
                       f"{icon} {who} {ST.short(e['wallet'], 4)} {verb} since the last check "
                       f"({e['before_pct']:.2f}% → {e['after_pct']:.2f}% of supply, about {e['supply_moved_pct']:.2f}% of supply moved)."))
    return events


# ================================================================ #11 Sell & Exit Check (/exit)
EXIT_SIZES_USD = (100, 500, 1000, 5000, 10000)


def _jup_quote(in_mint, out_mint, amount):
    url = f"{JUP_QUOTE}?inputMint={in_mint}&outputMint={out_mint}&amount={int(amount)}&slippageBps=300"
    for i in range(3):
        try:
            r = ST.S.get(url, timeout=10)
            if r.status_code == 200:
                return r.json(), None
            if r.status_code == 400:
                try:
                    return None, (r.json() or {}).get("errorCode") or "NO_ROUTES_FOUND"
                except Exception:
                    return None, "NO_ROUTES_FOUND"
            if r.status_code in (429, 500, 502, 503, 504) and i < 2:
                time.sleep(1.2 * (i + 1))
                continue
            return None, f"http_{r.status_code}"
        except Exception as e:
            if i < 2:
                time.sleep(0.8)
                continue
            return None, type(e).__name__
    return None, "busy"


def _lp_lock_summary(rc):
    best = None
    for m in ((rc or {}).get("markets") or []):
        lp = m.get("lp") or {}
        size = (ST.fnum(lp.get("quoteUSD"), 0.0) or 0.0) + (ST.fnum(lp.get("baseUSD"), 0.0) or 0.0)
        locked = ST.fnum(lp.get("lpLockedPct"))
        mt = m.get("marketType") or "?"
        if best is None or size > best[0]:
            best = (size, mt, locked)
    lockers = (rc or {}).get("lockers") or {}
    if best is None:
        return None, None, bool(lockers)
    return best[1], best[2], bool(lockers)


def _gecko_price(mint):
    """Fallback price/liquidity from GeckoTerminal pools (works for launchpad tokens DexScreener misses)."""
    def _f():
        try:
            r = ST.S.get(f"https://api.geckoterminal.com/api/v2/networks/solana/tokens/{mint}/pools", timeout=12)
            pools = (r.json() or {}).get("data") or [] if r.status_code == 200 else []
        except Exception:
            return {}
        best = {}
        for p in pools:
            a = p.get("attributes") or {}
            rel = ((p.get("relationships") or {}).get("base_token") or {}).get("data") or {}
            is_base = str(rel.get("id") or "").endswith(mint)
            pr = ST.fnum(a.get("base_token_price_usd") if is_base else a.get("quote_token_price_usd"))
            if not pr or pr <= 0:
                continue
            res = ST.fnum(a.get("reserve_in_usd")) or 0.0
            if not best or res > best.get("_res", 0.0):
                best = {"price": pr, "_res": res}
        if best:
            best["liq"] = best.pop("_res") or None
        return best
    try:
        return ST.cached("gt_px:" + mint, _f) or {}
    except Exception:
        return {}


def _rc_holders(mint, rc):
    """RugCheck sometimes returns a report with an empty topHolders list for very new tokens and the
    15-minute cache keeps it. Refetch once (uncached) when the holder list is empty."""
    rc = rc or {}
    if rc.get("topHolders"):
        return rc
    try:
        fresh = ST.get_json(f"https://api.rugcheck.xyz/v1/tokens/{mint}/report", timeout=15)
    except Exception:
        fresh = None
    if isinstance(fresh, dict) and fresh.get("topHolders"):
        return fresh
    return rc


def exit_info(mint):
    def _fetch():
        rc = _rc_holders(mint, ST.rugcheck(mint) or {})
        jt = ST.jup_token(mint) or {}
        dx = ST.dex_token(mint) or {}
        if not isinstance(jt, dict):
            jt = {}
        if not isinstance(dx, dict):
            dx = {}
        dec = None
        if jt.get("decimals") is not None:
            dec = int(jt["decimals"])
        elif (rc.get("token") or {}).get("decimals") is not None:
            dec = int(rc["token"]["decimals"])
        price = ST.fnum(jt.get("usdPrice")) or ST.fnum(dx.get("price_usd")) or ST.fnum(rc.get("price"))
        gt = _gecko_price(mint) if (not price or price <= 0 or not ST.fnum(dx.get("liquidity_usd"))) else {}
        if not price or price <= 0:
            price = gt.get("price")
        liq = ST.fnum(dx.get("liquidity_usd"))
        if liq is None:
            liq = gt.get("liq")
        if liq is None:
            liq = ST.fnum(jt.get("liquidity"))
        if liq is None:
            liq = ST.fnum(rc.get("totalMarketLiquidity"))
        launchpad = None
        if isinstance(rc.get("launchpad"), dict):
            launchpad = rc["launchpad"].get("name")
        elif jt.get("launchpad"):
            launchpad = jt.get("launchpad")
        supply_ui, _ = _supply_ui(rc)
        lps = _pool_like(rc)
        mtypes = [m.get("marketType") for m in (rc.get("markets") or []) if isinstance(m, dict)]
        dex_types = ("raydium", "raydium_cpmm", "orca", "meteora", "meteora_damm_v2", "meteoraDlmm", "pumpswap", "pump_fun_amm")
        on_curve = any(t in ("pump_fun", "launchlab", "meteora_dbc", "moonshot", "boop") for t in mtypes) and not any(t in dex_types for t in mtypes)
        curve_pct = None
        if on_curve and supply_ui:
            for h in (rc.get("topHolders") or []):
                if isinstance(h, dict) and ((h.get("owner") in lps) or ((h.get("address") or "") in lps)):
                    curve_pct = round(100.0 - (ST.fnum(h.get("pct"), 0.0) or 0.0), 1)
                    break
        out = {"ok": True, "mint": mint, "symbol": _sym(rc, jt.get("symbol") or dx.get("symbol") or "?"),
               "decimals": dec, "price": price, "liq": liq, "launchpad": launchpad, "on_curve": on_curve,
               "curve_sold_pct": curve_pct, "sizes": [], "buy_ok": None, "sell_back_ok": None,
               "transfer_fee_pct": None}
        tf = rc.get("transferFee") or {}
        if isinstance(tf, dict) and ST.fnum(tf.get("pct")):
            out["transfer_fee_pct"] = ST.fnum(tf.get("pct"))
        if dec is None or not price or price <= 0:
            out["ok"] = False
            out["error"] = "no_price"
            return out
        for usd_size in EXIT_SIZES_USD:
            raw = int(usd_size / price * (10 ** dec))
            if raw <= 0:
                continue
            q, err = _jup_quote(mint, SOL, raw)
            row = {"usd": usd_size, "ok": bool(q), "err": err}
            if q:
                imp = ST.fnum(q.get("priceImpactPct"))   # round 3: missing impact is unknown, not 0%
                row["impact_pct"] = round(imp * 100.0, 2) if imp is not None else None
                row["out_usd"] = ST.fnum(q.get("swapUsdValue"))
                row["route"] = ", ".join(sorted({(rp.get("swapInfo") or {}).get("label") or "?" for rp in (q.get("routePlan") or [])}))[:60]
            out["sizes"].append(row)
            time.sleep(0.25)
        sol_usd = None
        try:
            sol_usd = ST.fnum((ST.jup_token(SOL) or {}).get("usdPrice"))
        except Exception:
            sol_usd = None
        if sol_usd:
            bq, berr = _jup_quote(SOL, mint, int(100.0 / sol_usd * 1e9))
            out["buy_ok"] = bool(bq)
            if bq and bq.get("outAmount"):
                sq, serr = _jup_quote(mint, SOL, int(bq["outAmount"]))
                out["sell_back_ok"] = bool(sq)
                if sq:
                    back = ST.fnum(sq.get("swapUsdValue"))
                    if back is not None:
                        out["round_trip_back_usd"] = round(back, 2)
        mt, locked, has_lockers = _lp_lock_summary(rc)
        out["main_market"] = mt
        out["lp_locked_pct"] = locked
        out["has_lockers"] = has_lockers
        out["risks"] = [ST.clean_label(x.get("name"), 60) for x in (rc.get("risks") or []) if isinstance(x, dict)][:6]
        return out
    return ST.cached(f"exit:{mint}", _fetch)


def _impact_icon(p):
    if p is None:
        return "⚪"
    if p < 3:
        return "🟢"
    if p < 10:
        return "🟡"
    return "🔴"


def format_exit_report(info):
    if not info or not info.get("ok"):
        return "🚪 Couldn't get a price for that token right now, so the sell check can't run. Check the CA and try again in a minute. 🛡️"
    mint = info["mint"]
    sym = info["symbol"]
    sizes = info.get("sizes") or []
    sellable = [s for s in sizes if s.get("ok")]
    lines_sizes = []
    for s in sizes:
        if s.get("ok"):
            imp = s.get("impact_pct")
            got = s.get("out_usd")
            lines_sizes.append(f"{_impact_icon(imp)} Sell ~${s['usd']:,}: price impact {(f'{imp:.2f}%' if imp is not None else 'unknown')}" + (f" · you would get about ${got:,.2f}" if got else "") + (f" · via {s['route']}" if s.get("route") else ""))
        elif mint == OFFICIAL:
            why = "Jupiter has no quote right now (normal for a coin still on its launchpad curve)"
            lines_sizes.append(f"⚪ Sell ~${s['usd']:,}: {why}")
            continue
        else:
            why = "no sell route found" if s.get("err") in ("NO_ROUTES_FOUND", "TOKEN_NOT_TRADABLE", "COULD_NOT_FIND_ANY_ROUTE") else f"quote unavailable ({s.get('err')})"
            lines_sizes.append(f"🔴 Sell ~${s['usd']:,}: {why}")
    trap = bool(info.get("buy_ok") and info.get("sell_back_ok") is False) and mint != OFFICIAL
    if not sellable:
        if info.get("on_curve"):
            verdict = "🟡 Jupiter found no sell route at the tested sizes. This coin is still on its launchpad bonding curve, so sells may only work on the launchpad itself. Check carefully before buying. ⚠️"
        else:
            verdict = "🚫 No sell route was found for this token on Jupiter at any tested size. That can mean it can't be sold right now. Treat it as a possible sell trap. ⚠️"
    elif trap:
        verdict = "🚫 A buy quote worked but selling the same tokens back found no route. That's a classic can't-sell trap. ⚠️"
    elif mint != OFFICIAL and ((ST.fnum(info.get("transfer_fee_pct")) or 0) >= 10
                               or (info.get("round_trip_back_usd") is not None and info["round_trip_back_usd"] < 50)):
        verdict = ("🔴 Selling is possible but very costly: a big transfer fee or a $100 buy-and-sell-back that loses half "
                   "or more. Treat this as a trap. ⚠️")
    else:
        big = max(sellable, key=lambda s: s["usd"])
        worst = max((s.get("impact_pct") or 0.0) for s in sellable)
        if len(sellable) < len(sizes):
            verdict = "⚠️ Some bigger sells found no route. Small sells work, but large exits may fail or move the price a lot."
        elif worst >= 10:
            verdict = f"🔴 You can sell, but bigger sells move the price a lot (up to {worst:.1f}% impact at ~${big['usd']:,}). Getting out could cost real money."
        elif worst >= 3:
            verdict = f"🟡 You can sell, with moderate price impact (up to {worst:.1f}% at ~${big['usd']:,}). Sell in smaller pieces to lose less."
        elif ((ST.fnum(info.get("transfer_fee_pct")) or 0) >= 1
              or (info.get("round_trip_back_usd") is not None and info["round_trip_back_usd"] < 90)
              or any(s.get("impact_pct") is None for s in sellable)
              or (info.get("round_trip_back_usd") is None and mint != OFFICIAL)):
            # full code audit (Jan 1 2027): a transfer fee, a bad round trip or unknown impact is never green
            verdict = ("🟡 Sells found a route, but there's a catch: a transfer fee, a poor $100 buy-and-sell-back result, "
                       "or price impact we couldn't measure. Read the details below before buying. ⚠️")
        else:
            verdict = f"🟢 Selling looks smooth at every tested size (worst impact {worst:.2f}%). Liquidity is deep enough for these trade sizes."
    if mint == OFFICIAL:
        verdict = "Official Costco Cat ($CCAT) contract. Sell-impact quotes for standard sizes are below."
    lines = [f"🚪 Sell & Exit Check · ${sym}", "", verdict, "", "── Sell sizes (Jupiter quotes) ──"] + lines_sizes
    lines += ["", "── Technical Breakdown ──", f"• Token CA: {mint}",
              "• Price: " + (f"${info['price']:.8g}" if info.get("price") else "unknown") + " · Liquidity: " + (f"${info['liq']:,.0f}" if info.get("liq") is not None else "unknown")]
    if info.get("launchpad"):
        lines.append(f"• Launchpad: {info['launchpad']}" + (" · still on its bonding curve (not graduated to a DEX yet)" if info.get("on_curve") else ""))
    elif info.get("on_curve"):
        lines.append("• Launchpad coin · still on its bonding curve (not graduated to a DEX yet)")
    if info.get("curve_sold_pct") is not None:
        lines.append(f"• Bonding-curve progress (estimate): about {info['curve_sold_pct']:.1f}% of supply has left the curve account")
    if info.get("buy_ok") is not None:
        bad = "—" if mint == OFFICIAL else "❌"
        rt = "buy ✅" if info["buy_ok"] else f"buy {bad}" + (" (no Jupiter quote)" if mint == OFFICIAL and not info["buy_ok"] else "")
        sb = "sell back ✅" if info.get("sell_back_ok") else (f"sell back {bad}" if info.get("sell_back_ok") is False else "sell back n/a")
        extra = f" · $100 round trip returns about ${info['round_trip_back_usd']:.2f}" if info.get("round_trip_back_usd") is not None else ""
        lines.append(f"• Round-trip test (~$100): {rt} · {sb}{extra}")
    if info.get("transfer_fee_pct") and mint != OFFICIAL:
        lines.append(f"• ⚠️ Token-2022 transfer fee: {info['transfer_fee_pct']}% is taken on every transfer/sell")
    if info.get("main_market"):
        lp = info.get("lp_locked_pct")
        lines.append(f"• Main market: {info['main_market']}" + (f" · LP locked {lp:.0f}%" if isinstance(lp, (int, float)) and mint != OFFICIAL else "") + (" · lockers found" if info.get("has_lockers") else ""))
    if info.get("risks") and mint != OFFICIAL:
        lines.append("• RugCheck flags: " + "; ".join(info["risks"]))
    lines += ["", "Quotes are estimates at this moment and change fast. 🚪",
              f"🔎 Verify: jup.ag/swap/SOL-{mint}", f"⚠️ Checked {ST.pt_time()}. {DISCLAIMER}"]
    return ST.safe_reply("\n".join(lines), "🚪 Couldn't format the exit check safely. Verify on jup.ag.")


def exit_reply(raw, resolver=None):
    if not (raw or "").strip():
        return "🚪 Sell & Exit Check: add a Solana contract address.\nExample: /exit EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH\nShows if a coin can be sold and how much each sell size moves the price."
    mint = resolve_mint(raw, resolver)
    if not mint:
        return "🚪 Please pass a valid Solana token contract address (or $TICKER). Example: /exit <CA>"
    return format_exit_report(exit_info(mint))


# ================================================================ #12 Fresh-Wallet Radar (/fresh)
FRESH_MAX_SIGS = 25
FRESH_MAX_AGE_BEFORE_LAUNCH = 48 * 3600
FRESH_HOLDERS = 8


def _wallet_history(owner):
    sigs, err = ST.rpc2("getSignaturesForAddress", [owner, {"limit": 1000}], timeout=12, tries=2)
    if sigs is None:
        return {"ok": False, "error": err or "rpc_busy"}
    n = len(sigs)
    if n == 0:
        return {"ok": True, "tx_count": 0, "first_ts": None, "truncated": False, "funder": None}
    oldest = sigs[-1]
    truncated = n >= 1000
    funder = None
    if not truncated and n <= 200:
        tx, _ = ST.rpc2("getTransaction", [oldest.get("signature"), {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}], timeout=12, tries=2)
        if tx:
            funder, _sol = P7._extract_sol_funder(tx, owner)
    return {"ok": True, "tx_count": n, "first_ts": oldest.get("blockTime"), "truncated": truncated, "funder": funder}


def fresh_info(mint):
    def _fetch():
        rc = _rc_holders(mint, ST.rugcheck(mint) or {})
        if not rc:
            return {"ok": False, "mint": mint, "error": "rugcheck_unavailable"}
        jt = ST.jup_token(mint) or {}
        if not isinstance(jt, dict):
            jt = {}
        launch_ts = _iso_ts(jt.get("createdAt")) or _iso_ts((jt.get("firstPool") or {}).get("createdAt")) or _iso_ts(rc.get("detectedAt"))
        creator = rc.get("creator") or ""
        lps = _pool_like(rc)
        cands, seen = [], set()
        for h in (rc.get("topHolders") or []):
            if not isinstance(h, dict):
                continue
            owner = h.get("owner") or h.get("address") or ""
            if not owner or owner in seen or owner in lps or (h.get("address") or "") in lps or owner == creator:
                continue
            if not ST.valid_pubkey(owner):
                continue
            if (ST.fnum(h.get("pct"), 0.0) or 0.0) <= 0.0 and (ST.fnum(h.get("uiAmount"), 0.0) or 0.0) <= 0.0:
                continue          # wallets that already sold out are not current holders
            seen.add(owner)
            cands.append({"wallet": owner, "pct": round(ST.fnum(h.get("pct"), 0.0) or 0.0, 3), "insider": bool(h.get("insider"))})
            if len(cands) >= FRESH_HOLDERS:
                break
        rows, limited = [], False
        for i_c, c in enumerate(cands):
            h = _wallet_history(c["wallet"])
            if not h.get("ok"):
                limited = True
                rows.append(dict(c, status="unknown"))
                if "429" in str(h.get("error") or ""):
                    # K2 review fix: holders skipped after a 429 are still part of the sample (counted as unknown).
                    rows.extend(dict(cc, status="unknown") for cc in cands[i_c + 1:])
                    break
                continue
            first = h.get("first_ts")
            age_before = (launch_ts - first) if (launch_ts and first) else None
            fresh = (not h["truncated"]) and h["tx_count"] <= FRESH_MAX_SIGS and (
                age_before is None or age_before <= FRESH_MAX_AGE_BEFORE_LAUNCH)
            rows.append(dict(c, status="fresh" if fresh else "established", tx_count=h["tx_count"], truncated=h["truncated"],
                             first_ts=first, wallet_age_before_launch=age_before, funder=h.get("funder")))
            time.sleep(0.2)
        fresh_rows = [r for r in rows if r.get("status") == "fresh"]
        funders = {}
        for r in fresh_rows:
            if r.get("funder"):
                funders.setdefault(r["funder"], []).append(r["wallet"])
        shared = {f: ws for f, ws in funders.items() if len(ws) >= 2}
        creator_funded = [r["wallet"] for r in fresh_rows if r.get("funder") and r["funder"] == creator]
        return {"ok": True, "mint": mint, "symbol": _sym(rc), "creator": creator, "launch_ts": launch_ts,
                "rows": rows, "checked": len([r for r in rows if r.get("status") != "unknown"]),
                "sampled": len(cands),
                "fresh": fresh_rows, "fresh_pct": round(sum(r["pct"] for r in fresh_rows), 2),
                "shared_funders": shared, "creator_funded": creator_funded, "rpc_limited": limited}
    return ST.cached(f"fresh:{mint}", _fetch)


def format_fresh_report(info):
    if not info or not info.get("ok"):
        return "🐣 Couldn't load holder data for that token right now. Please check the CA and try again in a minute. 🛡️"
    mint = info["mint"]
    sym = info["symbol"]
    fresh = info.get("fresh") or []
    checked = info.get("checked") or 0
    shared = info.get("shared_funders") or {}
    cf = info.get("creator_funded") or []
    if mint == OFFICIAL:
        verdict = "Official Costco Cat ($CCAT) contract. Fresh-wallet details for its top holders are below."
    elif checked == 0:
        verdict = ("⚪ No current top holders could be checked for this token yet. It may be brand new, most early buyers "
                   "may have sold already, or the holder list wasn't available. Try again in a few minutes.")
    elif shared or cf:
        bits = []
        if shared:
            bits.append(f"{sum(len(v) for v in shared.values())} of them were funded by the SAME wallet")
        if cf:
            bits.append(f"{len(cf)} were funded by the creator")
        verdict = (f"🚩 {len(fresh)} of {checked} top holders are brand-new wallets, and " + " and ".join(bits)
                   + ". 👀 That pattern often means one person is hiding behind many fresh wallets. Be extra careful.")
    elif len(fresh) >= 3 or info.get("fresh_pct", 0) >= 15:
        verdict = (f"⚠️ {len(fresh)} of {checked} top holders are brand-new wallets holding about {info.get('fresh_pct', 0):.1f}% of supply. "
                   "Fresh wallets aren't proof of anything by themselves, but a lot of them is worth a closer look.")
    else:
        verdict = (f"🟢 Only {len(fresh)} of {checked} top holders look like brand-new wallets. "
                   "No shared-funder cluster showed up among them.")
        # K2 review fix: never green when RPC was rate-limited or fewer than half the sampled holders were checked.
        sampled = int(info.get("sampled") or len(info.get("rows") or []) or checked)
        if info.get("rpc_limited") or (sampled and checked < 0.5 * sampled) or checked < sampled:
            why = "public Solana RPC was busy / rate-limited" if info.get("rpc_limited") else "some holders couldn't be read"
            verdict = (f"🟡 Partial check: {checked} of {sampled} sampled top holders could be checked ({why}). "
                       f"Of those, {len(fresh)} look like brand-new wallets. This is not a clean result; try again in a minute for fuller coverage.")
    lines = [f"🐣 Fresh-Wallet Radar · ${sym}", "", verdict, "", "── Top holders checked ──"]
    labels = {"fresh": "🐣 FRESH", "established": "✅ established", "unknown": "❔ unknown (RPC busy)"}
    for i, r in enumerate(info.get("rows") or [], 1):
        extra = ""
        if r.get("status") in ("fresh", "established"):
            extra = f" · {r.get('tx_count')}{'+' if r.get('truncated') else ''} txs"
            if r.get("first_ts"):
                extra += f" · first seen {_pt(r['first_ts'])}"
            if r.get("wallet_age_before_launch") is not None and r.get("status") == "fresh":
                ab = r["wallet_age_before_launch"]
                extra += f" · wallet born {_age(ab)} before launch" if ab >= 0 else f" · wallet born {_age(-ab)} after launch"
        lines.append(f"{i}. {ST.short(r['wallet'], 4)} · {r['pct']:.2f}% · {labels[r.get('status', 'unknown')]}{extra}")
    lines += ["", "── Technical Breakdown ──", f"• Token CA: {mint}",
              f"• Launch time: {_pt(info.get('launch_ts'))}",
              f"• Fresh = {FRESH_MAX_SIGS} or fewer lifetime transactions, and first activity within 48h before launch (or later)",
              f"• Fresh holders' combined share: {info.get('fresh_pct', 0):.2f}%"]
    for f, ws in (list(shared.items())[:3] if mint != OFFICIAL else []):
        lines.append(f"• 🚩 Shared funder {ST.short(f, 4)} → {len(ws)} fresh holders")
    if info.get("rpc_limited"):
        lines.append("• ℹ️ Public Solana RPC was busy for part of this scan; partial results shown.")
    lines += ["", f"🔎 Verify: rugcheck.xyz/tokens/{mint}", f"⚠️ Checked {ST.pt_time()}. {DISCLAIMER}"]
    return ST.safe_reply("\n".join(lines), f"🐣 Couldn't format the fresh-wallet check safely. Verify: rugcheck.xyz/tokens/{mint}")


def fresh_reply(raw, resolver=None):
    if not (raw or "").strip():
        return "🐣 Fresh-Wallet Radar: add a Solana contract address.\nExample: /fresh EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH\nShows how many top holders are brand-new wallets and whether they share a funder."
    mint = resolve_mint(raw, resolver)
    if not mint:
        return "🐣 Please pass a valid Solana token contract address (or $TICKER). Example: /fresh <CA>"
    return format_fresh_report(fresh_info(mint))


# ================================================================ #7 Daily Launch Check (/launchcheck)
def _watched_mints(limit=5):
    try:
        import sqlite3
        con = sqlite3.connect(os.path.join(HERE, "watch_bot.sqlite"), timeout=5)
        rows = [r[0] for r in con.execute("SELECT DISTINCT mint FROM watches ORDER BY id DESC LIMIT ?", (limit,))]
        con.close()
        return rows
    except Exception:
        return []


def launchcheck_info(max_new=8, include_watched=True):
    recent = ST.get_json(JUP_RECENT, timeout=12) or []
    rc_new = ST.get_json(RC_NEW, timeout=12) or []
    items, seen = [], set()
    for x in recent if isinstance(recent, list) else []:
        m = x.get("id")
        if m and m not in seen:
            seen.add(m)
            items.append({"mint": m, "symbol": x.get("symbol"), "dev_mints": (x.get("audit") or {}).get("devMints")})
    for x in rc_new if isinstance(rc_new, list) else []:
        m = x.get("mint")
        if m and m not in seen:
            seen.add(m)
            items.append({"mint": m, "symbol": x.get("symbol"), "dev_mints": None})
    new_items = [dict(i, source="new") for i in items if i["mint"] != OFFICIAL][:max_new]
    watched = []
    if include_watched:
        for m in _watched_mints(4):
            if m not in seen and m != OFFICIAL:
                seen.add(m)
                watched.append({"mint": m, "symbol": None, "dev_mints": None, "source": "watched"})
    results = []
    for it in new_items + watched:
        m = it["mint"]
        try:
            data = ST.scan_info(m)
            sc = ST.scan_score(data)
        except Exception:
            data, sc = {}, {"score": None, "band_icon": "⚪", "band_label": "no data", "flags": []}
        rc = ST.rugcheck(m) or {}
        mt, locked, has_lockers = _lp_lock_summary(rc)
        bn = data.get("bundle") or {}
        pools = _pool_like(rc)
        big = None
        for h in (rc.get("topHolders") or []):
            if not isinstance(h, dict):
                continue
            o = h.get("owner") or h.get("address") or ""
            if o in pools or (h.get("address") or "") in pools or (rc.get("creator") and o == rc.get("creator")):
                continue
            hp = ST.fnum(h.get("pct"), 0.0) or 0.0
            if hp <= 0:
                continue
            if big is None or hp > (ST.fnum(big.get("pct"), 0.0) or 0.0):
                big = h
        if big is None and not rc.get("topHolders") and isinstance(bn, dict):
            big = bn.get("biggest")
            if isinstance(big, dict) and ((big.get("owner") or "") in pools or (big.get("address") or "") in pools):
                big = None
        bundled = bool((bn.get("insider_now_pct") or 0) >= 10 or (isinstance(big, dict) and (ST.fnum(big.get("pct"), 0) or 0) >= 20)
                       or (rc.get("graphInsidersDetected") or 0) > 0 or (rc.get("insiderNetworks") or []))
        dev_mints = it.get("dev_mints")
        repeat = bool((ST.fnum(dev_mints, 0) or 0) >= 3 or any("history" in (r.get("name") or "").lower() for r in (rc.get("risks") or []) if isinstance(r, dict)))
        liq = ST.fnum(rc.get("totalMarketLiquidity"))
        score = sc.get("score")
        if m == OFFICIAL and score is not None:
            score = max(score, 85)
        results.append({"mint": m, "symbol": ST.clean_label(it.get("symbol") or _sym(rc), 14), "source": it["source"],
                        "score": score, "band_icon": sc.get("band_icon"), "band_label": sc.get("band_label"),
                        "liq": liq, "market": mt, "lp_locked_pct": locked, "has_lockers": has_lockers,
                        "bundled": bundled, "repeat_creator": repeat, "dev_mints": dev_mints,
                        "rugged": bool(rc.get("rugged")), "flags": sc.get("flags") or []})
        time.sleep(0.3)
    return {"ok": bool(results), "results": results, "n_new": len(new_items), "n_watched": len(watched)}


def format_launchcheck(info):
    res = (info or {}).get("results") or []
    if not res:
        return "🚀 Daily Launch Check: the free launch feeds didn't answer right now. Please try again in a few minutes. 🛡️"
    new = [r for r in res if r["source"] == "new"]
    n = len(new)
    bundled = sum(1 for r in new if r["bundled"])
    repeat = sum(1 for r in new if r["repeat_creator"])
    low = sum(1 for r in new if isinstance(r["score"], (int, float)) and r["score"] < 60)
    lines = ["🚀 Daily Launch Check · newest Solana launches 🐾", "",
             f"👀 We checked {n} of the newest launches" + (f" plus {info.get('n_watched')} watched token(s)" if info.get("n_watched") else "") + ".",
             f"📦 {bundled} of {n} look bundled or insider-heavy · 🔁 {repeat} of {n} come from repeat creators · 🚩 {low} of {n} scored under 60/100.",
             "", "── Each token ──"]
    for r in res:
        icon = r.get("band_icon") or "⚪"
        sc = f"{r['score']}/100" if isinstance(r.get("score"), (int, float)) else "n/a"
        tags = []
        if r["bundled"]:
            tags.append("📦 bundled/insiders")
        if r["repeat_creator"]:
            dm = r.get("dev_mints")
            tags.append("🔁 repeat creator" + (f" ({int(dm)} launches)" if isinstance(dm, (int, float)) and dm >= 3 else ""))
        if r["rugged"]:
            tags.append("🚩 flagged as drained by RugCheck")
        liq = f"liq ${r['liq']:,.0f}" if isinstance(r.get("liq"), (int, float)) else "liq n/a"
        lp = f" · LP locked {r['lp_locked_pct']:.0f}%" if isinstance(r.get("lp_locked_pct"), (int, float)) else ""
        src = " · watched" if r["source"] == "watched" else ""
        lines.append(f"{icon} ${r['symbol']} · {sc} · {liq}{lp}{src}" + (" · " + ", ".join(tags) if tags else ""))
        lines.append(f"    {r['mint']}")
    lines += ["", "Scores come from the /scan 0-100 Safety Report. Low scores mean more warning signs, not a prediction.",
              f"⚠️ Checked {ST.pt_time()}. {DISCLAIMER}"]
    txt = "\n".join(lines)
    if len(txt) > 4000:
        txt = txt[:3900].rsplit("\n", 1)[0] + "\n… (trimmed)"
    return ST.safe_reply(txt, "🚀 Couldn't format the Launch Check safely. Try /scan <CA> on a token instead.")


def launchcheck_reply(arg=""):
    return format_launchcheck(launchcheck_info())


def save_launchcheck():
    txt = launchcheck_reply()
    os.makedirs(LAUNCHCHECK_DIR, exist_ok=True)
    day = time.strftime("%Y-%m-%d", time.localtime())
    path = os.path.join(LAUNCHCHECK_DIR, f"launchcheck_{day}.txt")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(txt + "\n")
    with open(os.path.join(LAUNCHCHECK_DIR, "latest.txt"), "w", encoding="utf-8") as fh:
        fh.write(txt + "\n")
    return path, txt


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)
    if a[0] == "launchcheck":
        if "--save" in a:
            p, t = save_launchcheck()
            print(t)
            print(f"\n[saved {p}]")
        else:
            print(launchcheck_reply())
    elif a[0] == "exit" and len(a) > 1:
        print(exit_reply(" ".join(a[1:])))
    elif a[0] == "fresh" and len(a) > 1:
        print(fresh_reply(" ".join(a[1:])))
    elif a[0] == "devsell" and len(a) > 1:
        print(json.dumps(dev_sell_check(a[1], persist=False), indent=1))
    else:
        print(__doc__)
        sys.exit(2)
