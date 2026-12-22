#!/usr/bin/env python3
"""Costco Cat ($CCAT) Community Weekly Safety Report Generator (T3-C).

Summarizes the past N days of:
  - Safety commands run (from actions.log)
  - Live /scan verdicts & High-Risk warnings (from track_record.db)
  - Historical backtest proof points
  - Impersonation Watch lookalike ledger count

IMPORTANT: Preview / CLI / admin-only DM (/weeklyreport). NEVER auto-posts publicly!
All timestamps use America/Los_Angeles. Zero banned words.
"""
import argparse
import collections
import datetime as dt
import json
import os
import re
import sqlite3
import sys
import time
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
ACTIONS_LOG_PATH = os.path.join(HERE, "actions.log")
PT_TZ = ZoneInfo("America/Los_Angeles")
NFA_LINE = "Not financial advice. DYOR. Not affiliated with Costco."
_BANNED_RE = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")


def _pt_now_str(ts=None):
    d = dt.datetime.fromtimestamp(ts if ts is not None else time.time(), tz=PT_TZ)
    return d.strftime("%b %-d, %Y · %-I:%M %p PT")


def _clean(text, fallback=""):
    s = str(text or fallback)
    s = _BANNED_RE.sub("high-risk", s)
    return re.sub(r"\s+", " ", s).strip()


def _parse_action_ts(ts_str):
    if not ts_str:
        return None
    s = str(ts_str).strip()
    parts = s.split()
    if len(parts) >= 2:
        try:
            naive = dt.datetime.strptime(parts[0] + " " + parts[1], "%Y-%m-%d %H:%M:%S")
            return naive.replace(tzinfo=PT_TZ).timestamp()
        except Exception:
            return None
    return None


def _scan_actions_log(days=7, log_path=None, now_ts=None):
    path = log_path or ACTIONS_LOG_PATH
    now_t = float(now_ts if now_ts is not None else time.time())
    since = now_t - max(1, int(days)) * 86400
    total_cmds = 0
    tool_counts = collections.Counter()
    mod_saves = 0

    if not path or not os.path.exists(path):
        return {"total_cmds": 0, "top_tools": [], "mod_saves": 0}

    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                if not line.strip().startswith("{"):
                    continue
                try:
                    ev = json.loads(line)
                except Exception:
                    continue
                if ev.get("dry_run"):
                    continue
                ts = _parse_action_ts(ev.get("ts"))
                if ts is not None and ts < since:
                    continue
                act = str(ev.get("action") or "")
                why = str(ev.get("why") or "")
                if act.endswith("_cmd") or why.startswith("command:/") or why.startswith("private:/"):
                    cmd = ev.get("cmd") or why.split(":/", 1)[-1].split(":")[0]
                    if cmd:
                        total_cmds += 1
                        tool_counts["/" + cmd.lstrip("/")] += 1
                elif "delete" in act.lower() or "warn" in act.lower() or "ban" in act.lower():
                    mod_saves += 1
    except Exception:
        pass

    return {
        "total_cmds": total_cmds,
        "top_tools": tool_counts.most_common(5),
        "mod_saves": mod_saves,
    }


def _impersonation_count(imp_db_path=None):
    try:
        import impersonation_watch as IW
        path = imp_db_path or IW.DEFAULT_DB_PATH
        if not os.path.exists(path):
            return 0
        con = sqlite3.connect(path, timeout=3.0)
        cnt = int(con.execute("SELECT COUNT(*) FROM seen_domains").fetchone()[0])
        con.close()
        return cnt
    except Exception:
        return 0


