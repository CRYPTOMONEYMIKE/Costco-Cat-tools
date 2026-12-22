"""Weekly window handling and metric computation."""
import collections
import datetime as dt
import os
import time

from .parsers import HEADLINE_COMMANDS, SAFETY_COMMANDS, PT, ParseStats, parse_file
from .redact import redact_secrets

DEFAULT_FILES = {
    "actions": "actions.log",
    "recent": "recent.jsonl",
    "redflags": "red_flags_watch_queue.jsonl",
}


def _day_start(d):
    return dt.datetime(d.year, d.month, d.day, tzinfo=PT).timestamp()


def resolve_window(days=7, since=None, until=None, now_ts=None):
    """Return (start_ts, end_ts, label). Dates are PT calendar days; --until is inclusive."""
    now_t = float(now_ts if now_ts is not None else time.time())
    today = dt.datetime.fromtimestamp(now_t, PT).date()

    def parse_day(s, name):
        try:
            return dt.date.fromisoformat(str(s).strip())
        except ValueError:
            raise ValueError("%s must be YYYY-MM-DD (got %r)" % (name, s))

    if since or until:
        end_day = parse_day(until, "--until") if until else today
        if since:
            start_day = parse_day(since, "--since")
        else:
            start_day = end_day - dt.timedelta(days=max(1, int(days)) - 1)
        if start_day > end_day:
            raise ValueError("--since must be on or before --until")
        start = _day_start(start_day)
        end = _day_start(end_day + dt.timedelta(days=1))
    else:
        n = max(1, int(days))
        end = now_t
        start = now_t - n * 86400
        start_day = dt.datetime.fromtimestamp(start, PT).date()
        end_day = today
    label = "%s to %s (PT)" % (start_day.strftime("%b %-d, %Y"), end_day.strftime("%b %-d, %Y"))
    return start, end, label


def find_default_files(log_dir):
    out = {}
    for key, name in DEFAULT_FILES.items():
        out[key] = os.path.join(log_dir, name)
    return out


def _safe_category(c):
    """Category labels can come from log text: redact secrets and cap the length."""
    return redact_secrets(str(c)).strip()[:40] or "Other"


def _count_checks(actions_events, recent_events):
    """Count safety-tool checks without double counting.

    actions.log logs a '<cmd>_cmd' line for private-DM commands and an outgoing reply
    (sendMessage/sendPhoto or WOULD_*) with why=command:/<cmd> or private:/<cmd> for replies.
    For each command we take the larger of (cmd lines, replies), where a ':card' reply only
    counts when the matching text reply fell back to a separate card. recent.jsonl commands are
    used only when actions.log has no command events at all.
    """
    per_cmd = collections.defaultdict(lambda: {"cmd": 0, "reply": 0, "card": 0, "fallback": 0})
    for e in actions_events:
        if not e.command:
            continue
        if e.kind == "cmd":
            per_cmd[e.command]["cmd"] += 1
        elif e.kind == "reply":
            per_cmd[e.command]["card" if e.sub == "card" else "reply"] += 1
        elif e.kind == "fallback":
            per_cmd[e.command]["fallback"] += 1
    counts = {}
    for cmd, c in per_cmd.items():
        # A ":card" reply is either the whole answer (short text sent as the photo caption) or an extra
        # card next to a separate text reply (long text fallback). So card-only replies count, and
        # cards that came with a text reply are not counted twice.
        replies = max(c["reply"], c["card"])
        counts[cmd] = max(c["cmd"], replies)
    source = "actions.log"
    if not any(counts.values()):
        rc = collections.Counter(e.command for e in recent_events if e.command)
        if rc:
            counts = dict(rc)
            source = "recent.jsonl"
    return counts, source


