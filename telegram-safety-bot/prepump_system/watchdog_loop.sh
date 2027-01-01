#!/usr/bin/env bash
# Long-running keep-alive: run watchdog.sh every 5 minutes. Survives as long as this process does.
# Started by start_keepalive.sh. The box has no systemd user bus.
# Dec 17 2026 lock fix (after the split-state.db incident): OS-level single-instance lock.
# A second copy (e.g. started because a restored/stale pid file fooled start_keepalive.sh) exits immediately.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
mkdir -p data logs
exec 8>>data/watchdog_loop.lock
if ! flock -n 8; then
  echo "$(date '+%F %T %Z') watchdog_loop pid=$$ refused: another watchdog_loop holds data/watchdog_loop.lock; exiting" >> logs/watchdog_loop.log
  exit 0
fi
echo $$ > data/watchdog_loop.pid
echo "$(date '+%F %T %Z') watchdog_loop start pid=$$ (lock held)" >> logs/watchdog_loop.log
trap 'exit 0' TERM INT
while true; do
  ./watchdog.sh >> logs/watchdog.cron.log 2>&1 || echo "$(date '+%F %T %Z') watchdog.sh exit $?" >> logs/watchdog_loop.log
  sleep 300 & wait $!   # background sleep so SIGTERM is handled right away
done
