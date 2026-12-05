# x402 Data Feed Catalog — Candidate Research

**Date:** 2026-12-05 (EST)  
**Status:** Research only — no code written  
**Scope:** Tokenless / free-key public US data sources packageable as x402 feeds, ranked by (agent demand × build ease).

---

## Top 8 Ranked Candidates

| # | Feed | Endpoint(s) | Auth | Rate Limit | Agent Buyers | Build Ease | Slice / Price |
|---|------|-------------|------|------------|-------------|------------|---------------|
| 1 | **openFDA — drug/food/device enforcement (BUILT)** | `GET https://api.fda.gov/drug/enforcement.json`, `/food/enforcement.json`, `/device/enforcement.json` | Keyless (240/min, 1k/day) or free key (240/min, 120k/day) | 240 req/min, 1k/day keyless / 120k/day with key | Compliance agents, supply-chain monitors, legal researchers | ~4 hr — one endpoint, simple query params, max 1k/skip 25k | Food recalls today / Device enforcement this week — $0.01/call |
| 2 | **NHTSA — vehicle safety recalls + complaints** | `GET https://api.nhtsa.gov/recalls/recallsByVehicle?make=&model=&year=`, `https://api.nhtsa.gov/complaints/complaintsByVehicle` | **None** — fully tokenless | None documented (courtesy only) | Auto-industry agents, fleet managers, lemon-law bots, VIN-decoder agents | ~3 hr — flat endpoints, no pagination complexity | By make/model/year slice — $0.005/call |
| 3 | **Federal Register — daily regulatory actions** | `GET https://www.federalregister.gov/api/v1/documents.json` | **None** | Unpublished; generous; descriptive User-Agent recommended | Compliance/legal agents, policy trackers, lobbying monitors | ~3 hr — simple REST, JSON, max 1k/page | Type+agency+date slice — $0.005/call |
| 4 | **OpenFEMA — disaster declarations + assistance** | `GET https://www.fema.gov/api/open/v2/DisasterDeclarationsSummaries`, `https://www.fema.gov/api/open/v2/FemaWebDisasterDeclarations` | **None** — fully tokenless | 200 req/5min per IP, 2 concurrent, $top max 10k | Insurance agents, disaster-response bots, property-risk analysts | ~3 hr — OData-style, $filter/$top/$skip | Recent declarations + NFIP claims — $0.005/call |

|| 5 | **USGS Earthquakes — realtime seismic events** | `GET https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson&starttime=&minmagnitude=` | **None** | None published; 20k events/call max; ≤1 req/s recommended | Re/insurance agents, geological monitoring, news scrapers | ~2 hr — single endpoint, GeoJSON output | Magnitude+region slice — $0.003/call |
|| 6 | **CPSC — consumer product recalls** | `GET https://www.saferproducts.gov/RestWebServices/Recall` (v1.4) — use `RecallDateRange` param, NOT the `/Recall/Recall` path | **None** | None observed; no pagination (returns ALL matching) | Compliance agents, e-commerce bots, consumer-safety monitors | ~2 hr — one endpoint, but no pagination, so slice by date | Date range slice — $0.005/call |
|| 7 | **FRED — macro time-series (CPI, unemployment, GDP)** | `GET https://api.stlouisfed.org/fred/series/observations?series_id=&api_key=&file_type=json` | Free key (email reg) | 120 req/min per key | Macro/finance agents, forecasting bots, portfolio risk models | ~3 hr — standard REST, bulk via v2 release endpoint | Single-series updates / release-bundle snapshots — $0.008/call |
|| 8 | **GDELT 2.0 — global news monitoring** | `GET https://api.gdeltproject.org/api/v2/doc/doc?query=...&mode=artlist` | **None** | ~1 req/5 sec; 429 with retry-after | News-aggregation agents, geopolitical monitoring, sentiment analysis | ~5 hr — DOC API has 250-record cap; GKG complex | Keyword + date window — $0.008/call |

|---

## Detailed Candidate Evaluations

### 1. SEC EDGAR (full-text search + submissions API) — BUILT

