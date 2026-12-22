#!/usr/bin/env python3
"""Worth a Second Look draft hold-and-recheck gate (added Nov 17, 2026).

Mike approved "Do suggestions" at 3:21 PM Pacific. A Worth a Second Look draft
is not sent on the run that first classifies the token. It is deferred one
research run, then re-checked: the draft is released only if the token still
holds at or above 50% of its pool high. If it is below 50%, the draft is
dropped. GEKKO (flagged at the 8 AM Nov 17 run, down ~76-78% by 2:15 PM) is
the motivating case.

Draft-only: this module never posts, never touches Possible Mooners
thresholds, and never rewrites historical classifications. The ledger is
append-only. Incomplete quotes keep the token pending (do not send, do not
drop). Times are Pacific / Vancouver (America/Dawson_Creek).
"""
from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import research

PT = ZoneInfo("America/Dawson_Creek")
TZ_LABEL = "Vancouver time"
HOLD_PCT = 50.0
KEY = "second_look_hold"
DEFAULT_PATH = Path(__file__).resolve().parent / "observations" / "second_look_hold.jsonl"


def now_pt(now=None) -> datetime:
    if now is None:
        return datetime.now(PT)
    if isinstance(now, (int, float)):
        return datetime.fromtimestamp(now, PT)
    if now.tzinfo is None:
        return now.replace(tzinfo=PT)
    return now.astimezone(PT)


def iso_pt(now=None) -> str:
    return now_pt(now).isoformat(timespec="seconds")


def _num(v):
    if isinstance(v, bool) or v is None:
        return None
    if not isinstance(v, (int, float)):
        try:
            v = float(str(v).replace(",", "").replace("$", "").strip())
        except (TypeError, ValueError):
            return None
    return float(v) if math.isfinite(v) and v > 0 else None


def hold_pct(current_usd, high_usd):
    """current / high * 100. None if either figure is missing."""
    cur, high = _num(current_usd), _num(high_usd)
    if cur is None or high is None or high <= 0:
        return None
    return cur / high * 100.0


def holds_above(current_usd, high_usd, threshold_pct=HOLD_PCT) -> bool:
    """True when current is at or above threshold_pct of the high.

    Exactly 50% holds. Below 50% does not. Missing figures do not hold.
    """
    pct = hold_pct(current_usd, high_usd)
    return pct is not None and pct >= float(threshold_pct)


def effective_high(stored_high, quote_high, current_usd):
    """Pool high at recheck: the max of stored, newly observed, and current."""
    vals = [_num(stored_high), _num(quote_high), _num(current_usd)]
    vals = [v for v in vals if v is not None]
    return max(vals) if vals else None


def load_records(path=None):
    path = Path(path or DEFAULT_PATH)
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        out.append(json.loads(line))
    return out


