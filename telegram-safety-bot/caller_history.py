#!/usr/bin/env python3
"""Read-only local caller track-record lookup for the Costco Cat Telegram bot (/caller <handle>).

Searches verified local Costco Cat logs and ledgers without making network calls or fabricating data:
  - /workspace/telegram/research_work/repeat_callers.json
  - /workspace/telegram/prepump_system/data/caller_scores.json
  - /workspace/telegram/prepump_system/data/early_callers.json
  - /workspace/telegram/prepump_system/data/late_callers.json
  - /workspace/telegram/caller/cache/<handle>.json

Strictly neutral, factual, and 100% free of banned words.
"""
import json
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPEAT_CALLERS_PATH = os.path.join(HERE, "research_work", "repeat_callers.json")
CALLER_SCORES_PATH = os.path.join(HERE, "prepump_system", "data", "caller_scores.json")
EARLY_CALLERS_PATH = os.path.join(HERE, "prepump_system", "data", "early_callers.json")
LATE_CALLERS_PATH = os.path.join(HERE, "prepump_system", "data", "late_callers.json")
CALLER_CACHE_DIR = os.path.join(HERE, "caller", "cache")

HANDLE_RE = re.compile(r"^@?([A-Za-z0-9_]{1,32})$")
URL_HANDLE_RE = re.compile(r"(?i)^(?:https?://)?(?:www\.)?(?:x|twitter|t)\.(?:com|me)/([A-Za-z0-9_]{1,32})(?:[/?#].*)?$")

try:
    import redflags as RF
    BANNED = RF.BANNED_WORDS
except Exception:  # pragma: no cover
    BANNED = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")

DISCLAIMER = "Not financial advice. DYOR. Not affiliated with Costco."

# Lightweight mtime-keyed cache so 10 MB repeat_callers.json isn't reparsed on every command
_INDEX_CACHE = {}


def _pt_time(ts=None):
    return time.strftime("%-I:%M %p", time.localtime(ts or time.time())) + " PT"


def _short(a, n=4):
    if not a:
        return "?"
    return f"{a[:n]}…{a[-n:]}" if len(a) > 2 * n + 2 else a


def _safe_text(text, fallback):
    if BANNED.search(text or ""):
        return fallback
    return text


def normalize_handle(raw):
    """Normalize @handle, handle, or x.com/t.me URL into a clean lowercase key + display handle."""
    s = (raw or "").strip()
    if not s:
        return None
    tok = s.split()[0].strip().rstrip(".,!?")
    m = URL_HANDLE_RE.match(tok) or HANDLE_RE.match(tok)
    if not m:
        return None
    return m.group(1)


def _load_json_cached(path):
    if not path or not os.path.exists(path):
        return None
    try:
        mt = os.path.getmtime(path)
    except OSError:
        return None
    hit = _INDEX_CACHE.get(path)
    if hit and hit[0] == mt:
        return hit[1]
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return None
    _INDEX_CACHE[path] = (mt, data)
    return data


def _repeat_index():
    """Return {handle_lower: (display_handle, list_of_records)} from repeat_callers.json."""
    path = REPEAT_CALLERS_PATH
    key = ("repeat_idx", path)
    if not os.path.exists(path):
        return {}
    try:
        mt = os.path.getmtime(path)
    except OSError:
        return {}
    hit = _INDEX_CACHE.get(key)
    if hit and hit[0] == mt:
        return hit[1]
    raw = _load_json_cached(path)
    idx = {}
    if isinstance(raw, dict):
        for h, rows in raw.items():
            if isinstance(h, str) and isinstance(rows, list):
                idx[h.lower()] = (h, rows)
    _INDEX_CACHE[key] = (mt, idx)
    return idx


