# Permit/CVI Signal Feed — AIF Datasheet

## Sources

| Source | Base URL | Type | Access | Records Fetched (30d) |
|--------|----------|------|--------|-----------------------|
| Columbus Building Permits | `services1.arcgis.com/…/Building_Permits/FeatureServer/0` | ArcGIS REST (tokenless) | Public, no auth | ~2000 |
| Columbus Code Enforcement | `maps2.columbus.gov/…/MapServer/23` | ArcGIS REST (tokenless) | Public, no auth | ~2000 |
| Cleveland Building Permits | `services3.arcgis.com/…/Building_Permits/FeatureServer/0` | ArcGIS REST (tokenless) | Public, no auth | ~874 |

All layers are open-data / public-records portals published by city governments.
No API keys, no rate limiting observed at 2k-result fetches.

- Columbus Permits: https://opendata.columbus.gov/datasets/columbus::building-permits-3
- Columbus Enforcement: https://opendata.columbus.gov/datasets/code-enforcement-cases
- Cleveland Permits: https://data.clevelandohio.gov/datasets/c08ddeaf2d1e41679a03103ff4e9fe17_0

## Refresh Schedule

**Daily.** Pipeline is idempotent: `.signal_seen.json` tracks already-processed
record IDs so re-runs produce only truly new rows. ArcGIS layers are updated
nightly by the city agencies.

Maximum practical fetch: 2,000 records per source per day (ArcGIS `maxRecordCount`
limit). For full historical crawl, paginate with `resultOffset`.

## Schema

| Field | Type | Description |
|-------|------|-------------|
| `record_id` | string | Unique record identifier (e.g. ALTR2647398, BRP26-050916) |
| `city` | string | City name (Columbus, Cleveland) |
| `source_type` | string | `building_permit` or `code_enforcement` |
| `record_type` | string | Human-readable permit/case type (e.g. "1,2,3 Family MEP Mechanical") |
| `record_category` | string | Category (Alteration, Mechanical, Plumbing, New, General, etc.) |
| `address` | string | Street address |
| `zip_code` | string | 5-digit ZIP (empty for Columbus enforcement) |
| `status` | string | Current status (e.g. "Permit Issued", "Active", "Issued") |
| `filed_date` | date | Date filed/issued (YYYY-MM-DD) |
| `last_update` | date | Last status change / inspection date |
| `trades_summary` | string | Contractor/business name if available |
| `why_this_matters` | string | One-line agent context: type + address + status + value |
| `detail_url` | string | Link to full record on Citizen Access portal |
| `source_url` | string | Link to source open-data page |

## Known Gaps

1. **Limit-bound.** Each ArcGIS query returns at most 2,000 records. If a source
   has >2k records in the lookback period, only the most recent 2k are captured.
   Pagination (`resultOffset`) is not yet implemented in this MVP.
2. **Cleveland code enforcement.** Not yet added — Cleveland's code enforcement
   layer requires a different ArcGIS service discovery. MVP covers only
   Cleveland building permits.
3. **Permit valuations.** Columbus enforcement cases don't carry valuation data.
   Cleveland permit records carry `JOB_VALUE` directly.
4. **No historical backfill.** Only records from the lookback window (30 days)
   are fetched. Historical crawl requires paginated multi-day iteration.
5. **Columbus enforcement ZIP field.** The code enforcement layer does not
   include a ZIP code field; only street address.
6. **Cleveland detail URLs.** Cleveland's ArcGIS layer doesn't include a direct
   portal link field. Details would need to be looked up on
   `https://ca.cuyahogacounty.us/` separately.
7. **EST date convention.** Feed filenames use EST date; during late-night UTC
   runs (before 7pm ET) the date may lag UTC by one day. This is documented.

## CANNOT Tell You

- Which contractor won the bid (only the applicant/filer is listed).
- Whether a permit was actually *completed* vs just issued (status may be stale).
- Full inspection reports — only first/last inspection results.
- Permit documents/plans uploaded to Accela (not exposed via ArcGIS).
- Property owner names (not in these public feature layers).

## Data Quality

- **Completeness:** Columbus permits ~690k records since 2010; our 30d slice
  captures active volume. Cleveland permits catalog updated monthly.
- **Accuracy:** Source of truth is the city's Accela/permitting system; records
  are as accurate as what cities publish.
- **Timeliness:** Columbus layers updated nightly; Cleveland appears monthly.
- **Consistency:** Fields vary between sources — careful mapping done in
  format functions per source.