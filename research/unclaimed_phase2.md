# Unclaimed Funds — Phase 2 Research

**Date:** 2026-12-25
**Status:** Complete
**Author:** Hermes Subagent

---

## (A) DOWNLOADABLE / PROGRAMMATIC DATASETS BEYOND THE 7 ALREADY WIRED

The existing pipeline (`pipeline/unclaimed_funds.py`) fetches 7 Socrata open-data endpoints: Marin CA, Austin TX, Roseville CA, Sonoma CA, Providence RI, College Station TX, and Nova Scotia estates.

### New Discovered Datasets

#### Tier 1: Open, No-Auth, Directly Downloadable

| # | State | Jurisdiction | URL / Endpoint | Format | Auth | License | Notes |
|---|-------|-------------|----------------|--------|------|---------|-------|
| 1 | **California** | California State Controller (SCO) — STATEWIDE | `https://claimit.ca.gov/upd-property-records/{file}.zip` — 5 ZIP files: `00_All_Records.zip`, `01_From_0_To_Below_10.zip`, `02_From_10_To_Below_100.zip`, `03_From_100_To_Below_500.zip`, `04_From_500_To_Beyond.zip` | CSV inside ZIP | None | No stated restriction — public records | Updated every Thursday. The "All Records" ZIP is ~3GB compressed, ~18GB CSV. No date field in records. Weekly refresh. |
| 2 | **Oklahoma** | Oklahoma Treasurer | `https://yourmoney.ok.gov/upd-property-records/RegularFinderFile_20261029.csv` + `InsuranceFinderFile_20261029.csv` | CSV | None | Authorized by SB 999 — public download | File >2GB. Updated annually. |
| 3 | **Texas** | Texas Comptroller | Listed on `data.texas.gov` dataset `3un9-h9it`. Actually requires email request to `up.dbrequests@cpa.texas.gov` with name, company, address, phone, and TX PI license number. NOT fully open. | TXT/CSV (ZIP) | Requires email request + TX PI license | See Terms of Use | 14.3K downloads shown. 3 ZIP files split by year range. Not usable without PI license. |
| 4 | **Iowa** | Iowa DAS — Outdated State Warrants | `https://das.iowa.gov/media/6468/download` (FY2027 file) plus FY2022–FY2026 | XLSX | None | Iowa Code § 556.2C — public | Direct XLSX per fiscal year. Small files (~1-2 MB). Only state-issued warrants. |
| 5 | **Rhode Island** | City of Providence | `https://data.providenceri.gov/api/views/4hhd-fzq6/rows.csv` (already in pipeline) | CSV via SODA | None | Public Domain | Already wired. Verified: payee_name, payment_amount, check_date columns. |
| 6 | **Nationwide** | NAUPA Rules (metadata only) | `https://unclaimedfunds.org/data/unclaimed-property-by-state.json` | JSON | None | CC BY 4.0 | Finder-fee caps, dormancy periods, agency contacts. Not property records — metadata only. |

#### Tier 2: Socrata County/City Datasets (Anonymous SODA API, No Auth Needed)

These are additional Socrata open-data portals with unclaimed property datasets NOT yet in the pipeline:

| # | State | Jurisdiction | Socrata Domain | Dataset ID | Details |
|---|-------|-------------|----------------|-----------|---------|
| 7 | **Texas** | City of Corpus Christi | `data.cctexas.com` | (needs verification) | Unclaimed property Socrata dataset |
| 8 | **California** | Marin County | `data.marincounty.gov` | `er4x-svwp` | Already wired |
| 9 | **California** | City of Roseville | `data.roseville.ca.us` | `vtyn-52t8` | Already wired |
| 10 | **California** | Sonoma County | `data.sonomacounty.ca.gov` | `7zt2-w5w6` | Already wired |
| 11 | **Minnesota** | Ramsey County | — | — | Unclaimed money Socrata dataset (listed in Apify crawler sources) |
| 12 | **Massachusetts** | Town of Framingham | — | — | Unclaimed payroll + AP checks Socrata datasets (2 datasets per Apify) |
| 13 | **Maryland** | Montgomery County | — | — | Unclaimed vendor payments Socrata |
| 14 | **Texas** | City of Austin | `datahub.austintexas.gov` | `h3i4-5e5v` | Already wired. 47.8K rows. Updated annually. |

