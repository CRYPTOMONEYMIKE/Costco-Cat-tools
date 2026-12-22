#!/usr/bin/env python3
"""Detect missed Red Flags runs (scheduled 2/8/14/20 Pacific) from snapshot dirs.

  python3 run_gap_check.py [--hours 48] [--record]

A slot counts as run if a research_drafts/YYYY-MM-DD/HHMMSS-offset* dir (or research_work/rYYYYMMDD_HHMM dir) starts within
-30/+150 minutes of the slot. --record appends newly seen gaps (deduped) to
research_work/missed_runs.jsonl. Also reports the box's last long freeze from
/tmp/sand-supervisor.log ("over NNNNs" ticks > 30 min), which is how the Nov 14-15 gap was found.
"""
import argparse, datetime as dt, json, os, re, sys
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Vancouver")
HERE = os.path.dirname(os.path.abspath(__file__))
DRAFTS = os.path.join(HERE, "research_drafts")
LOG = os.path.join(HERE, "research_work", "missed_runs.jsonl")
SLOTS = (2, 8, 14, 20)
DIR_RE = re.compile(r"^(\d{6})-0[78]00")


def run_starts(drafts=DRAFTS):
    out = []
    if not os.path.isdir(drafts):
        return out
    for day in os.listdir(drafts):
        if not re.match(r"\d{4}-\d{2}-\d{2}$", day):
            continue
        for sub in os.listdir(os.path.join(drafts, day)):
            m = DIR_RE.match(sub)
            if not m or "interim" in sub:
                continue
            h, mi, s = int(m.group(1)[:2]), int(m.group(1)[2:4]), int(m.group(1)[4:])
            y, mo, d = map(int, day.split("-"))
            out.append(dt.datetime(y, mo, d, h, mi, s, tzinfo=PT))
    rw = os.path.join(os.path.dirname(drafts), "research_work")
    if os.path.isdir(rw):
        for sub in os.listdir(rw):
            m = re.match(r"^r(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})", sub)
            if m:
                y, mo, d, h, mi = map(int, m.groups())
                out.append(dt.datetime(y, mo, d, h, mi, tzinfo=PT))
    return sorted(out)


def expected_slots(now, hours):
    start = now - dt.timedelta(hours=hours)
    t = start.replace(minute=0, second=0, microsecond=0)
    res = []
    while t <= now - dt.timedelta(minutes=150):
        if t.hour in SLOTS and t >= start:
            res.append(t)
        t += dt.timedelta(hours=1)
    return res


def gaps(now, hours, starts):
    miss = []
    for s in expected_slots(now, hours):
        if not any(s - dt.timedelta(minutes=30) <= r <= s + dt.timedelta(minutes=150) for r in starts):
            miss.append(s)
    return miss


def long_freezes(path="/tmp/sand-supervisor.log", min_s=1800):
    try:
        txt = open(path, errors="ignore").read()
    except OSError:
        return []
    return [int(x) for x in re.findall(r"cgroup interactive: cpu=[\d.]+% of 1 core over (\d+)s", txt) if int(x) >= min_s]


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--hours", type=float, default=48)
    ap.add_argument("--record", action="store_true"); ap.add_argument("--now")
    a = ap.parse_args(argv)
    now = dt.datetime.fromisoformat(a.now).astimezone(PT) if a.now else dt.datetime.now(PT)
    miss = gaps(now, a.hours, run_starts())
    labels = [m.strftime("%b %-d %-I %p PT") for m in miss]
    fr = long_freezes()
    res = {"checked_pt": now.strftime("%b %-d %-I:%M %p PT"), "missed_slots": labels,
           "box_freezes_seen_s": fr[-5:],
           "note": "A missed slot with a long box freeze is a platform-side outage, not a script error."}
    if a.record and miss:
        seen = set()
        if os.path.exists(LOG):
            seen = {json.loads(l)["slot_pt"] for l in open(LOG) if l.strip()}
        with open(LOG, "a") as f:
            for lab in labels:
                if lab not in seen:
                    f.write(json.dumps({"slot_pt": lab, "recorded_pt": res["checked_pt"], "freezes_s": fr[-3:]}) + "\n")
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
