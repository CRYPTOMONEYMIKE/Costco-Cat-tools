#!/usr/bin/env bash
# Watchdog loop: restarts bot.py if it exits. Token comes from env only.
cd "$(dirname "$0")"
trap 'kill $CHILD 2>/dev/null; exit 0' TERM INT
# Wake-only gate watcher (checks for work every ~60 s, POSTs a routine webhook only when an agent is needed).
# Idempotent: watcher.py takes a lock, so a second copy exits immediately. Detached (setsid) so it survives bot restarts.
[ -f gate/watcher.py ] && ( setsid nohup python3 gate/watcher.py >> gate/watcher.out 2>&1 < /dev/null & )
[ -f gate/keepalive.sh ] && ! pgrep -f gate/keepalive.sh >/dev/null && ( setsid nohup bash gate/keepalive.sh >/dev/null 2>&1 < /dev/null & )
# Holdings dip-watch gate (every 5 min 8:00 AM-10:30 PM PT, POSTs the dip-watch routine webhook only when a callout is at entry).
# Idempotent: dip_gate.py takes a lock. Detached (setsid). Added Dec 8 2026.
[ -f /workspace/x/dipwatch/dip_gate.py ] && ( setsid nohup python3 /workspace/x/dipwatch/dip_gate.py >> /workspace/x/dipwatch/dip_gate.out 2>&1 < /dev/null & )
[ -f /workspace/x/dipwatch/keepalive.sh ] && ! pgrep -f /workspace/x/dipwatch/keepalive.sh >/dev/null && ( setsid nohup bash /workspace/x/dipwatch/keepalive.sh >/dev/null 2>&1 < /dev/null & )
while true; do
  python3 bot.py & CHILD=$!
  wait $CHILD
  echo "$(date '+%F %T %Z') bot.py exited ($?), restarting in 10s" >> watchdog.log
  sleep 10
done
