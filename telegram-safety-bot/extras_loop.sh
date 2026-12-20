#!/bin/bash
# Runs approved Telegram extras checks every 15 minutes.
# `due --live` only sends the scheduled extras (weekend quiz recap, day-2 nudge)
# when their window is open and they have not already been sent.
# The one-time notes (quieter warehouse, Welcome Kit share) are never sent here.
cd /workspace/telegram || exit 1
PIDF=/workspace/telegram/extras_loop.pid
if [ "${1:-}" = "--start" ]; then
  if [ -f "$PIDF" ] && kill -0 "$(cat "$PIDF")" 2>/dev/null; then
    if tr '\0' ' ' < "/proc/$(cat "$PIDF")/cmdline" | grep -q extras_loop.sh; then
      echo "extras loop already running (pid $(cat "$PIDF"))"
      exit 0
    fi
  fi
  nohup bash /workspace/telegram/extras_loop.sh >> /workspace/telegram/extras_loop.log 2>&1 &
  echo $! > "$PIDF"
  echo "extras loop started (pid $!)"
  exit 0
fi
echo $$ > "$PIDF"
while true; do
  echo "$(date '+%F %T %Z') due check" >> /workspace/telegram/extras_loop.log
  python3 /workspace/telegram/tg.py extras due --live >> /workspace/telegram/extras_loop.log 2>&1
  sleep 900
done
