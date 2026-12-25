#!/usr/bin/env bash
# refresh_catalog.sh — run 4 data-catalog pipelines, then build+deploy _data.js
set -u
BASE="${HOME}/projects/data-catalog"
WORKER="${HOME}/projects/hms-data-catalog"
TIMESTAMP=$(date -u +"%Y%m%dT%H%M%SZ")
echo "[${TIMESTAMP}] refresh-catalog: START"

echo ""
echo "=== 1/4: permit_signals ==="
~/.hermes/scripts/runtm 600 python3 "${BASE}/pipeline/permit_signals.py"
RC1=$?
echo "  exit=${RC1}"

sleep 60

echo ""
echo "=== 2/4: edgar_filings ==="
~/.hermes/scripts/runtm 420 python3 "${BASE}/pipeline/edgar_filings.py"
RC2=$?
echo "  exit=${RC2}"

sleep 60

echo ""
echo "=== 3/4: usaspending_awards ==="
~/.hermes/scripts/runtm 420 python3 "${BASE}/pipeline/usaspending_awards.py"
RC3=$?
echo "  exit=${RC3}"

sleep 60

echo ""
echo "=== 4/4: recalls_feed (timeout 420s) ==="
~/.hermes/scripts/runtm 420 python3 "${BASE}/pipeline/recalls_feed.py"
RC4=$?
echo "  exit=${RC4}"

echo ""
echo "=== 5: build_data_js ==="
~/.hermes/scripts/runtm 600 python3 "${WORKER}/scripts/build_data_js.py"
GEN_RC=$?
echo "  exit=${GEN_RC}"

if [ "${GEN_RC}" -eq 0 ]; then
  echo ""
  echo "=== 6: wrangler deploy ==="
  cd "${WORKER}/worker"
  npx wrangler deploy 2>&1
  DEPLOY_RC=$?
  echo "  exit=${DEPLOY_RC}"

  if [ "${DEPLOY_RC}" -eq 0 ]; then
    echo ""
    echo "=== 7: coverage check ==="
    sleep 10
    curl -s https://hms-data-catalog.ares-hms.workers.dev/v1/coverage | python3 -m json.tool 2>&1 || echo "  coverage check failed (non-fatal)"
  else
    echo "  SKIP: coverage check (deploy failed, exit=${DEPLOY_RC})"
  fi
else
  echo "  SKIP: wrangler deploy + coverage check (build_data_js failed, exit=${GEN_RC})"
fi

echo ""
TIMESTAMP_END=$(date -u +"%Y%m%dT%H%M%SZ")
echo "[${TIMESTAMP_END}] refresh-catalog: DONE (codes: ${RC1} ${RC2} ${RC3} ${RC4} gen=${GEN_RC})"
exit 0