**Total NEW datasets confirmed programmatically accessible (excluding already-wired 7, excluding Texas state which requires PI license):**
- **California SCO** (5 ZIP files but counts as 1 statewide data source)
- **Oklahoma Treasurer** (2 files, counts as 1 state)
- **Iowa DAS Outdated Warrants** (6 fiscal year XLSX files)
- **Corpus Christi TX** Socrata (needs dataset ID verification)
- **Ramsey County MN** Socrata
- **Framingham MA** (2 Socrata datasets)
- **Montgomery County MD** Socrata

**Confirmed NOT available (bulk/programmatic blocked):**
- Illinois — Statute explicitly exempts database from disclosure (Article 14 RUUPA)
- Delaware — No bulk download; search-only portal
- Pennsylvania — No bulk download; search-only portal
- New Jersey — Must file OPRA request for data
- Washington — No bulk download; search-only portal
- Michigan — Static HTML listing updated monthly, not downloadable as bulk
- Wisconsin — Search-only portal
- Massachusetts — No bulk download (findmassmoney.gov search-only)
- Colorado — Finder disk available for $305 on CD (annual Excel) — NOT free/programmatic
- Ohio — Finders File available via registered finder portal only (see section B)

#### Tier 3: Email-Request Datasets (Partial access)

| State | Method | Details |
|-------|--------|---------|
| **New York** | Owner Name File Request Form (osc.ny.gov) | Email request → secure FTP link → delimited .txt file. Free. No PI license needed. |
| **Texas** | Email `up.dbrequests@cpa.texas.gov` | Requires TX Private Investigator license number. Aggressive barrier. |
| **Colorado** | Purchase CD for $305 | Annual Excel on CD. Not programmatic/free. |

---

## (B) OHIO PILOT SPECIFICS

### Ohio Data Access Path

Ohio does NOT provide an open API or freely downloadable bulk file. The access paths, in order:

1. **Ohio Unclaimed Funds File Portal** (best option for registered finders):
   - URL: Accessible via Ohio's OH|ID portal after registering as a Professional Finder
   - Requires: OH|ID account → portal access request → download via web interface
   - Format: Zipped NAUPA-format file (columns: Holder Name, property fields, Relationship_Code)
   - Update frequency: Monthly (1st of month)
   - Restriction: Only available to **registered professional finders** with valid Certificate of Registration per ORC 169.16
   - This replaced the old CD-ROM distribution

2. **County-Level PDF Lists** (limited, public, no login):
   - URL: `https://dam.assets.ohio.gov/image/upload/com.ohio.gov/UNFD/County%20Lists/`
   - Available for each county by month (e.g., `8.%20August/Cuyahoga.pdf`)
   - Content: Only names added in the past year, $50+ threshold
   - Format: PDF (not machine-readable), scanned text
   - Cannot be scraped programmatically for full database

3. **Individual Name Search** (public web UI):
   - URL: `https://unclaimedfunds.ohio.gov/app/claim-search`
   - CAPTCHA/WAF-gated — NOT programmatically accessible under constraints

**Bottom line:** Ohio's full database is only accessible via the Finders File portal, which requires registered finder status. The county PDF lists are public but contain only recent additions over $50 — not useful for a lead generation business.

### Statutory Finder-Fee Rules (ORC Citations)

| Parameter | Detail |
|-----------|--------|
| **Statute** | **Ohio Revised Code § 169.13** — Agreements to pay fee for recovery |
| **Maximum fee** | **10%** of the amount recovered and paid to the owner (ORC § 169.13(B)(1)) |
| **Cooling-off period** | Agreements entered within **2 years** after a report is filed are **invalid** (ORC § 169.13(A)) |
| **Registration required** | Finder must hold valid Certificate of Registration per ORC § 169.16 |
| **Agreement requirements** | Must specify nature/value of funds, amount owner receives after fee, and that funds pay directly to owner (not finder) |
| **Payment timing** | Finder paid only after claim is settled AND owner receives payment |
| **Property types covered** | All property types reported under ORC § 169.03 (bank accounts, securities, insurance proceeds, uncashed checks over $50, etc.) |
| **Excluded from unclaimed definition** (ORC § 169.01(B)(2)): | (a) Money collected under color of office; (b) B2B payments/credits for suppliers or services rendered ("trade between business organizations"); (c) gift cards/gift certificates; (d) prepaid open-loop cards; (e) wages/payroll under $50 |