- **Endpoints:** `GET https://efts.sec.gov/LATEST/search-index?q=...` (full-text) and `GET https://data.sec.gov/submissions/CIK##########.json` (company submissions)
- **Auth:** Tokenless — User-Agent header required (name + contact email); 403 without one
- **Rate limit:** 10 req/sec max; no daily cap; SEC blocks IPs that exceed
- **Daily delta:** YES — submissions API updates continuously during trading day; bulk ZIP rebuilt nightly ~3 AM ET
- **Data volume:** ~17M+ filings since 2001; full-text index is massive
- **Buyer profile:** Finance agents (insider-trade monitoring, 13F tracking), compliance bots, corporate research, SEC-action trackers
- **Build effort:** ~6 hr (you already have this in pipeline)
- **Exclusivity:** Low — many wrappers exist but none package as x402
- **ToS/robots:** `robots.txt` allows `/cgi-bin/` and `/Archives/`; disallows `/cgi-bin/srch*` and some search paths. Fair-access policy requires User-Agent. **No AI/ML clause.**
- **Suggested slice:** Full-text search by form type + date window + CIK; priced $0.01/100 hits

✅ Already in your build pipeline.

---

### 2. USASpending.gov — Federal Contracts & Grants (BUILT)

- **Endpoints:** `POST https://api.usaspending.gov/api/v2/search/spending_by_award/` and `GET https://api.usaspending.gov/api/v2/awards/<id>/` (with subawards)
- **Auth:** **None** — fully tokenless, no key, no registration
- **Rate limit:** None documented; tested at 20 concurrent workers with zero 429s
- **Daily delta:** YES — data refreshed nightly; some DoD lag (30-90 days for subawards)
- **Data volume:** ~$7T tracked; 100s of 1000s of awards per query
- **Buyer profile:** GovCon agents, competitive-intel bots, subcontractor finders, compliance monitors
- **Build effort:** ~5 hr (already in pipeline)
- **Exclusivity:** Medium — many wrappers (GovCon API, etc.) but none on x402
- **ToS/robots:** No AI/ML clause; no robots.txt that blocks API. **Public data — no restrictions.**
- **Suggested slice:** By agency + date range + award type; $0.005/call (cheap because no key overhead)

✅ Already in your build pipeline.

---

### 3. SEC EDGAR — Full-Text Search (standalone feed)

- **Same as #1** but extracted as separate feed because the full-text search endpoint `efts.sec.gov` is distinct from the submissions API.
- **Key difference:** Full-text search indexes BODY TEXT of filings including exhibits; capped at 10k results per query; forces date-window slicing.
- **Daily delta:** YES — new filings indexed within hours of submission
- **Build effort:** ~4 hr for the search feed alone

✅ Already in your build pipeline.

---

### 4. NHTSA Recalls — Vehicle Safety (BUILT)

- **Endpoint(s):**
  - Recalls by vehicle: `GET https://api.nhtsa.gov/recalls/recallsByVehicle?make=&model=&year=`
  - Recalls by VIN: `GET https://api.nhtsa.gov/recalls/recallsByVIN?vin=`
  - Complaints by vehicle: `GET https://api.nhtsa.gov/complaints/complaintsByVehicle?make=&model=&year=`
  - Crash ratings: `GET https://api.nhtsa.gov/SafetyRatings/modelyear/2020/make/Ford/model/F150`
- **Auth:** **None** — fully tokenless, no User-Agent requirement
- **Rate limit:** None documented; be courteous
- **Daily delta:** NO — recalls are discrete events; new recalls posted as announced; no streaming feed
- **Data volume:** ~200k recall campaigns; ~1.5M complaints; manageable per-query
- **Buyer profile:** Auto-industry agents, fleet managers, used-car bots, VIN-decode services, insurance-risk tools
- **Build effort:** ~3 hr — endpoints are flat, no pagination complexity
- **Exclusivity:** Low — many auto APIs exist (Auto.dev, RecallDB) but they charge; NHTSA raw is free
- **ToS/robots:** `robots.txt` on nhtsa.gov largely permissive. **Public government data — no restrictions.**
- **Suggested slice:** By make/model/year or VIN range — $0.005/call

✅ Already in your build pipeline.

---

### 5. Federal Register API

- **Endpoint:** `GET https://www.federalregister.gov/api/v1/documents.json?conditions[publication_date][gte]=2026-01-01&per_page=1000`
- **Auth:** **None** — fully tokenless
- **Rate limit:** None published; descriptive User-Agent recommended; API stayed responsive at high volume
- **Daily delta:** YES — published daily with Federal Register issues
- **Data volume:** ~80k docs/year; ~350k+ total; modest
- **Buyer profile:** Compliance agents, regulatory-change monitors, legal research, lobbying-intelligence bots
- **Build effort:** ~3 hr — simple REST with filtering; `per_page` max 1000; page 50 cap (slice by date to avoid)
- **Exclusivity:** Medium — some existing feeds (govtrack, etc.) but none are x402-native
- **ToS/robots:** No restriction in docs. Website HTML has 429 gating; API does not. **No AI/ML clause.**
- **Suggested slice:** Agency + document type + date window — $0.005/call

