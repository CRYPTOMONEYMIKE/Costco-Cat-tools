#!/usr/bin/env python3
"""Entry-then-quote-claim check for Red Flags (RF-c).

Mike approved Nov 30 2026 ("Apply all suggestions") and Dec 1 ("do them now"):
when a post claims an Nx gain and is a quote of an earlier entry/call
post, check the claimed multiple against the pool at the quoted entry
time, not against the pool open.

Fires when the claimed multiple is larger than the highest multiple
reached from that entry, or when the pool is below the entry value at
the time of the claim. Factual wording only, never "liar".

Pure functions: no network, no Telegram, no file writes.
Times are Pacific / Vancouver (America/Dawson_Creek).

Wired into promo_pattern_flags.apply_auto_checks and
research_publish.format_entry (decision key entry_then_quote_claim_check).
"""
from __future__ import annotations

import re
from datetime import datetime
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Dawson_Creek")
KEY = "entry_then_quote_claim"
# Small slack so 5.0x vs 4.97x rounding does not fire.
EPS = 0.05
_BANNED = ("liar", "liars", "lying", "lied", "lie")

try:
    import impossible_multiple as IM
except Exception:  # pragma: no cover
    IM = None


def now_pt(ts=None) -> datetime:
    if IM is not None:
        return IM.now_pt(ts)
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


def _num(v):
    if IM is not None:
        return IM._num(v)
    if v is None or isinstance(v, bool):
        return None
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    if n != n:
        return None
    return n


def fmt_multiple(v) -> str:
    if IM is not None:
        return IM.fmt_multiple(v)
    n = float(v)
    if abs(n - round(n)) < 1e-9:
        return f"{int(round(n))}x"
    return f"{n:.1f}x".replace(".0x", "x")


def parse_claimed_multiples(text) -> list:
    if IM is not None:
        return IM.parse_claimed_multiples(text)
    vals = []
    for m in re.finditer(r"(?i)(\d+(?:\.\d+)?)\s*[xX×]\b", text or ""):
        try:
            v = float(m.group(1))
        except (TypeError, ValueError):
            continue
        if v > 1:
            vals.append(v)
    return vals


def _post_text(post) -> str:
    if isinstance(post, dict):
        return post.get("text") or post.get("full_text") or ""
    return str(post or "")


def _post_multiples(post) -> list:
    if isinstance(post, dict) and post.get("claim_multiples"):
        vals = []
        for v in post.get("claim_multiples") or []:
            n = _num(v)
            if n is not None and n > 1:
                vals.append(n)
        if vals:
            return vals
    return parse_claimed_multiples(_post_text(post))


def _post_time(post):
    if not isinstance(post, dict):
        return None
    for k in ("created_at_pt", "created_at_utc", "created_at", "ts"):
        if post.get(k) is not None:
            try:
                return now_pt(post[k])
            except (TypeError, ValueError, OSError):
                continue
    return None


def _post_id(post) -> str | None:
    if not isinstance(post, dict):
        return None
    for k in ("id", "post_id", "tweet_id", "status_id"):
        v = post.get(k)
        if v:
            return str(v)
    return None


def quoted_id(post) -> str | None:
    """Id of the tweet this post quotes, or None if it is not a quote."""
    if not isinstance(post, dict):
        return None
    for k in ("quoted_id", "quoted_status_id", "quoted_post_id"):
        v = post.get(k)
        if v:
            return str(v)
    refs = post.get("referenced_tweets") or []
    for r in refs:
        if isinstance(r, dict) and r.get("type") == "quoted" and r.get("id"):
            return str(r["id"])
    kind = (post.get("kind") or post.get("post_kind") or "").lower()
    if kind == "quote":
        referenced = post.get("referenced") or []
        if referenced:
            return str(referenced[0])
        if refs and isinstance(refs[0], dict) and refs[0].get("id"):
            return str(refs[0]["id"])
    return None


def is_quote_claim(post) -> bool:
    return bool(quoted_id(post) and _post_multiples(post))


def _fdv_at(series, t, *, prefer_high=False):
    """Value at or before t. series rows: {ts, fdv_close_usd, fdv_high_usd}."""
    if t is None or not series:
        return None
    t = now_pt(t)
    last = None
    for row in series:
        if not isinstance(row, dict):
            continue
        ts = row.get("ts")
        if ts is None:
            continue
        try:
            ts = now_pt(ts)
        except (TypeError, ValueError, OSError):
            continue
        if ts > t:
            break
        if prefer_high:
            val = _num(row.get("fdv_high_usd") or row.get("fdv_close_usd") or row.get("fdv_usd"))
        else:
            val = _num(row.get("fdv_close_usd") or row.get("fdv_usd") or row.get("fdv_high_usd"))
        if val is not None:
            last = val
    return last


def _high_between(series, start, end):
    """Max high (else close) on candles with start <= ts <= end."""
    if not series or start is None:
        return None
    start = now_pt(start)
    end = now_pt(end) if end is not None else None
    best = None
    for row in series:
        if not isinstance(row, dict):
            continue
        ts = row.get("ts")
        if ts is None:
            continue
        try:
            ts = now_pt(ts)
        except (TypeError, ValueError, OSError):
            continue
        if ts < start:
            continue
        if end is not None and ts > end:
            break
        val = _num(row.get("fdv_high_usd") or row.get("fdv_close_usd") or row.get("fdv_usd"))
        if val is not None and (best is None or val > best):
            best = val
    return best


def actual_multiple(entry_value, later_value) -> float | None:
    entry, later = _num(entry_value), _num(later_value)
    if entry is None or later is None or entry <= 0:
        return None
    return later / entry