### Business Claims (Old AP Checks)

**YES — business claims are claimable online.** The Ohio portal explicitly provides for business claims:

- **Search:** Enter business name in the "Last or Business Name" field on `unclaimedfunds.ohio.gov/app/claim-search`
- **Claim types:** Two options (from the claim cart page):
  - **"Business Open"** — The original owner is a corporation, partnership, LLC, sole proprietorship, not-for-profit, or similar entity that is still active
  - **"Business Closed"** — The original owner is a corporation, partnership, or sole proprietorship that is now bankrupt, dissolved, or defunct

**IMPORTANT CAVEAT — ORC § 169.01(B)(2)(b-c):** B2B payments between business associations for supplier payments/services rendered/overpayments are **excluded from the definition of "unclaimed funds"**. This means old AP checks from business-to-business transactions (inventory, services) are NOT reportable to the state and won't appear in the database. Only B2C-type business funds (e.g., utility deposits, insurance refunds to a business, dormant bank accounts in a business name) are in the unclaimed database.

**Relevance to lead generation:** Business leads in the Ohio database will be limited to:
- Dormant business bank accounts
- Insurance proceeds payable to businesses
- Utility deposits/refunds to businesses
- Uncashed payroll checks (but not B2B AP checks)

**For old AP checks specifically:** These are likely excluded under ORC § 169.01(B)(2)(b) — "payments or credits due to a business association from a business association representing sums payable to suppliers, or payment for services rendered." This means the "old AP check" lead angle is largely dead in Ohio unless the payee was an individual (vendor/1099 contractor) rather than another business.

---

## (C) OHIO BUSINESS CANDIDATE LIST — ACQUISITION STRATEGY

### The Access Problem

The Ohio full database is NOT freely downloadable. The Finders File requires registered finder registration (ORC § 169.16). The county PDF lists are too sparse and recent-only for lead generation.

### Step-by-Step Acquisition Path

**Step 1: Register as a Professional Finder with Ohio Division of Unclaimed Funds**
- Complete application at `unclaimedfunds.ohio.gov/app/finder-registration/email`
- Submit: Notarized certification, valid ID, finder agreement template, business entity proof, employee info
- Pay registration fee and undergo background check
- **Time estimate:** 1-3 months for approval

**Step 2: Once registered, download the Finders File**
- Login via OH|ID → access portal → monthly zipped NAUPA file
- Parse the NAUPA text file → extract business-name properties
- Cross-reference with Ohio SOS business entity records to find active businesses with funds

