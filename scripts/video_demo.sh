#!/usr/bin/env bash
# Queries shown in the progress video.  scripts/video_demo.sh 5   (step 1-7; no argument: all)
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
exec psql -X -q -v step="${1:-0}" -f scripts/video_demo.sql
