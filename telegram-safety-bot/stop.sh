#!/usr/bin/env bash
# Stops the watchdog and bot.py. bot.py exits gracefully after its current long-poll (up to ~15 s),
# so wait for it and only SIGKILL as a last resort; this prevents a leftover bot.py after a restart.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
if [ -f bot.pid ] && kill -0 "$(cat bot.pid)" 2>/dev/null; then
  kill -TERM -- -"$(cat bot.pid)" 2>/dev/null || kill "$(cat bot.pid)"
  echo stopped
else
  pkill -f "/workspace/telegram/run.sh" 2>/dev/null; echo "not running"
fi
rm -f bot.pid
pkill -f "python3 bot.py" 2>/dev/null
for i in $(seq 1 40); do
  pgrep -f "python3 bot.py" >/dev/null || { echo "bot.py exited"; exit 0; }
  sleep 1
done
echo "bot.py still running after 40 s; forcing"; pkill -9 -f "python3 bot.py"; sleep 1
pgrep -f "python3 bot.py" >/dev/null && { echo "WARNING: bot.py still alive"; exit 1; }
exit 0
