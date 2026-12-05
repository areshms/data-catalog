# x402 EDGAR Filings Feed — Draft Packaging

## Product

**EDGAR Filings Signal Feed** — daily CSV + markdown digest of key SEC filings (8-K, 10-Q, Form 4, 13F-HR) for a configurable ticker watchlist.

## Pricing (Draft)

| Tier | Price | Scope | Refresh |
|------|-------|-------|---------|
| **Starter** | $0.05/day | 10 tickers, daily delta | 1x daily |
| **Pro** (ROADMAP) | $0.15/week | 50 tickers, daily delta | 2x daily |
| **Enterprise** (ROADMAP) | $0.50/month | 500+ tickers, all forms, intraday | Continuous |

## Target Audience

- Individual traders / small funds wanting SEC signal without manual EDGAR scraping
- Fintech apps needing structured filing alerts
- AI agents needing grounded SEC data

## Delivery

- Hosted CSV endpoint or push to customer S3/API
- Sample: `feed/edgar/YYYY-MM-DD.csv` (8 columns, ~2KB per ticker-day)
- The datasheet at `datasheet/EDGAR.md` documents fair-use terms

## Costs (Operator)

- **API cost:** $0 (SEC public data, no API key)
- **Compute:** ~0.5s/ticker/day on a cron node
- **Storage:** ~2KB/ticker-day CSV + ~1KB MD + evidence
- **Rate limit:** 10 req/s SEC — trivial for 10-100 tickers

## Honest-Zero Rule
If the SEC returns no new filings for the watchlist on a given day, the pipeline exits code 2 (honest-zero) BEFORE writing any deliverable. x402 will serve a free 200 with zero data rows rather than charging for an empty payload. Record counts are verifiable from the daily digest.

## Legal Note

SEC data is public domain. This feed is a derived transformation (structuring + ticker resolution). No redistribution restrictions, but the SEC fair-access User-Agent requirement applies to every upstream request. Provide `User-Agent` identifying the subscriber's application when proxying.

## To Ship

1. [ ] Deploy as a daily cron job
2. [ ] Set up x402 endpoint (serves feed CSV from `feed/` directory)
3. [ ] Add subscriber management — CIK→ticker resolution is the main cost
4. [ ] Write x402 metadata (`bazaar_metadata.json`)