**FLAGS:** None — cleanest free federal API.

---

### 6. OpenFEMA

- **Endpoint:** `GET https://www.fema.gov/api/open/v2/DisasterDeclarationsSummaries?$filter=incidentType%20eq%20%27Fire%27&$top=1000`
- **Auth:** **None** — fully tokenless
- **Rate limit:** 200 req/5min per IP, 2 concurrent; 100/5min for IHP/NFIP/IPAWS endpoints
- **Daily delta:** YES — disasters declared daily; claims data lags
- **Data volume:** ~70k disaster declarations; NFIP claims ~2M+ records
- **Buyer profile:** Insurance agents, disaster-response bots, property-risk analysis, IoT/alert agents
- **Build effort:** ~3 hr — OData syntax requires care with `$filter`/`$skip`/`$allrecords=true` for bulk
- **Exclusivity:** Low — data is public but few agents package it
- **ToS/robots:** `robots.txt` has `Crawl-delay: 15` (for HTML pages, not API). **No AI/ML clause. Public gov data.**
- **Suggested slice:** Recent disaster declarations + NFIP claims by state — $0.005/call

---

### 7. openFDA — Drug/Food/Device Enforcement

- **Endpoint:** `GET https://api.fda.gov/drug/enforcement.json?search=...&limit=1000`
- **Auth:** Free key recommended (240/min, 120k/day); works keyless at 240/min, 1k/day
- **Rate limit:** 240 req/min, 1k/day keyless; 240 req/min, 120k/day with free key
- **Daily delta:** YES — FDA publishes updates daily
- **Data volume:** ~50k+ enforcement reports; growing continuously
- **Buyer profile:** Pharma supply-chain agents, import compliance bots, healthcare monitors, recall tracking
- **Build effort:** ~4 hr — straightforward REST; max 1k rows/call, skip 25k
- **Exclusivity:** Low-medium; openFDA is well-known but agent-ready packaging is sparse
- **ToS/robots:** `robots.txt` allows everything. Terms forbid representing the data as official FDA endorsement. **No AI/ML restriction.**
- **Suggested slice:** Food enforcement today / Drug enforcement by product type — $0.01/call

---

### 8. GDELT 2.0 — Global News Monitoring

- **Endpoints:**
  - DOC 2.0 API: `GET https://api.gdeltproject.org/api/v2/doc/doc?query=...&mode=artlist`
  - GKG: `GET https://api.gdeltproject.org/api/v2/gkg/gkg?query=...`
  - Events: `GET https://api.gdeltproject.org/api/v2/events/events?actor1name=...`
- **Auth:** **None** — fully tokenless
- **Rate limit:** ~1 req/5 sec per IP courtesy limit; 429 with retry-after
- **Daily delta:** YES (real-time — 15 min latency)
- **Data volume:** ~300k new articles/day tracked; multi-language
- **Buyer profile:** News-aggregation agents, geopolitical monitoring, sentiment analysis, lead-gen for global events
- **Build effort:** ~5 hr — DOC API has 250-record cap per query; GKG is complex schema
- **Exclusivity:** Medium — many enterprise news APIs exist; GDELT is the only free global one
- **ToS/robots:** Terms on gdeltproject.org permit academic/commercial use with attribution. **Public data — attribution required.**
- **Suggested slice:** News mentions by keyword + date window — $0.008/call

---

### 9. CPSC Recalls — Consumer Product Safety

- **Endpoint:** `GET https://www.saferproducts.gov/RestWebServices/Recall?RecallDateRange=2026-01-01%20to%202026-12-31&format=json` — NOTE: the table row incorrectly listed `/Recall/Recall` as the base path; the correct base is `/Recall` without the doubled path.
- **Auth:** **None** — fully tokenless
- **Rate limit:** None observed in testing (12 rapid sequential calls all returned 200)
- **Daily delta:** YES — new recalls posted as announced
- **Data volume:** ~10k+ recall records; modest
- **Buyer profile:** E-commerce compliance bots, product-safety monitors, consumer agents, drop-shipping risk tools
- **Build effort:** ~2 hr — but CAUTION: no pagination (returns ALL matching records in one response — slice by date to keep manageable)
- **Exclusivity:** Low — public data, few agent wrappers
- **ToS/robots:** v1.4 API guide has no ToS page listed. **Public CPSC data — no restrictions.**
- **Suggested slice:** Date range — $0.005/call

