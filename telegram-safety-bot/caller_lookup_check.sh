#!/usr/bin/env bash
# caller_lookup_check.sh - saved quiet-when-empty check for the caller-lookup-fetch routine (Dec 20 2026).
#
# Exit 0 and print NOTHING when there is no real /caller request waiting:
#   - "pending" is []                          -> nothing queued
#   - quiet hours (12-6 AM PT) object          -> no X reads allowed; queued requests wait until 6 AM PT
# Prints the pending JSON (same output as "python3 caller_lookup.py pending") and exits 0 when >=1 real
# request is queued, so the routine can run the listed x.search_posts_all queries and ingest.
# Exit 2 (with a short message on stderr) only if the pending check itself fails, so errors are not hidden.
# Read-only: never writes the queue, never calls X, never posts.
set -u
cd "${CALLER_LOOKUP_ROOT:-/workspace/telegram}" || { echo "caller_lookup_check: cannot cd caller_lookup root" >&2; exit 2; }
out=$(timeout 60 python3 caller_lookup.py pending 2>/tmp/caller_lookup_check.err); rc=$?
if [ $rc -ne 0 ]; then
  echo "caller_lookup_check: 'caller_lookup.py pending' failed rc=$rc: $(tail -c 400 /tmp/caller_lookup_check.err)" >&2
  exit 2
fi
printf '%s' "$out" | python3 -c '
import sys, json
raw = sys.stdin.read()
try:
    d = json.loads(raw)
except Exception as e:
    sys.stderr.write("caller_lookup_check: pending output is not JSON: %s\n" % e); sys.exit(2)
if isinstance(d, dict):            # quiet-hours notice
    sys.exit(0 if d.get("quiet_hours") else 2)
if isinstance(d, list):
    if not d:
        sys.exit(0)                # empty -> silent
    sys.stdout.write(raw if raw.endswith("\n") else raw + "\n"); sys.exit(10)
sys.stderr.write("caller_lookup_check: unexpected pending output type\n"); sys.exit(2)
'
prc=$?
case $prc in
  10) exit 0 ;;   # pending items printed
  0)  exit 0 ;;   # silent
  *)  exit 2 ;;
esac
