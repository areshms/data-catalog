# EDGAR Filings Feed — Datasheet

## Source

**SEC EDGAR Full-Text Search (EFTS)**

- ⚡ **Endpoint:** `https://efts.sec.gov/LATEST/search-index`
- 🆔 **Identity:** accession number (`adsh`)
- 💰 **Cost:** Free, no API key required
- 📡 **Protocol:** HTTPS GET, JSON response
- 🕒 **Coverage:** Filings indexed since ~2001 (historical FTS corpus)
- 📊 **Indexing Latency:** Minutes after SEC acceptance

## Fair-Access Terms (SEC)

1. **User-Agent is mandatory.** Must name the application + contact email. This pipeline sends:
   ```
   HMS Data-Catalog/1.0 EDGAR-Filings-Feed (hms@hightower-marketing.com; sec-fair-access-inquiry)
   ```
2. **Rate limit: 10 requests per second.** This pipeline enforces a 120ms minimum gap between requests (conservative).
3. **Bulk scraping / redistribution** of SEC data may require separate approval. This feed is for internal signal research.
4. **No authentication** mechanism exists on the public EFTS endpoint.

## Query Capabilities

| Filter | Param | Format |
|--------|-------|--------|
| Form types | `forms` | Comma-separated (e.g. `4,8-K,10-Q`) |
| Date range | `dateRange=custom&startdt=YYYY-MM-DD&enddt=YYYY-MM-DD` | |
| CIK filter | `ciks` | Comma-separated, zero-padded 10-digit |
| Free text | `q` | Phrase, boolean operators (AND, OR, NOT, -) |
| Pagination | `from` | Offset in steps of 100 (max 10k results total) |
| Page size | `size` | Default 100, max 100 |

## Feed Coverage

| Form Type | Root Form | Includes Amendments |
|-----------|-----------|-------------------|
| 8-K | `8-K` | 8-K/A |
| 10-Q | `10-Q` | 10-Q/A |
| Form 4 | `4` | 4/A |
| 13F-HR | `13F-HR` | 13F-HR/A |

## Known Gaps & Limitations

- **FTS is not the SEC's full corpus.** Content before ~2001 is not searchable.
- **`company_tickers.json`** resolves CIK → ticker but is exchange-listed only; OTC/pink-sheets tickers may be missing.
- **Multiple tickers per CIK** (e.g. GOOG/GOOGL → same CIK). The pipeline picks the shortest ticker by default, with manual overrides.
- **Not a streaming feed.** Daily delta requires re-running the pipeline. No webhook or push.
- **10,000 result cap.** For broad queries across many CIKs, paginate carefully or risk truncated results.
- **`items` field** for 8-K is an array of item numbers; there is no structured description in the search response — we map via `ITEM_DESCRIPTIONS`.
- **No direct insider name ↔ ticker** mapping in Form 4 responses; the CIK may be the insider, not the issuer.
- **`company_tickers.json`** is cached locally for 24h; stale cache can miss new listings.

## Refresh Schedule

- **Frequency:** On-demand (ready for cron). Run daily after market close for prior day's filings.
- **Pipeline duration:** ~2 minutes for 10 tickers (rate-limited to 0.12s between SEC requests).
- **Expected coverage:** Filings indexed by SEC FTS within hours of submission; daily delta available after ~6 PM ET.
- **Est date convention:** Feed files named with EST date (America/New_York). During late-night UTC runs the date may lag UTC by one day.
- **Historical depth:** No full archive — seen-state dedup tracks only what's been delivered since first run.

## CANNOT Tell You

- Whether a filing contains materially new information vs. a boilerplate update.
- Insider trading intent — Form 4 filings show transactions but not the reason.
- The full text or exhibits of a filing (only metadata and links).
- Whether the market reacted to a filing (price/volume data not included).
- Whether a filing was amended or superseded by a later filing of the same type.
- Filings for tickers not on the configured watchlist.
- OTC/pink-sheet filings that lack a CIK-to-ticker mapping in the SEC's company_tickers.json.

## Data Quality

- **Source of truth:** SEC EDGAR Full-Text Search — same index powering SEC.gov search.
- **Completeness:** All 8-K, 10-Q, Form 4, and 13F-HR filings for watched CIKs should appear within hours of SEC acceptance. Amendments (/A) are included.
- **Accuracy:** Fields come directly from SEC's structured metadata. CIK→ticker resolution uses the SEC's own company_tickers.json.
- **Timeliness:** EFTS indexes filings within minutes of SEC acceptance. Daily runs capture that day's filings.
- **Known gaps documented above:** No insider·issuer separation in Form 4, OTC tickers may be missing, 10k-result cap on broad queries.

## Output Schema

### CSV Fields

| Field | Type | Description |
|-------|------|-------------|
| ticker | string | Resolved ticker (or blank if CIK unknown) |
| cik | string | Zero-padded 10-digit CIK |
| form | string | Form type (e.g. 4, 8-K, 10-Q, 13F-HR) |
| filing_date | string | YYYY-MM-DD |
| accession | string | EDGAR accession number (adsh) |
| filer_name | string | Entity/person name (CIK tag stripped) |
| link | string | SEC EDGAR filing detail page |
| why_this_matters | string | Human-readable significance |