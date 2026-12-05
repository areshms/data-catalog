# Recalls Feed — Data Sheet

## Product
**Name:** Recalls Feed — Combined FDA + NHTSA Recall Digest
**Tagline:** One daily feed of every product recall that matters — drugs, food, and vehicles.

## Sources

### openFDA Drug Enforcement
- **Endpoint:** `https://api.fda.gov/drug/enforcement.json`
- **Documentation:** https://open.fda.gov/apis/drug/enforcement/
- **Auth:** Tokenless — no API key required (240 req/min per IP without key, 120,000/day with free key)
- **Frequency:** Updated weekly (FDA Enforcement Report)
- **Coverage:** ~18,200 records, from 2004 to present
- **Schema:** recall_number, recalling_firm, product_description, reason_for_recall, classification (Class I/II/III), status, report_date, recall_initiation_date, distribution_pattern, quantity, code_info, voluntary_mandated

### openFDA Food Enforcement
- **Endpoint:** `https://api.fda.gov/food/enforcement.json`
- **Documentation:** https://open.fda.gov/apis/food/enforcement/
- **Auth:** Tokenless
- **Frequency:** Updated weekly
- **Coverage:** ~29,650 records, from 2004 to present
- **Schema:** Same as drug (recall_number prefixed with prefix for food)

### NHTSA Vehicle Recalls
- **Endpoint:** `https://api.nhtsa.gov/recalls/recallsByVehicle` (by make/model/year)
- **Documentation:** https://www.nhtsa.gov/nhtsa-datasets-and-apis
- **Also:** `https://api.nhtsa.gov/products/vehicle/makes` (list makes with recalls), `https://api.nhtsa.gov/products/vehicle/models` (list models for a make/year)
- **Auth:** Tokenless
- **Frequency:** Updated continuously (manufacturers file within 5 business days of defect determination)
- **Scope:** 2022-2025 model years, top 31 makes, 2 models each

### Rate Limits
- **openFDA (no key):** 240 requests per minute per IP, 1,000 requests per day
- **openFDA (free key):** 240 requests per minute, 120,000 requests per day
- **NHTSA:** No documented rate limit; tested at ~3 calls/sec without issues
- This pipeline uses a 0.35s pause between NHTSA calls and 0.15s between openFDA page fetches

### Terms
- **openFDA:** Public government data under U.S. law; no license restrictions for use/reuse. Source: https://open.fda.gov/license/
- **NHTSA:** Public government data; per NHTSA's terms of use at https://www.nhtsa.gov/website-policies
- Both require attribution; no redistribution restrictions

## Refresh Schedule
- **Frequency:** Manual-only (no cron scheduled). Run on demand.
- **Pipeline duration:** ~2 minutes (FDA paging + NHTSA make/model iteration; ~248 NHTSA calls at 0.35s each)
- **Expected coverage best after:** openFDA weekly report typically published Wed/Thu; NHTSA data is real-time
- **Lookback:** openFDA uses 45-day window on `report_date` field (FDA's weekly processing date, lags 2-5 weeks). NHTSA covers all recalls for sampled years/makes — not date-filtered.
- **Historical depth:** Pipeline retains seen-state dedup; no full historical archive

## Schema (Per Row)

| Field | Type | Description |
|---|---|---|
| source | string | `drug`, `food`, or `nhtsa` |
| recall_number | string | FDA recall number (e.g. `D-0145-2027`) or NHTSA campaign number (e.g. `23V782000`) |
| class_type | string | FDA classification (Class I/II/III) or NHTSA component (e.g. `SEAT BELTS:FRONT`) |
| product_description | string | FDA product description or NHTSA make/model/year summary |
| brand_company | string | Recalling firm (FDA) or vehicle manufacturer (NHTSA) |
| recall_date | date | Recall initiation date (FDA) or report received date (NHTSA) |
| report_date | date | FDA weekly report date or NHTSA report received date |
| status | string | Ongoing / Terminated / Completed |
| link | string | Deep link to the recall record or NHTSA campaign page |
| why_it_matters | string | Buyer-facing note: severity + reason summary |

## Known Gaps & Limitations
1. **FDA report_date lag** — The `report_date` field reflects the FDA's weekly Enforcement Report publication, not when the recall was initiated. Recent recalls may take 2-5 weeks to appear. The 45-day lookback mitigates this but doesn't eliminate it.
2. **FDA 404 on empty search** — openFDA returns HTTP 404 when a date range search matches zero records (not 200 with empty list). The pipeline handles this as "no results."
3. **NHTSA coverage** — Only top 31 makes × 2 models × 4 model years (2022-2025). This does NOT cover all vehicles on the road, only the most popular recent ones. Missing: older models, niche manufacturers, heavy trucks, motorcycles, RVs, child seats, tires, and equipment.
4. **NHTSA no date filter** — The NHTSA API doesn't support date-range filtering; all recalls for the selected make/model/year are returned. New-seen detection relies on the dedup set.
5. **NHTSA ReportReceivedDate** — Format is DD/MM/YYYY (British format). Normalized to YYYY-MM-DD.
6. **No NHTSA bulk endpoint** — No `/recallsByAll` or flat-file endpoint exists. Iteration is required.
7. **Dedup key domain** — FDA recall numbers are unique within each category (drug/food) but could theoretically collide across categories. The dedup key is `{source}::{recall_number}`.
8. **No child seat / tire / equipment recalls from NHTSA** — Only vehicle recalls are covered.
9. **No product image enrichment** — Recalls are text-only; no images, packaging photos, or diagrams.

## What This Data CANNOT Tell You
- Whether a recalled product is in your specific batch/lot/unit (check lot numbers against the full recall notice)
- Whether a vehicle recall has been repaired on a specific VIN (use NHTSA's VIN lookup)
- The geographic distribution of a recall (FDA data includes distribution_pattern text but it's unstructured)
- Whether a recall is likely to expand (Class II → Class I)
- The financial impact of a recall on the company
- Alternative products that are not recalled
- Store-level inventory status of recalled products
- Whether an FDA recall was triggered by inspection, consumer complaint, or manufacturer discovery

## Data Quality Checks Applied
- [x] Dedup by `(source, recall_number)` enforced
- [x] openFDA JSON parsed and validated
- [x] NHTSA pagination (by make/model/year iteration)
- [x] 404-from-FDA treated as "no results" (not failure)
- [x] Non-destructive rerun guard
- [x] `ReportReceivedDate` DD/MM/YYYY normalization checked
- [ ] Manual spot-check of sample rows against source pages (planned)
- [ ] Cross-source dedup (same product recalled by FDA and NHTSA? unlikely but possible)