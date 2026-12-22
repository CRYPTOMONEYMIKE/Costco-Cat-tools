#!/usr/bin/env bash
cd "$(dirname "$(readlink -f "$0")")" || exit 1
if [ -f bot.pid ] && kill -0 "$(cat bot.pid)" 2>/dev/null; then echo "running (pid $(cat bot.pid)), bot.py pids: $(pgrep -f 'python3 bot.py' | tr '\n' ' ')"; else echo "not running"; fi
echo "dry_run in config: $(python3 -c 'import json;print(json.load(open("config.json")).get("dry_run"))')"
[ -f pinned.json ] && echo "pinned: $(cat pinned.json)"
echo "--- last log lines"; tail -n 8 actions.log 2>/dev/null