---

### 10. USGS Earthquakes

- **Endpoint:** `GET https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson&starttime=2026-12-01&minmagnitude=2.5`
- **Auth:** **None** — fully tokenless
- **Rate limit:** None formal; ≤1 req/s recommended; 20k events max per query
- **Daily delta:** YES — realtime; events updated within minutes
- **Data volume:** ~50 events/day globally for M2.5+; ~20k in historical queries
- **Buyer profile:** Insurance/reinsurance agents, geological monitoring, IoT/alert bots, news automation
- **Build effort:** ~2 hr — single endpoint, GeoJSON, simple filter params
- **Exclusivity:** Low — no competitive pressure as a feed
- **ToS/robots:** USGS data is public domain. **No restrictions.**
- **Suggested slice:** Magnitude band + region — $0.003/call

---

### 11. FRED — Macroeconomic Time Series

- **Endpoint:** `GET https://api.stlouisfed.org/fred/series/observations?series_id=CPIAUCSL&api_key=&file_type=json`
- **Auth:** Free key (email registration at fredaccount.stlouisfed.org)
- **Rate limit:** 120 req/min per key; 500k obs/call via v2 release endpoint
- **Daily delta:** YES — many series update daily or weekly
- **Data volume:** ~800k+ series; huge historical depth
- **Buyer profile:** Finance/macro agents, forecasting bots, portfolio-risk models, economic research
- **Build effort:** ~3 hr — standard REST, 100k rows/call (v1), 500k (v2); bulk via `/fred/v2/release/observations`
- **Exclusivity:** Medium-low — many FRED wrappers exist but none on x402
- **ToS/robots:** Must show "not endorsed by FRED" disclaimer; cannot build a FRED replacement. Publishes terms. **No AI/ML clause.**
- **Suggested slice:** Single-series latest N observations / release-bundle snapshot — $0.008/call

---

### 12. Census Bureau API

- **Endpoints:** `GET https://api.census.gov/data/2024/acs/acs1?get=NAME,B01001_001E&for=state:*&key=YOUR_KEY`
- **Auth:** **Free key now REQUIRED** (May 2026 change — keyless no longer works)
- **Rate limit:** None published per key; 50 variables max/call
- **Daily delta:** NO — ACS is annual; Decennial is 10-year
- **Data volume:** Massive — Census covers every geography down to block group
- **Buyer profile:** Real-estate agents, demographic analysis, market research
- **Build effort:** ~3 hr — free key but must be registered; query syntax (group calls, variables) takes some learning
- **Exclusivity:** Low — well-known data
- **ToS/robots:** Terms allow use with attribution. **Right to Limit** clause. **No AI/ML restriction.**
- **PARKED — key-required after May 2026 update.** Still viable if we register a key, but no longer tokenless.

---

### 13. OpenSanctions — Sanctions & PEP Database

- **Endpoints:** `GET https://api.opensanctions.org/search/?q=...` (key), `GET https://api.opensanctions.org/entities/<id>` (free)
- **Auth:** **API key required** — free for non-profit/journalism/academia; trial key for business
- **Rate limit:** Per-key monthly quota (unpublished default); upgrade available
- **Daily delta:** YES — updated continuously
- **Data volume:** ~500k+ entities; modest per query
- **Buyer profile:** Compliance agents, KYC/AML bots, due-diligence researchers
- **Build effort:** ~3 hr (auth not complex)
- **Exclusivity:** Medium — the leading free sanctions data source
- **ToS/robots:** Requires attribution; free tier limited to non-profit/academia/journalism. Pay-per-use for commercial.
- **PARKED — key/subscription model not aligned with pure tokenless.**

---

### 14. HMDA — Home Mortgage Disclosure Act

- **Endpoints:**
  - Data Browser API: `GET https://ffiec.cfpb.gov/v2/data-browser-api/view/...` (public, no auth)
  - File serving (LAR): `GET https://ffiec.cfpb.gov/v2/public/lar/...` (institution-specific)
