"""Phase 14A — /hlwallet <0xAddress> (Hyperliquid Wallet & Whale Position Check).

Queries Hyperliquid's free public info API (https://api.hyperliquid.xyz/info):
  * clearinghouseState
  * userFills
  * spotClearinghouseState
Pure Python stdlib, read-only, zero paid API keys.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Callable

from .net import HttpError, fetch_json
from .safety import (
    NFA_LINE,
    enforce_telegram_cap,
    fmt_usd,
    format_ts_pt,
    guard_input,
    is_valid_evm_address,
    now_pt_str,
    sanitize_display_text,
    short_addr,
)

HL_INFO_URL = "https://api.hyperliquid.xyz/info"
ALLOWED_HL_HOSTS = frozenset({"api.hyperliquid.xyz"})

EXTREME_LEVERAGE_X = 20.0
NEAR_LIQ_PCT = 5.0
HIGH_CONCENTRATION_PCT = 60.0
HIGH_MARGIN_UTIL_PCT = 75.0


def _to_float(val: Any, default: float = 0.0) -> float:
    try:
        if val is None or val == "":
            return default
        return float(val)
    except (TypeError, ValueError):
        return default


def _parse_address(raw_input: str | None) -> str | None:
    if not raw_input:
        return None
    text = raw_input.strip()
    if text.lower().startswith("/hlwallet"):
        text = text[len("/hlwallet"):].strip()
    parts = text.split()
    if not parts:
        return None
    cand = parts[0].strip()
    return cand if is_valid_evm_address(cand) else None


def _default_fetcher(payload: dict[str, Any]) -> Any:
    return fetch_json(HL_INFO_URL, payload=payload, allowed_hosts=ALLOWED_HL_HOSTS)


def _analyze_positions(asset_positions: list[dict[str, Any]], total_ntl: float) -> tuple[list[dict[str, Any]], list[str]]:
    positions: list[dict[str, Any]] = []
    flags: list[str] = []

    for item in asset_positions or []:
        if not isinstance(item, dict):
            continue
        pos = item.get("position") if isinstance(item.get("position"), dict) else item
        szi = _to_float(pos.get("szi"))
        if abs(szi) <= 0:
            continue
        coin = sanitize_display_text(pos.get("coin") or "UNKNOWN", 24)
        side = "LONG" if szi > 0 else "SHORT"
        size = abs(szi)
        entry_px = _to_float(pos.get("entryPx"))
        pos_val = abs(_to_float(pos.get("positionValue")))
        mark_px = (pos_val / size) if (pos_val > 0 and size > 0) else entry_px
        liq_px_raw = pos.get("liquidationPx")
        liq_px = _to_float(liq_px_raw, -1.0) if liq_px_raw is not None else -1.0
        upnl = _to_float(pos.get("unrealizedPnl"))
        lev_obj = pos.get("leverage") if isinstance(pos.get("leverage"), dict) else {}
        lev_val = _to_float(lev_obj.get("value"))
        lev_type = sanitize_display_text(lev_obj.get("type") or "cross", 16).lower()

        dist_pct: float | None = None
        if liq_px > 0 and mark_px > 0:
            if side == "LONG":
                dist_pct = ((mark_px - liq_px) / mark_px) * 100.0
            else:
                dist_pct = ((liq_px - mark_px) / mark_px) * 100.0

        share_pct = (pos_val / total_ntl * 100.0) if (total_ntl > 0 and pos_val > 0) else 0.0

        positions.append({
            "coin": coin,
            "side": side,
            "size": size,
            "entry_px": entry_px,
            "mark_px": mark_px,
            "position_value": pos_val,
            "leverage": lev_val,
            "leverage_type": lev_type,
            "liq_px": liq_px if liq_px > 0 else None,
            "dist_liq_pct": dist_pct,
            "upnl": upnl,
            "share_pct": share_pct,
        })

    positions.sort(key=lambda p: p["position_value"], reverse=True)

    extreme_lev = [p for p in positions if p["leverage"] >= EXTREME_LEVERAGE_X]
    if extreme_lev:
        top = extreme_lev[0]
        flags.append(
            f"Extreme leverage: {top['coin']} {top['side']} is at {top['leverage']:.1f}x "
            f"(>= {EXTREME_LEVERAGE_X:.0f}x can wipe out fast on a small move)."
        )

    near_liq = [p for p in positions if p["dist_liq_pct"] is not None and p["dist_liq_pct"] < NEAR_LIQ_PCT]
    if near_liq:
        top = sorted(near_liq, key=lambda p: p["dist_liq_pct"])[0]
        flags.append(
            f"Near liquidation: {top['coin']} {top['side']} is only {top['dist_liq_pct']:.2f}% "
            f"from its liquidation price ({fmt_usd(top['liq_px'])})."
        )

    if len(positions) >= 1 and total_ntl > 0:
        top = positions[0]
        if top["share_pct"] >= HIGH_CONCENTRATION_PCT:
            flags.append(
                f"High concentration: {top['coin']} {top['side']} makes up {top['share_pct']:.0f}% "
                f"of total open notional ({fmt_usd(top['position_value'])})."
            )

    return positions, flags


def _summarize_fills(fills: Any, sample_limit: int = 50) -> dict[str, Any]:
    if not isinstance(fills, list):
        return {"count": 0, "realized_pnl": 0.0, "top_coins": [], "latest_ts": None}
    sampled = [f for f in fills[:sample_limit] if isinstance(f, dict)]
    realized = sum(_to_float(f.get("closedPnl")) for f in sampled)
    coins = Counter(sanitize_display_text(f.get("coin") or "?", 20) for f in sampled)
    timestamps = [int(f["time"]) for f in sampled if isinstance(f.get("time"), (int, float))]
    latest_ts = max(timestamps) if timestamps else None
    return {
        "count": len(sampled),
        "total_returned": len(fills),
        "realized_pnl": realized,
        "top_coins": coins.most_common(3),
        "latest_ts": latest_ts,
    }


def _summarize_spot(spot_state: Any) -> dict[str, Any]:
    if not isinstance(spot_state, dict):
        return {"usdc": 0.0, "nonzero_count": 0, "top_tokens": []}
    balances = spot_state.get("balances")
    if not isinstance(balances, list):
        return {"usdc": 0.0, "nonzero_count": 0, "top_tokens": []}
    usdc = 0.0
    nonzero = []
    for b in balances:
        if not isinstance(b, dict):
            continue
        coin = sanitize_display_text(b.get("coin") or "?", 20)
        tot = _to_float(b.get("total"))
        if tot <= 0:
            continue
        if coin.upper() == "USDC":
            usdc += tot
        else:
            nonzero.append((coin, tot))
    return {
        "usdc": usdc,
        "nonzero_count": len(nonzero) + (1 if usdc > 0 else 0),
        "top_tokens": nonzero[:3],
    }


def check_hlwallet(
    raw_input: str,
    *,
    fetcher: Callable[[dict[str, Any]], Any] | None = None,
) -> dict[str, Any]:
    """Run /hlwallet check and return structured result + Telegram-ready text."""
    blocked = guard_input(raw_input)
    if blocked:
        return {"ok": False, "blocked": True, "text": blocked}

    address = _parse_address(raw_input)
    if not address:
        msg = (
            "🐋 Hyperliquid Wallet Check (/hlwallet)\n\n"
            "Please pass a valid 0x EVM wallet address.\n"
            "Example: /hlwallet 0x1234…abcd\n\n"
            "Tip: Hyperliquid uses 0x EVM addresses (42 characters starting with 0x). "
            "Never paste a private key or seed phrase. 🔐\n\n"
            + NFA_LINE
        )
        return {"ok": False, "error": "invalid_address", "text": enforce_telegram_cap(msg)}

    fetch = fetcher or _default_fetcher
    coverage_notes: list[str] = []

    perp_state = None
    fills_data = None
    spot_state = None

    try:
        perp_state = fetch({"type": "clearinghouseState", "user": address})
    except HttpError as e:
        coverage_notes.append(f"Perp state unavailable ({e.message})")
    except Exception:
        coverage_notes.append("Perp state unavailable (unexpected error)")

    try:
        fills_data = fetch({"type": "userFills", "user": address})
    except HttpError as e:
        coverage_notes.append(f"Recent fills unavailable ({e.message})")
    except Exception:
        coverage_notes.append("Recent fills unavailable (unexpected error)")

    try:
        spot_state = fetch({"type": "spotClearinghouseState", "user": address})
    except HttpError as e:
        coverage_notes.append(f"Spot balances unavailable ({e.message})")
    except Exception:
        coverage_notes.append("Spot balances unavailable (unexpected error)")

    if perp_state is None and fills_data is None and spot_state is None:
        msg = (
            f"🐋 Hyperliquid Wallet Check — {short_addr(address, 6)}\n\n"
            "⚠️ Could not reach Hyperliquid's public API right now, so I have no live data to show.\n"
            "Details: " + "; ".join(coverage_notes) + "\n\n"
            "Try again in a minute. 🔄\n\n"
            + NFA_LINE
        )
        return {
            "ok": False,
            "error": "api_unavailable",
            "address": address,
            "coverage_notes": coverage_notes,
            "text": enforce_telegram_cap(msg),
        }

    margin = {}
    if isinstance(perp_state, dict):
        margin = perp_state.get("marginSummary") or perp_state.get("crossMarginSummary") or {}

    equity = _to_float(margin.get("accountValue"))
    total_ntl = _to_float(margin.get("totalNtlPos"))
    margin_used = _to_float(margin.get("totalMarginUsed"))
    withdrawable = _to_float(perp_state.get("withdrawable")) if isinstance(perp_state, dict) else 0.0
    margin_util_pct = (margin_used / equity * 100.0) if (equity > 0 and margin_used > 0) else 0.0

    asset_positions = perp_state.get("assetPositions", []) if isinstance(perp_state, dict) else []
    positions, risk_flags = _analyze_positions(asset_positions, total_ntl)

    if margin_util_pct >= HIGH_MARGIN_UTIL_PCT:
        risk_flags.append(
            f"Heavy margin use: {margin_util_pct:.0f}% of account equity is locked as margin "
            f"(leaves less cushion if price swings)."
        )

    fills_summary = _summarize_fills(fills_data)
    spot_summary = _summarize_spot(spot_state)

    # Determine plain-English risk level
    has_near_liq = any("Near liquidation" in f for f in risk_flags)
    has_extreme_lev = any("Extreme leverage" in f for f in risk_flags)
    if has_near_liq or (has_extreme_lev and len(risk_flags) >= 2):
        risk_badge = "🔴 HIGH RISK"
        summary_line = (
            "This Hyperliquid wallet is running very hot right now — high leverage or close to liquidation. "
            "Copying a leveraged perp trader blind can blow up fast if they get liquidated or flip sides."
        )
    elif risk_flags:
        risk_badge = "🟡 WATCH CLOSELY"
        summary_line = (
            "This wallet has active perp risk signals worth knowing before you follow its moves. "
            "Check the leverage and position size below."
        )
    elif positions:
        risk_badge = "🟢 MODERATE / ACTIVE"
        summary_line = (
            f"This wallet has {len(positions)} open perp position(s) with no extreme leverage or "
            f"near-liquidation warnings right now."
        )
    else:
        risk_badge = "🟢 FLAT / NO OPEN PERPS"
        summary_line = (
            "This wallet has no open perp positions on Hyperliquid right now "
            "(either sitting in cash/spot or inactive)."
        )

    lines = [
        f"🐋 Hyperliquid Wallet Check — {short_addr(address, 6)}",
        f"Status: {risk_badge} 📊",
        "",
        "💡 Plain-English Summary:",
        f"• {summary_line}",
        f"• Perp equity: {fmt_usd(equity)} | Open notional: {fmt_usd(total_ntl)} | Open positions: {len(positions)}",
    ]

    if risk_flags:
        lines.append("")
        lines.append("🚩 Risk Flags:")
        for rf in risk_flags[:4]:
            lines.append(f"• {rf}")

    lines.append("• Safety tip: Nobody legit needs your deposit or wallet keys to copy-trade a public whale. 🔒")

    # Technical Details section
    lines.append("")
    lines.append("🔎 Technical Details:")
    lines.append(f"• Wallet: {address}")
    lines.append(
        f"• Margin: used {fmt_usd(margin_used)} ({margin_util_pct:.1f}% of equity) | "
        f"withdrawable {fmt_usd(withdrawable)}"
    )

    if positions:
        lines.append("• Open Perp Positions (top by notional):")
        for p in positions[:6]:
            liq_str = fmt_usd(p["liq_px"]) if p["liq_px"] else "none"
            dist_str = f"{p['dist_liq_pct']:.1f}% away" if p["dist_liq_pct"] is not None else "n/a"
            lev_str = f"{p['leverage']:.1f}x {p['leverage_type']}" if p["leverage"] > 0 else p["leverage_type"]
            lines.append(
                f"  - {p['coin']} {p['side']} | size {p['size']:,.4g} ({fmt_usd(p['position_value'])}) | "
                f"entry {fmt_usd(p['entry_px'])} | {lev_str} | liq {liq_str} ({dist_str}) | "
                f"uPnL {fmt_usd(p['upnl'])}"
            )
        if len(positions) > 6:
            lines.append(f"  - …and {len(positions) - 6} more open position(s)")
    else:
        lines.append("• Open Perp Positions: none")

    if fills_data is not None:
        if fills_summary["count"] > 0:
            coins_str = ", ".join(f"{c} ({n})" for c, n in fills_summary["top_coins"])
            lines.append(
                f"• Recent Fills (last {fills_summary['count']} sampled): "
                f"realized PnL {fmt_usd(fills_summary['realized_pnl'])} | "
                f"most active: {coins_str} | latest: {format_ts_pt(fills_summary['latest_ts'])}"
            )
        else:
            lines.append("• Recent Fills: 0 fills returned")

    if spot_state is not None:
        spot_extra = ""
        if spot_summary["top_tokens"]:
            tok_str = ", ".join(f"{c} ({amt:,.3g})" for c, amt in spot_summary["top_tokens"])
            spot_extra = f" | other tokens: {tok_str}"
        lines.append(f"• Spot Account: {fmt_usd(spot_summary['usdc'])} USDC ({spot_summary['nonzero_count']} non-zero assets){spot_extra}")

    if coverage_notes:
        lines.append(f"• Partial Coverage: {'; '.join(coverage_notes)}")
    else:
        lines.append("• Coverage: Full (perp state + recent fills + spot balances via Hyperliquid public API)")

    lines.append(f"• Checked: {now_pt_str()}")
    lines.append("")
    lines.append(NFA_LINE)

    text = enforce_telegram_cap("\n".join(lines))
    return {
        "ok": True,
        "address": address,
        "risk_badge": risk_badge,
        "equity_usd": equity,
        "total_notional_usd": total_ntl,
        "margin_used_usd": margin_used,
        "margin_util_pct": margin_util_pct,
        "positions": positions,
        "risk_flags": risk_flags,
        "fills_summary": fills_summary,
        "spot_summary": spot_summary,
        "coverage_notes": coverage_notes,
        "text": text,
    }
