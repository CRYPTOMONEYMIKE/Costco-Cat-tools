"""Phase 14A — /polycheck <polymarket_url | slug | 0xWallet> (Polymarket Market & Fresh-Wallet Check).

Queries Polymarket's free public APIs:
  * Gamma API: https://gamma-api.polymarket.com/markets/slug/<slug> & /events?slug=<slug>
  * Data API v2: https://data-api.polymarket.com/v2/holders, /v2/trades, /v2/positions, /v2/activity
    (Note: Data API v1 is retired with HTTP 410; this module strictly uses v2.)

Informational only — never an accusation.
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
from typing import Any, Callable

from .net import HttpError, fetch_json
from .safety import (
    NFA_LINE,
    enforce_telegram_cap,
    fmt_usd,
    format_iso_pt,
    format_ts_pt,
    guard_input,
    is_valid_evm_address,
    now_pt_str,
    sanitize_display_text,
    short_addr,
)

GAMMA_BASE = "https://gamma-api.polymarket.com"
DATA_V2_BASE = "https://data-api.polymarket.com/v2"
ALLOWED_POLY_HOSTS = frozenset({"gamma-api.polymarket.com", "data-api.polymarket.com"})

_SLUG_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{2,150}$")
_AMBIGUITY_PATTERNS = (
    "sole discretion",
    "at its discretion",
    "consensus of credible",
    "generally accepted",
    "ambiguous",
    "subjective",
    "good faith determination",
)

THIN_LIQUIDITY_USD = 25_000.0
TOP5_CONCENTRATION_PCT = 60.0
SINGLE_HOLDER_CONCENTRATION_PCT = 30.0
FRESH_ACTIVITY_MAX = 5
FRESH_AGE_DAYS = 7
MAX_FRESH_SPOTCHECKS = 3


def _to_float(val: Any, default: float = 0.0) -> float:
    try:
        if val is None or val == "":
            return default
        return float(val)
    except (TypeError, ValueError):
        return default


def _parse_json_list(val: Any) -> list[Any]:
    if isinstance(val, list):
        return val
    if isinstance(val, str):
        try:
            parsed = json.loads(val)
            if isinstance(parsed, list):
                return parsed
        except Exception:
            pass
    return []


def _parse_target(raw_input: str | None) -> tuple[str | None, str | None, str | None]:
    """Return (mode, value, error). mode is 'wallet' or 'market'."""
    if not raw_input:
        return None, None, "missing_input"
    text = raw_input.strip()
    if text.lower().startswith("/polycheck"):
        text = text[len("/polycheck"):].strip()
    parts = text.split()
    if not parts:
        return None, None, "missing_input"
    cand = parts[0].strip()

    if is_valid_evm_address(cand):
        return "wallet", cand.lower(), None

    # Polymarket URL parsing
    if "://" in cand or cand.lower().startswith("polymarket.com/"):
        url_str = cand if "://" in cand else "https://" + cand
        parsed = urllib.parse.urlparse(url_str)
        host = (parsed.hostname or "").lower().rstrip(".")
        if host not in ("polymarket.com", "www.polymarket.com"):
            return None, None, "non_polymarket_url"
        segs = [s for s in parsed.path.split("/") if s]
        # /event/<event-slug> or /event/<event-slug>/<market-slug> or /market/<slug>
        if len(segs) >= 2 and segs[0].lower() in ("event", "market", "markets"):
            slug = segs[-1]
            if _SLUG_RE.match(slug):
                return "market", slug, None
        return None, None, "invalid_polymarket_url"

    if _SLUG_RE.match(cand):
        return "market", cand, None

    return None, None, "invalid_input"


def _default_fetcher(url: str) -> Any:
    return fetch_json(url, allowed_hosts=ALLOWED_POLY_HOSTS)


def _fetch_market_by_slug(slug: str, fetch: Callable[[str], Any]) -> tuple[dict[str, Any] | None, int, str | None]:
    """Return (market_dict, event_market_count, error_note)."""
    encoded = urllib.parse.quote(slug, safe="-_")
    try:
        m = fetch(f"{GAMMA_BASE}/markets/slug/{encoded}")
        if isinstance(m, dict) and (m.get("conditionId") or m.get("question")):
            return m, 1, None
    except HttpError as e:
        if e.code != "not_found":
            return None, 0, e.message
    except Exception:
        pass

    # Fallback: event slug
    try:
        ev_list = fetch(f"{GAMMA_BASE}/events?slug={encoded}")
        if isinstance(ev_list, list) and ev_list:
            ev = ev_list[0]
            if isinstance(ev, dict):
                markets = ev.get("markets") or []
                if isinstance(markets, list) and markets:
                    # Pick highest volume active market (or first)
                    valid = [mk for mk in markets if isinstance(mk, dict)]
                    if valid:
                        valid.sort(key=lambda mk: _to_float(mk.get("volumeNum") or mk.get("volume")), reverse=True)
                        return valid[0], len(valid), None
    except HttpError as e:
        return None, 0, e.message
    except Exception:
        return None, 0, "Gamma API lookup failed"

    return None, 0, "Market or event slug not found on Polymarket"


def _check_market(
    slug: str,
    fetch: Callable[[str], Any],
    *,
    now_ts: float | None = None,
) -> dict[str, Any]:
    now_val = now_ts if now_ts is not None else time.time()
    market, event_count, err_note = _fetch_market_by_slug(slug, fetch)
    if market is None:
        msg = (
            f"🎯 Polymarket Check — {sanitize_display_text(slug, 60)}\n\n"
            f"⚠️ Could not load that Polymarket market ({err_note or 'not found'}).\n"
            "Double-check the Polymarket URL or market slug and try again. 🔄\n\n"
            + NFA_LINE
        )
        return {"ok": False, "mode": "market", "slug": slug, "error": "not_found", "text": enforce_telegram_cap(msg)}

    question = sanitize_display_text(market.get("question") or slug, 140)
    cond_id = str(market.get("conditionId") or "")
    outcomes = _parse_json_list(market.get("outcomes"))
    prices = [_to_float(p) for p in _parse_json_list(market.get("outcomePrices"))]
    volume = _to_float(market.get("volumeNum") if market.get("volumeNum") is not None else market.get("volume"))
    liquidity = _to_float(market.get("liquidityNum") if market.get("liquidityNum") is not None else market.get("liquidity"))
    end_date = format_iso_pt(market.get("endDate"))
    description = str(market.get("description") or "")
    res_source = str(market.get("resolutionSource") or "").strip()

    coverage_notes: list[str] = []
    holders_groups: list[dict[str, Any]] = []
    trades: list[dict[str, Any]] = []

    if cond_id:
        q_cond = urllib.parse.quote(cond_id, safe="")
        try:
            h_resp = fetch(f"{DATA_V2_BASE}/holders?condition={q_cond}&limit=20")
            holders_groups = (h_resp.get("data") or []) if isinstance(h_resp, dict) else []
        except HttpError as e:
            coverage_notes.append(f"Holders unavailable ({e.message})")
        except Exception:
            coverage_notes.append("Holders unavailable")

        try:
            t_resp = fetch(f"{DATA_V2_BASE}/trades?condition={q_cond}&limit=50")
            trades = (t_resp.get("data") or []) if isinstance(t_resp, dict) else []
        except HttpError as e:
            coverage_notes.append(f"Recent trades unavailable ({e.message})")
        except Exception:
            coverage_notes.append("Recent trades unavailable")
    else:
        coverage_notes.append("Missing conditionId; skipped holders & trades lookup")

    # Analyze holder concentration per outcome side
    holder_stats: list[dict[str, Any]] = []
    max_top5_pct = 0.0
    max_top1_pct = 0.0
    for grp in holders_groups:
        if not isinstance(grp, dict):
            continue
        h_list = [h for h in (grp.get("holders") or []) if isinstance(h, dict)]
        if not h_list:
            continue
        amounts = sorted((_to_float(h.get("amount")) for h in h_list), reverse=True)
        total_amt = sum(amounts)
        if total_amt <= 0:
            continue
        top5_pct = sum(amounts[:5]) / total_amt * 100.0
        top1_pct = amounts[0] / total_amt * 100.0
        max_top5_pct = max(max_top5_pct, top5_pct)
        max_top1_pct = max(max_top1_pct, top1_pct)
        out_idx = h_list[0].get("outcome_index")
        label = outcomes[out_idx] if (isinstance(out_idx, int) and 0 <= out_idx < len(outcomes)) else f"Side {out_idx}"
        holder_stats.append({
            "side": sanitize_display_text(label, 20),
            "sampled_holders": len(h_list),
            "top1_pct": top1_pct,
            "top5_pct": top5_pct,
        })

    # Analyze recent trades & spot-check top large recent traders for fresh-wallet cues
    wallet_trade_usd: dict[str, float] = {}
    total_recent_usd = 0.0
    for tr in trades:
        if not isinstance(tr, dict):
            continue
        usd = _to_float(tr.get("size")) * _to_float(tr.get("price"))
        w = str(tr.get("proxy_wallet") or "").lower()
        total_recent_usd += usd
        if is_valid_evm_address(w):
            wallet_trade_usd[w] = wallet_trade_usd.get(w, 0.0) + usd

    fresh_large_traders: list[dict[str, Any]] = []
    large_candidates = sorted(
        [(w, usd) for w, usd in wallet_trade_usd.items() if usd >= 500.0],
        key=lambda x: x[1],
        reverse=True,
    )[:MAX_FRESH_SPOTCHECKS]

    for w, usd in large_candidates:
        try:
            act_resp = fetch(f"{DATA_V2_BASE}/activity?user={w}&limit=20")
            acts = (act_resp.get("data") or []) if isinstance(act_resp, dict) else []
            ts_list = [int(a["timestamp"]) for a in acts if isinstance(a, dict) and isinstance(a.get("timestamp"), (int, float))]
            age_days = ((now_val - min(ts_list)) / 86400.0) if ts_list else 0.0
            if len(acts) <= FRESH_ACTIVITY_MAX or (ts_list and age_days < FRESH_AGE_DAYS):
                fresh_large_traders.append({
                    "wallet": w,
                    "recent_usd": usd,
                    "activity_count": len(acts),
                    "age_days": max(0.0, age_days),
                })
        except Exception:
            coverage_notes.append(f"Fresh-wallet check skipped for {short_addr(w)}")

    # Risk / research flags
    risk_flags: list[str] = []
    if liquidity < THIN_LIQUIDITY_USD:
        risk_flags.append(
            f"Thin liquidity ({fmt_usd(liquidity)}): big orders can move the odds sharply and make exits costly."
        )

    desc_low = description.lower()
    matched_ambig = [kw for kw in _AMBIGUITY_PATTERNS if kw in desc_low]
    if matched_ambig or (not res_source and len(description) < 40):
        cue = f"wording '{matched_ambig[0]}'" if matched_ambig else "no explicit resolution source listed"
        risk_flags.append(
            f"Resolution-rule check: {cue} — read the exact settlement rules before betting."
        )

    if max_top1_pct >= SINGLE_HOLDER_CONCENTRATION_PCT:
        risk_flags.append(
            f"Concentrated holder: #1 sampled holder owns {max_top1_pct:.0f}% of top-20 sampled shares on one side."
        )
    elif max_top5_pct >= TOP5_CONCENTRATION_PCT:
        risk_flags.append(
            f"Top-5 concentration: top 5 holders own {max_top5_pct:.0f}% of sampled top-20 shares on one side."
        )

    if fresh_large_traders:
        fl = fresh_large_traders[0]
        risk_flags.append(
            f"Fresh-wallet activity cue: {len(fresh_large_traders)} large recent trader(s) "
            f"(e.g. {short_addr(fl['wallet'])}, {fmt_usd(fl['recent_usd'])} recent) have low history "
            f"({fl['activity_count']} sampled activities, ~{fl['age_days']:.1f}d). Informational only."
        )

    if len(risk_flags) >= 2:
        badge = "🟡 ELEVATED CAUTION"
        summary_line = (
            "Multiple market-structure cues popped up (thin liquidity, concentrated holders, resolution wording, "
            "or fresh-wallet bets). Double-check the rules and order book before putting money in."
        )
    elif risk_flags:
        badge = "🟡 WATCH"
        summary_line = "One notable market-structure cue showed up below — worth a quick read before trading."
    else:
        badge = "🟢 HEALTHY MARKET STRUCTURE"
        summary_line = (
            "Solid liquidity and no major fresh-wallet or concentration flags showed up in the sampled Polymarket data."
        )

    odds_parts = []
    for i, out_name in enumerate(outcomes[:4]):
        p = prices[i] * 100.0 if i < len(prices) else 0.0
        odds_parts.append(f"{sanitize_display_text(out_name, 16)}: {p:.1f}%")
    odds_str = " | ".join(odds_parts) if odds_parts else "n/a"

    lines = [
        f"🎯 Polymarket Market Check — {badge}",
        f"Question: {question}",
        "",
        "💡 Plain-English Summary:",
        f"• {summary_line}",
        f"• Implied Odds: {odds_str} 📊",
        f"• Volume: {fmt_usd(volume)} | Liquidity: {fmt_usd(liquidity)} | Ends: {end_date}",
    ]

    if risk_flags:
        lines.append("")
        lines.append("🚩 Market & Fresh-Wallet Cues:")
        for rf in risk_flags:
            lines.append(f"• {rf}")

    lines.append("")
    lines.append("🔎 Technical Details:")
    lines.append(f"• Slug: {sanitize_display_text(market.get('slug') or slug, 80)}")
    if event_count > 1:
        lines.append(f"• Event note: this event has {event_count} sub-markets; showing the highest-volume market.")
    if cond_id:
        lines.append(f"• Condition ID: {short_addr(cond_id, 8)}")
    if holder_stats:
        for hs in holder_stats[:2]:
            lines.append(
                f"• Holders ({hs['side']}, top {hs['sampled_holders']} sampled): "
                f"#1 = {hs['top1_pct']:.1f}% | Top 5 = {hs['top5_pct']:.1f}%"
            )
    lines.append(
        f"• Recent Trades Sampled: {len(trades)} trade(s) totaling {fmt_usd(total_recent_usd)} "
        f"across {len(wallet_trade_usd)} unique wallet(s)"
    )
    if fresh_large_traders:
        lines.append(
            "• Fresh Large Traders Spot-Checked: "
            + ", ".join(
                f"{short_addr(f['wallet'])} ({fmt_usd(f['recent_usd'])}, {f['activity_count']} acts)"
                for f in fresh_large_traders
            )
        )
    if coverage_notes:
        lines.append(f"• Partial Coverage: {'; '.join(coverage_notes)}")
    else:
        lines.append("• Coverage: Full (Gamma API + Data API v2 holders & trades)")
    lines.append(f"• Checked: {now_pt_str()}")
    lines.append("")
    lines.append(NFA_LINE)

    return {
        "ok": True,
        "mode": "market",
        "slug": market.get("slug") or slug,
        "question": question,
        "condition_id": cond_id,
        "odds": odds_parts,
        "volume_usd": volume,
        "liquidity_usd": liquidity,
        "holder_stats": holder_stats,
        "fresh_large_traders": fresh_large_traders,
        "risk_flags": risk_flags,
        "coverage_notes": coverage_notes,
        "text": enforce_telegram_cap("\n".join(lines)),
    }


def _check_wallet(
    address: str,
    fetch: Callable[[str], Any],
    *,
    now_ts: float | None = None,
) -> dict[str, Any]:
    now_val = now_ts if now_ts is not None else time.time()
    coverage_notes: list[str] = []
    positions: list[dict[str, Any]] = []
    activities: list[dict[str, Any]] = []

    pos_ok = False
    act_ok = False

    try:
        p_resp = fetch(f"{DATA_V2_BASE}/positions?user={address}&limit=25")
        positions = (p_resp.get("data") or []) if isinstance(p_resp, dict) else []
        pos_ok = True
    except HttpError as e:
        coverage_notes.append(f"Positions unavailable ({e.message})")
    except Exception:
        coverage_notes.append("Positions unavailable")

    try:
        a_resp = fetch(f"{DATA_V2_BASE}/activity?user={address}&limit=50")
        activities = (a_resp.get("data") or []) if isinstance(a_resp, dict) else []
        act_ok = True
    except HttpError as e:
        coverage_notes.append(f"Activity unavailable ({e.message})")
    except Exception:
        coverage_notes.append("Activity unavailable")

    if not pos_ok and not act_ok:
        msg = (
            f"🎯 Polymarket Wallet Check — {short_addr(address, 6)}\n\n"
            "⚠️ Could not reach Polymarket Data API v2 right now.\n"
            "Details: " + "; ".join(coverage_notes) + "\n\n"
            + NFA_LINE
        )
        return {"ok": False, "mode": "wallet", "address": address, "error": "api_unavailable", "text": enforce_telegram_cap(msg)}

    open_pos = [
        p for p in positions
        if isinstance(p, dict) and (_to_float(p.get("current_value")) > 0 or str(p.get("status") or "").upper() == "OPEN")
    ]
    open_pos.sort(key=lambda p: _to_float(p.get("current_value")), reverse=True)

    total_val = sum(_to_float(p.get("current_value")) for p in open_pos)
    total_cost = sum(_to_float(p.get("entry_cost_usdc")) for p in open_pos)
    total_upnl = sum(_to_float(p.get("unrealized_pnl")) for p in open_pos)
    total_rpnl = sum(_to_float(p.get("realized_pnl")) for p in positions if isinstance(p, dict))

    by_cond: dict[str, float] = {}
    for p in open_pos:
        cid = str(p.get("condition_id") or p.get("slug") or "unknown")
        by_cond[cid] = by_cond.get(cid, 0.0) + _to_float(p.get("current_value"))
    top_market_share = (max(by_cond.values()) / total_val * 100.0) if (by_cond and total_val > 0) else 0.0

    act_ts = [int(a["timestamp"]) for a in activities if isinstance(a, dict) and isinstance(a.get("timestamp"), (int, float))]
    oldest_ts = min(act_ts) if act_ts else None
    newest_ts = max(act_ts) if act_ts else None
    age_days = ((now_val - oldest_ts) / 86400.0) if oldest_ts is not None else 0.0

    risk_flags: list[str] = []
    if act_ok and (len(activities) <= FRESH_ACTIVITY_MAX or (oldest_ts is not None and age_days < FRESH_AGE_DAYS)):
        risk_flags.append(
            f"Fresh / low-history account: only {len(activities)} sampled activity record(s) "
            f"(oldest seen ~{max(0.0, age_days):.1f}d ago). Informational only."
        )

    if len(by_cond) >= 1 and total_val >= 100.0 and top_market_share >= 80.0:
        risk_flags.append(
            f"Single-market concentration: {top_market_share:.0f}% of open value ({fmt_usd(total_val)}) "
            f"is sitting in one market."
        )

    if open_pos and total_cost >= 100.0 and total_upnl / total_cost <= -0.50:
        risk_flags.append(
            f"Heavy open drawdown: open positions are down {abs(total_upnl / total_cost) * 100:.0f}% "
            f"({fmt_usd(total_upnl)}) vs entry cost."
        )

    has_fresh = any("Fresh / low-history" in f for f in risk_flags)
    has_single = any("Single-market concentration" in f for f in risk_flags)
    if has_fresh and has_single:
        badge = "🟡 FRESH & CONCENTRATED ACCOUNT"
        summary_line = (
            "This Polymarket wallet looks new/low-history and heavily concentrated in a single market. "
            "That is an informational pattern to note — never proof of anything on its own."
        )
    elif len(risk_flags) >= 2:
        badge = "🟡 MULTIPLE WALLET CUES"
        summary_line = (
            "Multiple wallet risk cues showed up in the sampled Polymarket data below. "
            "Informational only — review positions carefully."
        )
    elif risk_flags:
        badge = "🟡 NOTABLE PATTERN"
        summary_line = "One notable wallet pattern showed up in the sampled Polymarket data below."
    elif open_pos or activities:
        badge = "🟢 ESTABLISHED / ACTIVE"
        summary_line = (
            f"This wallet has {len(open_pos)} open position(s) worth {fmt_usd(total_val)} "
            f"and {len(activities)} sampled activity records."
        )
    else:
        badge = "⚪ NO POLYMARKET ACTIVITY SEEN"
        summary_line = "No open Polymarket positions or recent activity were returned for this 0x address."

    lines = [
        f"🎯 Polymarket Wallet Check — {short_addr(address, 6)}",
        f"Status: {badge} 📊",
        "",
        "💡 Plain-English Summary:",
        f"• {summary_line}",
        f"• Open value: {fmt_usd(total_val)} | Unrealized PnL: {fmt_usd(total_upnl)} | Realized PnL: {fmt_usd(total_rpnl)}",
    ]

    if risk_flags:
        lines.append("")
        lines.append("🚩 Wallet Cues (Informational):")
        for rf in risk_flags:
            lines.append(f"• {rf}")

    lines.append("")
    lines.append("🔎 Technical Details:")
    lines.append(f"• Wallet: {address}")
    lines.append(
        f"• Sampled Activity: {len(activities)} event(s) | "
        f"oldest sampled: {format_ts_pt(oldest_ts)} | latest: {format_ts_pt(newest_ts)}"
    )
    if open_pos:
        lines.append("• Top Open Positions:")
        for p in open_pos[:5]:
            title = sanitize_display_text(p.get("title") or p.get("slug") or short_addr(p.get("condition_id")), 55)
            out = sanitize_display_text(p.get("outcome") or "", 14)
            out_s = f" [{out}]" if out else ""
            lines.append(
                f"  - {title}{out_s}: val {fmt_usd(_to_float(p.get('current_value')))} | "
                f"avg {_to_float(p.get('avg_price')) * 100:.1f}¢ -> now {_to_float(p.get('current_price')) * 100:.1f}¢ | "
                f"uPnL {fmt_usd(_to_float(p.get('unrealized_pnl')))}"
            )
    else:
        lines.append("• Top Open Positions: none")

    if coverage_notes:
        lines.append(f"• Partial Coverage: {'; '.join(coverage_notes)}")
    else:
        lines.append("• Coverage: Full (Polymarket Data API v2 positions + activity)")
    lines.append(f"• Checked: {now_pt_str()}")
    lines.append("")
    lines.append(NFA_LINE)

    return {
        "ok": True,
        "mode": "wallet",
        "address": address,
        "open_positions_count": len(open_pos),
        "total_value_usd": total_val,
        "total_upnl_usd": total_upnl,
        "total_rpnl_usd": total_rpnl,
        "activity_count": len(activities),
        "top_market_share_pct": top_market_share,
        "risk_flags": risk_flags,
        "coverage_notes": coverage_notes,
        "text": enforce_telegram_cap("\n".join(lines)),
    }


def check_polycheck(
    raw_input: str,
    *,
    fetcher: Callable[[str], Any] | None = None,
    now_ts: float | None = None,
) -> dict[str, Any]:
    """Run /polycheck for a Polymarket market URL/slug or 0x wallet."""
    blocked = guard_input(raw_input, allow_hex64_in_url=True)
    if blocked:
        return {"ok": False, "blocked": True, "text": blocked}

    mode, target, err = _parse_target(raw_input)
    if err or not mode or not target:
        reason = (
            "Only polymarket.com links, market slugs, or 0x wallet addresses are supported."
            if err == "non_polymarket_url"
            else "Please pass a Polymarket market URL, market slug, or 0x wallet address."
        )
        msg = (
            "🎯 Polymarket Check (/polycheck)\n\n"
            f"{reason}\n"
            "Examples:\n"
            "• /polycheck https://polymarket.com/event/xi-jinping-out-before-2027\n"
            "• /polycheck xi-jinping-out-before-2027\n"
            "• /polycheck 0x1234…abcd\n\n"
            "Never paste a private key or seed phrase. 🔐\n\n"
            + NFA_LINE
        )
        return {"ok": False, "error": err or "invalid_input", "text": enforce_telegram_cap(msg)}

    fetch = fetcher or _default_fetcher
    if mode == "wallet":
        return _check_wallet(target, fetch, now_ts=now_ts)
    return _check_market(target, fetch, now_ts=now_ts)