def append_record(rec, path=None):
    """Append one ledger row. Never rewrites existing lines."""
    path = Path(path or DEFAULT_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    return rec


def latest_by_mint(records=None, path=None):
    """Last append-only action per mint (file order)."""
    rows = records if records is not None else load_records(path)
    out = {}
    for r in rows:
        mint = r.get("mint")
        if mint:
            out[mint] = r
    return out


def is_pending(rec) -> bool:
    return bool(rec) and rec.get("action") in ("deferred", "recheck_incomplete")


def _quote_for(mint, quotes):
    q = (quotes or {}).get(mint) or {}
    return {
        "current_usd": _num(q.get("current_usd") or q.get("fdv_usd") or q.get("value")),
        "high_usd": _num(q.get("high_usd") or q.get("pool_high_usd") or q.get("fdv_high_usd")),
        "source": q.get("source") or "pool data",
    }


def _decision_from_record(rec, batch, now, hold, action):
    """Rebuild a second_look decision so research.format_second_look can run."""
    return {
        "section": "second_look",
        "mint": rec.get("mint"),
        "symbol": rec.get("symbol"),
        "chain": rec.get("chain") or "solana",
        "entry": rec.get("entry") or {},
        "batch": batch,
        "draft_only": True,
        "second_look_hold": hold,
        "hold_action": action,
        "decided_at": iso_pt(now),
    }


def _base_record(*, action, mint, symbol, chain, batch, source_batch, high_usd,
                 current_usd, source, entry, now, note=None, threshold_pct=HOLD_PCT):
    pct = hold_pct(current_usd, high_usd)
    return {
        "key": KEY,
        "action": action,
        "mint": mint,
        "symbol": symbol,
        "chain": chain or "solana",
        "batch": batch,
        "source_batch": source_batch,
        "high_usd": high_usd,
        "current_usd": current_usd,
        "hold_pct": pct,
        "threshold_pct": float(threshold_pct),
        "holds": (pct is not None and pct >= float(threshold_pct)),
        "source": source,
        "entry": entry or {},
        "at": iso_pt(now),
        "timezone": "America/Dawson_Creek",
        "timezone_label": TZ_LABEL,
        "note": note,
        "draft_only": True,
    }


def _fmt_usd(x):
    x = _num(x)
    if x is None:
        return "unknown"
    for div, s in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if x >= div:
            v = x / div
            return f"${v:.1f}{s}" if v < 10 or not float(v).is_integer() else f"${v:.0f}{s}"
    return f"${x:,.0f}"


def _fmt_when(t):
    t = now_pt(t)
    try:
        return t.strftime("%-I:%M %p")
    except ValueError:
        return t.strftime("%I:%M %p").lstrip("0")


def defer_note(symbol, current_usd, high_usd, now):
    pct = hold_pct(current_usd, high_usd)
    pct_txt = f"{pct:.1f}% of" if pct is not None else "an unverified share of"
    label = symbol or "Token"
    return (
        f"DRAFT HELD — {label} Worth a Second Look deferred one run. "
        f"FDV {_fmt_usd(current_usd)} is {pct_txt} the {_fmt_usd(high_usd)} pool high "
        f"at {_fmt_when(now)} {TZ_LABEL}. Will re-check next research run "
        f"(release at or above {HOLD_PCT:.0f}% of the high; drop if below)."
    )


def release_note(symbol, current_usd, high_usd, now):
    pct = hold_pct(current_usd, high_usd)
    label = symbol or "Token"
    return (
        f"{label} still holds {pct:.1f}% of the {_fmt_usd(high_usd)} pool high "
        f"(FDV {_fmt_usd(current_usd)}) at {_fmt_when(now)} {TZ_LABEL}. "
        f"Draft released (threshold {HOLD_PCT:.0f}%). DRAFT ONLY, not a buy idea."
    )


def drop_note(symbol, current_usd, high_usd, now):
    pct = hold_pct(current_usd, high_usd)
    label = symbol or "Token"
    return (
        f"{label} is at {pct:.1f}% of the {_fmt_usd(high_usd)} pool high "
        f"(FDV {_fmt_usd(current_usd)}) at {_fmt_when(now)} {TZ_LABEL}, "
        f"below the {HOLD_PCT:.0f}% hold threshold. Worth a Second Look draft dropped."
    )


def incomplete_note(symbol, now):
    label = symbol or "Token"
    return (
        f"{label} recheck is incomplete (current FDV or pool high missing) "
        f"at {_fmt_when(now)} {TZ_LABEL}. Draft stays pending; not sent."
    )


def process_second_look_drafts(decisions, quotes, *, batch, now=None, path=None,
                               threshold_pct=HOLD_PCT):
    """Defer new WSL drafts; recheck pending ones; return only released drafts.

    quotes: {mint: {current_usd, high_usd, source}}
    Never posts. Appends to the ledger only. Existing history is not rewritten.
    """
    now = now_pt(now)
    path = Path(path or DEFAULT_PATH)
    threshold_pct = float(threshold_pct)
    records = load_records(path)
    latest = latest_by_mint(records)
    released, deferred, dropped, incomplete = [], [], [], []

    # 1. Recheck every still-pending mint, whether or not it is in this run.
    pending_mints = [m for m, rec in latest.items() if is_pending(rec)]
    for mint in pending_mints:
        rec = latest[mint]
        q = _quote_for(mint, quotes)
        high = effective_high(rec.get("high_usd"), q["high_usd"], q["current_usd"])
        current = q["current_usd"]
        if current is None or high is None:
            row = _base_record(
                action="recheck_incomplete", mint=mint, symbol=rec.get("symbol"),
                chain=rec.get("chain"), batch=batch, source_batch=rec.get("source_batch") or rec.get("batch"),
                high_usd=high, current_usd=current, source=q["source"],
                entry=rec.get("entry"), now=now, threshold_pct=threshold_pct,
                note=incomplete_note(rec.get("symbol"), now),
            )
            append_record(row, path)
            incomplete.append(row)
            latest[mint] = row
            continue
        holds = holds_above(current, high, threshold_pct)
        action = "released" if holds else "dropped"
        note = release_note(rec.get("symbol"), current, high, now) if holds else drop_note(rec.get("symbol"), current, high, now)
        row = _base_record(
            action=action, mint=mint, symbol=rec.get("symbol"),
            chain=rec.get("chain"), batch=batch, source_batch=rec.get("source_batch") or rec.get("batch"),
            high_usd=high, current_usd=current, source=q["source"] or rec.get("source"),
            entry=rec.get("entry"), now=now, threshold_pct=threshold_pct, note=note,
        )
        append_record(row, path)
        latest[mint] = row
        if holds:
            released.append(_decision_from_record(row, batch, now, row, action))
        else:
            dropped.append(row)

    # 2. New second_look rows this run start a deferral (never sent same run).
    seen_new = set()
    for d in decisions or []:
        if (d or {}).get("section") != "second_look":
            continue
        mint = d.get("mint")
        if not mint or mint in seen_new:
            continue
        seen_new.add(mint)
        if is_pending(latest.get(mint)):
            continue
        # A mint just released or dropped this run is not deferred again here.
        last = latest.get(mint)
        if last and last.get("batch") == batch and last.get("action") in ("released", "dropped"):
            continue
        q = _quote_for(mint, quotes)
        high = effective_high(None, q["high_usd"], q["current_usd"])
        current = q["current_usd"]
        row = _base_record(
            action="deferred", mint=mint, symbol=d.get("symbol"),
            chain=d.get("chain"), batch=batch, source_batch=batch,
            high_usd=high, current_usd=current, source=q["source"],
            entry=d.get("entry") or {}, now=now, threshold_pct=threshold_pct,
            note=defer_note(d.get("symbol"), current, high, now),
        )
        append_record(row, path)
        latest[mint] = row
        deferred.append(row)

    draft = research.format_second_look(released)
    return {
        "key": KEY,
        "draft_only": True,
        "threshold_pct": threshold_pct,
        "batch": batch,
        "at": iso_pt(now),
        "timezone_label": TZ_LABEL,
        "released": released,
        "deferred": deferred,
        "dropped": dropped,
        "incomplete": incomplete,
        "draft": draft if released else None,
        "n_released": len(released),
        "n_deferred": len(deferred),
        "n_dropped": len(dropped),
        "n_incomplete": len(incomplete),
    }


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--help-thresholds", action="store_true")
    args = ap.parse_args()
    print(json.dumps({
        "HOLD_PCT": HOLD_PCT,
        "frozen_at": "2026-11-17T15:21:00-07:00",
        "draft_only": True,
        "default_path": str(DEFAULT_PATH),
    }, indent=2))
