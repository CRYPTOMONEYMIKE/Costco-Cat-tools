#!/usr/bin/env python3
"""Stepped-claim pattern on the same token (Dec 1 rule N).

Mike approved Dec 1 2026, 2:57 PM Pacific ("Add all suggestions"):
flag when one account posts escalating multiples (e.g. 2x, 4x, 6x)
on the same token within ~1 minute (configurable, default 90s) as
its own pattern "stepped claims". Record it in the run notes and
use it as a fact line.

Pure functions: no network, no Telegram, no file writes.
Public fact lines never include handles (Telegram never gets handles).
Handles stay in the structured result for private run notes / X review.

Wired into promo_pattern_flags.apply_auto_checks and
research_publish.format_entry (decision key stepped_claims_check).
"""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import impossible_multiple as IM

PT = ZoneInfo("America/Dawson_Creek")
PATTERN = "stepped claims"
DEFAULT_WINDOW_SEC = 90
KEY = "stepped_claims"


def now_pt(ts=None) -> datetime:
    return IM.now_pt(ts)


def _handle(post) -> str:
    if not isinstance(post, dict):
        return ""
    return str(post.get("username") or post.get("handle") or post.get("author") or "").lstrip("@").strip()


def _mints(post) -> list:
    if not isinstance(post, dict):
        return []
    out = []
    for key in ("mints", "mints_via_referenced"):
        for m in post.get(key) or []:
            if m and m not in out:
                out.append(m)
    if post.get("mint") and post["mint"] not in out:
        out.append(post["mint"])
    return out


def _time(post):
    return IM._post_time(post)


def _multiples(post) -> list:
    return IM._post_multiples(post)


def _max_multiple(post):
    vals = _multiples(post)
    return max(vals) if vals else None


def fmt_window(window_sec) -> str:
    sec = int(window_sec) if window_sec else DEFAULT_WINDOW_SEC
    if sec == 60:
        return "within 1 minute"
    if sec == 90:
        return "within 1 minute"
    if sec % 60 == 0 and sec >= 60:
        n = sec // 60
        return f"within {n} minute" if n == 1 else f"within {n} minutes"
    return f"within {sec} seconds"


def fact_line(multiples, *, window_sec=DEFAULT_WINDOW_SEC, include_handle=False, handle=None):
    """Public fact line. Handles are omitted unless include_handle=True (private notes)."""
    seq = ", then ".join(IM.fmt_multiple(v) for v in multiples)
    window = fmt_window(window_sec)
    if include_handle and handle:
        who = f"@{str(handle).lstrip('@')} posted"
    else:
        who = "one account posted"
    return f"Stepped claims: {who} {seq} on this token {window}."


def format_run_notes(findings, *, include_handle=True) -> str:
    """Private run-notes bullets, one line per stepped sequence."""
    lines = []
    for f in (findings or {}).get("sequences") or []:
        handle = f.get("handle")
        multiples = f.get("multiples") or []
        window = f.get("window_sec") or findings.get("window_sec") or DEFAULT_WINDOW_SEC
        line = fact_line(
            multiples, window_sec=window,
            include_handle=include_handle, handle=handle,
        )
        mint = f.get("mint")
        if mint:
            short = mint if len(str(mint)) <= 12 else f"{mint[:6]}…{mint[-4:]}"
            line = line[:-1] + f" ({short})."
        lines.append(line)
    return "\n".join(lines)


def _sequences_for_group(rows, window_sec, mint, handle):
    """rows: list of (t, max_mult, post) sorted by time, same handle+mint."""
    found = []
    n = len(rows)
    if n < 2:
        return found
    for i in range(n):
        t0, m0, _p0 = rows[i]
        if t0 is None or m0 is None:
            continue
        chain = [(t0, m0, rows[i][2])]
        last_m = m0
        for j in range(i + 1, n):
            t1, m1, p1 = rows[j]
            if t1 is None or m1 is None:
                continue
            if (t1 - t0).total_seconds() > window_sec:
                break
            if m1 > last_m:
                chain.append((t1, m1, p1))
                last_m = m1
        if len(chain) >= 2:
            span = (chain[-1][0] - chain[0][0]).total_seconds()
            found.append({
                "pattern": PATTERN,
                "handle": handle,
                "mint": mint,
                "multiples": [c[1] for c in chain],
                "n_posts": len(chain),
                "window_sec": window_sec,
                "span_sec": span,
                "start_pt": chain[0][0].isoformat(timespec="seconds"),
                "end_pt": chain[-1][0].isoformat(timespec="seconds"),
                "urls": [p.get("url") or p.get("link") for _, _, p in chain if isinstance(p, dict)],
            })
    # Prefer the longest escalating sequence starting at each i;
    # then drop sequences fully contained in a longer one.
    found.sort(key=lambda s: (-s["n_posts"], s["start_pt"]))
    kept = []
    seen = set()
    for s in found:
        key = (s["handle"], s["mint"], s["start_pt"], tuple(s["multiples"]))
        if key in seen:
            continue
        contained = False
        for k in kept:
            if (s["handle"] == k["handle"] and s["mint"] == k["mint"]
                    and s["start_pt"] >= k["start_pt"] and s["end_pt"] <= k["end_pt"]
                    and s["n_posts"] < k["n_posts"]):
                contained = True
                break
        if contained:
            continue
        seen.add(key)
        kept.append(s)
    kept.sort(key=lambda s: s["start_pt"])
    return kept


def find(posts, *, mint=None, window_sec=DEFAULT_WINDOW_SEC, symbol=None):
    """Find stepped-claim sequences. Default window is 90 seconds.

    Groups by (handle, mint). Requires at least two posts from the
    same account on the same token, with strictly increasing max
    claimed multiples, all inside the window.
    """
    window_sec = int(window_sec) if window_sec else DEFAULT_WINDOW_SEC
    groups = {}
    for post in posts or []:
        if not isinstance(post, dict):
            continue
        handle = _handle(post)
        if not handle:
            continue
        if _max_multiple(post) is None:
            continue
        t = _time(post)
        if t is None:
            continue
        mints = _mints(post)
        if mint:
            if mints and mint not in mints:
                continue
            use = [mint]
        else:
            use = mints or [None]
        for m in use:
            groups.setdefault((handle, m), []).append(post)

    sequences = []
    for (handle, m), group in groups.items():
        rows = []
        for p in group:
            rows.append((_time(p), _max_multiple(p), p))
        rows.sort(key=lambda r: (r[0], r[1] or 0))
        sequences.extend(_sequences_for_group(rows, window_sec, m, handle))

    best = sequences[0] if sequences else None
    # Pick the longest sequence for the public fact line; tie-break earlier.
    if sequences:
        best = sorted(sequences, key=lambda s: (-s["n_posts"], s["start_pt"]))[0]
    note = None
    if best:
        note = fact_line(best["multiples"], window_sec=window_sec, include_handle=False)
    return {
        "fires": bool(sequences),
        "key": KEY,
        "pattern": PATTERN,
        "window_sec": window_sec,
        "n_sequences": len(sequences),
        "mint": mint,
        "symbol": symbol,
        "note": note,
        "sequences": sequences,
        "run_notes": format_run_notes({"sequences": sequences, "window_sec": window_sec}),
    }


# Alias used in the routine-prompt block.
find_stepped_claims = find