def build_weekly_summary(days=7, track_db_path=None, log_path=None, imp_db_path=None, now_ts=None):
    import track_record as TR
    now_t = float(now_ts if now_ts is not None else time.time())
    tr = TR.get_track_record_summary(days=days, db_path=track_db_path, include_backtest=True, now_ts=now_t)
    act = _scan_actions_log(days=days, log_path=log_path, now_ts=now_t)
    imp_cnt = _impersonation_count(imp_db_path=imp_db_path)

    lw = tr["live_window"]
    bt = tr.get("backtest") or {}
    plain = (
        f"In the last {days} days, Costco Cat ran {act['total_cmds']:,} safety tool check(s) and logged "
        f"{lw['total']:,} live /scan verdict(s) ({lw['counts']['HIGH']} High-Risk warning(s)). "
        + (
            f"Of {lw['eval_24h']['HIGH']} High-Risk warning(s) checked 24h later, "
            f"{lw['crashed_24h']['HIGH']} ({lw['high_hit_pct']}%) dropped 80%+."
            if lw["eval_24h"]["HIGH"] > 0 else
            f"Backed by {bt.get('universe_total', 0):,} historically tracked Solana launches."
        )
    )

    return {
        "ok": True,
        "days": int(days),
        "total_cmds": act["total_cmds"],
        "top_tools": act["top_tools"],
        "mod_saves": act["mod_saves"],
        "live_window": lw,
        "live_all": tr["live_all"],
        "backtest": bt,
        "impersonation_tracked": imp_cnt,
        "plain": plain,
        "checked_at": _pt_now_str(now_t),
    }


def format_weekly_report(summary):
    if not summary or not summary.get("ok"):
        return f"🟡 Community Weekly Safety Report unavailable.\n\n{NFA_LINE}"

    lw = summary["live_window"]
    bt = summary.get("backtest") or {}
    lines = [
        f"🗞️ Costco Cat Community Weekly Safety Report (Last {summary['days']} Days)",
        "(Private Admin Preview — approve before posting)",
        "",
        f"Plain English: {summary['plain']}",
        "",
        "── Technical Breakdown & Weekly Highlights ──",
        f"• Safety Tool Checks Run: {summary['total_cmds']:,}  ·  Moderation Saves: {summary['mod_saves']:,}",
        f"• Live /scan Verdicts: {lw['total']:,}  (🔴 High: {lw['counts']['HIGH']} · 🟡 Med: {lw['counts']['MEDIUM']} · 🟢 Low: {lw['counts']['LOW']})",
    ]
    if lw["eval_24h"]["HIGH"] > 0:
        lines.append(f"• High-Risk 24h Accuracy: {lw['crashed_24h']['HIGH']}/{lw['eval_24h']['HIGH']} ({lw['high_hit_pct']}%) lost 80%+ · Honest Misses: {lw['low_misses']}")
    if summary.get("top_tools"):
        tt = ", ".join(f"{k} ({v})" for k, v in summary["top_tools"][:4])
        lines.append(f"• Most-Used Tools: {tt}")
    lines.append(f"• Brand Impersonation Ledger: {summary['impersonation_tracked']} lookalike domain(s) tracked")
    if bt.get("available"):
        lines.append(f"• Historical Proof DB: {bt['universe_total']:,} launches ({bt['universe_severe_pct']}% severe drops)")
    lines.append(f"• Generated: {summary['checked_at']}")
    lines.append("")
    lines.append(NFA_LINE)
    return "\n".join(lines)[:4000]


def weeklyreport_full(arg="", track_db_path=None, log_path=None, imp_db_path=None):
    days = 7
    a = (arg or "").strip().lower()
    if a in ("30", "30d", "month"):
        days = 30
    elif a.isdigit():
        days = max(1, min(90, int(a)))
    summ = build_weekly_summary(days=days, track_db_path=track_db_path, log_path=log_path, imp_db_path=imp_db_path)
    return format_weekly_report(summ), summ


def main(argv=None):
    p = argparse.ArgumentParser(description="Costco Cat Community Weekly Safety Report CLI (Preview Only)")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--json", action="store_true", dest="as_json")
    p.add_argument("--png", default=None, help="Optional path to render 1200x675 PNG card")
    args = p.parse_args(argv)
    txt, summ = weeklyreport_full(str(args.days))
    if args.png:
        import phase8c_cards as C8C
        C8C.render_community_weekly_card(summ, args.png)
    if args.as_json:
        print(json.dumps(summ, indent=2))
    else:
        print(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
