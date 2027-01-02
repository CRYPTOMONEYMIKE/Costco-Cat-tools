#!/usr/bin/env bash
# Supervisor loop: restarts the collector with backoff if it ever exits. Keys come from the env or the chmod-600 .env (never printed).
cd "$(dirname "$(readlink -f "$0")")" || exit 1
[ -f .env ] && { set -a; . ./.env; set +a; }
echo $$ > data/supervisor.pid
delay=5
while true; do
  started=$(date +%s)
  python3 collector.py run >> logs/collector.out 2>&1
  rc=$?
  ran=$(( $(date +%s) - started ))
  echo "$(date '+%F %T %Z') collector exited rc=$rc after ${ran}s; restarting in ${delay}s" >> logs/supervisor.log
  sleep $delay; [ $ran -gt 300 ] && delay=5 || delay=$(( delay * 2 > 120 ? 120 : delay * 2 ))
done
