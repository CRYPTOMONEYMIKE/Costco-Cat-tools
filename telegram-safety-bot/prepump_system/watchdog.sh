#!/usr/bin/env bash
# Idempotent health check + (re)start. Safe to run every 5 minutes from a scheduled job. Exit 0 = healthy/started, 1 = could not start.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
mkdir -p data logs
# Only one watchdog pass at a time: the scheduled loop and a manual run can overlap.
# Use a separate descriptor; watchdog_loop.sh passes down its own lock on fd 8.
if ! exec {WD_LOCK_FD}>>data/watchdog.lock; then
  echo "watchdog: cannot open data/watchdog.lock" >&2
  exit 1
fi
flock -n -E 75 "$WD_LOCK_FD"
lock_rc=$?
if [ "$lock_rc" -eq 75 ]; then
  echo "$(date '+%F %T %Z') watchdog: another watchdog is running; skipping this pass" >> logs/watchdog.log
  exit 0
elif [ "$lock_rc" -ne 0 ]; then
  echo "watchdog: cannot lock data/watchdog.lock" >&2
  exit 1
fi
alive() { [ -f "$1" ] && kill -0 "$(cat "$1" 2>/dev/null)" 2>/dev/null; }
hb_val() { python3 - <<'PY'
import sqlite3
try:
    c=sqlite3.connect('data/state.db',timeout=10); r=c.execute("select v from meta where k='heartbeat'").fetchone()
    print(r[0] if r else "none")
except Exception: print("err")
PY
}
hb_age() { python3 - <<'PY'
import sqlite3,time,sys
try:
    c=sqlite3.connect('data/state.db',timeout=10); r=c.execute("select v from meta where k='heartbeat'").fetchone()
    print(int(time.time()-float(r[0])) if r else 99999)
except Exception: print(99999)
PY
}
need_start=0
restarted_stale=0
restarted_down=0
if ! alive data/supervisor.pid; then need_start=1; restarted_down=1; echo "$(date '+%F %T %Z') watchdog: supervisor not running" >> logs/watchdog.log; fi
if [ $need_start -eq 0 ]; then
  age=$(hb_age)
  # Dec 29 2026 (Mike approved Dec 29 suggestion #1): restart at 300s stale instead of 600s.
  # Guard against false restarts: the box is often paused/frozen for minutes (collector logs "feed gap ... box paused"),
  # and right after a pause the heartbeat looks minutes old although the collector is alive and about to resume.
  # So when age > 300s, poll every 5s for up to 45s and stop as soon as the heartbeat advances.
  # Only a heartbeat that is still > 300s old AND did not advance gets restarted. If the box itself pauses during a poll,
  # give the collector one more 45s window so its 15s keepalive pulse has time to land.
  if [ "$age" -gt 300 ]; then
    hb1=$(hb_val)
    hb_advanced=0
    polls=0
    waited=0
    pause_extended=0
    while [ "$polls" -lt 9 ]; do
      poll_start=$(date +%s)
      sleep 5
      poll_end=$(date +%s)
      polls=$((polls + 1))
      waited=$((waited + 5))
      hb2=$(hb_val)
      age2=$(hb_age)
      if [ "$hb2" != "$hb1" ] && [ "$age2" -le 300 ]; then
        hb_advanced=1
        break
      fi
      if { [ $((poll_end - poll_start)) -gt 15 ] || [ "$poll_end" -lt "$poll_start" ]; } && [ "$pause_extended" -eq 0 ]; then
        pause_extended=1
        polls=0
        echo "$(date '+%F %T %Z') watchdog: clock jumped during recheck (likely box pause), polling for another 45s" >> logs/watchdog.log
      fi
    done
    if [ "$hb_advanced" -eq 1 ]; then
      echo "$(date '+%F %T %Z') watchdog: heartbeat was stale (${age}s) but advanced during the recheck after ${waited}s (now ${age2}s); collector alive (likely box pause), not restarting" >> logs/watchdog.log
    else
      echo "$(date '+%F %T %Z') watchdog: heartbeat stale (${age}s, still ${age2}s after ${waited}s recheck), restarting" >> logs/watchdog.log
      kill "$(cat data/supervisor.pid)" 2>/dev/null; [ -f data/collector.pid ] && kill "$(cat data/collector.pid)" 2>/dev/null; sleep 3
      [ -f data/collector.pid ] && kill -9 "$(cat data/collector.pid)" 2>/dev/null
      need_start=1
      restarted_stale=1
    fi
  fi
