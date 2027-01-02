#!/usr/bin/env bash
# Review pending Costco Cat bundles with Claude, one at a time (20 attempts/day).
# Usage: /workspace/claude_review/review_pending.sh [--dry-run] [bundle.txt ...]
set -euo pipefail
base=$(cd -- "$(dirname -- "$0")" && pwd -P)
exec python3 "$base/review_control.py" "$@"
