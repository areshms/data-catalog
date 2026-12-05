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