fi
record_restart() {
  python3 - "$@" <<'PY' >> logs/watchdog.log 2>&1
import json, sys, time, datetime, os
from zoneinfo import ZoneInfo
PT = ZoneInfo("America/Dawson_Creek")
HIST = "data/watchdog_restarts.json"
now = time.time()
try: h = json.load(open(HIST))
except Exception: h = {"restarts": [], "last_alert_ts": 0}
h["restarts"] = [r for r in h.get("restarts", []) if now - r["ts"] <= 7 * 86400] + [{"ts": now, "reason": sys.argv[1]}]
recent = [r for r in h["restarts"] if now - r["ts"] <= 3600]
fmt = lambda t: datetime.datetime.fromtimestamp(t, PT).strftime("%b %d %I:%M %p PT")
if sys.argv[1] == "start_failed":
    last_failed = float(h.get("last_start_failed_alert_ts") or 0)
    # Keep recording every failed start, but alert at most once an hour.
    if not last_failed or now - last_failed >= 3600:
        line = (f"{datetime.datetime.now(PT).strftime('%Y-%m-%d %H:%M %Z')} ALERT pre-pump watchdog FAILED to start the supervisor "
                f"(start_failed; {sys.argv[2]}, {len(recent)} restart attempt(s) in the last hour); check logs/watchdog.log, logs/supervisor.out and logs/collector.log")
        open("logs/watchdog_alerts.log", "a").write(line + "\n")
        open("data/watchdog_alert_pending.txt", "a").write(line + "\n")
        h["last_alert_ts"] = now
        h["last_start_failed_alert_ts"] = now
        print(line)
elif len(recent) >= 2 and now - float(h.get("last_alert_ts") or 0) > 3600:
    line = (f"{datetime.datetime.now(PT).strftime('%Y-%m-%d %H:%M %Z')} ALERT pre-pump watchdog restarted the collector "
            f"{len(recent)} times in the last hour ({', '.join(fmt(r['ts']) + ' ' + r['reason'] for r in recent)}); check logs/watchdog.log and logs/collector.log")
    open("logs/watchdog_alerts.log", "a").write(line + "\n")
    open("data/watchdog_alert_pending.txt", "a").write(line + "\n")
    h["last_alert_ts"] = now
    print(line)
json.dump(h, open(HIST + ".tmp", "w"))
os.replace(HIST + ".tmp", HIST)
PY
}

if [ $need_start -eq 1 ]; then
  setsid nohup ./run.sh >> logs/supervisor.out 2>&1 < /dev/null {WD_LOCK_FD}>&- &
  sleep 6
  if alive data/supervisor.pid; then
    echo "$(date '+%F %T %Z') watchdog: started supervisor pid $(cat data/supervisor.pid)" >> logs/watchdog.log
  else
    record_restart start_failed "$([ "$restarted_stale" -eq 1 ] && echo stale_heartbeat || echo supervisor_down)" || true
    echo "watchdog: FAILED to start"
    exit 1
  fi
fi
# Dec 29 2026 (Mike approved Dec 29 suggestion #1): record every supervisor (re)start by the watchdog and, if the
# watchdog had to restart it twice within one hour, write ONE alert line. The alert goes to logs/watchdog_alerts.log and
# data/watchdog_alert_pending.txt (read by the Daily pre-pump pattern review, which tells Mike once and clears it).
if [ "$restarted_stale" -eq 1 ] || [ "$restarted_down" -eq 1 ]; then
  record_restart "$([ "$restarted_stale" -eq 1 ] && echo stale_heartbeat || echo supervisor_down)" || true
fi
# v13 (Nov 10): real-time watch of flagged coins runs as its OWN process (own pid file); this keeps it alive. Idempotent. Falls back to polling by itself if the websocket is unavailable.
sw_age() { python3 - <<'PY'
import sqlite3,time
try:
    c=sqlite3.connect('data/state.db',timeout=10); r=c.execute("select v from meta where k='stream_last_beat'").fetchone(); print(int(time.time()-float(r[0])) if r else 99999)
except Exception: print(99999)
PY
}
if alive data/stream_watch.pid; then
  if [ "$(sw_age)" -gt 900 ]; then echo "$(date '+%F %T %Z') watchdog: stream_watch heartbeat stale, restarting" >> logs/watchdog.log; kill "$(cat data/stream_watch.pid)" 2>/dev/null; sleep 3; kill -9 "$(cat data/stream_watch.pid)" 2>/dev/null; rm -f data/stream_watch.pid; fi
