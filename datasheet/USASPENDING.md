# USAspending Awards Feed — Data Sheet

## Product
**Name:** USAspending Awards Feed — Construction & Trades Award Slice
**Tagline:** Every federal contract award in your construction/trades NAICS, the day it's signed.

## Sources
- **Primary:** [USAspending.gov POST API](https://api.usaspending.gov/api/v2/search/spending_by_award/) — spending_by_award search
  - Public, tokenless, no API key required
  - Backend: USAspending.gov's award database, fed by the federal government's Financial Assistance Broker (FABS) and Procurement Data System (FPDS)
  - Schema: 14+ fields per award (Award ID/PIID, Recipient Name, Award Amount, Awarding Agency, NAICS, PSC, Description, Period of Performance, Place of Performance, etc.)
- **Filtered-by:** NAICS codes covering specialty trades contracting (238220 Plumbing/HVAC, 238290 Building Equipment, 238320 Painting, 238330 Flooring, 238350 Finish Carpentry, 238910 Site Prep/Excavation, 238990 Specialty Trades)
- **Date scope**: `date_signed` — only awards actually signed/obligated in the window (not modifications to old contracts)
- **Terms:** Public government data. No usage restrictions. USAspending.gov was mandated by the Federal Funding Accountability and Transparency Act of 2006.

## Refresh Schedule
- **Frequency:** On-demand (ready for cron). Run daily after ~08:00 ET for coverage of prior day's signed awards.
- **Expected availability:** FPGS data is typically available 24-48 hours after signature by the contracting officer; some same-day awards appear, most appear within 2 business days.
- **Historical depth:** 7-day lookback window. No historical archive stored beyond the daily digests (the API supports queries back to 2007-10-01 via download endpoints).
- **Lookback window:** Configurable at the top of the pipeline script (default: 7 days to catch weekend/holiday gaps).

## Schema (Per Row)

| Field | Type | Description |
|---|---|---|
| award_id | string | Award ID / PIID — the procurement identifier |
| recipient | string | Recipient/Contractor name |
| agency | string | Awarding agency (top-level) |
| sub_agency | string | Awarding sub-agency |
| naics | string (6-digit) | NAICS code assigned to the award |
| psc | string | Product Service Code |
| amount | string | Formatted dollar amount (e.g. "$1,234,567.00") |
| amount_raw | number | Raw dollar amount for sorting/analysis |
| start_date | date (YYYY-MM-DD) or N/A | Period of performance start date |
| end_date | date (YYYY-MM-DD) or N/A | Period of performance end date |
| place | string | Place of Performance (City, State) |
| description | string | Award description |
| award_type | string | Definitive Contract, Delivery Order, Purchase Order, etc. |
| link | string | USAspending award detail page |
| why_this_matters | string | One-line interpretation for trades contractors |

## Known Gaps & Limitations
1. **No place-of-performance geo filter** — Many records have null place of performance fields. Can't reliably filter to Ohio only from this endpoint alone.
2. **No set-aside info** — The endpoint doesn't return set-aside details (8(a), SDVOSB, HUBZone, WOSB). That data lives in a different endpoint.
3. **Data lag** — Signed awards may take 24-72 hours to appear in the API. The pipeline uses a 7-day lookback to catch late arrivals but newer records may be incomplete.
4. **No subcontract data** — This is prime award data only. Subcontracts are not tracked in USAspending.
5. **Null start/end dates** — Period of Performance dates are often null in the search results. Full data requires hitting the award detail endpoint.
6. **NAICS coverage** — Only the 238xxx specialty trades subset is included. Broader construction NAICS (236xxx, 237xxx) are excluded by design.
7. **Single page only** — Pipeline caps at 100 results (one page). If there are more, they are not collected. The API supports pagination via `page_metadata.last_record`.

## What This Data CANNOT Tell You
- Whether your company qualifies under the solicitation's small business size standard
- Whether there were competing bids or the award was sole-source
- What the actual margin/profitability of the work is
- Whether the recipient is prime, joint venture, or subcontractor
- Period of performance details when the dates are null in search results
- Modifications, options exercised, or termination details after the initial award
- Who the contracting officer is or their contact information
- Whether the work is already complete or ongoing

## Data Quality Checks Applied
- [x] Award ID uniqueness enforced (dedup key)
- [x] API response validated (JSON parse, non-empty)
- [x] NAICS code match against known trades/construction codes
- [x] `date_signed` filter ensures only new obligations, not modifications
- [x] Non-destructive rerun guard (existing non-empty feed files preserved)
- [x] Raw fetch evidence persisted (full JSON + metadata)
- [ ] Manual spot-check: occasional full-text review against live USAspending.gov pages