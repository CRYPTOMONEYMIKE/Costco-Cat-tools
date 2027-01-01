#!/usr/bin/env python3
"""Weekly paper scorecard for pre-pump and Red Flags (caller-vs-random) lanes.

PRIVATE, PAPER-ONLY. Reads existing append-only ledgers only. Never posts.
Never edits ledgers. Not a routine.

Writes markdown + JSON under prepump_system/scorecards/.

  python3 weekly_paper_scorecard.py
  python3 weekly_paper_scorecard.py --week-ending 2026-11-29
  python3 weekly_paper_scorecard.py --out-dir /tmp/scorecards

Lanes
  prepump_watch  — hidden paper flags vs matched random controls. Hit = peak >= 2x
                   the +60 min entry within the horizon (coverage_ok rows only).
  cvr-v1         — repeat-caller calls vs first-match controls (and panel/census
                   when present). Hit (2x) = max_gain >= 1.0, same as caller_vs_random.report.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from datetime import datetime, timedelta, date
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
TELEGRAM = HERE.parent
PT = ZoneInfo("America/Dawson_Creek")

DEFAULT_PREPUMP_LEDGER = HERE / "ledgers" / "prepump_watch.jsonl"
DEFAULT_CVR_ROOT = TELEGRAM / "observations" / "caller_vs_random"
DEFAULT_OUT = HERE / "scorecards"
HORIZONS = (1, 6, 24)

# Dec 20 2026 (Mike "Apply all"): read-time price-glitch filter, same rule the exitsim scorecard has used since
# Nov 15 2026 ("trades with a return over +900%" are likely price glitches). A prepump_watch outcome row is a glitch
# when its peak is more than 10x the +60 min entry (peak_x > 10) or its end return is over +900% (ret_end > 9).
# Example: the Dec 14 HAMX control read ~0.755 with liquidity 0 against a 0.0000559 entry (+1,350,400%).
# Ledgers are append-only and are never edited; glitch rows are only left out of the stats and counted separately.
GLITCH_PEAK_X = 10.0
GLITCH_RET_END = 9.0
# 1h is not a scored prepump_watch horizon: config.json outcome.horizons_h = [6, 24], and t0 is itself the +60 min
# entry snapshot, so no 1h outcome rows are ever written (1h n=0 all-time is by design, not a poller failure).
PREPUMP_SCORED_HORIZONS = (6, 24)
TP_LEVELS = ((0.5, "+50%"), (1.0, "2x"), (2.0, "3x"))


def now_pt(now=None):
    if now is None:
        return datetime.now(PT)
    if isinstance(now, datetime):
        return now if now.tzinfo else now.replace(tzinfo=PT)
    return now


def parse_ts(val):
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return datetime.fromtimestamp(float(val), PT)
    s = str(val).strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=PT)
    return dt.astimezone(PT)


def week_window(week_ending=None, now=None):
    """Monday 00:00 PT through Sunday 23:59:59 PT (inclusive) for the week that ends on week_ending (a Sunday, or any day in the week)."""
    now = now_pt(now)
    if week_ending is None:
        end_day = now.date()
    elif isinstance(week_ending, date) and not isinstance(week_ending, datetime):
        end_day = week_ending
    else:
        end_day = parse_ts(week_ending).date() if not isinstance(week_ending, date) else week_ending
    # Monday of that week
    monday = end_day - timedelta(days=end_day.weekday())
    sunday = monday + timedelta(days=6)
    start = datetime(monday.year, monday.month, monday.day, 0, 0, 0, tzinfo=PT)
    end = datetime(sunday.year, sunday.month, sunday.day, 23, 59, 59, tzinfo=PT)
    return start, end, monday, sunday


def median(xs):
    xs = sorted(x for x in xs if x is not None)
    n = len(xs)
    if not n:
        return None
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    hw = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - hw), min(1.0, c + hw))


def pct(x, d=1):
    if x is None:
        return "n/a"
    return f"{x * 100:.{d}f}%"


def iter_jsonl(path):
    path = Path(path)
    # Dec 28 2026 outcomes rotation (Mike approved morning suggestion #1): outcomes.jsonl keeps the last
    # 7 days raw; older rows live, in order, in outcomes.rotated-*.jsonl.gz listed in outcomes.rotation.json.
    if path.name == "outcomes.jsonl":
        man = path.parent / "outcomes.rotation.json"
        if man.exists():
            import gzip
            try:
                arcs = [a["file"] for a in json.loads(man.read_text()).get("archives", [])]
            except Exception:
                arcs = []
            for name in arcs:
                ap = path.parent / name
                if not ap.exists():
                    continue
                with gzip.open(ap, "rt", encoding="utf-8") as g:
                    for line in g:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            yield json.loads(line)
                        except json.JSONDecodeError:
                            continue
    if not path.exists():
        return
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def in_window(ts, start, end):
    if ts is None:
        return False
    return start <= ts <= end


# ---- prepump_watch lane -----------------------------------------------------

def load_prepump(path, start, end):
    flags = {}          # mint|t0 or id -> row
    flag_by_id = {}
    outcomes_week = []  # outcomes whose t0 is in the week
    outcomes_all = []
    n_flag_week = n_flag_all = 0
    n_ctrl_week = n_ctrl_all = 0
    for rec in iter_jsonl(path):
        typ = rec.get("type")
        d = rec.get("data") or {}
        ts = parse_ts(d.get("t0") or rec.get("ts"))
        if typ == "flag":
            n_flag_all += 1
            if in_window(ts, start, end):
                n_flag_week += 1
            flag_by_id[rec.get("id")] = d
        elif typ == "control":
            n_ctrl_all += 1
            if in_window(ts, start, end):
                n_ctrl_week += 1
        elif typ == "outcome":
            outcomes_all.append(d)
            if in_window(ts, start, end):
                outcomes_week.append(d)
    return {
        "n_flag_week": n_flag_week,
        "n_flag_all": n_flag_all,
        "n_ctrl_week": n_ctrl_week,
        "n_ctrl_all": n_ctrl_all,
        "outcomes_week": outcomes_week,
        "outcomes_all": outcomes_all,
        "flag_by_id": flag_by_id,
    }


def is_glitch_prepump(r):
    """Read-time sanity filter (see GLITCH_PEAK_X / GLITCH_RET_END). Never modifies the row or the ledger."""
    return _glitch_num(r.get("peak_x"), GLITCH_PEAK_X) or _glitch_num(r.get("ret_end"), GLITCH_RET_END)


def _glitch_num(v, limit):
    """True when v is a number (or numeric string) strictly above limit (+inf counts). None, NaN and non-numeric
    values never raise and are not treated as glitches here (Dec 20 2026, Kepler #2 review, low note)."""
    if v is None or isinstance(v, bool):
        return False
    try:
        f = float(v)
    except (TypeError, ValueError):
        return False
    return not math.isnan(f) and f > limit


def hit_stats_prepump(rows, typ, horizon, require_cov=True, drop_glitches=True):
    rs = [r for r in rows if r.get("of") == typ and r.get("horizon_h") == horizon]
    ok = [r for r in rs if r.get("n_points") and (r.get("coverage_ok") or not require_cov)]
    glitches = [r for r in ok if is_glitch_prepump(r)] if drop_glitches else []
    if drop_glitches:
        ok = [r for r in ok if not is_glitch_prepump(r)]
    hits = sum(1 for r in ok if r.get("hit_2x"))
    rets = [r.get("ret_end") for r in ok if r.get("ret_end") is not None]
    peaks = [r.get("peak_x") for r in ok if r.get("peak_x") is not None]
    return {
        "n": len(ok),
        "n_all_rows": len(rs),
        "n_coverage_ok": len(ok) + len(glitches),
        "n_glitch_excluded": len(glitches),
        "hits": hits,
        "hit_rate": (hits / len(ok)) if ok else None,
        "median_return": median(rets),
        "median_peak_x": median(peaks),
    }



def tp_stats_prepump(rows, typ, horizon):
    """Paper-only take-profit / dump-risk summary from ledger outcome fields (coverage_ok, glitch-filtered).
    Uses peak_x (highest poll sample / entry), ret_end (last sample / entry - 1) and max_drawdown_from_peak.
    Poll samples, not trades: no costs or slippage."""
    rs = [r for r in rows if r.get("of") == typ and r.get("horizon_h") == horizon]
    ok = [r for r in rs if r.get("n_points") and r.get("coverage_ok") and not is_glitch_prepump(r)
          and r.get("peak_x") is not None and r.get("ret_end") is not None]
    n = len(ok)
    out = {"n": n, "n_rows": len(rs)}
    if not n:
        return out
    for lvl, lab in TP_LEVELS:
        k = sum(1 for r in ok if r["peak_x"] >= 1 + lvl)
        out[f"peak_ge_{lab}"] = {"hits": k, "rate": k / n}
    ends = [r["ret_end"] for r in ok]
    out["median_peak_x"] = median([r["peak_x"] for r in ok])
    out["median_ret_end"] = median(ends)
    out["share_end_positive"] = sum(1 for x in ends if x > 0) / n
    dd = [r["max_drawdown_from_peak"] for r in ok if r.get("max_drawdown_from_peak") is not None]
    out["median_max_drawdown_from_peak"] = median(dd)
    out["share_drawdown_from_peak_50"] = (sum(1 for x in dd if x <= -0.5) / len(dd)) if dd else None
    hit2 = [r for r in ok if r["peak_x"] >= 2.0]
    out["n_peak_2x"] = len(hit2)
    if hit2:
        out["peak2x_end_below_entry"] = sum(1 for r in hit2 if r["ret_end"] < 0) / len(hit2)
        out["peak2x_end_down_50"] = sum(1 for r in hit2 if r["ret_end"] <= -0.5) / len(hit2)
        out["peak2x_median_ret_end"] = median([r["ret_end"] for r in hit2])
        # share of the peak gain given back by the end of the window (0 = kept all, 1 = back to entry)
        gb = [(r["peak_x"] - (1 + r["ret_end"])) / (r["peak_x"] - 1) for r in hit2 if r["peak_x"] > 1]
        out["peak2x_median_giveback_share"] = median(gb)
    return out

# ---- cvr-v1 lane ------------------------------------------------------------

def first_matches(matched_path):
    first, allowed = {}, set()
    if not matched_path or not Path(matched_path).exists():
        return {"calls": 0, "allowed": allowed, "states": {}}
    states = defaultdict(int)
    for rec in iter_jsonl(matched_path):
        d = rec.get("data") or rec
        k = d.get("call_mint") or rec.get("id")
        if k in first:
            continue
        first[k] = d
        states[d.get("state")] += 1
        t0 = d.get("call_t0")
        for c in d.get("controls") or []:
            allowed.add((c, t0))
    return {"calls": len(first), "allowed": allowed, "states": dict(states), "first": first}


def load_cvr_events(events_path, start, end):
    n_week = n_all = 0
    for rec in iter_jsonl(events_path):
        d = rec.get("data") or rec
        ts = parse_ts(d.get("t0") if not isinstance(d.get("t0"), (int, float)) else d.get("t0"))
        # t0 may be unix seconds
        if isinstance(d.get("t0"), (int, float)):
            ts = parse_ts(d["t0"])
        elif d.get("t0"):
            ts = parse_ts(d["t0"])
        n_all += 1
        if in_window(ts, start, end):
            n_week += 1
    return n_week, n_all


def load_cvr_outcomes(outcomes_path, matched_path, start, end):
    fm = first_matches(matched_path)
    latest = {}
    n_read = 0
    for rec in iter_jsonl(outcomes_path):
        n_read += 1
        d = rec.get("data") or rec
        key = d.get("supersedes") or rec.get("id") or f"{d.get('arm')}|{d.get('mint')}|{d.get('t0')}|{d.get('horizon_h')}"
        latest[key] = d
    rows_week, rows_all, excluded_week, excluded_all = [], [], 0, 0
    for d in latest.values():
        if d.get("arm") == "matched" and fm["allowed"]:
            if (d.get("mint"), d.get("t0")) not in fm["allowed"]:
                excluded_all += 1
                ts = parse_ts(d.get("t0"))
                if in_window(ts, start, end):
                    excluded_week += 1
                continue
        ts = parse_ts(d.get("t0"))
        rows_all.append(d)
        if in_window(ts, start, end):
            rows_week.append(d)
    return {
        "rows_week": rows_week,
        "rows_all": rows_all,
        "n_read": n_read,
        "n_latest": len(latest),
        "excluded_all": excluded_all,
        "excluded_week": excluded_week,
        "matched_meta": {k: fm[k] for k in ("calls", "states") if k in fm},
    }


def cvr_arm_stats(rows, arm, horizon):
    xs = [r for r in rows if r.get("arm") == arm and r.get("horizon_h") == horizon]
    if not xs:
        return {"n": 0, "n_unavailable": 0, "median_return": None, "hit_rate_2x": None, "hits_2x": 0,
                "share_dead": None, "share_down_50": None}
    g = [r["gross_return"] for r in xs if r.get("gross_return") is not None]
    k2 = sum(1 for r in xs if (r.get("max_gain") or -1) >= 1.0)
    kd = sum(1 for r in xs if r.get("dead"))
    k50 = sum(1 for x in g if x <= -0.5)
    return {
        "n": len(xs),
        "n_unavailable": sum(1 for r in xs if r.get("state") == "unavailable"),
        "n_with_return": len(g),
        "hits_2x": k2,
        "hit_rate_2x": k2 / len(xs),
        "median_return": median(g),
        "share_dead": kd / len(xs),
        "share_down_50": (k50 / len(g)) if g else None,
        "ci_2x": wilson(k2, len(xs)),
        "ci_dead": wilson(kd, len(xs)),
    }


# ---- report -----------------------------------------------------------------

def build_report(
    *,
    week_ending=None,
    now=None,
    prepump_path=None,
    cvr_root=None,
    out_dir=None,
    write=True,
):
    now = now_pt(now)
    start, end, monday, sunday = week_window(week_ending, now=now)
    prepump_path = Path(prepump_path or DEFAULT_PREPUMP_LEDGER)
    cvr_root = Path(cvr_root or DEFAULT_CVR_ROOT)
    out_dir = Path(out_dir or DEFAULT_OUT)

    pw = load_prepump(prepump_path, start, end)
    prepump = {"week": {}, "all_time": {}}
    for label, rows in (("week", pw["outcomes_week"]), ("all_time", pw["outcomes_all"])):
        prepump[label] = {}
        for typ in ("flag", "control"):
            prepump[label][typ] = {str(h): hit_stats_prepump(rows, typ, h) for h in HORIZONS}

    tp = {"week": {}, "all_time": {}}
    for label, rows in (("week", pw["outcomes_week"]), ("all_time", pw["outcomes_all"])):
        for typ in ("flag", "control"):
            tp[label][typ] = {str(h): tp_stats_prepump(rows, typ, h) for h in PREPUMP_SCORED_HORIZONS}
    coverage = {}
    for label, rows in (("week", pw["outcomes_week"]), ("all_time", pw["outcomes_all"])):
        coverage[label] = {}
        for typ in ("flag", "control"):
            coverage[label][typ] = {}
            for h in PREPUMP_SCORED_HORIZONS:
                rs = [r for r in rows if r.get("of") == typ and r.get("horizon_h") == h]
                cov = [r for r in rs if r.get("n_points") and r.get("coverage_ok")]
                npts = sorted(r.get("n_points") or 0 for r in rs)
                coverage[label][typ][str(h)] = {
                    "outcome_rows": len(rs),
                    "coverage_ok": len(cov),
                    "coverage_ok_share": (len(cov) / len(rs)) if rs else None,
                    "median_n_points": median(npts),
                    "no_points": sum(1 for r in rs if not r.get("n_points")),
                }

    cvr = load_cvr_outcomes(
        cvr_root / "outcomes.jsonl",
        cvr_root / "matched.jsonl",
        start, end,
    )
    ev_week, ev_all = (0, 0)
    events_path = cvr_root / "events.jsonl"
    if events_path.exists():
        ev_week, ev_all = load_cvr_events(events_path, start, end)

    cvr_stats = {"week": {}, "all_time": {}}
    for label, rows in (("week", cvr["rows_week"]), ("all_time", cvr["rows_all"])):
        for arm in ("called", "matched", "panel", "census"):
            cvr_stats[label][arm] = {str(h): cvr_arm_stats(rows, arm, h) for h in HORIZONS}

    report = {
        "title": "Weekly paper scorecard — pre-pump and Red Flags (cvr-v1) lanes",
        "private": True,
        "paper_only": True,
        "not_advice": True,
        "generated_pt": now.isoformat(timespec="seconds"),
        "timezone": "America/Dawson_Creek (Pacific)",
        "week_start_pt": start.isoformat(timespec="seconds"),
        "week_end_pt": end.isoformat(timespec="seconds"),
        "week_ending": sunday.isoformat(),
        "week_label": f"{monday.isoformat()} to {sunday.isoformat()} PT",
        "sources": {
            "prepump_watch_ledger": str(prepump_path),
            "cvr_events": str(cvr_root / "events.jsonl"),
            "cvr_matched": str(cvr_root / "matched.jsonl"),
            "cvr_outcomes": str(cvr_root / "outcomes.jsonl"),
        },
        "notes": [
            "PRIVATE, PAPER-ONLY. Nothing is posted or scheduled from this file.",
            "Ledgers are append-only and were not modified.",
            "prepump_watch hit = peak (poll-sample) price >= 2x the +60 min entry, coverage_ok rows only.",
            "cvr-v1 2x hit = max_gain >= 1.0 (same definition as caller_vs_random.report). Matched-arm outcomes use only the first match row's controls.",
            "Median return is the median gross price return (cvr) or ret_end (prepump_watch).",
            "Insufficient data: treat n<20 as directional only; n<5 as too small to quote as a rate.",
            "prepump_watch stats exclude likely price glitches at read time (peak_x > 10 or ret_end > +900%); excluded counts are shown. Ledgers unchanged.",
            "prepump_watch 1h is not scored by design (only 6h and 24h outcomes are written; t0 = +60 min entry).",
        ],
        "prepump_watch": {
            "calls_week": pw["n_flag_week"],
            "calls_all_time": pw["n_flag_all"],
            "controls_week": pw["n_ctrl_week"],
            "controls_all_time": pw["n_ctrl_all"],
            "stats": prepump,
            "coverage": coverage,
            "take_profit_dump_risk": tp,
            "glitch_filter": {
                "rule": f"read-time: exclude coverage_ok rows with peak_x > {GLITCH_PEAK_X:g} or ret_end > {GLITCH_RET_END:g} (+900%)",
                "ledger_edited": False,
            },
            "horizon_1h_note": "1h is not scored for prepump_watch: outcome.horizons_h = [6, 24] and t0 is the +60 min entry, so no 1h rows exist (by design).",
        },
        "cvr_v1": {
            "calls_week": ev_week,
            "calls_all_time": ev_all,
            "matched_first_only": cvr.get("matched_meta"),
            "outcomes_read": cvr["n_read"],
            "outcomes_latest": cvr["n_latest"],
            "excluded_matched_duplicates_week": cvr["excluded_week"],
            "excluded_matched_duplicates_all": cvr["excluded_all"],
            "stats": cvr_stats,
        },
    }

    md = render_md(report)
    paths = {}
    if write:
        out_dir.mkdir(parents=True, exist_ok=True)
        stem = f"weekly_paper_scorecard_{sunday.isoformat()}"
        jp = out_dir / f"{stem}.json"
        mp = out_dir / f"{stem}.md"
        jp.write_text(json.dumps(report, indent=2, default=str) + "\n")
        mp.write_text(md)
        paths = {"json": str(jp), "md": str(mp)}
        report["written"] = paths
    report["_markdown"] = md
    return report


def _rate_cell(st, key_rate="hit_rate", key_n="n", key_hits="hits"):
    n = st.get(key_n) or 0
    if n < 5:
        return f"n={n} (too small)"
    rate = st.get(key_rate)
    hits = st.get(key_hits)
    suffix = " *" if n < 20 else ""
    if rate is None:
        return f"n={n}{suffix}"
    if hits is not None:
        return f"{pct(rate)} ({hits}/{n}){suffix}"
    return f"{pct(rate)} (n={n}){suffix}"


def _med_cell(st, key="median_return"):
    n = st.get("n") or 0
    v = st.get(key)
    if v is None:
        return "n/a"
    suffix = " *" if n < 20 else ""
    return f"{pct(v)}{suffix}"


def render_md(r):
    lines = []
    a = lines.append
    a(f"# {r['title']}")
    a("")
    a(f"Generated {r['generated_pt']} ({r['timezone']}). **PRIVATE, PAPER-ONLY. Not advice.**")
    a("")
    a(f"**Week:** {r['week_label']}")
    a("")
    a("> Nothing in this scorecard is posted or scheduled. Ledgers were read, not edited. `*` means n<20 (directional only). n<5 is too small to quote as a rate.")
    a("")
    a("## 1. Pre-pump lane (`prepump_watch`)")
    a("")
    pw = r["prepump_watch"]
    a(f"- Flags (calls) this week: **{pw['calls_week']}** (all-time {pw['calls_all_time']})")
    a(f"- Matched random controls this week: **{pw['controls_week']}** (all-time {pw['controls_all_time']})")
    a("- Hit = peak poll-sample price ≥ 2× the +60 min entry, `coverage_ok` rows only.")
    a(f"- Price-glitch filter (read-time, ledger unchanged): rows with peak > {GLITCH_PEAK_X:g}× entry or end return > +900% are left out and counted below.")
    a("- 1h: not scored for pre-pump by design (only 6h and 24h outcomes are written; the entry t0 is itself the +60 min snapshot).")
    a("")
    a("### This week")
    a("")
    a("| Horizon | Flag 2x hit rate | Control 2x hit rate | Flag median return | Control median return |")
    a("|---|---|---|---|---|")
    for h in HORIZONS:
        f = pw["stats"]["week"]["flag"][str(h)]
        c = pw["stats"]["week"]["control"][str(h)]
        if h not in PREPUMP_SCORED_HORIZONS:
            a(f"| {h}h | not scored (by design) | not scored (by design) | n/a | n/a |")
            continue
        a(f"| {h}h | {_rate_cell(f)} | {_rate_cell(c)} | {_med_cell(f)} | {_med_cell(c)} |")
    a("")
    a("### All-time (ledger to date)")
    a("")
    a("| Horizon | Flag 2x hit rate | Control 2x hit rate | Flag median return | Control median return |")
    a("|---|---|---|---|---|")
    for h in HORIZONS:
        f = pw["stats"]["all_time"]["flag"][str(h)]
        c = pw["stats"]["all_time"]["control"][str(h)]
        if h not in PREPUMP_SCORED_HORIZONS:
            a(f"| {h}h | not scored (by design) | not scored (by design) | n/a | n/a |")
            continue
        a(f"| {h}h | {_rate_cell(f)} | {_rate_cell(c)} | {_med_cell(f)} | {_med_cell(c)} |")
    a("")
    def _gl(label):
        bits = []
        for h in PREPUMP_SCORED_HORIZONS:
            for typ in ("flag", "control"):
                st = pw["stats"][label][typ][str(h)]
                bits.append(f"{h}h {typ} {st.get('n_glitch_excluded', 0)}/{st.get('n_coverage_ok', 0)}")
        return "; ".join(bits)

    a(f"- Glitch rows excluded (excluded / coverage_ok), this week: {_gl('week')}")
    a(f"- Glitch rows excluded (excluded / coverage_ok), all-time: {_gl('all_time')}")
    a("")
    a("### Coverage check (why a week can be inconclusive)")
    a("")
    a("| Window | Horizon | Flag outcome rows | Flag coverage_ok | Flag median points | Control outcome rows | Control coverage_ok | Control median points |")
    a("|---|---|---|---|---|---|---|---|")
    for label, name in (("week", "this week"), ("all_time", "all-time")):
        for h in PREPUMP_SCORED_HORIZONS:
            f = pw["coverage"][label]["flag"][str(h)]
            c = pw["coverage"][label]["control"][str(h)]
            a(f"| {name} | {h}h | {f['outcome_rows']} | {f['coverage_ok']} | {f['median_n_points'] if f['median_n_points'] is not None else 'n/a'} | "
              f"{c['outcome_rows']} | {c['coverage_ok']} | {c['median_n_points'] if c['median_n_points'] is not None else 'n/a'} |")
    a("")
    a("coverage_ok needs enough poll samples across the window (6h: at least 8 points; 24h: at least 29) and a sample near the window end. "
      "Outcome rows are written once, so sparse sampling at the time cannot be repaired later without new data.")
    a("")
    a("## 1b. Pre-pump take-profit / dump-risk (paper-only, ledger fields)")
    a("")
    a("Peak = highest poll sample within the horizon vs the +60 min entry. End = last poll sample in the window. "
      "coverage_ok rows only, glitch rows excluded. Poll samples, not trades; no costs or slippage. Not advice.")
    a("")
    tp = pw["take_profit_dump_risk"]
    a("| Window | Horizon | Group | n | Peak ≥ +50% | Peak ≥ 2x | Peak ≥ 3x | Median peak | Median end | End > 0 | Median drop from peak | Drop from peak ≥ 50% |")
    a("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for label, name in (("week", "this week"), ("all_time", "all-time")):
        for h in PREPUMP_SCORED_HORIZONS:
            for typ in ("flag", "control"):
                st = tp[label][typ][str(h)]
                n = st.get("n", 0)
                if not n:
                    a(f"| {name} | {h}h | {typ} | 0 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |")
                    continue
                def cell(key):
                    v = st.get(key) or {}
                    nn = n
                    if nn < 5:
                        return f"n={nn} (too small)"
                    return f"{pct(v.get('rate'))} ({v.get('hits')}/{nn})" + (" *" if nn < 20 else "")
                star = " *" if n < 20 else ""
                small = n < 5
                def rate_or_small(key):
                    # same n<5 rule as the Peak columns (Dec 20 2026, Kepler #2 review, low note)
                    return f"n={n} (too small)" if small else f"{pct(st.get(key))}{star}"
                def med(v, suffix=""):
                    # a missing median is plain n/a, never "n/a *"
                    if v is None:
                        return "n/a"
                    try:
                        return (f"{float(v):.2f}x" if suffix == "x" else pct(v)) + star
                    except (TypeError, ValueError):
                        return "n/a"
                mpk = st.get("median_peak_x")
                a(f"| {name} | {h}h | {typ} | {n} | {cell('peak_ge_+50%')} | {cell('peak_ge_2x')} | {cell('peak_ge_3x')} | "
                  f"{med(mpk, 'x')} | {med(st.get('median_ret_end'))} | {rate_or_small('share_end_positive')} | "
                  f"{med(st.get('median_max_drawdown_from_peak'))} | {rate_or_small('share_drawdown_from_peak_50')} |")
    a("")
    a("Of the coins that touched 2x (dump risk after the peak):")
    a("")
    a("| Window | Horizon | Group | Touched 2x | Ended below entry | Ended −50% or worse | Median end | Median share of peak gain given back |")
    a("|---|---|---|---|---|---|---|---|")
    for label, name in (("week", "this week"), ("all_time", "all-time")):
        for h in PREPUMP_SCORED_HORIZONS:
            for typ in ("flag", "control"):
                st = tp[label][typ][str(h)]
                k = st.get("n_peak_2x", 0) or 0
                if k < 5:
                    a(f"| {name} | {h}h | {typ} | {k} | n={k} (too small) | n={k} (too small) | n/a | n/a |")
                    continue
                star = " *" if k < 20 else ""
                gb = st.get("peak2x_median_giveback_share")
                a(f"| {name} | {h}h | {typ} | {k} | {pct(st.get('peak2x_end_below_entry'))}{star} | {pct(st.get('peak2x_end_down_50'))}{star} | "
                  f"{pct(st.get('peak2x_median_ret_end'))}{star} | {pct(gb)}{star} |")
    a("")
    a("## 2. Red Flags lane (cvr-v1 caller vs random)")
    a("")
    cv = r["cvr_v1"]
    a(f"- Calls ingested this week: **{cv['calls_week']}** (all-time {cv['calls_all_time']})")
    a("- 2x hit = `max_gain >= 1.0` (same definition as `caller_vs_random.report`). Median is median gross return from the call.")
    a("- Matched controls: only the first match row per call is counted.")
    a("")
    a("### This week")
    a("")
    a("| Horizon | Called n | Called 2x | Called median | Matched 2x | Matched median | Panel 2x | Panel median |")
    a("|---|---|---|---|---|---|---|---|")
    for h in HORIZONS:
        called = cv["stats"]["week"]["called"][str(h)]
        matched = cv["stats"]["week"]["matched"][str(h)]
        panel = cv["stats"]["week"]["panel"][str(h)]
        a(
            f"| {h}h | {called.get('n', 0)} | {_rate_cell(called, 'hit_rate_2x', 'n', 'hits_2x')} | {_med_cell(called)} | "
            f"{_rate_cell(matched, 'hit_rate_2x', 'n', 'hits_2x')} | {_med_cell(matched)} | "
            f"{_rate_cell(panel, 'hit_rate_2x', 'n', 'hits_2x')} | {_med_cell(panel)} |"
        )
    a("")
    a("### All-time (ledger to date)")
    a("")
    a("| Horizon | Called n | Called 2x | Called median | Matched 2x | Matched median | Panel 2x | Panel median |")
    a("|---|---|---|---|---|---|---|---|")
    for h in HORIZONS:
        called = cv["stats"]["all_time"]["called"][str(h)]
        matched = cv["stats"]["all_time"]["matched"][str(h)]
        panel = cv["stats"]["all_time"]["panel"][str(h)]
        a(
            f"| {h}h | {called.get('n', 0)} | {_rate_cell(called, 'hit_rate_2x', 'n', 'hits_2x')} | {_med_cell(called)} | "
            f"{_rate_cell(matched, 'hit_rate_2x', 'n', 'hits_2x')} | {_med_cell(matched)} | "
            f"{_rate_cell(panel, 'hit_rate_2x', 'n', 'hits_2x')} | {_med_cell(panel)} |"
        )
    a("")
    a("## 3. Sources")
    a("")
    for k, v in r["sources"].items():
        a(f"- `{k}`: `{v}`")
    a("")
    a("This script does not change any routine and does not write to live queues.")
    a("")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Weekly paper scorecard (private; never posts)")
    ap.add_argument("--week-ending", default=None, help="YYYY-MM-DD (any day in the week; week is Monday–Sunday PT)")
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT))
    ap.add_argument("--prepump-ledger", default=str(DEFAULT_PREPUMP_LEDGER))
    ap.add_argument("--cvr-root", default=str(DEFAULT_CVR_ROOT))
    ap.add_argument("--stdout", action="store_true")
    ap.add_argument("--no-write", action="store_true")
    args = ap.parse_args(argv)
    report = build_report(
        week_ending=args.week_ending,
        prepump_path=args.prepump_ledger,
        cvr_root=args.cvr_root,
        out_dir=args.out_dir,
        write=not args.no_write,
    )
    if args.stdout or args.no_write:
        print(report["_markdown"])
    else:
        print(json.dumps({"ok": True, "week": report["week_label"], "written": report.get("written"), "paper_only": True}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
