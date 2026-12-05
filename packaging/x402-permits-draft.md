# x402 Data Product: Permit/CVI Signal Feed

## Product Name
**OH Permit & Code-Violation Signals** — daily fresh permit and code-enforcement
records for Ohio metro areas (Columbus + Cleveland pilot).

## Pricing

| Plan | Price | Details |
|------|-------|---------|
| Day pass | **$0.05** | Raw CSV of today's new signals (typical daily volume observed: 4-2400 rows depending on city coverage) |
|| Weekly custom slice (ROADMAP) | **$0.15** | Custom query: any city, ZIP, permit type, time range, or keyword — not yet built; pipeline is fixed-3-sources |

## What You Get

A daily markdown digest + CSV of building permits and code-enforcement cases
for Ohio metro areas. Each record is a *signal* — a row with address, permit
type, status, valuation, contractor, and a one-line "why this matters" for
agents.

## Coverage

| City | Source Type | Est. Monthly Volume |
|------|-------------|---------------------|
| Columbus | Building Permits | ~2,500 |
| Columbus | Code Enforcement | ~2,000 |
| Cleveland | Building Permits | ~900 |
| **Total** | | **~5,400** |

## Use Cases

- **RE agents:** Spot building activity in target neighborhoods.
- **Skip-tracers:** New permit = signal the owner is investing in the property.
- **Contractor lead gen:** See which contractors are active; find end-buyers.
- **Policy analysts:** Track housing code enforcement patterns.

## Limitations

- 2,000-record cap per source per query (ArcGIS limit).
- Cleveland code enforcement not yet included (MVP).
- EST-date filenames; UTC runs may cause date shift in late evening.

## Delivery

- Feed files: `feed/permits/YYYY-MM-DD.csv` + `feed/permits/YYYY-MM-DD.md`
- Raw fetch evidence: `data/raw/permits/fetch_meta.json` with CSV-content SHA-256

## Honest-Zero Rule
If no new permit or code-enforcement signals are found on a given day, the pipeline exits code 2 (honest-zero) BEFORE writing any deliverable. x402 will serve a free 200 with zero data rows rather than charging for an empty payload. Record counts are verifiable from the daily digest.

Data sourced from City of Columbus (CC0) and City of Cleveland (ODbL) open data portals.