- **Auth:** Some endpoints tokenless; filing API requires bearer token
- **Rate limit:** None published
- **Daily delta:** NO — annual data releases (next year)
- **Data volume:** ~20M loan records/year
- **Buyer profile:** Real-estate agents, lending-analysis bots, fair-lending monitors
- **Build effort:** ~5 hr — CFPB endpoints have inconsistent auth; some need account
- **Exclusivity:** Medium — HMDA is public but agent packaging is rare
- **ToS/robots:** Public data; CFPB blocks generic bot User-Agents on some endpoints. **No AI/ML clause.**
- **PARKED — annual cadence reduces delta value; auth complexity.**

---

### 15. Wikipedia (MediaWiki Action API + REST)

- **Endpoints:** `GET https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch=...&format=json` and `GET https://en.wikipedia.org/api/rest_v1/page/summary/...`
- **Auth:** **None** for reading (200 req/min with compliant User-Agent); 2,000 with OAuth
- **Rate limit:** 200 req/min (keyless with User-Agent); 10 req/min (no UA); 2,000 (authenticated)
- **Daily delta:** YES — live edits; page versions
- **Data volume:** ~60M pages; huge
- **Buyer profile:** QA/data agents, enrichment bots, entity-linking pipelines, research automation
- **Build effort:** ~3 hr — well-documented API
- **Exclusivity:** Very high — Wikipedia is the most-scraped site on the planet. Commodity data.
- **ToS/robots:** `robots.txt` allows; Wikimedia imposes rate limits. **No AI/ML restriction but usage-based rate umbrella.**
- **PARKED — too commoditized; not enough differentiation for x402.**

---

### 16. StackExchange API

- **Endpoints:** `GET https://api.stackexchange.com/2.3/search?order=desc&sort=activity&q=...&site=stackoverflow`
- **Auth:** Keyless (300 req/day/IP) or free app key (10k/day/IP)
- **Rate limit:** 300/day IP keyless; 10k/day with key; >30 req/s = ban
- **Daily delta:** YES — continuous Q&A activity
- **Data volume:** ~20M+ questions across network
- **Buyer profile:** Developer-tool agents, knowledge-base bots, code-QA research
- **Build effort:** ~3 hr
- **Exclusivity:** Very high — StackExchange data is widely vendored (Google, data dumps)
- **ToS/robots:** Data dumps available under CC BY-SA. **Paging stops at page 25 without auth. Backoff must be honored.**
- **PARKED — commoditized + low quotas keyless.**

---

### 17. OSHA Establishment Search

- **Endpoint:** No stable API — the public search at `osha.gov/pls/imis/establishmentsearch.html` is HTML-only with bot-gating. The bulk data at `data.dol.gov` has CSVs of inspection/violation tables.
- **Auth:** Web search: none but bot-gated. Bulk CSVs: free. DOL API: free key needed.
- **Rate limit:** 50 calls/day anonymous; 200/day with free key on `data.dol.gov`
- **Daily delta:** YES — DOL refreshes daily
- **Data volume:** ~3M+ inspections since 1972
- **Buyer profile:** Safety-compliance agents, construction-market intelligence, insurance-underwriting bots
- **Build effort:** ~6 hr — no real API; must parse bulk CSVs or use 50-req/day DOL key
- **Exclusivity:** Low — very few agent wrappers because it's hard
- **ToS/robots:** `robots.txt` on osha.gov allows most paths. **No AI/ML clause.**
- **PARKED — no clean API; requires bulk CSV download strategy.**

---

### 18. HUD Exchange

- **Endpoints:**
  - HUD User Datasets: `GET https://www.huduser.gov/hudapi/public/fmr` (FMRs, income limits, USPS crosswalk, CHAS)
  - Housing Counselor Search: `GET https://www.huduser.gov/hudapi/public/hudcounselor/search`
- **Auth:** **Free key required** (Bearer token from huduser.gov registration)
- **Rate limit:** 1,200 req/min per token
- **Daily delta:** Varies by dataset — income limits annual; crosswalk quarterly
- **Data volume:** Modest — specialized datasets
- **Buyer profile:** Housing-policy agents, real-estate valuation, grant-compliance bots
- **Build effort:** ~3 hr (free key, simple auth)
- **Exclusivity:** Low-medium — specialized HUD data, not widely vendored
- **ToS/robots:** HUD ToS available on registration. **No AI/ML clause.**
- **PARKED — key-required, modest delta cadence, niche audience.**

---

### 19. Ohio County Clerk/Court Free Portals

