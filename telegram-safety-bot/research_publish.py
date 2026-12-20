#!/usr/bin/env python3
"""Red Flags research auto-publish (gated).

ONLY red_flags may ever be published from this module. second_look and
possible_mooner are refused here and remain hard-blocked in tg.py.

Default: research_publish.red_flags_auto = false in config.json.
Flip that one switch to true AFTER Mike confirms the group explainer.
This module never posts while the switch is off; process() still builds
plans and can enqueue for quiet hours when enabled.

Quiet hours: 12:00 AM–5:59 AM America/Dawson_Creek (PT, UTC−7). Overnight
finds go to research_work/redflags_queue.jsonl; flush-queue posts after 6 AM.

Dedupe: same mint skipped for dedupe_hours (default 24) unless the fact
no new risk finding appears (see should_skip).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
PT = timezone(timedelta(hours=-7))
DISCLAIMER = (
    "⚠️ Based on info available at the time of this scan, which can change fast. "
    "This isn't an accusation or a recommendation, just a heads-up. Always do your own research."
)
BANNED = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")
DEFAULTS = {
    "red_flags_auto": False,
    "quiet_hours_pt": [0, 6],  # [start_hour_inclusive, end_hour_exclusive]
    "dedupe_hours": 24,
    "max_posts_per_day": 6,
    "header": "🚩 Red Flags",
    # Nov 15 2026 (Mike approved): ISO time with offset. Until then every run is DRAFT-ONLY: nothing is sent,
    # nothing is queued for a later flush; the would-be post is appended to research_work/redflags_draft_only.jsonl.
    "draft_only_until": None,
}


# Nov 17 2026 (Mike approved 5:47 PM Pacific, "Do all suggestions"): public Red Flags text NEVER shows a full
# contract address. Render CAs as first 6 + "…" + last 4 (e.g. CUg5Ab…pump). Full CAs stay in private logs/drafts
# (redflags_posted.json, publish log, queue, classifications files). redact_full_cas() is a final safety net for any
# base58 address that slips into notes/reasons; assert_no_full_ca() refuses to return text that still has one.
_B58 = "1-9A-HJ-NP-Za-km-z"
FULL_CA_RE = re.compile(rf"(?<![{_B58}])[{_B58}]{{32,44}}(?![{_B58}])")


def short_ca(ca) -> str:
    ca = (ca or "").strip()
    return f"{ca[:6]}…{ca[-4:]}" if len(ca) > 12 else (ca or "?")


def find_full_cas(text: str) -> list:
    return FULL_CA_RE.findall(text or "")


def redact_full_cas(text: str) -> str:
    return FULL_CA_RE.sub(lambda m: short_ca(m.group(0)), text or "")


def assert_no_full_ca(text: str) -> str:
    left = find_full_cas(text)
    if left:
        raise ValueError(f"full contract address in public text: {short_ca(left[0])}")
    return text


def public_x_text(text: str, *, allow_tags: bool = True) -> str:
    """For Red Flags X posts built by per-run scripts: shorten any full CA, then verify none remain.

    LABEL-SAFE (Mike OK Dec 8 2026): callers' handles go out WITHOUT the "@" (no notification).
    A real "@" survives only for repeat offenders (after-crash count >= 3, or >= 2 flagged claims
    in repeat_callers.json), max 1 per text (Dec 10 2026, was 2), not tagged in the last 7 days, and only while the
    1-tagged-post-per-PT-day budget is unused (see label_safe.py). For a root + reply thread call
    public_x_thread() so the reply counts with the root. Pass allow_tags=False to strip every "@".
    """
    import label_safe as LS
    return LS.apply_handle_policy(assert_no_full_ca(redact_full_cas(text)), allow_tags=allow_tags)


def public_x_thread(texts, *, allow_tags: bool = True) -> list:
    """Root + reply texts for X: root and reply count as ONE tagged post, so at most 1 real tag across all of them."""
    import label_safe as LS
    clean = [assert_no_full_ca(redact_full_cas(t)) for t in texts]
    if not allow_tags:
        return [LS.apply_handle_policy(t, allow_tags=False) for t in clean]
    return LS.apply_thread_policy(clean)


def x_red_flags_gate():
    """Dec 10 2026: (ok, reason). Call BEFORE building any Red Flags X post; if ok is False skip X for this run
    (a Red Flags-branded post already went out or is queued today). Telegram is not affected."""
    import label_safe as LS
    return LS.x_red_flags_allowed()


def is_plain_call_claim(text) -> bool:
    """Dec 1 rule J: True for a plain current-gain claim; False for past-peak-only posts."""
    import after_crash_counts as ACC
    return ACC.is_plain_call_claim(text)


def select_accounts_to_tag(posts, *, counts=None, path=None, max_per_token=4):
    """Accounts to @tag on an @early4lph4 Red Flag post (Nov 21 tagging rule + Dec 1 I/J).

    Only plain current-gain claims ("Nx on my call", "still sending", "now at $X")
    are eligible. Past-peak-only posts ("touched $126k", "hit 10x earlier",
    "peaked at", "ATH was") are never tagged. Handles are ranked by the
    running after-crash claim count (after_crash_counts.rank). Telegram
    still never gets handles. The run must still re-open and verify each
    post URL before posting.
    """
    import after_crash_counts as ACC
    import label_safe as LS
    # LABEL-SAFE (Dec 8 2026, tightened Dec 10 2026): real tags only for repeat offenders, max 1 per post,
    # 1 tagged post per PT day, no repeat handle in 7 days. Everyone else is named without "@" by public_x_text.
    picked = ACC.select_accounts_to_tag(
        posts, counts=counts, path=path, max_per_token=max_per_token,
    )
    if not LS.tag_budget_available():
        return []
    offenders = LS.offender_counts()
    recent = LS.recently_tagged()   # Dec 10 2026: no handle twice within 7 days
    picked = [r for r in picked if str(r.get("handle", "")).lower().lstrip("@") in offenders
              and str(r.get("handle", "")).lower().lstrip("@") not in recent]
    # Dec 10 2026: ONE tag per post, and the root + its reply count as one tagged post.
    return picked[:LS.MAX_TAGS_PER_POST]



# Buffer/X unauthenticated posts on this account are cut at 280 characters (Nov 21 2026:
# the ANT/AI closer and the Nov 20 $GTA 6 Coin closer were truncated mid-sentence).
# Always split overflow into a new tweet; never truncate.
X_TWEET_LIMIT = 280
_X_URL_RE = re.compile(r"https?://\S+", re.I)


def x_char_len(text: str) -> int:
    """Conservative X length: t.co URLs count as 23, emoji/wide characters as 2, else 1."""
    if not text:
        return 0

    def units(s: str) -> int:
        n = 0
        for ch in s:
            o = ord(ch)
            if o > 0xFFFF or 0x2300 <= o <= 0x23FF or 0x2600 <= o <= 0x27BF or 0x2B00 <= o <= 0x2BFF:
                n += 2
            else:
                n += 1
        return n

    n = 0
    pos = 0
    for m in _X_URL_RE.finditer(text):
        n += units(text[pos:m.start()]) + 23
        pos = m.end()
    return n + units(text[pos:])


def _max_prefix(text: str, limit: int) -> int:
    """Largest index such that x_char_len(text[:index]) <= limit."""
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if x_char_len(text[:mid]) <= limit:
            lo = mid
        else:
            hi = mid - 1
    return lo


def _split_point(text: str, limit: int) -> int:
    """Index at which to break `text` so the head stays <= limit.

    Prefers a paragraph break, then a newline, sentence, comma, or space.
    Paragraph separators are left on the tail (not in the head).
    """
    if x_char_len(text) <= limit:
        return len(text)
    cut = _max_prefix(text, limit)
    if cut <= 0:
        raise ValueError("cannot split tweet: no prefix fits in the limit")
    head = text[:cut]
    # Paragraph first: split at the last blank line in the prefix.
    i = head.rfind("\n\n")
    if i >= 8:
        return i
    for sep in ("\n", ". ", "? ", "! ", "; ", ", ", " "):
        i = head.rfind(sep)
        if i >= 8:
            return i + len(sep)
    return cut


def split_overlong_x_tweets(tweets, *, limit: int = X_TWEET_LIMIT) -> list:
    """Split any tweet over `limit` into additional tweets at a natural break. Never truncates."""
    out = []
    for raw in tweets or []:
        text = public_x_text((raw or "").strip())
        if not text:
            continue
        rest = text
        while rest:
            if x_char_len(rest) <= limit:
                out.append(rest)
                break
            at = _split_point(rest, limit)
            head, tail = rest[:at].rstrip(), rest[at:].lstrip()
            if not head or not tail or head == rest:
                at = _max_prefix(rest, limit)
                head, tail = rest[:at].rstrip(), rest[at:].lstrip()
            if not head or not tail or head == rest:
                raise ValueError("cannot split tweet without truncating")
            out.append(public_x_text(head))
            rest = tail
    for t in out:
        if x_char_len(t) > limit:
            raise ValueError(f"split tweet still over limit ({x_char_len(t)}): {t[:40]!r}")
    return out


def _cfg():
    raw = {}
    try:
        raw = (json.loads((HERE / "config.json").read_text()).get("research_publish") or {})
    except Exception:
        raw = {}
    out = dict(DEFAULTS)
    out.update({k: raw[k] for k in DEFAULTS if k in raw})
    return out


def _paths():
    work = HERE / "research_work"
    work.mkdir(parents=True, exist_ok=True)
    return {
        "posted": work / "redflags_posted.json",
        "queue": work / "redflags_queue.jsonl",
        "log": work / "redflags_publish_log.jsonl",
    }


def draft_only_active(now=None, cfg=None):
    cfg = cfg or _cfg()
    until = cfg.get("draft_only_until")
    if not until:
        return False
    try:
        u = datetime.fromisoformat(str(until))
    except ValueError:
        return True  # unparseable value fails safe: stay draft-only
    if u.tzinfo is None:
        u = u.replace(tzinfo=PT)
    return now_pt(now) < u


def _record_draft_only(text, chosen, batch, now, paths):
    _append_jsonl(
        HERE / "research_work" / "redflags_draft_only.jsonl",
        {
            "action": "draft_only_held",
            "ts": now.isoformat(timespec="seconds"),
            "batch": batch,
            "mints": [d["mint"] for d in chosen],
            "symbols": [d.get("symbol") for d in chosen],
            "text": text,
            "note": "Not sent. Draft-only window; Mike reviews before anything is published.",
        },
    )


def now_pt(now=None):
    if now is None:
        return datetime.now(PT)
    if isinstance(now, (int, float)):
        return datetime.fromtimestamp(now, PT)
    if now.tzinfo is None:
        return now.replace(tzinfo=PT)
    return now.astimezone(PT)


def in_quiet_hours(now=None, cfg=None):
    cfg = cfg or _cfg()
    start, end = cfg["quiet_hours_pt"]
    h = now_pt(now).hour
    if start == end:
        return False
    if start < end:
        return start <= h < end
    # wraps midnight
    return h >= start or h < end


def fact_fingerprint(decision: dict) -> str:
    """Stable hash of the neutral facts we would post for a mint."""
    parts = [
        decision.get("chain") or "solana",
        decision.get("mint") or "",
        decision.get("symbol") or "",
        "|".join(str(x) for x in (decision.get("reasons") or [])),
        (decision.get("review_notes") or decision.get("note") or ""),
        (decision.get("observations") or ""),
    ]
    blob = "\n".join(parts).strip().encode()
    return hashlib.sha256(blob).hexdigest()[:16]


def load_posted(path=None):
    path = path or _paths()["posted"]
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_posted(posted, path=None):
    path = path or _paths()["posted"]
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(posted, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(path)


HEADS_UP_PREFIX = "Heads-up:"
_HEADS_UP_RE = re.compile(r"(?i)^heads-up:\s*")
# Dec 8 2026 (KEP-143, Mike approved t3583u): a label a reviewer wrote at the start of the review notes
# ("Red Flag: $Poppy ...") sat right after the added "Heads-up:", so entries read "Heads-up: Red Flag:".
_NOTE_LABEL_RE = re.compile(r"(?i)^(?:heads-up|red\s+flags?)\s*:\s*")


def is_new_to_public_bar(mint, posted=None) -> bool:
    """True when this mint has not yet been published as a public Red Flag."""
    if not mint:
        return False
    posted = posted if posted is not None else load_posted()
    return mint not in (posted or {})


def with_heads_up_prefix(text, *, new=False) -> str:
    """Prefix 'Heads-up:' for tokens new to the public bar. Idempotent."""
    text = (text or "").strip()
    if not new:
        return text
    while _NOTE_LABEL_RE.match(text):   # drop leading "Heads-up:" / "Red Flag:" labels so one remains
        text = _NOTE_LABEL_RE.sub("", text, count=1).lstrip()
    return f"Heads-up: {text}" if text else "Heads-up:"


def with_heads_up_opener(text, mints=None, *, decisions=None, posted=None) -> str:
    """Prefix 'Heads-up:' on an X thread opener when every token is new to the public bar.

    Per-run X builders share this helper (same rule as the Telegram post).
    """
    text = text or ""
    if decisions and not mints:
        mints = [d.get("mint") for d in decisions]
    mints = [m for m in (mints or []) if m]
    if not mints:
        return text
    posted = posted if posted is not None else load_posted()
    if not all(is_new_to_public_bar(m, posted=posted) for m in mints):
        return text
    return with_heads_up_prefix(text, new=True)


# Dec 4 2026 fix (Mike approved t3216u): the old check compared a hash of the free-text notes, which embed live
# prices, claim counts and clock times, so the hash differed on every run and the 24h dedupe never fired (GI
# was almost posted to Telegram twice, 2:34 PM and 5:42 PM). Now: within dedupe_hours a mint is skipped UNLESS
# the decision carries a genuinely NEW risk finding (a risk tag not seen in the earlier post). Numbers and
# wording changes alone never count as material.
_RISK_TAGS = [
    ("mint_authority_live", r"\b(?:quote )?mint authority (?:is |still |remains )?(?:live|active|enabled|not revoked)"),
    ("freeze_authority_live", r"\bfreeze authority (?:is |still |remains )?(?:live|active|enabled|not revoked)"),
    ("liquidity_removed", r"\bliquidity (?:was |has been )?(?:removed|pulled|drained)|\blp (?:removed|pulled|burned? down)"),
    ("dev_sold", r"\b(?:dev|creator|deployer)\b[^.]{0,40}\b(?:sold|dumped|exited)"),
    ("top_holders_dumping", r"top holders? (?:are |is )?(?:dumping|selling)|holders? (?:are )?dumping"),
    ("bundled_supply", r"bundl(?:e|ed|ers?)"),
    ("copycat_ticker", r"copycat|real token"),
    ("fake_market_cap", r"market cap the pool never reached|never reached"),
    ("fast_crash_alert", r"fast alert|80% or more within 15 minutes|15-minute"),
]


def _norm_reason(r) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[$]?\d[\d,._]*[kKmMbB%x]?", "#", str(r).lower())).strip()


def risk_signature(decision: dict) -> list:
    """Sorted stable tags: normalized reason texts (numbers stripped) + risk tags found in reasons/notes."""
    reasons = decision.get("reasons") or []
    text = " ".join(str(x) for x in reasons) + " " + (decision.get("review_notes") or decision.get("note") or "")
    text = text.lower()
    tags = {"tag:" + name for name, rx in _RISK_TAGS if re.search(rx, text)}
    tags |= {"reason:" + _norm_reason(r) for r in reasons}
    return sorted(tags)


def should_skip(mint, fingerprint, posted=None, now=None, cfg=None, decision=None):
    """Return (skip: bool, reason: str).

    Skip when this mint was already published within dedupe_hours, unless `decision` carries a risk
    signature entry the earlier post did not have. Exact-fingerprint repeats are always skipped in-window.
    """
    cfg = cfg or _cfg()
    posted = posted if posted is not None else load_posted()
    mint = (mint or "").strip()
    rec = posted.get(mint) or {}
    if not rec:
        return False, "new"
    prev_fp = rec.get("fingerprint")
    prev_ts = float(rec.get("ts") or 0)
    age_h = (now_pt(now).timestamp() - prev_ts) / 3600.0
    if age_h >= float(cfg["dedupe_hours"]):
        return False, "dedupe_expired"
    if prev_fp == fingerprint:
        return True, f"dedupe_{age_h:.1f}h"
    if decision is not None and rec.get("risk_sig") is not None:
        new = set(risk_signature(decision)) - set(rec["risk_sig"])
        if new:
            return False, "material_change"
    return True, f"dedupe_{age_h:.1f}h_no_new_risk"


# Well-known tickers that often get copied. Only include a CA after verifying
# it against an authoritative source (official site/docs or CoinGecko). Never guess.
# Update this map when verifying a new ticker; omit ca to force the site-check line.
KNOWN_REAL_TOKENS = {
    "PUMP": {
        "label": "pump.fun",
        "ca": "pumpCmXqMfrsAkQ5r49WcJnRayYRqmXz6ae8H7H9Dfn",
        "sources": [
            "https://www.coingecko.com/en/coins/pump-fun",
            "https://api.coingecko.com/api/v3/coins/pump-fun",
            "https://phantom.com/learn/crypto-101/how-to-buy-pump-token",
        ],
        "verified_pt": "2026-11-09",
    },
}

_COPYCAT_HINT = re.compile(
    r"(?i)\b(copycat|copy\s*cat|not the (?:real|established)|uses the \$[A-Z0-9]+ ticker but|ticker (?:is )?copied|lookalike|impersonat)\b"
)


def is_copycat_entry(decision: dict) -> bool:
    """True when notes/reasons indicate a well-known ticker is being copied."""
    blob = " ".join(
        [
            str(decision.get("review_notes") or ""),
            str(decision.get("note") or ""),
            " ".join(str(r) for r in (decision.get("reasons") or [])),
        ]
    )
    if _COPYCAT_HINT.search(blob):
        return True
    # Also treat exact ticker match against the known map plus a different mint as copycat
    # only when the notes already say it isn't the real one (hint above). No silent guesses.
    return False


def copycat_real_token_line(decision: dict) -> str | None:
    """Factual real-token line for copycat-ticker posts. Never invents a CA."""
    if not is_copycat_entry(decision):
        return None
    sym = re.sub(r"[^A-Za-z0-9]", "", (decision.get("symbol") or "")).upper()
    if not sym:
        return None
    info = KNOWN_REAL_TOKENS.get(sym)
    if not info:
        return (
            f"• Not the real ${sym}. Check the official project site for the verified contract."
        )
    label = info.get("label") or sym
    ca = (info.get("ca") or "").strip()
    if ca:
        return f"• Not the real ${sym} ({label}). Real contract starts {ca[:6]} and ends {ca[-4:]} ({short_ca(ca)})."
    return (
        f"• Not the real ${sym} ({label}). Check the official project site for the verified contract."
    )


PUBLIC_LIQUIDITY_UNVERIFIED = "Liquidity unverified."
_LIQ_MISMATCH_SENTENCE = re.compile(
    r"(?i)liquidity display mismatch:.*?pricing artifact\.?"
)


def liquidity_sources_disagree(decision: dict) -> bool:
    """True when DexScreener and RugCheck disagree, or liquidity could not be verified."""
    st = ((decision or {}).get("liquidity_check") or {}).get("status")
    return st in ("liquidity_display_mismatch", "liquidity_unverified")


def liquidity_note(decision: dict) -> str | None:
    """Public wording when the liquidity sanity check flagged this token.

    From Nov 22, 2026 1:57 PM Pacific (Mike approved "Yes do suggestions"):
    when the sources disagree, or liquidity is unverified, public posts say
    "Liquidity unverified." and do not quote a liquidity number. The detailed
    DexScreener vs RugCheck figures stay on liquidity_check.note for private
    review only.
    """
    if liquidity_sources_disagree(decision):
        return PUBLIC_LIQUIDITY_UNVERIFIED
    return None


def _public_text_without_liq_amounts(text, decision) -> str:
    """Replace a private mismatch note that leaked into review_notes."""
    if not text or not liquidity_sources_disagree(decision):
        return text
    lc = (decision or {}).get("liquidity_check") or {}
    detail = (lc.get("note") or "").strip()
    if detail and detail in text:
        text = text.replace(detail, PUBLIC_LIQUIDITY_UNVERIFIED)
    text = _LIQ_MISMATCH_SENTENCE.sub(PUBLIC_LIQUIDITY_UNVERIFIED, text)
    return text


def stale_claim_is_public(decision: dict) -> bool:
    """True when a stale current-value claim meets the public bar (>=2 accounts or >=3 posts)."""
    import stale_claim_check as SCC
    sc = (decision or {}).get("stale_claim_check") or {}
    return SCC.meets_public_bar(sc)


def fast_alert_is_public(decision: dict) -> bool:
    """True when a 15-minute / 3-account fast crash alert fired (already at the public bar)."""
    import promo_pattern_flags as PPF
    fa = (decision or {}).get("fast_alert_check") or {}
    return PPF.meets_fast_alert_bar(fa)


def is_early_lead(decision: dict) -> bool:
    """True when copied promo text across tokens is an early watch/priority signal.

    Supporting evidence / shortlist priority only — never proof on its own
    and never enough to publish a Red Flag.
    """
    tt = (decision or {}).get("template_text_check") or {}
    if tt.get("early_lead") or (tt.get("fires") and tt.get("standalone") is False):
        if tt.get("one_liner") or tt.get("fires"):
            return True
    return False


def publish_sort_key(decision) -> tuple:
    """Fast alerts first, then already-qualified flags that also have an early lead."""
    if fast_alert_is_public(decision):
        return (0, 0)
    if is_early_lead(decision):
        return (1, 0)
    return (2, 0)


def early_leads(decisions) -> list:
    """Tokens with cross-mint copied promo text, for watch/shortlist priority only."""
    out = []
    for d in decisions or []:
        if not is_early_lead(d):
            continue
        tt = d.get("template_text_check") or {}
        out.append({
            "mint": d.get("mint"),
            "symbol": d.get("symbol"),
            "section": d.get("section"),
            "early_lead": True,
            "standalone": False,
            "public": False,
            "one_liner": tt.get("one_liner") or tt.get("note"),
        })
    return out


def format_entry(decision: dict, *, posted=None) -> str:
    sym = decision.get("symbol") or "?"
    mint = decision.get("mint") or "?"
    notes = (decision.get("review_notes") or "").strip()
    reasons = [str(r) for r in (decision.get("reasons") or []) if r]
    new = is_new_to_public_bar(None if mint == "?" else mint, posted=posted)
    # Strip reviewer boilerplate from public bullets
    public_reasons = []
    for r in reasons:
        low = r.lower()
        if low.startswith("reviewer:"):
            continue
        if "private triage" in low:
            continue
        public_reasons.append(r)
    lines = [f"{sym}", f"CA: {short_ca(mint) if mint != '?' else mint}"]   # never the full CA in public text
    real_line = copycat_real_token_line(decision)
    if real_line:
        lines.append(real_line)
    if notes:
        body = _public_text_without_liq_amounts(notes, decision)
        lines.append(f"• {with_heads_up_prefix(body, new=new)}")
    elif public_reasons:
        for i, r in enumerate(public_reasons[:3]):
            body = f"Observed / reported: {r}"
            if i == 0:
                body = with_heads_up_prefix(body, new=new)
            lines.append(f"• {body}")
    else:
        lines.append(f"• {with_heads_up_prefix('Flagged in research review; see prior notes.', new=new)}")
    lc_note = liquidity_note(decision)
    if lc_note and lc_note not in "\n".join(lines):
        lines.append(f"• {lc_note}")
    fm = decision.get("fake_mcap_check") or {}
    if fm.get("fires") and fm.get("note") and fm["note"] not in "\n".join(lines):
        lines.append(f"• {fm['note']}")
    pc = decision.get("post_crash_check") or {}
    if pc.get("fires") and pc.get("note") and pc["note"] not in "\n".join(lines):
        lines.append(f"• {pc['note']}")
    burst = decision.get("burst_fake_mcap_check") or {}
    if burst.get("fires") and burst.get("note") and burst["note"] not in "\n".join(lines):
        lines.append(f"• {burst['note']}")
    sc = decision.get("stale_claim_check") or {}
    if sc.get("fires") and sc.get("note") and sc["note"] not in "\n".join(lines):
        lines.append(f"• {sc['note']}")
    fa = decision.get("fast_alert_check") or {}
    if fa.get("fires") and fa.get("note") and fa["note"] not in "\n".join(lines):
        lines.append(f"• {fa['note']}")
    tt = decision.get("template_text_check") or {}
    one = tt.get("one_liner") or (tt.get("note") if tt.get("fires") and not tt.get("standalone", True) else None)
    if one and one not in "\n".join(lines):
        lines.append(f"• {one}")
    try:
        import venue_warning as VW
        vline = VW.line_for_decision(decision, short=True)
        if vline and vline not in "\n".join(lines):
            lines.append(f"• {vline}")
    except Exception:
        pass
    # Dec 1 PM rules L and N: factual lines only (never "liar").
    im = decision.get("impossible_multiple_check") or {}
    if im.get("fires") and im.get("note") and im["note"] not in "\n".join(lines):
        lines.append(f"• {im['note']}")
    stc = decision.get("stepped_claims_check") or {}
    if stc.get("fires") and stc.get("note") and stc["note"] not in "\n".join(lines):
        lines.append(f"• {stc['note']}")
    eqc = decision.get("entry_then_quote_claim_check") or {}
    if eqc.get("fires") and eqc.get("note") and eqc["note"] not in "\n".join(lines):
        lines.append(f"• {eqc['note']}")
    return "\n".join(lines)



CALLER_STAT_MIN_N = 100


def _has_call_or_profit_claim(decision) -> bool:
    """True when this Red Flag has a post-crash call claim or a fake profit / fake market-cap claim."""
    import promo_pattern_flags as PPF
    crash = PPF.post_crash_from_decision(decision)
    if crash and crash.get("fires"):
        return True
    fm = (decision or {}).get("fake_mcap_check") or {}
    if fm.get("fires"):
        return True
    burst = (decision or {}).get("burst_fake_mcap_check") or {}
    if burst.get("fires"):
        return True
    return False


def _usernames_from_decision(decision) -> set:
    """Collect account handles if they are already on the decision. Never used in public text."""
    names = set()

    def walk(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in ("username", "author", "handle", "screen_name") and v:
                    names.add(str(v).lstrip("@").lower())
                else:
                    walk(v)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(decision)
    return names


def _repeat_caller_involved(decision, *, repeat_set=None, called_mints=None) -> bool:
    """Whether the claim is from an account on the private repeat-caller list.

    If the decision already carries usernames, those are checked against the list
    and win. If no usernames are present, a mint in the caller_vs_random events
    ledger is accepted as a name-free stand-in (that ledger only records first
    posts by listed accounts). Never returns or logs the names themselves.
    """
    if not decision:
        return False
    if decision.get("repeat_caller_involved") is True:
        return True
    if decision.get("repeat_caller_involved") is False:
        return False
    names = _usernames_from_decision(decision)
    if names:
        if repeat_set is None:
            try:
                import caller_vs_random as cvr
                repeat_set = cvr.repeat_caller_set()
            except Exception:
                return False
        listed = {str(x).lstrip("@").lower() for x in (repeat_set or set())}
        return bool(names & listed)
    mint = decision.get("mint")
    if not mint:
        return False
    if called_mints is not None:
        return mint in called_mints
    try:
        import caller_vs_random as cvr
        return any((r.get("data") or {}).get("mint") == mint for r in cvr.L["events"].rows())
    except Exception:
        return False


def load_caller_6h_stat(*, report=None):
    """Recompute the 6h called-arm median and n from caller_vs_random. None if unusable."""
    try:
        if report is None:
            import caller_vs_random as cvr
            report = cvr.report()
        elif callable(report):
            report = report()
        if not report:
            return None
        arm = (report.get("arms") or {}).get("called_6h") or {}
        n_out = int(arm.get("n") or 0)
        n_un = int(arm.get("n_unavailable") or 0)
        n = n_out - n_un
        med = arm.get("median_return")
        if med is None or n < CALLER_STAT_MIN_N or med >= 0:
            return None
        as_of = report.get("generated_pt") or now_pt().strftime("%b %d %-I:%M %p Pacific")
        return {
            "n": n,
            "median_return": med,
            "median_pct": int(round(abs(float(med)) * 100)),
            "as_of": as_of,
        }
    except Exception:
        return None


def format_caller_stat_line(stat) -> str | None:
    """Plain public line. Returns None when the sample is too small or the stat is missing."""
    if not stat:
        return None
    n = stat.get("n")
    pct = stat.get("median_pct")
    as_of = stat.get("as_of")
    med = stat.get("median_return")
    if n is None or int(n) < CALLER_STAT_MIN_N or pct is None or not as_of:
        return None
    if med is not None and med >= 0:
        return None
    return (
        f"In our tracking, coins called this way fell a median {int(pct)}% "
        f"within 6 hours of the call (n={int(n)}, as of {as_of})."
    )


def caller_stat_line_for_posts(decisions, *, stat="auto", repeat_set=None, called_mints=None) -> str | None:
    """One line for a public post, or None. Recomputes live numbers when stat='auto'."""
    rows = [
        d for d in (decisions or [])
        if _has_call_or_profit_claim(d)
        and _repeat_caller_involved(d, repeat_set=repeat_set, called_mints=called_mints)
    ]
    if not rows:
        return None
    st = load_caller_6h_stat() if stat == "auto" else stat
    return format_caller_stat_line(st)


def with_caller_stat_line(text, decisions, *, stat="auto", repeat_set=None, called_mints=None) -> str:
    """Append the caller stat line to Red Flags X text when the rule applies, then CA-guard."""
    line = caller_stat_line_for_posts(
        decisions, stat=stat, repeat_set=repeat_set, called_mints=called_mints
    )
    text = text or ""
    if line and line not in text:
        text = text.rstrip() + "\n\n" + line
    return public_x_text(text)


TELEGRAM_LIMIT = 4096


def format_red_flags_post(decisions, *, scanned_at_label=None, header=None, cfg=None,
                          caller_stat="auto", repeat_set=None, called_mints=None,
                          enforce_limit=True, posted=None) -> str:
    """Group-facing post body for red_flags rows only."""
    cfg = cfg or _cfg()
    rows = [d for d in decisions if d.get("section") == "red_flags" and d.get("mint")]
    if not rows:
        return ""
    posted = posted if posted is not None else load_posted()
    title = header or cfg["header"]
    if scanned_at_label:
        title = f"{title} · {scanned_at_label}"
    blocks = [title, "Neutral heads-ups only. Exact mint matters — tickers get copied. Match the first 6 and last 4 characters.", ""]
    for d in rows:
        blocks.append(format_entry(d, posted=posted))
        blocks.append("")
    line = caller_stat_line_for_posts(
        rows, stat=caller_stat, repeat_set=repeat_set, called_mints=called_mints
    )
    if line:
        blocks.append(line)
        blocks.append("")
    blocks.append(DISCLAIMER)
    text = redact_full_cas("\n".join(blocks).rstrip() + "\n")   # notes/reasons may quote a mint
    assert_no_full_ca(text)
    chk = re.sub(r"(?i)rugcheck\.xyz/tokens/\w+", "", text)
    bad = BANNED.search(chk)
    if bad:
        raise ValueError(f"banned wording in red flags post: {bad.group(0)!r}")
    if enforce_limit and len(text) > TELEGRAM_LIMIT:
        # Callers that can split (process/flush) use pack_red_flags_posts instead.
        raise ValueError(f"red flags post too long ({len(text)} chars); split the run")
    return text


def pack_red_flags_posts(decisions, *, scanned_at_label=None, cfg=None, limit=TELEGRAM_LIMIT,
                         caller_stat="auto", repeat_set=None, called_mints=None, posted=None):
    """Split red_flags rows into one or more Telegram posts, each <= limit.

    Nov 23 2026: an overnight queue of 7 entries made one 6.7K-char post and the
    6 AM flush failed. Each part keeps the header, intro line, caller stat line
    (when it applies to that part) and the full disclaimer. Order is kept.
    Returns a list of (rows, text). One part when everything fits (old behavior:
    label unchanged). Raises if a single entry cannot fit on its own.
    """
    cfg = cfg or _cfg()
    rows = [d for d in decisions if d.get("section") == "red_flags" and d.get("mint")]
    if not rows:
        return []
    posted = posted if posted is not None else load_posted()
    kw = dict(cfg=cfg, caller_stat=caller_stat, repeat_set=repeat_set, called_mints=called_mints, posted=posted)
    whole = format_red_flags_post(rows, scanned_at_label=scanned_at_label, enforce_limit=False, **kw)
    if len(whole) <= limit:
        return [(rows, whole)]

    def label_for(i, n):
        tag = f"part {i}/{n}"
        return f"{scanned_at_label} · {tag}" if scanned_at_label else tag

    # Greedy pack using a worst-case label width, then render real "part i/n" labels.
    n_guess = len(rows)
    groups, cur = [], []
    for d in rows:
        trial = cur + [d]
        t = format_red_flags_post(trial, scanned_at_label=label_for(n_guess, n_guess),
                                  enforce_limit=False, **kw)
        if len(t) <= limit:
            cur = trial
            continue
        if not cur:
            raise ValueError(f"single red flag entry too long ({len(t)} chars): {d.get('symbol')}")
        groups.append(cur)
        cur = [d]
        t1 = format_red_flags_post(cur, scanned_at_label=label_for(n_guess, n_guess),
                                   enforce_limit=False, **kw)
        if len(t1) > limit:
            raise ValueError(f"single red flag entry too long ({len(t1)} chars): {d.get('symbol')}")
    if cur:
        groups.append(cur)
    n = len(groups)
    out = []
    for i, g in enumerate(groups, 1):
        text = format_red_flags_post(g, scanned_at_label=label_for(i, n), **kw)  # enforces limit
        out.append((g, text))
    return out


def _joined_preview(rows, label, cfg):
    """Preview text for held/switch-off plans; parts joined when over the limit."""
    parts = pack_red_flags_posts(rows, scanned_at_label=label, cfg=cfg)
    return "\n\n----- next post -----\n\n".join(t for _r, t in parts)


def _append_jsonl(path, rec):
    with open(path, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def _day_key(now=None):
    return now_pt(now).strftime("%Y-%m-%d")


def posts_today(log_path=None, now=None):
    path = log_path or _paths()["log"]
    if not path.exists():
        return 0
    day = _day_key(now)
    n = 0
    for line in path.read_text().splitlines():
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("day") == day and r.get("action") == "posted":
            n += 1
    return n


def select_for_publish(decisions, *, now=None, cfg=None, posted=None):
    """Filter to red_flags that pass dedupe. Never includes other sections."""
    cfg = cfg or _cfg()
    posted = posted if posted is not None else load_posted()
    now = now_pt(now)
    chosen, skipped = [], []
    for d in decisions:
        section = d.get("section")
        mint = d.get("mint")
        if section != "red_flags":
            skipped.append({"mint": mint, "reason": f"section_{section}"})
            continue
        if not mint:
            skipped.append({"mint": None, "reason": "missing_mint"})
            continue
        # Nov 17 2026 3:21 PM Pacific: thin post-crash call flags stay private.
        import promo_pattern_flags as PPF
        if (PPF.blocks_public_post_crash(d)
                and not stale_claim_is_public(d)
                and not fast_alert_is_public(d)):
            skipped.append({"mint": mint, "reason": "post_crash_thin_evidence"})
            continue
        # Copied promo text is an early lead only — never enough on its own.
        fp = fact_fingerprint(d)
        skip, why = should_skip(mint, fp, posted=posted, now=now, cfg=cfg, decision=d)
        if skip:
            skipped.append({"mint": mint, "reason": why, "fingerprint": fp})
        else:
            chosen.append(dict(d, _fingerprint=fp, _dedupe_reason=why))
    chosen.sort(key=publish_sort_key)
    return chosen, skipped


def enqueue(decisions, *, batch=None, now=None, reason="quiet_hours"):
    path = _paths()["queue"]
    rec = {
        "queued_at": now_pt(now).isoformat(timespec="seconds"),
        "reason": reason,
        "batch": batch,
        "decisions": [d for d in decisions if d.get("section") == "red_flags"],
    }
    _append_jsonl(path, rec)
    return rec


def read_queue(path=None):
    path = path or _paths()["queue"]
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except Exception:
            continue
    return out


def clear_queue(path=None):
    path = path or _paths()["queue"]
    if path.exists():
        path.write_text("")


def send_post(text, *, send=None, dry_run=False):
    """Post to the Red Flags topic via bot.act routing. send= override for tests."""
    if send is not None:
        return send(text)
    if dry_run:
        return {"ok": True, "dry_run": True, "result": {"message_id": 0}}
    import bot  # local Costco Cat bot helper

    res = bot.act(
        "sendMessage",
        "content:redflag",
        chat_id=bot.CHAT_ID,
        text=text,
        link_preview_options={"is_disabled": True},
    )
    return res


def process(decisions, *, batch=None, now=None, send=None, force_enable=None, dry_run=False, scanned_at_label=None,
            enqueue_unsent=True):
    """Main entry after a research run.

    Returns a plan dict. Posts only when red_flags_auto is true (or force_enable
    for tests), outside quiet hours, with at least one new/changed mint.
    """
    cfg = _cfg()
    enabled = cfg["red_flags_auto"] if force_enable is None else bool(force_enable)
    now = now_pt(now)
    paths = _paths()
    posted = load_posted(paths["posted"])
    chosen, skipped = select_for_publish(decisions, now=now, cfg=cfg, posted=posted)
    plan = {
        "enabled": enabled,
        "quiet_hours": in_quiet_hours(now, cfg),
        "batch": batch,
        "at": now.isoformat(timespec="seconds"),
        "chosen_mints": [d["mint"] for d in chosen],
        "skipped": skipped,
        "action": "noop",
    }
    # Refuse non-red sections explicitly in the plan
    other = sorted({d.get("section") for d in decisions if d.get("section") not in (None, "red_flags")})
    if other:
        plan["ignored_sections"] = other

    if not chosen:
        plan["action"] = "nothing_to_post"
        return plan

    if not enabled:
        plan["action"] = "switch_off"
        plan["preview"] = _joined_preview(chosen, scanned_at_label, cfg)
        return plan

    if draft_only_active(now, cfg):
        label = scanned_at_label or now.strftime("%b %d %-I:%M %p PT")
        text = _joined_preview(chosen, label, cfg)
        plan["action"] = "draft_only_held"
        plan["draft_only_until"] = cfg.get("draft_only_until")
        plan["preview"] = text
        if not dry_run:
            _record_draft_only(text, chosen, batch, now, paths)
        return plan

    if in_quiet_hours(now, cfg):
        label = scanned_at_label or now.strftime("%b %d %-I:%M %p PT")
        plan["preview"] = _joined_preview(chosen, label, cfg)
        if dry_run:
            # --dry-run must not write the overnight queue (Nov 30 bug).
            plan["action"] = "would_queue_quiet_hours"
            plan["queue_retained_for_dry_run"] = True
            return plan
        enqueue(chosen, batch=batch, now=now, reason="quiet_hours")
        plan["action"] = "queued_quiet_hours"
        return plan

    if posts_today(paths["log"], now) >= int(cfg["max_posts_per_day"]):
        label = scanned_at_label or now.strftime("%b %d %-I:%M %p PT")
        plan["preview"] = _joined_preview(chosen, label, cfg)
        if dry_run:
            plan["action"] = "would_queue_daily_cap"
            plan["queue_retained_for_dry_run"] = True
            return plan
        if enqueue_unsent:   # flush-queue keeps its own queue; don't duplicate it
            enqueue(chosen, batch=batch, now=now, reason="daily_cap")
        plan["action"] = "queued_daily_cap"
        return plan

    label = scanned_at_label or now.strftime("%b %d %-I:%M %p PT")
    parts = pack_red_flags_posts(chosen, scanned_at_label=label, cfg=cfg)
    plan["parts"] = len(parts)
    cap = int(cfg["max_posts_per_day"])
    used = posts_today(paths["log"], now)
    sent_mints, results, previews = [], [], []
    failed = False
    capped_rows = []
    for idx, (rows, text) in enumerate(parts, 1):
        if not dry_run and used >= cap:
            # Daily cap hit mid-run: keep the rest for later (each part = 1 post).
            for r, _t in parts[idx - 1:]:
                capped_rows.extend(r)
            break
        res = send_post(text, send=send, dry_run=dry_run)
        ok = bool(res.get("ok"))
        mid = ((res.get("result") or {}) or {}).get("message_id")
        results.append({
            "part": idx, "ok": ok, "message_id": mid, "chars": len(text),
            "mints": [d["mint"] for d in rows],
            "send": {k: res.get(k) for k in ("ok", "dry_run", "description") if k in res or k == "ok"},
        })
        if dry_run:
            previews.append(text)
        if not ok:
            failed = True
            break
        used += 1
        sent_mints.extend(d["mint"] for d in rows)
        if not dry_run:
            ts = now.timestamp()
            for d in rows:
                posted[d["mint"]] = {
                    "fingerprint": d["_fingerprint"],
                    "risk_sig": risk_signature(d),
                    "ts": ts,
                    "symbol": d.get("symbol"),
                    "batch": batch,
                    "message_id": mid,
                }
            save_posted(posted, paths["posted"])
            rec = {
                "action": "posted",
                "day": _day_key(now),
                "ts": now.isoformat(timespec="seconds"),
                "batch": batch,
                "message_id": mid,
                "mints": [d["mint"] for d in rows],
            }
            if len(parts) > 1:
                rec["part"] = f"{idx}/{len(parts)}"
            _append_jsonl(paths["log"], rec)
    unsent = [d["mint"] for d in chosen if d["mint"] not in set(sent_mints)]
    plan["sent_mints"] = sent_mints
    plan["unsent_mints"] = unsent
    plan["part_results"] = results
    first = results[0] if results else {}
    plan["message_id"] = first.get("message_id")
    plan["message_ids"] = [r["message_id"] for r in results if r["ok"]]
    plan["send"] = first.get("send", {})
    if failed:
        plan["action"] = "send_failed" if not sent_mints else "partial_send_failed"
    elif capped_rows:
        plan["action"] = "partial_daily_cap" if sent_mints else "queued_daily_cap"
    else:
        plan["action"] = "posted"
    if not dry_run and enqueue_unsent and unsent and (sent_mints or capped_rows):
        # Keep what did not go out so flush-queue can retry it.
        enqueue([d for d in chosen if d["mint"] in set(unsent)], batch=batch, now=now,
                reason="daily_cap" if capped_rows and not failed else "send_failed_part")
    if dry_run and results and all(r["ok"] for r in results):
        plan["preview"] = previews[0] if len(previews) == 1 else ("\n\n----- next post -----\n\n".join(previews))
        plan["previews"] = previews
    return plan


def flush_queue(*, now=None, send=None, force_enable=None, dry_run=False):
    """Post queued overnight red_flags after quiet hours end."""
    cfg = _cfg()
    enabled = cfg["red_flags_auto"] if force_enable is None else bool(force_enable)
    now = now_pt(now)
    if not enabled:
        return {"action": "switch_off", "enabled": False}
    if draft_only_active(now, cfg):
        return {"action": "draft_only_queue_held", "draft_only_until": cfg.get("draft_only_until"),
                "queued_items": len(read_queue())}
    if in_quiet_hours(now, cfg):
        return {"action": "still_quiet_hours", "at": now.isoformat(timespec="seconds")}
    items = read_queue()
    if not items:
        return {"action": "queue_empty"}
    # Merge queued decisions, latest wins per mint
    by_mint = {}
    for item in items:
        for d in item.get("decisions") or []:
            if d.get("section") == "red_flags" and d.get("mint"):
                by_mint[d["mint"]] = d
    decisions = list(by_mint.values())
    plan = process(
        decisions,
        batch="queue_flush",
        now=now,
        send=send,
        force_enable=True,
        dry_run=dry_run,
        scanned_at_label=now.strftime("queued · flushed %b %d %-I:%M %p PT"),
        enqueue_unsent=False,
    )
    action = plan.get("action")
    if dry_run:
        if action in ("posted", "nothing_to_post"):
            plan["queue_retained_for_dry_run"] = True
        return plan
    if action in ("posted", "nothing_to_post"):
        clear_queue()
    elif plan.get("sent_mints"):
        # Partial: some parts posted, a later part failed or hit the cap.
        # Remove only what actually posted; leave the rest for a retry.
        retain_queue_except(plan["sent_mints"])
        plan["queue_retained_mints"] = plan.get("unsent_mints", [])
    return plan


def retain_queue_except(sent_mints, path=None):
    """Rewrite the queue without decisions whose mint already posted."""
    path = path or _paths()["queue"]
    sent = set(sent_mints)
    keep = []
    for item in read_queue(path):
        ds = [d for d in (item.get("decisions") or []) if d.get("mint") not in sent]
        if ds:
            keep.append(dict(item, decisions=ds))
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in keep))
    return keep


def main(argv=None):
    ap = argparse.ArgumentParser(description="Gated Red Flags auto-publish")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("process", help="Process a classifications JSON list from a research run")
    p.add_argument("--classifications", required=True, help="Path to classifications JSON (list) or JSONL")
    p.add_argument("--batch", default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--scanned-at", default=None, help="Label like 'Nov 8 8:21 PM PT'")
    f = sub.add_parser("flush-queue", help="Flush quiet-hours queue (after 6 AM PT)")
    f.add_argument("--dry-run", action="store_true")
    s = sub.add_parser("status", help="Show switch, quiet hours, queue depth, posts today")
    args = ap.parse_args(argv)

    if args.cmd == "status":
        cfg = _cfg()
        q = read_queue()
        print(
            json.dumps(
                {
                    "red_flags_auto": cfg["red_flags_auto"],
                    "draft_only_until": cfg.get("draft_only_until"),
                    "draft_only_active": draft_only_active(None, cfg),
                    "quiet_hours_now": in_quiet_hours(),
                    "queue_items": len(q),
                    "queue_mints": sorted(
                        {
                            d.get("mint")
                            for item in q
                            for d in (item.get("decisions") or [])
                            if d.get("mint")
                        }
                    ),
                    "x_red_flags_allowed": x_red_flags_gate(),
                    "posts_today": posts_today(),
                    "posted_mints": len(load_posted()),
                    "disclaimer": DISCLAIMER,
                },
                indent=2,
            )
        )
        return 0

    if args.cmd == "flush-queue":
        plan = flush_queue(dry_run=args.dry_run)
        print(json.dumps(plan, indent=2, default=str))
        return 0 if plan.get("action") not in ("send_failed", "partial_send_failed") else 1

    # process
    path = Path(args.classifications)
    raw = path.read_text()
    if path.suffix == ".jsonl" or (raw.lstrip().startswith("{") and "\n{" in raw):
        decisions = [json.loads(line) for line in raw.splitlines() if line.strip()]
    else:
        decisions = json.loads(raw)
        if isinstance(decisions, dict) and "decisions" in decisions:
            decisions = decisions["decisions"]
    if not isinstance(decisions, list):
        raise SystemExit("classifications must be a JSON list")
    plan = process(
        decisions,
        batch=args.batch or path.stem,
        dry_run=args.dry_run,
        scanned_at_label=args.scanned_at,
    )
    # Don't dump huge preview unless dry-run / switch off
    print(json.dumps({k: v for k, v in plan.items() if k != "preview" or args.dry_run}, indent=2, default=str))
    if args.dry_run and plan.get("preview"):
        print("--- preview ---")
        print(plan["preview"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
