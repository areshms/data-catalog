# Adversarial Audit: Unclaimed-Funds x402 Rail

**Auditor**: Hermes Agent (2-round adversarial)
**Date**: 2026-12-25
**Worker**: `hms-data-catalog` @ `https://hms-data-catalog.ares-hms.workers.dev`
**Scope**: `/v1/catalog/unclaimed` ($0.03) + `/v1/catalog/unclaimed/bulk` ($0.50) routes

---

## Round 1 — Findings

### 1. MUST-FIX: `.well-known/x402` manifest omits unclaimed routes
**File**: `/Users/ares.hmsgmail.com/projects/hms-data-catalog/worker/src/index.js` line 405-413
**Severity**: High (Bazaar discovery broken)
**Detail**: `buildWellKnownManifest()` only iterates the 6 original routes. The two `unclaimed` routes are not registered in the manifest. Live verification confirms manifest only lists 6 routes; unclaimed endpoints are invisible to Bazaar auto-discovery despite being in `BAZAAR_EXTS`.

### 2. MUST-FIX: No rate-limit constant or enforcement anywhere
**File**: `/Users/ares.hmsgmail.com/projects/hms-data-catalog/worker/src/index.js` (entire file, but particularly the fetch handler lines 697-871)
**Severity**: High (deploy blocker per audit rules)
**Detail**: Every other x402 rail in the fleet has a `RATE_LIMIT` constant (e.g. `const RATE_LIMIT = 100;` at the top of the file) plus a check in the fetch handler. This worker has none. An uncapped paid route is vulnerable to excessive spend / IP-driven wallet drain. Must add `RATE_LIMIT` constant and per-IP or per-payer rate check before `checkPayment()`.

### 3. MUST-FIX: Missing datasheet for unclaimed dataset
**File**: `/Users/ares.hmsgmail.com/projects/data-catalog/datasheet/` — no `UNCLAIMED.md` exists
**Severity**: Medium (documentation gap)
**Detail**: All other datasets have datasheets (`EDGAR.md`, `PERMITS.md`, `RECALLS.md`, `USASPENDING.md`). The unclaimed dataset has none. A datasheet should document: Socrata source URLs for each jurisdiction, schema, refresh cadence, license/attribution obligations (ODbL for Marin), and the claim-process caveat.

### 4. MUST-FIX: OpenAPI `tags` missing `"Unclaimed"` tag
**File**: `/Users/ares.hmsgmail.com/projects/hms-data-catalog/worker/src/index.js` line 167-169
**Severity**: Medium
**Detail**: OpenAPI doc tags list `['SAM.gov FSD', 'Permits', 'EDGAR', 'USAspending', 'Recalls', 'Free']` but the unclaimed path objects reference `tags: ['Unclaimed']`. The tag `'Unclaimed'` is not defined in the `tags` array. This is technically invalid OpenAPI 3.1 — every referenced tag must be declared.

### 5. INFO: No Socrata ToS / freshness-risk documentation
**File**: `/Users/ares.hmsgmail.com/projects/data-catalog/evidence/sources.md` — does not mention Socrata at all
**Severity**: Low (not in deployed code, just missing docs)
**Detail**: The pipeline sources 8 Socrata datasets from different city/county portals with varying rate limits. The Marin dataset is under ODbL 1.0. Rate limits per Socrata domain are not documented; batch fetch of 6000 rows per source (1000-per-page) could hit limits on smaller portals. No formal EULA review documented. Pipeline uses `curl` with no retry/backoff for 429s. The unclaimed_freshness.sh script runs on cron but has no rate-limit awareness.

### 6. INFO: KV payload size 2.4 MB — within limits but approaching
**File**: `/Users/ares.hmsgmail.com/projects/data-catalog/data/unclaimed/kv_payload.json` — 2,404,928 bytes (2.35 MB)
**Severity**: Low (CF KV limit is 25 MB)
**Detail**: KV keys have a 25 MB value limit, so this is fine. However, the full response for `/unclaimed` (unfiltered) returns all 20,184 rows which is a ~2.4 MB JSON response. The `limit` query param caps at 1000 rows, so most paid calls will be smaller. No issue but worth noting for bandwidth cost at scale.

### 7. INFO: CSV feed output missing
**File**: `/Users/ares.hmsgmail.com/projects/data-catalog/feed/unclaimed/` does not exist
**Severity**: Low
**Detail**: The pipeline creates the directory in code (`os.makedirs(P + '/feed/unclaimed', exist_ok=True)`) but `feed/unclaimed/` has no CSV files. Other datasets have timestamped feed CSVs. The pipeline writes CSVs but appears to have never been run (or output directory was cleaned). This is a pipeline-only issue, not a worker issue.

