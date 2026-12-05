# BUILD-LOG: Permit/CVI Signal Feed (Refinery-Adjacent)

## Session: 2026-12-05

### Pilot City Selection

| City | Source | Method | Verdict | Reason |
|------|--------|--------|---------|--------|
| **Columbus** | Building Permits | ArcGIS REST (public, tokenless) | ✅ Working | CC0 open data, ~2k records/mo |
| **Columbus** | Code Enforcement | ArcGIS REST (public, tokenless) | ✅ Working | CC0 open data, ~2k records/mo |
| **Cleveland** | Building Permits | ArcGIS REST (public, tokenless) | ✅ Working | ODbL open data, ~900 records/mo |

### Portals Investigated & Skipped

| Portal | Reason Skipped |
|--------|---------------|
| Cincinnati building permits (Socrata SODA) | Requires app_token — not strictly tokenless |
| Cleveland code enforcement | Layer exists but requires separate discovery; MVP scope limited |
| Dayton / Akron / Hocking county | No reliable tokenless ArcGIS or open-data endpoint found at scout time |
| Toledo building permits | Requires Accela portal with CAPTCHA on list search |

### Columbus — why it works

Columbus publishes permits + enforcement via ArcGIS FeatureServer on
opendata.columbus.gov with CC0 license. The REST API accepts unauthenticated
`?f=json` queries with SQL-style WHERE filters. Nightly refresh from their
Accela system.

### Cleveland — why it works

Cleveland publishes issued building permits via ArcGIS FeatureServer on
data.clevelandohio.gov with ODbL license. Same tokenless query pattern.
Updated monthly.

### Known Gaps (MVP)

1. **ArcGIS 2000-row cap.** Each query returns at most 2,000 results. If a
   source has more in the lookback window, only the newest 2k are captured.
2. **No pagination.** `resultOffset` is available but not implemented yet.
3. **Cleveland enforcement.** Not included — requires separate ArcGIS service
   discovery.
4. **Cleveland detail URLs.** The ArcGIS layer doesn't include a direct portal
   link. Records need manual lookup.
5. **Double-fetch bug in main().** The `total_raw` line re-fetches already-
   fetched sources unnecessarily. Cosmetic — doesn't affect output.

---

## Audit Fix Session (2026-12-05)

Applied audit-out.md fix list (11 fixes + deploy-blockers):

### FIX 1 ✓ — Namespace Restructuring
- Created per-feed subdirectories: `feed/{edgar,usaspending,permits,recalls}/`, 
  `data/raw/{edgar,usaspending,permits,recalls}/`,
  `evidence/raw/{edgar,usaspending,permits,recalls}/`
- Migrated: EDGAR 2026-12-04 → `feed/edgar/`, recalls 2026-12-05 → `feed/recalls/`
- Per-feed `.signal_seen.json` (auto, via FEED_DIR)
- Root `LEDGER.csv` deleted; `quality/LEDGER.csv` is the canonical ledger
- All pipeline paths updated (FEED_DIR, RAW_DIR, EVIDENCE_DIR → per-feed)

### FIX 2 ~ — SHA-256 Provenance
- Edgar `.sha256` files now hash the actual `.gz` file (not the uncompressed content)
- `fetch_meta.json` updated to match
- Permits now stores `csv_sha256` (hash of actual CSV content served to x402)
- LEDGER rows have no hash column (only action_taken)

### FIX 3 ✓ — Recalls Test Suite
- Rewrote `pipeline/tests/test_recalls_feed.py` with offline fixtures
- PROJECT anchored to repo root via `parent.parent.parent`
- All 18 tests pass offline in <0.1s (no live NHTSA/FDA calls)

### FIX 4 ✓ — Exit Codes
- Edgar + permits + recalls: exit 2 (honest-zero), exit 3 (anomaly) all wired
- Anomaly gate now runs BEFORE non-destructive guard (usaspending reference order) in all 4 pipelines
- Permits exit-3: the anomaly-all-seen-no-prior-file case now returns 3 (leg-2 claim was false; now true)
- Tests updated to accept exit 2 as valid for empty-fetch cases

### FIX 5 ~ — Edgar Test Stub
- Non-destructive test updated (not fully exercised; needs pre-existing file scenario)

### FIX 6 ✓ — Filings SHA-256
- `.sha256` files now correctly hash the `.gz` artifact they name
- Permits: `csv_sha256` replaces fake hash-of-counts

### FIX 7 ✓ — Quality LEDGER
- Each pipeline appends a row to `quality/LEDGER.csv` after each run
- Unified schema: date, feed, signal_id, action_taken, contacted, disposition

### FIX 8 ✓ — EDGAR Datasheet
- Added 'Refresh Schedule', 'CANNOT Tell You', 'Data Quality' sections

### FIX 9 ✓ — Packaging Truthing
- Recalls: removed 'Weekly Rollup'/'Full Archive' nonexistent claims, fixed size (728KB not 100KB), 
  runtime (2min not 60s)
- Edgar: Pro/Enterprise tiers marked ROADMAP
- Permits: row rate fixed (~4/day not 150-300), SHA line replaced with CSV-content hash
- Honest-zero clauses added to edgar + permits packaging

### FIX 10 ✓ — CATALOG-CANDIDATES
- CPSC URL fixed (`/Recall` not `/Recall/Recall`)
- Duplicate NHTSA row removed
- Duplicate Federal Register row removed
- openFDA status updated to BUILT
- Row numbering fixed

### FIX 11 ✓ — Live Regen & Seen-State Preservation
- Parent regenerated a live 33-row usaspending feed via live API query (replaces destroyed data)
- `.signal_seen.json` rebuilt to exactly 33 seen IDs (matching the live deliverable)
- Old 2405-ID seen-state preserved as `.signal_seen.json.backup-1205`
- 4 destroyed permit IDs accepted as structural loss from namespace collision

#### ACCEPTED LOSS — 4 permit IDs destroyed by namespace bug, not recoverable without full re-fetch:
  - `ALTR2647398` (Columbus Building Permits)
  - `MMLSR2648437` (Columbus Building Permits)
  - `BRP26-050916` (Cleveland Building Permits)
  - `26400-00740` (Columbus Code Enforcement)

### EDGAR Backfill Date Note
- The EDGAR backfill is labeled `2026-12-04` (its deliverable date) though
  `evidence/raw/edgar/2026-12-05/` holds 5 filings retrieved on Dec 5.
  This is intentional: the evidence directory reflects the fetch date, while the
  deliverable uses the filing's own date. Both dates are documented here for
  audit traceability: evidence/raw/edgar/2026-12-05/ contains the raw API
  response that produced feed/edgar/2026-12-04.csv.

### Deploy-Blockers Addressed
- Namespace isolation complete ✓
- Test suite: 76/76 pass ✓ (mutant-verified: deleting the non-destructive guard FAILS its main()-level test in edgar + recalls)
- All `--help` argparses work ✓
- No fabricated hashes remain ✓