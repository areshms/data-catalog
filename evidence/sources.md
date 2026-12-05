# Evidence: USAspending Awards Feed — Source Provenance

## Source
- Endpoint: `POST https://api.usaspending.gov/api/v2/search/spending_by_award/`
- Documentation: https://api.usaspending.gov/docs/endpoints
- Terms: Public data, no API key required, no usage restrictions
- Background: USAspending.gov is mandated by the Federal Funding Accountability and Transparency Act of 2006

## Connection Verified
- Date: 2026-12-05
- Method: `curl -X POST` with JSON payload
- Test payload: `award_type_codes: [A,B,C,D]`, `time_period: [{date_type: "date_signed", start_date: "2026-12-03", end_date: "2026-12-05"}]`, `naics_codes: {require: [238220,238290,238320,238330,238350,238910,238990]}`
- Result: HTTP 200, 33 real award rows returned
- Full response persisted to: `../data/raw/latest.json`

## NAICS Codes Used
```
238220 - Plumbing, Heating, and Air-Conditioning Contractors
238290 - Other Building Equipment Contractors
238320 - Painting and Wall Covering Contractors
238330 - Flooring Contractors
238350 - Finish Carpentry Contractors
238910 - Site Preparation Contractors
238990 - All Other Specialty Trade Contractors
```

## Award Type Codes
```
A - Definitive Contract
B - Purchase Order
C - Delivery Order
D - BPA Call
```

## Verified Sample Rows (top 5 by amount)
1. 36C24627C0004 | JETT'S SPECIALTY CONTRACTING, LLC | $11,599,935.00 | VA | 238220
2. 124PCA27F0013 | ETTM JV LLC | $366,281.90 | USDA | 238220
3. 6973GH27F00205 | DUPONT BUILDING, INC. | $282,842.23 | DOT/FAA | 238990
4. 36C26127P0090 | MESA ENERGY SYSTEMS, INC | $244,065.00 | VA | 238220
5. 6973GH27P00443 | KLP INC | $132,347.88 | DOT/FAA | 238990

---

# Evidence: Permit/CVI Signal Feed — Source Provenance

## Columbus Building Permits
- **Portal:** https://opendata.columbus.gov/datasets/columbus::building-permits-3
- **API:** `https://services1.arcgis.com/9yy6msODkIBzkUXU/arcgis/rest/services/Building_Permits/FeatureServer/0/query`
- **Access:** Tokenless ArcGIS REST (public)
- **License:** CC0 1.0 Universal
- **Content:** ~690k permits since 2010, updated nightly. Fields used: B1_ALT_ID, B1_PER_GROUP, B1_PER_TYPE, B1_PER_SUB_TYPE, B1_PER_CATEGORY, SITE_ADDRESS, B1_SITUS_ZIP, PERMIT_STATUS, APPLICANT_BUS_NAME, G3_VALUE_TTL, ISSUED_DT, LAST_STATUS_DT, ACA_URL

## Columbus Code Enforcement Cases
- **Portal:** https://opendata.columbus.gov/datasets/code-enforcement-cases
- **API:** `https://maps2.columbus.gov/arcgis/rest/services/Schemas/BuildingZoning/MapServer/23/query`
- **Access:** Tokenless ArcGIS REST (public)
- **License:** CC0 1.0 Universal
- **Content:** Code enforcement cases. Fields used: B1_ALT_ID, B1_PER_GROUP, B1_PER_TYPE, B1_PER_SUB_TYPE, B1_PER_CATEGORY, SITE_ADDRESS, B1_FILE_DD, B1_APPL_STATUS, INSP_1ST_DATE, INSP_1ST_RESULT, INSP_LAST_DATE, INSP_LAST_RESULT, ACA_URL

## Cleveland Building Permits
- **Portal:** https://data.clevelandohio.gov/datasets/c08ddeaf2d1e41679a03103ff4e9fe17_0
- **API:** `https://services3.arcgis.com/dty2kHktVXHrqO8i/arcgis/rest/services/Building_Permits/FeatureServer/0/query`
- **Access:** Tokenless ArcGIS REST (public)
- **License:** ODbL
- **Content:** Issued permits, updated monthly. Fields used: PERMIT_ID, PERMIT_TYPE, PERMIT_SUBTYPE, PERMIT_CATEGORY, PRIMARY_ADDRESS, JOB_VALUE, JOB_DESCRIPTION, ISSUE_DATE, PARCEL_NUMBER, WORK_DESCRIPTION

## Verification
- Date: 2026-12-05
- Method: Python `urllib`, tokenless GET with `?f=json`
- Result: Columbus permits ~2000 rows, Columbus enforcement ~2000 rows, Cleveland ~874 rows
- Full evidence: `data/raw/fetch_meta.json`

---

# Evidence: Recalls Feed — Source Provenance

## FDA Drug Enforcement
- **Endpoint:** `https://api.fda.gov/drug/enforcement.json`
- **Query:** `search=report_date:[YYYYMMDD TO YYYYMMDD]`, 45-day lookback
- **Verified:** 2026-12-05 via Python urllib → HTTP 200
- **Total available (45d):** ~110 records
- **Rate limit:** 240 req/min (unauth)
- **Auth:** None (tokenless)

## FDA Food Enforcement
- **Endpoint:** `https://api.fda.gov/food/enforcement.json`
- **Query:** Same date-range pattern
- **Verified:** 2026-12-05 → HTTP 200
- **Total available (45d):** ~56 records

## NHTSA Vehicle Recalls
- **Discovery:** `https://api.nhtsa.gov/products/vehicle/makes` and `/vehicle/models`
- **Data:** `https://api.nhtsa.gov/recalls/recallsByVehicle?make=X&model=Y&modelYear=Z`
- **Verified:** 2026-12-05 → HTTP 200, JSON with results (e.g. Honda Accord 2020 → 5 recalls)
- **Scope:** 31 top makes × 2 models × 4 years (2022-2025), ~248 API calls
- **Raw evidence persisted to:** `data/raw/latest_nhtsa.json.gz`

## Verification
- Pipeline ran 2026-12-05 EST producing records from all 3 sources
- Combined row count: verified during pipeline execution
- Dedup by `(source, recall_number)` enforced
- See also: `datasheet/RECALLS.md`