def _scores_index():
    """Return {handle_lower: entry} from caller_scores.json."""
    path = CALLER_SCORES_PATH
    key = ("scores_idx", path)
    if not os.path.exists(path):
        return {}
    try:
        mt = os.path.getmtime(path)
    except OSError:
        return {}
    hit = _INDEX_CACHE.get(key)
    if hit and hit[0] == mt:
        return hit[1]
    raw = _load_json_cached(path)
    idx = {}
    callers = (raw or {}).get("callers") if isinstance(raw, dict) else None
    if isinstance(callers, list):
        for row in callers:
            h = (row or {}).get("handle")
            if h:
                idx[h.lower()] = row
    elif isinstance(callers, dict):
        for h, row in callers.items():
            if h and isinstance(row, dict):
                idx[h.lower()] = dict(row, handle=row.get("handle") or h)
    _INDEX_CACHE[key] = (mt, idx)
    return idx


def _cohort_lookup(path, handle_low):
    raw = _load_json_cached(path)
    callers = (raw or {}).get("callers") if isinstance(raw, dict) else None
    if isinstance(callers, list):
        for row in callers:
            if ((row or {}).get("handle") or "").lower() == handle_low:
                return row
    elif isinstance(callers, dict):
        for h, row in callers.items():
            if h.lower() == handle_low:
                return row
    return None


def _date_label(item):
    for k in ("claim_created_at_utc", "post_time_utc", "claim_time_utc7", "date", "ts"):
        v = item.get(k)
        if isinstance(v, str) and v.strip():
            s = v.strip()
            if len(s) >= 10 and s[4] == "-" and s[7] == "-":
                return s[:10]
            return s[:16]
    return "date n/a"


def lookup_caller(raw_handle):
    """Return structured dict with all verified local records for a handle (never fabricates)."""
    h = normalize_handle(raw_handle)
    if not h:
        return {"ok": False, "error": "invalid_handle", "handle": None}
    h_low = h.lower()
    display = h

    rep_idx = _repeat_index()
    rep_rows = []
    if h_low in rep_idx:
        display, rep_rows = rep_idx[h_low]

    sc_idx = _scores_index()
    score_entry = sc_idx.get(h_low)
    if score_entry and score_entry.get("handle"):
        display = score_entry["handle"]

    early_entry = _cohort_lookup(EARLY_CALLERS_PATH, h_low)
    late_entry = _cohort_lookup(LATE_CALLERS_PATH, h_low)

    cache_entry = None
    cache_file = os.path.join(CALLER_CACHE_DIR, f"{h_low}.json")
    if os.path.exists(cache_file):
        cache_entry = _load_json_cached(cache_file)

    # Deduplicate observed token appearances across logs by (symbol, mint_prefix)
    seen = {}
    appearances = []

    def _add_app(sym, mint, dt, pct_move=None, source="log", liq_usd=None):
        sym_clean = re.sub(r"[^A-Za-z0-9_$-]", "", str(sym or "")).lstrip("$")[:16] or "?"
        k = (sym_clean.upper(), (mint or "")[:16]) if mint else (sym_clean.upper(), dt)
        if k in seen:
            existing = seen[k]
            if existing.get("pct_move") is None and pct_move is not None:
                existing["pct_move"] = pct_move
            if existing.get("liq_usd") is None and liq_usd is not None:
                existing["liq_usd"] = liq_usd
            if (not existing.get("date") or existing["date"] == "date n/a") and dt != "date n/a":
                existing["date"] = dt
            return
        rec = {
            "symbol": sym_clean,
            "mint": mint or "",
            "date": dt,
            "pct_move": pct_move,
            "liq_usd": liq_usd,
            "source": source,
        }
        seen[k] = rec
        appearances.append(rec)

    for r in rep_rows:
        if not isinstance(r, dict):
            continue
        sym = r.get("sym") or r.get("symp") or "?"
        mint = r.get("mint") or ""
        dt = _date_label(r)
        dd = r.get("pct_since_post")
        if dd is None:
            dd = r.get("drawdown_pct")
        liq = r.get("liq_usd") or r.get("liquidity_usd")
        _add_app(sym, mint, dt, pct_move=dd, source="redflags_log", liq_usd=liq)

    if isinstance(score_entry, dict):
        for p in (score_entry.get("posts") or []):
            if not isinstance(p, dict):
                continue
            sym = p.get("sym") or "?"
            mint = p.get("mint") or ""
            dt = _date_label(p)
            mv = p.get("pct_since_post")
            _add_app(sym, mint, dt, pct_move=mv, source="caller_scores")

    if isinstance(cache_entry, dict):
        for c in (cache_entry.get("calls") or []):
            if not isinstance(c, dict):
                continue
            sym = (c.get("label") or "?").lstrip("$")
            mint = c.get("contract") or ""
            ts = c.get("ts")
            dt = time.strftime("%Y-%m-%d", time.localtime(ts)) if isinstance(ts, (int, float)) else "recent"
            mv = c.get("since")
            _add_app(sym, mint, dt, pct_move=mv, source="caller_cache")

    steep_drawdowns = sum(1 for a in appearances if isinstance(a.get("pct_move"), (int, float)) and a["pct_move"] <= -50)
    thin_liq_count = sum(1 for a in appearances if isinstance(a.get("liq_usd"), (int, float)) and a["liq_usd"] < 5000)

    # Sort appearances most recent first when dates are sortable
    appearances.sort(key=lambda x: x.get("date") or "", reverse=True)

    total_appearances = len(appearances)
    has_records = bool(rep_rows or score_entry or early_entry or late_entry or (cache_entry and cache_entry.get("calls")))

    return {
        "ok": True,
        "handle": display,
        "has_records": has_records,
        "total_appearances": total_appearances,
        "repeat_log_count": len(rep_rows),
        "score_entry": score_entry,
        "in_early_cohort": bool(early_entry),
        "in_late_cohort": bool(late_entry),
        "has_cached_x_lookup": bool(cache_entry),
        "steep_drawdowns": steep_drawdowns,
        "thin_liq_count": thin_liq_count,
        "appearances": appearances,
    }