fi
if ! alive data/stream_watch.pid; then
  setsid nohup python3 stream_watch.py run >> logs/stream_watch.out 2>&1 < /dev/null {WD_LOCK_FD}>&- &
  sleep 3; echo "$(date '+%F %T %Z') watchdog: started stream_watch pid $(cat data/stream_watch.pid 2>/dev/null)" >> logs/watchdog.log
fi
echo "OK supervisor=$(cat data/supervisor.pid) collector=$(cat data/collector.pid 2>/dev/null) heartbeat_age_s=$(hb_age)"
# Dec 20 2026: fast corruption/stall alert for caller_vs_random samples.db + stalled ticks/forward S60 snapshots
# (samples.db was malformed for ~36 h before the nightly caught it). Runs every watchdog pass (~5 min) in its own
# background job with its own flock, so slow fallback steps never delay it. Read-only; writes
# observations/caller_vs_random/db_health.json (+ db_health.log on problems); never restarts, swaps or deletes anything.
( flock -n 7 || exit 0; timeout 120 python3 ../cvr_db_health.py >> logs/cvr_db_health.log 2>&1 || true ) 7>>data/.cvr_db_health.flock {WD_LOCK_FD}>&- &
# Dec 20 2026 (Mike "Apply all"): price-check prepump_watch flags + matched controls within 25 h of their paper entry
# every watchdog pass (~5 min), so 6h/24h outcome windows get enough samples for coverage_ok. Own background job + flock.
( flock -n 6 || exit 0; timeout 90 python3 prepump_outcome_poll.py tick >> logs/prepump_outcome_poll.log 2>&1 || true ) 6>>data/.prepump_outcome_poll_job.flock {WD_LOCK_FD}>&- &
# Dec 6 2026 plumbing fix: price-check coins in their 30-minute exit window first, in its own background job (own lock),
# so it is never queued behind the slower fallbacks below or the collector's long steps.
( flock -n 8 || exit 0; timeout 90 python3 priority_poll.py tick >> logs/priority_poll.log 2>&1 || true ) 8>>data/.priority_poll_job.flock {WD_LOCK_FD}>&- &
# Paper fallbacks used to run inline (15-20 min) and delayed the next heartbeat check, so a
# stuck collector could sit far past the 600s limit (stale ages of 1-3 hours were logged).
# Run them in the background; only one fallback set at a time. The 5-minute watchdog_loop
# can then re-check heartbeats on time. Each module still self-throttles and is flock-protected.
(
  flock -n 9 || exit 0
  timeout 120 python3 exitsim.py tick >> logs/exitsim.log 2>&1 || true
  timeout 120 python3 rugfilter.py tick >> logs/rugfilter.log 2>&1 || true
  timeout 150 python3 rugwarn.py tick >> logs/rugwarn.log 2>&1 || true
  timeout 120 python3 callercluster.py tick >> logs/callercluster.log 2>&1 || true
  timeout 120 python3 exit_v1.py tick >> logs/exit_v1.log 2>&1 || true
  timeout 120 python3 variant_t10rf.py tick >> logs/variant_t10rf.log 2>&1 || true
  timeout 180 python3 variant_t10exit.py tick >> logs/variant_t10exit.log 2>&1 || true
  timeout 120 python3 variant_t10exit_v2.py tick >> logs/variant_t10exit_v2.log 2>&1 || true   # Dec 12 2026: PAPER-ONLY parallel exit variant (half@+30%, -15% stop, rest@30m) + top-10 lane + dead-pool tags
  timeout 180 python3 dumpwarn_exit.py tick >> logs/dumpwarn_exit.log 2>&1 || true
  timeout 90 python3 ../caller_vs_random.py ingest-calls >> logs/caller_vs_random.log 2>&1 || true
  timeout 15 python3 ../caller_vs_random.py ensure >> logs/caller_vs_random.log 2>&1 || true
  timeout 120 python3 -c "import sys; sys.path.insert(0,'..'); import second_look_eval; print(second_look_eval.tick(allow_network=False))" >> logs/second_look_eval.log 2>&1 || true
  timeout 120 python3 v13.py tick >> logs/v13.log 2>&1 || true
) 9>>data/.watchdog_fallback.flock {WD_LOCK_FD}>&- &
# Dec 31 2026 (Mike approved suggestion #2): disk-space alert at 85% and 93% full, every pass. Own background job + flock.
( flock -n 5 || exit 0; timeout 30 python3 disk_alert.py >> logs/disk_alert.log 2>&1 || true ) 5>>data/.disk_alert.flock {WD_LOCK_FD}>&- &
