#!/usr/bin/env bash
# One-time historical outcome backfill: loops score-due in chunks until a chunk adds no snapshots (or 40 chunks).
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")"
exec 9>data/.update.lock
flock -n 9 || { echo "another ledger update is running"; exit 0; }
for i in $(seq 1 40); do
  out=$(python3 cli.py score-due --max-mints 150 2>&1) || { echo "$(date '+%F %T %Z') chunk $i error: $out" | tail -c 2000; sleep 60; continue; }
  n=$(printf '%s' "$out" | python3 -c 'import json,sys; print(json.load(sys.stdin)["snapshots"])' 2>/dev/null || echo 0)
  echo "$(date '+%F %T %Z') chunk $i: +$n snapshots"
  [ "$n" = "0" ] && break
done
python3 cli.py stats
echo "$(date '+%F %T %Z') backfill finished"
