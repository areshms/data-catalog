# x402 Storefront Listing Draft — USAspending Awards Feed

**Do NOT publish.** This is a draft for review only.

## Listing Name
`usaspending-awards` — Federal Contract Award Feed: Construction & Trades

## One-Line Pitch
Daily, pre-filtered federal contract awards for plumbing/HVAC, painting, flooring, carpentry, site prep, and specialty trades — no SAM.gov slog, no API key.

## Full Pitch
Every day, the federal government signs thousands of new contracts. Most are irrelevant to a trades contractor. This feed delivers only awards in your NAICS: plumbing/HVAC (238220), building equipment (238290), painting (238320), flooring (238330), finish carpentry (238350), site prep/excavation (238910), and all other specialty trades (238990).

Each row gives you the contractor who won, the dollar amount, the agency, a description of the work, and a one-line "why this matters" assessment. Award page links go straight to the USAspending.gov detail page.

## Audience
- AI agents serving construction/trades businesses (competitive intelligence — who's winning what)
- Business coaching/lead-gen platforms in the construction vertical
- Procurement consultants tracking award patterns
- Subcontractors looking for prime awardees to approach
- Data brokers building industry-specific intelligence feeds

## Pricing Tiers (Draft)

| Tier | Interval | Price | Access |
|---|---|---|---|
| Daily Signal | per-fetch | $0.05 | One day's filtered awards (MD + CSV) |
|| **Weekly Rollup** (ROADMAP) | per-fetch | $0.15 | 7-day accumulated awards digest — not yet built; pipeline is fixed-NAICS |
|| **Custom NAICS Slice** (ROADMAP) | per-fetch | $0.25 | Custom NAICS codes set — not yet built; pipeline is fixed-NAICS |

x402 pricing structure per the storefront pattern: micropayments per fetch, Base USDC only (EVM eip155:8453).

## x402 Price Tag Pathway
Following the storefront-x402 proven pattern:
1. Worker in `~/projects/storefront-x402/worker/` (new endpoint `usaspending-awards`)
2. Coverage endpoint: `/v1/coverage` returns real record count + daily freshness
3. Health: `/health` (free)
4. Paid endpoint: `/v1/feed?date=YYYY-MM-DD&format=csv` or `md` — returns the awards digest
5. Honest-zero rule: serve free 200 with empty rows if no data available
6. Registration: Bazaar auto-index-on-first-settle + x402scan after live deploy
7. Pricing constants: same multi-network accepts as sibling rails (Base EVM + variant support)

## Wire Check (per x402-rail-pattern)
1. ✅ Stable schema an agent can consume blind (15 fields, consistent types)
2. ✅ Daily refresh, verifiable freshness (datasheet + coverage endpoint)
3. ✅ Same buyer audience as existing endpoints — fold into storefront-x402 worker
4. ✅ Honest-zero gate: >= 1 real record today (33 records as of 2026-12-05 EST)
5. ❌ Not yet indexed in Bazaar — zero self-buy settles done

## Comparison vs SAM.gov FSD Signal Feed
- **USAspending Awards**: contract awards (who won, how much) — post-award intelligence for competitive analysis
- **SAM.gov FSD**: contract opportunities (who's bidding, what's open) — pre-award signal for bidding pipeline
- Both are available as separate x402 products or as a bundled construction-intelligence feed