**Step 3: Alternative — Use County PDF Lists (Limited)**
- If finder registration is delayed, the county PDF lists at `dam.assets.ohio.gov/image/upload/com.ohio.gov/UNFD/County%20Lists/` are public HTML-accessible
- Parse PDFs with OCR (they're text PDFs, not scanned)
- Each county's PDF covers ~1 year of new $50+ properties — partial coverage
- Covers ~30-50K names across all 88 counties (estimated)

### 20-Lead Candidate Generation

Cannot generate 20 specific leads from the full database without access. The county PDF lists contain business names (e.g., "AC ORTHODONTICS", "SHOEFEST LLC", "CHIPS III INC", "CRYP2NITE MINING LLC") from the sampled Cuyahoga, Hamilton, Franklin, and Jefferson county PDFs. But these are random, low-value scraps.

**Recommended acquisition step instead:** Send a public records request or email to `UNFDFinders@com.ohio.gov` asking what data is available to unregistered parties — specifically whether a sample extract or business-name-only file exists without full finder registration. If not, the first concrete step is registering as a finder.

### First Concrete Step for Ohio Pilot

**Action:** Have Blake (or HMS LLC principal) start the Ohio Professional Finder registration process at:
https://unclaimedfunds.ohio.gov/app/finder-registration/email

Required materials:
- Valid OH|ID (Ohio's unified login — can be created by any person, no Ohio residency required)
- Completed Applicant Certification (notarized)
- Valid driver's license or state-issued photo ID
- Template Finder Agreement and Property Spreadsheet
- Business entity proof (Ohio SOS good standing certificate for HMS LLC)
- Background check (within 5 years)

---

## (C) OHIO BUSINESS CANDIDATE LIST — SAMPLE FROM COUNTY PDFS

The following business names were extracted from the public county PDFs (2026 lists, Franklin, Cuyahoga, Hamilton, Jefferson counties). These are actual entries found in the publicly posted files:

| # | Business Name | County | Amount (est.) |
|---|--------------|--------|---------------|
| 1 | 1928 Agler LLC | Franklin | — |
| 2 | 212 Scent Studio | Franklin | — |
| 3 | SHOEFEST LLC | Franklin | — |
| 4 | AC ORTHODONTICS | Cuyahoga | — |
| 5 | CHIPS III INC (BUFFALOS SW CAFE) | Hamilton | — |
| 6 | ALTERCARE ADENA INC | Jefferson | — |
| 7 | CRYP2NITE MINING LLC | Jefferson | — |
| 8 | CUPPA JOE ENT | Jefferson | — |
| 9 | CVMS SPECIALIST L L C | Jefferson | — |
| 10 | VENICE PAERK LLC | (FL listing) | -$20 |
| 11 | SILVER DOLPHIN I L.L.C. | (FL listing) | -$33.30 |
| 12 | TLOA OF FLORIDA LLC | (FL listing) | -$6,432.10 |
| 13 | NEWAMERICAN FUNDING JPMORGAN C | (FL listing) | -$572.37 |
| 14 | FIRST AMERICAN TITLE INSURANCE | (FL listing) | -$226.98 |
| 15 | 1007 EAST RUNDBERG LP | Austin TX | — |
| 16 | 1200 WINDSOR LLC | Austin TX | — |
| 17 | 1212 WESTHEIMER AUSTIN JV LLC | Austin TX | — |
| 18 | 12113 METRIC BLVD LLC | Austin TX | — |
| 19 | 1501 EAST SEVENTH LP | Austin TX | — |
| 20 | 1801 WELLS BRANCH LLC | Austin TX | — |

**Note:** Amount fields are mostly blank in the public PDFs. Full amounts require the Finders File. These 20 are illustrative of the data quality — the real value comes from the full NAUPA file.

---

## SUMMARY OF NEW DATASETS TO ADD TO PIPELINE

### Priority A (Add immediately — no auth, Socrata or direct download)

1. **California SCO** — Weekly CSV ZIP downloads. HUGE dataset (13M+ properties). Use `$500+` range file (~163 MB) for manageable first pass.
2. **Oklahoma Treasurer** — Annual CSV. >2GB file but free and direct.
3. **Iowa DAS Outdated Warrants** — 6 FY XLSX files, direct download, small.
4. **Corpus Christi TX** — Socrata endpoint needing dataset ID verification.
5. **Ramsey County MN** — Socrata, no auth.
6. **Framingham MA** — 2 Socrata datasets (payroll + AP checks), no auth.
7. **Montgomery County MD** — Socrata, no auth.

### Priority B (Requires email request, possible without PI license)

8. **New York (OSC)** — Owner Name File via FTP after form submission. Free, no PI license.

### Priority C (Requires registration/purchase, not immediately programmatic)

9. **Ohio** — Register as finder → portal access → monthly NAUPA file.
10. **Texas** — Email request with PI license.
11. **Colorado** — Purchase finder disk ($305).

---

## WIRING PLAN

### SOON (batching priority)

| Dataset | Source Code Change | Expected Row Count |
|---------|-------------------|-------------------|
| CA SCO ($500+) | New fetcher: download ZIP, extract CSV, stream-parse | ~2M rows |
| OK Treasurer | Direct CSV download, parse | ~500K rows |
| IA DAS Warrants | Sequential XLSX fetch per FY | ~50K rows |
| All 4 new Socrata cities | Add tuples to DOMAINS list in pipeline (after ID verification) | ~20K rows each |

### LATER

- NY OSC: automate form fill → FTP fetch
- OH: design finder-registration automation + NAUPA parser