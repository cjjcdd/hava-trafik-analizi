#!/usr/bin/env bash
# Rows per hour (UTC) for the last 24 h of live-collector data.
cd "$(dirname "$0")/.."
for f in $(ls -1 data/raw/live/*.csv.gz 2>/dev/null | tail -2); do zcat "$f" | tail -n +2; done |
  awk -F, '{h=strftime("%Y-%m-%d %H:00", $1); c[h]++} END{for(k in c) print k, c[k]}' | sort | tail -24
pgrep -af opensky_collector || echo "collector NOT running"
tail -3 logs/collector.log 2>/dev/null
