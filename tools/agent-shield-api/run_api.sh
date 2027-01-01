#!/usr/bin/env bash
# Start the Costco Cat Agent Shield API (read-only JSON, binds 127.0.0.1 by default).
#   ./run_api.sh                 foreground on 127.0.0.1:8795
#   ./run_api.sh --port 9000     other port
#   AGENT_SHIELD_HOST / AGENT_SHIELD_PORT / AGENT_SHIELD_RATE_LIMIT / AGENT_SHIELD_MAX_BODY override defaults.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
exec python3 -m shieldapi.server "$@"
