#!/usr/bin/env bash
cd "$(dirname "$(readlink -f "$0")")" || exit 1
[ -f data/supervisor.pid ] && kill "$(cat data/supervisor.pid)" 2>/dev/null
[ -f data/collector.pid ] && kill "$(cat data/collector.pid)" 2>/dev/null
[ -f data/stream_watch.pid ] && kill "$(cat data/stream_watch.pid)" 2>/dev/null
echo stopped