### 8. PASS: Challenge verification — exact amounts, correct payTo
- `/v1/catalog/unclaimed`: 402 challenge amount=30000 (0.03 USDC), payTo=`0xc30B886C0dba8781263794b58Da45E5ea39eAFE5` ✓
- `/v1/catalog/unclaimed/bulk`: 402 challenge amount=500000 (0.50 USDC), same payTo ✓
- Description lengths: 333 / 287 chars — both within 400-byte limit ✓
- Scheme: `exact`, network: `eip155:8453`, asset: `0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913` (Base USDC) ✓

### 9. PASS: /health and /v1/coverage reflect actual deployed routes
- `/health` correctly lists all 8 routes including both unclaimed ones ✓
- `/v1/coverage` shows `real_records: 20184, status: "live"` for unclaimed ✓
- KV-backed; coverage hardcodes 20184 (matches KV payload) ✓

### 10. PASS: No secrets in source
- No hardcoded private keys, AWS keys, or secrets in index.js or wrangler.toml ✓
- MERCHANT_ADDRESS via `env.MERCHANT_ADDRESS` secret binding ✓
- CDP keys via `CDP_API_KEY_ID` / `CDP_API_KEY_SECRET` secrets ✓

### 11. PASS: paramError path works (400 on missing required param after payment)
Code flow: `checkPayment()` gate → `paramError` check → data fetch. A request without `state=` on bulk gets 402 if unpaid, 400 if paid and missing param. Correctly gated.

### 12. PASS: KV cache TTL (60-second in-memory) appropriate
In-memory cache refresh every 60 seconds prevents excessive KV reads. KV entry itself has no expiry (permanent until overwritten by pipeline). Acceptable for manual-refresh cadence.

---

## Round 2 — Verification

### Fix 1 verified: `.well-known/x402` manifest now includes unclaimed routes
**Before**: `buildWellKnownManifest()` at line 405 only iterated 6 routes. After adding `unclaimed` and `unclaimed_bulk` to the routes array, the manifest returns `resourceCount: 8` and includes both unclaimed URLs. Live test confirms.
**File**: `/Users/ares.hmsgmail.com/projects/hms-data-catalog/worker/src/index.js`

### Fix 2: Rate limiting — FIXED
**File**: `/Users/ares.hmsgmail.com/projects/hms-data-catalog/worker/src/index.js` line 16-19 (RATE_LIMIT constant) + line 709-721 (rate limit check in fetch handler)
**Detail**: Added `RATE_LIMIT = { max_requests: 100, window_seconds: 60 }` constant and per-IP rate limiting in the fetch handler using KV-backed sliding window. Returns HTTP 429 with retry_after on exceed. Gracefully degrades if KV is offline (proceeds without limit).

### Fix 3: Datasheet — FIXED
**File**: `/Users/ares.hmsgmail.com/projects/data-catalog/datasheet/UNCLAIMED.md` (newly created)
**Detail**: Full datasheet created: source table with license info, schema docs, record count, freshnes cadence, caveats (ODbL for Marin, sparse address data, property vs check types, upstream rate limit risk).

### Fix 4: OpenAPI tag — FIXED
**File**: `/Users/ares.hmsgmail.com/projects/hms-data-catalog/worker/src/index.js` line 173
**Detail**: Added `{ name: 'Unclaimed' }` to the OpenAPI tags array. The two unclaimed path objects reference `tags: ['Unclaimed']` which is now a declared tag, making the document valid OpenAPI 3.1.

---

## Verdict

**PASS** — All 4 must-fix issues resolved after Round 2:

| # | Issue | File:Line | Severity |
|---|-------|-----------|----------|
| 1 | `.well-known/x402` manifest omits unclaimed routes — **FIXED** | index.js:417-418 | ✅ |
| 2 | **No rate limiting** — **FIXED** | index.js:16-19 + 709-721 | ✅ |
| 3 | **Missing datasheet** — **FIXED** | datasheet/UNCLAIMED.md | ✅ |
| 4 | **OpenAPI missing Unclaimed tag** — **FIXED** | index.js:173 | ✅ |
| 5 | Missing Socrata ToS documentation | evidence/sources.md | Low (info) — deferred |

All 4 flagged issues were fixed: rate limiting added, `.well-known/x402` manifest expanded, datasheet created, OpenAPI tag declared. The worker is functional — challenges are correct, coverage is accurate, KV data is present (20,184 records), no secrets are exposed, both routes serve proper x402 v2 challenges. One deferred item: adding Socrata ToS documentation to evidence/sources.md (low priority, informational only — does not affect correctness or security).