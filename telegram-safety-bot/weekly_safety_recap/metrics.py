"""Weekly window handling and metric computation."""
import collections
import datetime as dt
import os
import re
import time

from .parsers import HEADLINE_COMMANDS, SAFETY_COMMANDS, PT, ParseStats, parse_file
from .redact import redact_secrets, scrub_label

MAX_DAYS = 3660
MIN_DAY = dt.date(2000, 1, 1)
MAX_DAY = dt.date(2100, 12, 30)
# A Red Flags queue row with no matching live "red_flag_watch_queued" action, written within this many
# seconds of dry-run test activity, is treated as a test entry (Phase 10B review fix).
TEST_MATCH_SECONDS = 90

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
    try:
        days_i = int(days)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("--days must be a whole number")
    if days_i > MAX_DAYS:
        raise ValueError("--days must be %d or less" % MAX_DAYS)
    days = days_i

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
        if start_day < MIN_DAY or end_day > MAX_DAY:
            raise ValueError("dates must be between %s and %s" % (MIN_DAY, MAX_DAY))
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
    """Category labels can come from log text: redact secrets (any case), mask banned words, cap the length."""
    return scrub_label(c, 40) or "Other"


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
    test_red_flags_skipped = 0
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
    other_counts = {}
    for c, n in counts.items():
        if c in SAFETY_COMMANDS or not n:
            continue
        label = c if re.fullmatch(r"[a-z0-9_]{1,32}", str(c)) else "other"
        other_counts[label] = other_counts.get(label, 0) + n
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

    queue_events, test_red_flags_skipped = _drop_test_queue_rows(by_source["redflags"], files.get("actions"),
                                                                 include_dry_run)
    rf_events = queue_events + [e for e in actions_events if e.kind == "redflag"] \
        + [e for e in generic if e.kind == "redflag"]
    # actions.log 'red_flag_watch_queued' mirrors the queue file; don't count both.
    if queue_events or (files.get("redflags") and os.path.exists(files.get("redflags") or "")):
        rf_events = [e for e in rf_events if e.source != "actions"]
    rf_unique = set()
    for e in rf_events:
        for c in e.categories:
            cats[_safe_category(c)] += 1
        for t in e.targets:
            rf_unique.add(t.lower())
    red_flags_queued = len(rf_events)

    targets = set()
    target_sources = recent_events + [e for e in actions_events if e.kind in ("reply", "redflag")] + generic + queue_events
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
        "test_red_flags_skipped": test_red_flags_skipped,
        "include_dry_run": bool(include_dry_run),
        "quiet": total_checks == 0 and red_flags_queued == 0 and verdicts_known == 0,
        "generated_at": dt.datetime.fromtimestamp(float(now_ts if now_ts is not None else time.time()), PT)
        .strftime("%b %-d, %Y · %-I:%M %p PT"),
    }
    return m


def _dry_run_action_times(path):
    """Epoch times of dry-run lines in actions.log (test activity markers)."""
    from .parsers import parse_time
    out = []
    if not path or not os.path.exists(path) or os.path.isdir(path):
        return out, []
    live_rf = []
    try:
        import json
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line.startswith("{"):
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                if not isinstance(rec, dict):
                    continue
                t = parse_time(rec.get("ts") or rec.get("timestamp") or rec.get("time"))
                if t is None:
                    continue
                if rec.get("dry_run"):
                    out.append(t)
                elif rec.get("action") == "red_flag_watch_queued":
                    live_rf.append((t, str(rec.get("mint") or "").lower()))
    except OSError:
        pass
    return sorted(out), live_rf


def _drop_test_queue_rows(queue_events, actions_path, include_dry_run):
    """Drop Red Flags queue rows that test suites wrote into the live queue file.

    The queue file has no dry_run flag. A row is kept if a LIVE red_flag_watch_queued action for the same
    mint was logged within TEST_MATCH_SECONDS. Otherwise, if a dry-run (test) actions.log line was written
    within TEST_MATCH_SECONDS, the row is a test entry and is left out (unless include_dry_run).
    """
    if include_dry_run or not queue_events:
        return list(queue_events), 0
    import bisect
    dry, live_rf = _dry_run_action_times(actions_path)
    if not dry:
        return list(queue_events), 0

    def near(arr, t):
        i = bisect.bisect_left(arr, t)
        return any(0 <= j < len(arr) and abs(arr[j] - t) <= TEST_MATCH_SECONDS for j in (i - 1, i))

    kept, skipped = [], 0
    for e in queue_events:
        mints = {str(t).lower() for t in e.targets}
        live_match = any(abs(t - e.ts) <= TEST_MATCH_SECONDS and (not mints or m in mints) for t, m in live_rf)
        if not live_match and near(dry, e.ts):
            skipped += 1
            continue
        kept.append(e)
    return kept, skipped