def compute_metrics(files, days=7, since=None, until=None, now_ts=None, include_dry_run=False):
    """files: dict like {"actions": path, "recent": path, "redflags": path} and/or {"extra": [paths]}."""
    start, end, label = resolve_window(days, since, until, now_ts)
    stats = ParseStats()
    by_source = collections.defaultdict(list)

    def in_window(ev):
        return start <= ev.ts < end

    for key in ("actions", "recent", "redflags"):
        p = files.get(key)
        if p is None:
            continue
        for ev in parse_file(p, stats, include_dry_run=include_dry_run, kind=key):
            if in_window(ev):
                by_source[key].append(ev)
    generic = []
    for p in files.get("extra") or []:
        for ev in parse_file(p, stats, include_dry_run=include_dry_run):
            if in_window(ev):
                generic.append(ev)

    actions_events = by_source["actions"]
    recent_events = by_source["recent"]
    counts, count_source = _count_checks(actions_events, recent_events)

    generic_checks = [e for e in generic if e.kind == "generic"]
    for e in generic_checks:
        if e.command:
            counts[e.command] = counts.get(e.command, 0) + 1
    generic_nocmd = sum(1 for e in generic_checks if not e.command)

    safety_counts = {c: n for c, n in counts.items() if c in SAFETY_COMMANDS and n}
    other_counts = {c: n for c, n in counts.items() if c not in SAFETY_COMMANDS and n}
    total_checks = sum(safety_counts.values()) + generic_nocmd

    # Verdict levels come from reply text/captions (actions.log) and generic records.
    levels = collections.Counter()
    cats = collections.Counter()
    verdict_events = [e for e in actions_events if e.kind == "reply" and e.command in SAFETY_COMMANDS]
    # A ':card' reply plus a text reply for the same check: count the text reply only when both exist.
    seen_card = collections.Counter()
    filtered = []
    text_replies = collections.Counter(e.command for e in verdict_events if e.sub != "card")
    for e in verdict_events:
        if e.sub == "card" and text_replies.get(e.command):
            continue
        filtered.append(e)
    for e in filtered + generic_checks:
        if e.level in ("red", "yellow", "green"):
            levels[e.level] += 1
            if e.level in ("red", "yellow"):
                for c in e.categories:
                    cats[_safe_category(c)] += 1
        else:
            levels["unknown"] += 1

    rf_events = [e for e in by_source["redflags"]] + [e for e in actions_events if e.kind == "redflag"] \
        + [e for e in generic if e.kind == "redflag"]
    # actions.log 'red_flag_watch_queued' mirrors the queue file; don't count both.
    if by_source["redflags"]:
        rf_events = [e for e in rf_events if e.source != "actions"]
    rf_unique = set()
    for e in rf_events:
        for c in e.categories:
            cats[_safe_category(c)] += 1
        for t in e.targets:
            rf_unique.add(t.lower())
    red_flags_queued = len(rf_events)

    targets = set()
    target_sources = recent_events + [e for e in actions_events if e.kind in ("reply", "redflag")] + generic + by_source["redflags"]
    for e in target_sources:
        for t in e.targets:
            targets.add(t.lower() if t.lower().startswith("0x") else t)

    verdicts_known = levels["red"] + levels["yellow"] + levels["green"]
    high_risk = levels["red"] + red_flags_queued

    m = {
        "window_start": start,
        "window_end": end,
        "window_label": label,
        "total_checks": total_checks,
        "high_risk_caught": high_risk,
        "red_verdicts": levels["red"],
        "red_flags_queued": red_flags_queued,
        "red_flags_unique_tokens": len(rf_unique),
        "yellow_cautions": levels["yellow"],
        "green_lower_risk": levels["green"],
        "verdicts_unknown": levels["unknown"],
        "verdicts_known": verdicts_known,
        "by_command": dict(sorted(safety_counts.items(), key=lambda kv: (-kv[1], kv[0]))),
        "other_commands": dict(sorted(other_counts.items(), key=lambda kv: (-kv[1], kv[0]))),
        "headline_commands": {c: safety_counts.get(c, 0) for c in HEADLINE_COMMANDS},
        "top_categories": cats.most_common(5),
        "unique_targets": len(targets),
        "count_source": count_source,
        "files_read": [os.path.basename(p) for p in stats.files_read],
        "files_missing": [os.path.basename(p) for p in stats.files_missing],
        "lines_total": stats.lines_total,
        "lines_skipped": stats.lines_skipped,
        "lines_no_time": stats.lines_no_time,
        "dry_run_skipped": stats.dry_run_skipped,
        "include_dry_run": bool(include_dry_run),
        "quiet": total_checks == 0 and red_flags_queued == 0 and verdicts_known == 0,
        "generated_at": dt.datetime.fromtimestamp(float(now_ts if now_ts is not None else time.time()), PT)
        .strftime("%b %-d, %Y · %-I:%M %p PT"),
    }
    return m
