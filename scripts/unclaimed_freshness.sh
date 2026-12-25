#!/bin/bash
# Unclaimed rail weekly freshness: re-ingest Socrata datasets -> KV refresh -> drift check -> x402scan retry
set -e
cd ~/projects/data-catalog
python3 pipeline/unclaimed_funds.py 2>&1 | tail -4
NEW=$(md5 -q data/unclaimed/kv_payload.json)
CUR=$(~/projects/hms-data-catalog/worker/scripts/kv_hash_remote.txt 2>/dev/null || echo none)
if [ "$NEW" != "$CUR" ]; then
  export CLOUDFLARE_API_TOKEN=$(grep -m1 CLOUDFLARE_API_TOKEN ~/.hermes/.env | cut -d= -f2)
  cd ~/projects/hms-data-catalog/worker
  npx wrangler kv key put unclaimed_all --namespace-id=7fea9aedc5e94a78b77f37258ddf66e2 --remote --path ~/projects/data-catalog/data/unclaimed/kv_payload.json 2>&1 | tail -1
  md5 -q ~/projects/data-catalog/data/unclaimed/kv_payload.json > scripts/kv_hash_remote.txt
  echo "$(date -u +%F) KV refreshed" >> ~/projects/data-catalog/data/unclaimed/refresh.log
  node ~/projects/re-refinery/worker/scripts/x402scan_register_any.mjs https://hms-data-catalog.ares-hms.workers.dev 2>&1 | tail -1 || true
else
  echo "$(date -u +%F) no change" >> ~/projects/data-catalog/data/unclaimed/refresh.log
fi
