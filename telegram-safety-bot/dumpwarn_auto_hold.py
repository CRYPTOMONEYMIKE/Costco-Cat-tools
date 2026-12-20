#!/usr/bin/env python3
"""Auto-hold dump-warnings with low liquidity or no ticker (Dec 1 rule M).

Mike approved Dec 1 2026, 2:57 PM Pacific ("Add all suggestions"):
auto-hold dump-warnings (keep private, log the reason) when pool
liquidity is under $1,000 or the token has no ticker/symbol.

Nothing in this module posts to Telegram or X. The hold stays off
the ready-to-post list. Reasons are appended to
research_work/dumpwarn_auto_holds.jsonl.

Wired into dumpwarn_heads_up.build_candidates / run.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Dawson_Creek")
HERE = Path(__file__).resolve().parent
DEFAULT_LOG = HERE / "research_work" / "dumpwarn_auto_holds.jsonl"
MIN_LIQUIDITY_USD = 1000.0
HOLD_STATUS = "auto_hold"
REASON_LIQUIDITY = "liquidity under $1,000"
REASON_NO_TICKER = "no ticker/symbol"
_PLACEHOLDER_TICKERS = frozenset({
    "", "?", "-", "n/a", "na", "none", "null", "unknown", "ticker", "symbol",
})


def now_pt(ts=None) -> datetime:
    if ts is None:
        return datetime.now(PT)
    if isinstance(ts, datetime):
        return ts.astimezone(PT) if ts.tzinfo else ts.replace(tzinfo=PT)
    if isinstance(ts, str):
        d = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=PT)
        return d.astimezone(PT)
    return datetime.fromtimestamp(float(ts), PT)


def iso_pt(ts=None) -> str:
    return now_pt(ts).isoformat(timespec="seconds")


def _num(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, str):
        s = v.strip().replace(",", "").replace("$", "")
        if not s:
            return None
        v = s
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    if n != n:  # NaN
        return None
    return n


def _looks_like_mint(value) -> bool:
    s = str(value or "").strip()
    if len(s) >= 32 and s.isalnum():
        return True
    return False


def is_usable_ticker(value) -> bool:
    if value is None:
        return False
    s = str(value).strip()
    if not s or s.lower() in _PLACEHOLDER_TICKERS:
        return False
    if _looks_like_mint(s):
        return False
    # Tickers in this pipeline are short symbols, not sentences.
    if len(s) > 24:
        return False
    return True


def _walk_liquidity(obj, depth=0):
    """Best-effort liquidity USD from a warning, candidate, or pool snapshot."""
    if obj is None or depth > 4:
        return None
    if isinstance(obj, (int, float)) and not isinstance(obj, bool):
        return _num(obj)
    if not isinstance(obj, dict):
        return None
    for k in (
        "liquidity_usd", "reserve_in_usd", "pool_liquidity_usd",
        "liq_usd", "liquidityUsd",
    ):
        if obj.get(k) is not None:
            n = _num(obj.get(k))
            if n is not None:
                return n
    # Bare "liquidity" can be a number or a nested dict.
    if "liquidity" in obj:
        v = obj.get("liquidity")
        n = _num(v) if not isinstance(v, dict) else _walk_liquidity(v, depth + 1)
        if n is not None:
            return n
    for k in ("facts", "pool", "liquidity_check", "dex", "dx", "pair"):
        if isinstance(obj.get(k), dict):
            n = _walk_liquidity(obj[k], depth + 1)
            if n is not None:
                return n
    return None


def _walk_ticker(obj, depth=0):
    if obj is None or depth > 4:
        return None
    if not isinstance(obj, dict):
        return None
    for k in ("symbol", "ticker", "token_symbol", "base_symbol", "name"):
        if is_usable_ticker(obj.get(k)):
            # "name" is a weaker ticker stand-in; prefer symbol/ticker.
            if k == "name":
                continue
            return str(obj.get(k)).strip()
    # Fall back to a short name if nothing else is present.
    if is_usable_ticker(obj.get("name")):
        name = str(obj.get("name")).strip()
        # Avoid using a long descriptive name as the ticker.
        if len(name) <= 24 and " " not in name:
            return name
    for k in ("facts", "pool", "token", "base_token"):
        if isinstance(obj.get(k), dict):
            t = _walk_ticker(obj[k], depth + 1)
            if t:
                return t
    return None


def liquidity_usd(*sources):
    for src in sources:
        n = _walk_liquidity(src)
        if n is not None:
            return n
    return None


def ticker_of(*sources):
    for src in sources:
        t = _walk_ticker(src)
        if t:
            return t
    return None


def should_hold(warning=None, *, liquidity=None, symbol=None, ticker=None,
                pool=None, candidate=None, min_liquidity_usd=MIN_LIQUIDITY_USD):
    """Hold when liquidity is under $1,000 or there is no ticker/symbol.

    Liquidity is only a hold reason when a figure is actually present
    and is under the floor. A missing liquidity figure does not hold
    on its own. A missing ticker always holds.
    """
    liq = liquidity_usd(
        {"liquidity_usd": liquidity} if liquidity is not None else None,
        warning, candidate, pool,
    )
    # Explicit symbol/ticker arguments win, including a blank that
    # means "no ticker" when the caller passed them.
    if symbol is not None or ticker is not None:
        tick = ticker if ticker is not None else symbol
        tick = str(tick).strip() if tick is not None and is_usable_ticker(tick) else None
    else:
        tick = ticker_of(warning, candidate, pool)
    reasons = []
    if liq is not None and liq < float(min_liquidity_usd):
        reasons.append(REASON_LIQUIDITY)
    if not tick:
        reasons.append(REASON_NO_TICKER)
    return {
        "hold": bool(reasons),
        "reasons": reasons,
        "reason": "; ".join(reasons) if reasons else None,
        "liquidity_usd": liq,
        "ticker": tick,
        "min_liquidity_usd": float(min_liquidity_usd),
        "status": HOLD_STATUS if reasons else None,
        "private": True if reasons else False,
    }


def apply_to_candidate(candidate, verdict):
    """Stamp a candidate with a private auto-hold. Returns the same dict."""
    cand = candidate if isinstance(candidate, dict) else {}
    if not (verdict or {}).get("hold"):
        return cand
    cand["status"] = HOLD_STATUS
    cand["auto_hold"] = True
    cand["private"] = True
    cand["hold_reason"] = verdict.get("reason")
    cand["hold_reasons"] = list(verdict.get("reasons") or [])
    if verdict.get("liquidity_usd") is not None:
        cand["hold_liquidity_usd"] = verdict["liquidity_usd"]
    # Keep copy text off the ready path; do not add the reason to public text.
    return cand


def log_holds(candidates, path=None, *, now=None):
    """Append private auto-hold rows. Creates the file if needed. Returns n written."""
    rows = [c for c in (candidates or []) if (c or {}).get("auto_hold") or (c or {}).get("status") == HOLD_STATUS]
    if not rows:
        return 0
    path = Path(path or DEFAULT_LOG)
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = iso_pt(now)
    n = 0
    with open(path, "a") as f:
        for c in rows:
            rec = {
                "logged_pt": stamp,
                "timezone": "America/Dawson_Creek",
                "mint": c.get("mint"),
                "symbol": c.get("symbol") or c.get("ticker"),
                "signal": c.get("signal"),
                "t_warn_unix": c.get("t_warn_unix"),
                "status": c.get("status") or HOLD_STATUS,
                "hold_reason": c.get("hold_reason"),
                "hold_reasons": c.get("hold_reasons") or ([c.get("hold_reason")] if c.get("hold_reason") else []),
                "liquidity_usd": c.get("hold_liquidity_usd"),
                "private": True,
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
    return n
