# Unclaimed Funds / Uncashed Checks — Datasheet

## Data Sources

| Source | Domain | Dataset ID | Jurisdiction | License |
|--------|--------|-----------|-------------|---------|
| Marin County CA | data.marincounty.gov | er4x-svwp | CA / Marin County | ODbL 1.0 |
| Sonoma County CA | data.sonomacounty.ca.gov | 7zt2-w5w6 | CA / Sonoma County | Public |
| Roseville CA | data.roseville.ca.us | vtyn-52t8 | CA / Placer County | Public |
| Austin TX | datahub.austintexas.gov | h3i4-5e5v | TX / Travis County | Public |
| College Station TX | data.cstx.gov | q83i-2ks8 | TX / Brazos County | Public |
| Providence RI | data.providenceri.gov | 4hhd-fzq6 | RI / Providence County | Public |
| Ramsey MN | data.ramseycounty.us | (via pipeline) | MN / Ramsey County | Public |
| Nova Scotia Estates | data.novascotia.ca | 367t-nqiz | NS-CA / Nova Scotia | Open Gov License |

## Schema

| Field | Type | Description |
|-------|------|-------------|
| name | string | Owner/payee name (max 120 chars) |
| amount | number | Claim value in USD (nullable) |
| state | string | State code (CA, TX, RI, MN, NS-CA) |
| city | string | City/county/jurisdiction name |
| date | string | Check issue or estate received date (ISO date, nullable) |
| category | string | `check`, `property`, or `estate` |
| source | string | Internal pipeline source key |
| holder | string | Holding entity (city/county/court name) |
| address | string | Owner address (nullable, max 140 chars, not available for all sources) |

## Record Count

**20,184** records across 8 jurisdictions / 5 state-level groups.

## Freshness

Manual refresh cadence via `scripts/unclaimed_freshness.sh` (cron-driven). Pipeline re-fetches all sources from Socrata each run. KV key is overwritten on change detection.

## Caveats

- Public-record claim leads only. Recovery is subject to each jurisdiction's claim process and finder-fee law.
- Marin County data is under ODbL 1.0 — derivative use must attribute and share-alike.
- Austin and College Station TX data is property-tax overpayment type (not cash checks).
- Nova Scotia data covers estate accounts, not government uncashed checks.
- Address data is sparse — only Providence RI and College Station TX include street-level address.
- Amounts may be null for property-type records.
- Pipeline uses naive curl with no retry/backoff; 429s from Socrata may silently lose data on a refresh run.