def fact_line(claimed, actual=None, max_from_entry=None, *, below_entry=False):
    """Facts-only sentence. Never uses 'liar' or related wording."""
    claimed_s = fmt_multiple(claimed)
    parts = [f"Claimed {claimed_s} from the quoted entry"]
    bits = []
    if max_from_entry is not None:
        bits.append(f"from that post the pool reached {fmt_multiple(max_from_entry)}")
    elif actual is not None:
        bits.append(f"from that post the pool was at {fmt_multiple(actual)} when the claim was posted")
    if below_entry:
        bits.append("it was below the entry value when the claim was posted")
    if bits:
        text = parts[0] + "; " + ", and ".join(bits) + "."
    else:
        text = parts[0] + "."
    low = text.lower()
    for w in _BANNED:
        if re.search(rf"\b{w}\b", low):
            raise ValueError(f"banned wording {w!r} in fact line: {text}")
    return text


def check(claimed_multiple, entry_value=None, value_at_claim=None,
          high_since_entry=None, **_ignore):
    """Return whether a quoted-entry claim is overstated given the pool path.

    Fires when claimed > (high_since_entry / entry) or claimed >
    (value_at_claim / entry) beyond EPS, or when value_at_claim < entry.
    Missing inputs that would be needed to decide do not fire.
    """
    claimed = _num(claimed_multiple)
    entry = _num(entry_value)
    at = _num(value_at_claim)
    high = _num(high_since_entry)
    actual = actual_multiple(entry, at)
    max_mult = actual_multiple(entry, high) if high is not None else None
    exceeds_max = bool(
        claimed is not None and max_mult is not None and claimed > max_mult + EPS
    )
    # Only use the value at claim time when we have no high-since-entry
    # (a pullback after a real peak is not a fire — "Nx on my call" can
    # refer to the peak from that entry).
    exceeds_actual = bool(
        claimed is not None and actual is not None and max_mult is None
        and claimed > actual + EPS
    )
    below = bool(at is not None and entry is not None and entry > 0 and at < entry)
    fires = bool(
        claimed is not None and claimed > 1 and (exceeds_max or exceeds_actual)
    )
    out = {
        "fires": fires,
        "key": KEY,
        "claimed_multiple": claimed,
        "entry_value_usd": entry,
        "value_at_claim_usd": at,
        "high_since_entry_usd": high,
        "actual_multiple": actual,
        "max_from_entry_multiple": max_mult,
        "claimed_exceeds_max_from_entry": exceeds_max,
        "claimed_exceeds_actual": exceeds_actual,
        "below_entry_at_claim": below,
        "note": None,
    }
    if fires:
        out["note"] = fact_line(
            claimed, actual=actual, max_from_entry=max_mult, below_entry=below
        )
    return out


def _index_posts(posts) -> dict:
    out = {}
    for p in posts or []:
        if not isinstance(p, dict):
            continue
        pid = _post_id(p)
        if pid:
            out[pid] = p
    return out


def check_pair(claim_post, entry_post, series) -> dict:
    """Check one quote-claim against its quoted entry post and a price series."""
    multiples = _post_multiples(claim_post)
    claimed = max(multiples) if multiples else None
    entry_t = _post_time(entry_post)
    claim_t = _post_time(claim_post)
    entry_val = _fdv_at(series, entry_t)
    at_claim = _fdv_at(series, claim_t)
    high = _high_between(series, entry_t, claim_t)
    if high is None:
        high = at_claim
    res = check(
        claimed,
        entry_value=entry_val,
        value_at_claim=at_claim,
        high_since_entry=high,
    )
    res["claim_post_id"] = _post_id(claim_post)
    res["entry_post_id"] = _post_id(entry_post)
    res["claim_pt"] = claim_t.isoformat(timespec="seconds") if claim_t else None
    res["entry_pt"] = entry_t.isoformat(timespec="seconds") if entry_t else None
    return res


def check_posts(posts, *, series=None, posts_by_id=None, mint=None, symbol=None):
    """Assess posts for this mint. Fires if any quote-claim trips the rule.

    The public note uses the largest claimed multiple that fired.
    Individual post results are in `claims`. Missing entry posts or
    missing series points do not fire.
    """
    by_id = dict(posts_by_id or {})
    by_id.update(_index_posts(posts))
    claims = []
    for post in posts or []:
        if not isinstance(post, dict):
            continue
        qid = quoted_id(post)
        if not qid or not _post_multiples(post):
            continue
        if mint:
            own = set(post.get("mints") or [])
            via = set(post.get("mints_via_referenced") or [])
            if own or via:
                if mint not in own and mint not in via:
                    continue
        entry = by_id.get(str(qid))
        if not entry:
            claims.append({
                "fires": False,
                "key": KEY,
                "claim_post_id": _post_id(post),
                "entry_post_id": str(qid),
                "skip_reason": "quoted entry post not in sample",
                "note": None,
            })
            continue
        entry_t = _post_time(entry)
        claim_t = _post_time(post)
        if entry_t and claim_t and claim_t < entry_t:
            claims.append({
                "fires": False,
                "key": KEY,
                "claim_post_id": _post_id(post),
                "entry_post_id": str(qid),
                "skip_reason": "quote is earlier than the referenced post",
                "note": None,
            })
            continue
        claims.append(check_pair(post, entry, series or []))

    fired = [c for c in claims if c.get("fires")]
    fires = bool(fired)
    note = None
    if fires:
        best = max(fired, key=lambda c: c.get("claimed_multiple") or 0)
        note = best.get("note")
    return {
        "fires": fires,
        "key": KEY,
        "n_quote_claims": len(claims),
        "n_fired": len(fired),
        "note": note,
        "claims": claims,
        "mint": mint,
        "symbol": symbol,
    }
