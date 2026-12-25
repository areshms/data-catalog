#!/usr/bin/env bash
# x402-drift-guard wrapper — ALWAYS exits 0; drift code only affects the log line
set -u
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR" || exit 1

DRIFT_CODE=0
TIMESTAMP=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

python3 "${DIR}/x402_drift_guard.py"
DRIFT_CODE=$?

echo "[$TIMESTAMP] drift-guard exit=$DRIFT_CODE"
exit 0