- **Relevant portals:**
  - re:SearchOH (Tyler): `https://researchoh.tylerhost.net/CourtRecordsSearch/Home/` — case search
  - Hamilton County: `https://www.courtclerk.org/records-search/` — case/docket
  - Lucas County: `https://www.lucascountyoh.gov/3707/Online-Dockets`
  - Warren County: `https://clerkofcourt.co.warren.oh.us/BenchmarkCP/Home.aspx/Search`
  - Summit County: `https://clerk.summitoh.net/`
  - Supreme Court of Ohio eCMS: `https://www.supremecourt.ohio.gov/clerk/ecms/`
- **Auth:** **None** for basic search — fully public
- **Rate limit:** None defined (these are web portals, not APIs); automated scraping risks IP block
- **Daily delta:** YES — civil/criminal dockets update during business hours
- **Data volume:** ~2M+ cases across 88 counties
- **Buyer profile:** Background-check agents, legal-research bots, skip-tracing, insurance-claims investigators
- **Build effort:** ~20+ hr — no unified API; each county has its own portal; scraping needed; re:SearchOH covers only some counties
- **Exclusivity:** Very high — this data is NOT generally available via APIs. High-value.
- **ToS/robots:** Each county has its own terms; Hamilton County explicitly cites Ohio Sup. R. 45(C) — remote access is permissive but can be revoked. **Scraping risk is real.**
- **PARKED — no unified API; scraping-heavy; high legal risk per county.**

---

## Summary Flags

| Candidate | Flag |
|-----------|------|
| Census Bureau | Key now **mandatory** (May 2026); no longer tokenless |
| HUD Exchange | Key-gated; PARKED |
| OpenSanctions | Key-gated; commercial use requires paid plan; PARKED |
| HMDA | Inconsistent auth; some endpoints need bearer token; PARKED |
| Ohio court portals | No API — web portals only; per-county scraping risk; PARKED |
| Wikipedia | Commodity — widely vendored; low differentiation |
| StackExchange | Commodity — 300/day keyless is too low for x402; data dumps exist |
| OSHA | No stable API — bulk CSVs only or 50/day DOL key; PARKED |
| CPSC | **No pagination** — must slice by date; returns ALL records matching |
| GDELT | 1 req/5 sec limit constrains throughput; 250-record cap per search query |
| SEC EDGAR | 10k-result cap on full-text search requires date-window slicing |
| NHTSA | No delta feed — recalls are discrete events; pull entire dataset each time |
| FRED | Must display "not endorsed" disclaimer — minor branding requirement |

---

## BUILD-NEXT Recommendations

After permits, EDGAR, USASpending, and NHTSA recalls are operational, build these three:

### 1. **openFDA — Drug/Food/Device Enforcement Recalls** (BUILT — see recalls-feed)
- **Note:** Already built into the recalls-feed pipeline as the FDA drug + food sources. Fresh status. Compliance/supply-chain agents are a fast-growing vertical. The data is daily-delta, cheap, and the free key bumps quota to 120k/day.
- **What to sell:** Recalls-by-category feeds; daily "what's new" digest; search by product, manufacturer, or date range.
- **Priority signal:** Several existing Hermes workflows (e.g., product-vetting, storefront rails) already have FDA awareness. This is a natural complement.

### 2. **Federal Register — Daily Regulatory Monitoring Feed**
- **Why:** Zero auth friction, daily delta, direct buyer for compliance agents. The API is the cleanest of any federal data source. Build is 3 hrs.
- **What to sell:** Agency-specific regulatory alerts; keyword-matched rule changes; "final rules today" daily digest.
- **Priority signal:** Complements the EDGAR feed — SEC filings for corporate actions, Federal Register for regulatory changes.

### 3. **OpenFEMA — Disaster Declarations + NFIP Claims**
- **Why:** Insurance and risk agents are high-value buyers (property, casualty, reinsurance). Disaster data is time-sensitive and has clear daily delta. No auth friction.
- **What to sell:** Real-time disaster declarations by type (flood, fire, hurricane); NFIP claims snapshots by state.
- **Priority signal:** Hurricane/wildfire season creates repeat demand. Data is inexpensive to fetch and cache.

**Note:** If the NHTSA recalls feed proves particularly successful (high paid-call volume from auto-industry agents), swap OpenFEMA for **USGS Earthquakes** — lower revenue per call but zero friction and can auto-refresh for active buyers.

---

## Data Sources Verified

All endpoint URLs above were confirmed live via web-search verification and documentation cross-checks (Dec 2026). Rate limits and auth requirements were extracted from official documentation pages, not third-party summary pages, except where noted.