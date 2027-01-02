#!/usr/bin/env bash
# Review one Costco Cat bundle, subject to the shared lock and daily cap.
# Usage: /workspace/claude_review/review_bundle.sh /path/to/bundle.txt
set -euo pipefail
if [[ $# -ne 1 ]]; then
  echo "Usage: $0 /path/to/bundle.txt" >&2
  exit 2
fi
base=$(cd -- "$(dirname -- "$0")" && pwd -P)
input=$1
if [[ $input != /* ]]; then
  input="$PWD/$input"
fi
exec python3 "$base/review_control.py" --single -- "$input"