def has_local_record(raw_handle):
    res = lookup_caller(raw_handle)
    return bool(res.get("ok") and res.get("has_records"))


def caller_usage():
    return (
        "🧾 Caller Track-Record Lookup (/caller)\n\n"
        "Send: /caller @handle (or /caller handle)\n"
        "Checks our verified Costco Cat Red Flags & caller-tracking logs for observed past calls, "
        "post-call moves, and timing patterns before you trust a call. 🐾"
    )


def format_caller_report(info, compact=False):
    """Format a plain-English + technical caller track-record report with zero banned words."""
    if not info or not info.get("ok"):
        return caller_usage()

    h = info["handle"]
    if not info.get("has_records"):
        lines = [
            f"🧾 Caller Track-Record · @{h}",
            "",
            f"🔍 No records found for @{h} in our Costco Cat caller logs yet — always verify independently! 🛡️",
            "💡 Before acting on any call, check the token itself with /scan <CA> and inspect liquidity, holders, and contract settings yourself. 📊",
            "",
            f"⚠️ Checked {_pt_time()} (local verified logs only). {DISCLAIMER}",
        ]
        return _safe_text("\n".join(lines), f"🧾 No local records found for @{h}. {DISCLAIMER}")

    n_app = info["total_appearances"]
    n_rep = info["repeat_log_count"]
    sc = info.get("score_entry") or {}
    sc_n = sc.get("n") or 0
    med = sc.get("median_pct_since_post")
    late_share = sc.get("late_share")
    early_share = sc.get("early_share")
    dd = info.get("steep_drawdowns") or 0
    thin = info.get("thin_liq_count") or 0

    # Plain-English summary (13-year-old clarity, 3+ emojis)
    plain = []
    if n_rep > 0:
        plain.append(f"🚩 @{h} shows up {n_rep} time{'s' if n_rep != 1 else ''} in our Costco Cat Red Flags / repeat-caller logs.")
    else:
        plain.append(f"📊 @{h} has {n_app} tracked token appearance{'s' if n_app != 1 else ''} in our Costco Cat caller logs.")

    if isinstance(med, (int, float)):
        sign = "+" if med > 0 else ""
        if med <= -30:
            plain.append(f"📉 Across {sc_n} scored post{'s' if sc_n != 1 else ''}, the median move after their post was {sign}{med:.1f}% (steep post-call drawdown pattern — extra caution).")
        elif med < 0:
            plain.append(f"🟡 Across {sc_n} scored post{'s' if sc_n != 1 else ''}, the median move after their post was {sign}{med:.1f}%.")
        else:
            plain.append(f"🟢 Across {sc_n} scored post{'s' if sc_n != 1 else ''}, the median move after their post was {sign}{med:.1f}%.")

    if info.get("in_late_cohort") or (isinstance(late_share, (int, float)) and late_share >= 0.6 and sc_n >= 2):
        plain.append("⏰ Timing note: most tracked posts happened after the main price spike (late-entry timing).")
    elif info.get("in_early_cohort") or (isinstance(early_share, (int, float)) and early_share >= 0.6 and sc_n >= 2):
        plain.append("⚡ Timing note: several tracked posts appeared earlier in the move, though past timing never guarantees future results.")

    if dd > 0:
        plain.append(f"⚠️ {dd} tracked appearance{'s' if dd != 1 else ''} saw a steep drawdown (-50% or worse) after the post.")
    if thin > 0:
        plain.append(f"💧 {thin} tracked token{'s' if thin != 1 else ''} had thin liquidity (<$5K).")

    plain.append("🛡️ Always check the token contract yourself with /scan <CA> before touching any call.")

    if compact:
        # Compact snippet suitable for appending to a live queue ack
        top_syms = ", ".join(f"${a['symbol']}" for a in info["appearances"][:5])
        parts = [
            f"📊 Local Costco Cat log hit for @{h}: {n_app} observed token{'s' if n_app != 1 else ''}"
            + (f" ({n_rep} in Red Flags logs)" if n_rep else "")
            + (f" · median post-call move {med:+.1f}% (n={sc_n})" if isinstance(med, (int, float)) else ""),
        ]
        if top_syms:
            parts.append(f"Observed tickers: {top_syms}")
        parts.append(DISCLAIMER)
        return _safe_text("\n".join(parts), f"📊 Local log record exists for @{h}. {DISCLAIMER}")

    lines = [
        f"🧾 Caller Track-Record · @{h}",
        "",
        " ".join(plain),
        "",
        "── Technical Breakdown ──",
        f"• Observed appearances in local logs: {n_app} (Red Flags / repeat-caller log: {n_rep})",
    ]
    if sc_n:
        ls_txt = f"{late_share * 100:.0f}%" if isinstance(late_share, (int, float)) else "n/a"
        es_txt = f"{early_share * 100:.0f}%" if isinstance(early_share, (int, float)) else "n/a"
        med_txt = f"{med:+.1f}%" if isinstance(med, (int, float)) else "n/a"
        lines.append(f"• Scored post history: n={sc_n} · median move {med_txt} · early {es_txt} · late {ls_txt}")
    if dd or thin:
        lines.append(f"• Observed risk patterns: {dd} steep drawdown(s) (-50%+) · {thin} thin-liquidity (<$5K)")

    if info["appearances"]:
        lines.append("• Recent observed calls:")
        for a in info["appearances"][:6]:
            ca_part = f" ({_short(a['mint'], 4)})" if a.get("mint") else ""
            mv = a.get("pct_move")
            mv_part = f" · {mv:+.1f}% since post" if isinstance(mv, (int, float)) else ""
            lines.append(f"   - {a['date']} · ${a['symbol']}{ca_part}{mv_part}")

    lines += [
        "",
        f"⚠️ Checked {_pt_time()} from local verified Costco Cat logs. Neutral historical record only — {DISCLAIMER}",
    ]
    return _safe_text("\n".join(lines), f"🧾 Local log summary for @{h} couldn't be formatted safely. {DISCLAIMER}")


def caller_reply(arg):
    raw = (arg or "").strip()
    if not raw:
        return caller_usage()
    info = lookup_caller(raw)
    if not info.get("ok"):
        return (
            "❌ That doesn't look like a valid X or Telegram handle.\n"
            "Try: /caller @handle (letters, numbers, and underscores only)."
        )
    return format_caller_report(info, compact=False)


if __name__ == "__main__":
    import sys
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(caller_usage())
        sys.exit(0)
    print(caller_reply(" ".join(a)))
