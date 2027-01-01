#!/usr/bin/env bash
cd "$(dirname "$(readlink -f "$0")")" || exit 1
# "running" only if bot.pid is really our watchdog (run.sh), not just any live process that reused the pid.
P="$(cat bot.pid 2>/dev/null)"
if [ -n "$P" ] && kill -0 "$P" 2>/dev/null && tr '\0' ' ' < "/proc/$P/cmdline" 2>/dev/null | grep -q "telegram/run.sh"; then
  BP="$(pgrep -f 'python3 bot.py' | tr '\n' ' ')"
  if [ -n "$BP" ]; then echo "running (pid $P), bot.py pids: $BP"; else echo "running (pid $P) but bot.py not found (watchdog restarts it within ~10 s; check again)"; fi
else
  echo "not running"
fi
echo "dry_run in config: $(python3 -c 'import json;print(json.load(open("config.json")).get("dry_run"))')"
[ -f pinned.json ] && echo "pinned: $(cat pinned.json)"
echo "--- last log lines"; tail -n 8 actions.log 2>/dev/null
