# x402 Storefront Listing Draft — Recalls Feed

**Do NOT publish.** This is a draft for review only.

## Listing Name
`recalls-feed` — Consumer Product & Vehicle Recalls Digest

## One-Line Pitch
Daily, unified recall feed from FDA (drugs + food) and NHTSA (vehicles) — no API keys, no pagination, one combined CSV/MD per day.

## Full Pitch
There are three separate government recall databases every consumer-facing agent should check — FDA drug recalls, FDA food recalls, and NHTSA vehicle safety recalls. Each has its own API, its own schema, and its own quirks. This feed merges all three into one daily digest with a consistent schema: one row per recall, deduplicated, with a buyer-facing "why it matters" note. Drug and food recalls come from openFDA (tokenless weekly enforcement reports). Vehicle recalls come from NHTSA (top makes/models for 2022–2025). Every row has: source label, recall number, classification/type, product description, brand/company, dates, status, link, and a severity note.

## Audience
- E-commerce agents checking whether inventory items are subject to an active recall
- Consumer safety dashboards and alert services
- Insurance risk-assessment pipelines
- Marketplace compliance teams
- Data brokers building safety-intelligence feeds
- AI shopping assistants that need to warn users before purchase

## Pricing Tiers (Draft)

| Tier | Interval | Price | Access |
|---|---|---|---|
| Daily Signal | per-fetch | $0.03 | One day's combined digest (MD + CSV) |
|| Weekly pass (ROADMAP) | per-fetch | $0.10 | 7 consecutive day digests — not yet built; 1 day of retained history |
|| Monthly pass (ROADMAP) | per-fetch | $0.25 | 30 consecutive day digests — not yet built; 1 day of retained history |

x402 pricing structure per the storefront pattern: micropayments per fetch, Base USDC only (EVM eip155:8453).

## x402 Price Tag Pathway
1. Worker in `~/projects/storefront-x402/worker/` (new endpoint `recalls-feed`)
2. Coverage endpoint: `/v1/coverage` returns real record count + daily freshness
3. Health: `/health` (free)
4. Paid endpoint: `/v1/feed?date=YYYY-MM-DD&format=csv` or `md` — returns the recall digest
5. Honest-zero rule: serve free 200 with empty rows if no data available
6. Registration: Bazaar auto-index-on-first-settle + x402scan after live deploy
7. Pricing constants: same multi-network accepts as sibling rails

## Wire Check
1. ✅ Stable schema an agent can consume blind (10 fields, consistent types across 3 sources)
2. ✅ Daily refresh, verifiable freshness (datasheet + coverage endpoint)
3. ✅ Same buyer audience as existing endpoints — fold into storefront-x402 worker
4. ✅ Honest-zero gate: >= 1 real record today
5. ❌ Not yet indexed in Bazaar — zero self-buy settles done

## Cost Estimate
- **openFDA:** Free tier, ~4-6 API calls/run (2 sources × 2-3 pages each) = negligible
- **NHTSA:** ~248 calls/run (31 makes × 2 models × 4 years), each < 500ms = ~2 minutes runtime
- **Storage:** ~412KB per daily digest (MD) + ~316KB (CSV) = ~728KB combined; gzipped raw evidence ~50KB
- **Total cost per day:** ~$0.00 (no API keys needed)
- **Price per fetch:** $0.03/day = pure margin after x402 gas fees