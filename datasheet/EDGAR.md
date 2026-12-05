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