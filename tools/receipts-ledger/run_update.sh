#!/usr/bin/env bash
# Routine-friendly update: re-ingest saved Red Flags receipts and Telegram lead logs (idempotent), then fill due 1h/24h/7d outcomes.
# Usage: ./run_update.sh [MAX_MINTS]   (default 60; GeckoTerminal free tier ~30 calls/min, ~2 calls per mint)
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
MAX="${1:-60}"
exec 9>data/.update.lock
flock -n 9 || { echo "another ledger update is running"; exit 0; }
python3 cli.py ingest > data/last_ingest.json
python3 cli.py ingest-tg > data/last_tg_ingest.json
python3 cli.py score-due --max-mints "$MAX" > data/last_score.json
python3 cli.py stats
