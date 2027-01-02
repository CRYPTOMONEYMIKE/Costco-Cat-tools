#!/usr/bin/env bash
# Idempotent: start watchdog_loop.sh if it is not already running.
# Dec 17 2026 lock fix: "already running" is decided by the kernel lock data/watchdog_loop.lock (held by the live loop),
# not only by the pid file, because a pid file can be stale, restored from a snapshot, or point at a reused pid.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
mkdir -p data logs
alive() { [ -f "$1" ] && kill -0 "$(cat "$1" 2>/dev/null)" 2>/dev/null; }
loop_locked() { local rc=0; [ -e data/watchdog_loop.lock ] || return 1; flock -n -E 75 data/watchdog_loop.lock true 2>/dev/null || rc=$?; [ $rc -eq 75 ]; }
if loop_locked; then
  echo "watchdog_loop already running (lock held; pid file says $(cat data/watchdog_loop.pid 2>/dev/null))"
  exit 0
fi
# Transition guard: a loop started before the lock fix holds no lock. Detect it by process scan so we never add a duplicate.
legacy=""
for p in /proc/[0-9]*; do
  p=${p#/proc/}; [ "$p" = "$$" ] && continue
  c=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null) || continue
  case "$c" in *watchdog_loop.sh*) [ "$(readlink /proc/$p/cwd 2>/dev/null)" = "$PWD" ] && legacy="$legacy $p";; esac
done
if [ -n "$legacy" ]; then
  echo "watchdog_loop already running without lock (legacy pid(s):$legacy); not starting another"
  exit 0
fi
setsid nohup ./watchdog_loop.sh >> logs/watchdog_loop.log 2>&1 < /dev/null &
sleep 1
if alive data/watchdog_loop.pid; then
  echo "started watchdog_loop pid $(cat data/watchdog_loop.pid)"
  exit 0
fi
echo "failed to start watchdog_loop; see logs/watchdog_loop.log"
exit 1
