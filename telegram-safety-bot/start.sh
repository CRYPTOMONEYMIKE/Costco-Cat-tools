#!/usr/bin/env bash
# Idempotent: starts the bot watchdog if not already running. Safe to run repeatedly.
# Needs TELEGRAM_BOT_TOKEN in env. Mode comes from config.json "dry_run" unless DRY_RUN is set.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
[ -z "$TELEGRAM_BOT_TOKEN" ] && { echo "TELEGRAM_BOT_TOKEN not set"; exit 1; }
P="$(cat bot.pid 2>/dev/null)"
if [ -n "$P" ] && kill -0 "$P" 2>/dev/null && tr '\0' ' ' < "/proc/$P/cmdline" 2>/dev/null | grep -q "telegram/run.sh"; then echo "already running (pid $P)"; exit 0; fi
if pgrep -f "/workspace/telegram/run.sh" >/dev/null || pgrep -f "python3 bot.py" >/dev/null; then
  echo "found a stray instance without pid file; stopping it first"; pkill -f "/workspace/telegram/run.sh"; pkill -f "python3 bot.py"; sleep 2
fi
export TELEGRAM_BOT_TOKEN DRY_RUN
setsid nohup "$PWD/run.sh" >> bot.out 2>&1 < /dev/null &
echo $! > bot.pid
sleep 3
if kill -0 "$(cat bot.pid)" 2>/dev/null; then
  echo "started (pid $(cat bot.pid), dry_run=${DRY_RUN:-$(python3 -c 'import json;print(json.load(open("config.json")).get("dry_run"))')})"
else
  echo "failed to start; see bot.out"; rm -f bot.pid; exit 1
fi
