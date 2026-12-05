All verification complete. Compiling the audit.

CATALOG AUDIT — drill leg 2 — 4 x402 data-feed builds (data-catalog/)
Note: test_findings.txt does not exist at the given path; audited directly against the repo and live sources.

================================================================
VERDICTS
================================================================
permit_signals.py   COMMIT-AFTER-FIXES
edgar_filings.py    COMMIT-AFTER-FIXES  (worst integrity findings)
usaspending_awards  COMMIT-AFTER-FIXES  (best convention compliance)
recalls_feed.py     COMMIT-AFTER-FIXES  (best data, broken test suite)
No ROLLBACK — zero fabrication found in any feed's actual rows. No clean COMMIT: the shared-namespace architecture flaw affects all four.

================================================================
1. FABRICATION GATE — all four feeds pass on row reality
================================================================
EDGAR: 5/5 rows in feed/2026-12-04.csv; all 5 SEC links resolve HTTP 200 and contain the cited accession. evidence/raw/2026-12-04+05/filings.json.gz each hold exactly the 5 cited filings. REFETCH-VERIFIED.
USASpending: 4/4 sampled award IDs verified live via spending_by_award API — recipients AND dollar amounts match the ledger notes exactly (JETT'S $11,599,935 / ETTM JV $366,282 / DUPONT $282,842 / $110,915). data/raw/latest.json holds the 33 claimed raw results. REFETCH-VERIFIED.
Recalls: feed 721 parsed rows = evidence raw exactly (drug 145 + food 137 + nhtsa 439). Live refetch of openFDA today: totals 145/137 — identical. 2 FDA recall links resolve to the cited recall_number/product; 2 NHTSA campaign numbers verify via api.nhtsa.gov (right manufacturer). REFETCH-VERIFIED.
Permits: 4/4 sampled record IDs resolve live in the cited ArcGIS layers (ALTR2647398, MMLSR2648437, BRP26-050916, 26400-00740) at real addresses. REFETCH-VERIFIED. Caveat: evidence is counts-only (fetch_meta.json), no raw rows persisted — rows cannot be audited retroactively.
Row-count note: the "722 rows" figure is physical lines; one CSV cell contains an embedded newline. Parsed records = 721, consistent with the md digest.

BUT — provenance layer is fabricated in one place:
- Root LEDGER.csv (EDGAR's) contains hash values that are all wrong: none match the artifacts; one is literally the SHA-1 of empty string (da39a3ee...), two are 32/40-hex values in a sha256 column. All 5 hash claims fail verification.
- evidence/raw/*/filings.sha256 and fetch_meta.json hash the UNCOMPRESSED JSON but the filename says filings.json.gz — `sha256sum -c` fails as written (content is internally consistent, so this is mislabeling, not fabricated content).
- permits' fetch_meta.json "sha256" is a hash of row COUNTS, not of any data — its packaging claim of "SHA-256 integrity" is hollow.

================================================================
2. HARNESS CONVENTIONS
================================================================
Exit codes (spec 0/1/2/3; reference = 0 ok/skip, 1 fetch fatal, 2 honest-zero, 3 anomaly):
- usaspending: 0/1/2/3 COMPLETE
- recalls: 0/1/2 — missing 3 (no anomaly gate)
- edgar: 0/1 only — missing 2 and 3; a 0-row day writes an empty deliverable and returns 0
- permits: 0/1 only — honest-zero returns 0; failure branches at permit_signals.py:437-442 both return 1 (dead distinction); no 3
--allow-empty guard: present in all 4. parse_known_args: all 4. Non-destructive rerun (0-new-row skip): present in all 4 — but see architecture.
EST naming: compliant (UTC-5 derived date label, same convention as reference).
Shared quality/LEDGER.csv: PARTIAL. quality/LEDGER.csv holds usaspending (12) + permits (4) rows; the recalls row is appended with the wrong shape ("recalls-feed" in the award_id column, no trailing newline); EDGAR rows are NOT there at all — that worker created a second root LEDGER.csv with a different schema. No pipeline writes the ledger programmatically; all rows are hand-appended.
Datasheets per AIF spec: PERMITS ✓ all sections. USASPENDING ✓ (naming variants). RECALLS ✓ (variants). EDGAR ✗ — missing "Refresh Schedule", "CANNOT Tell You", "Data Quality" sections entirely.

================================================================
3. TESTS
================================================================
edgar (pipeline/tests/test_edgar_feed.py): 22/22 PASS — but test_does_not_overwrite_without_allow_empty (line 218) is a no-op stub: it writes a file, opens a mock context, and does `pass` with no call and no assertion. It tests nothing.
usaspending (tests/test_feed.py): 13 pass / 4 FAIL — failures are real: asserts against feed/<today>.csv which now contains recalls data (namespace collision made the suite red).
permits (tests/test_permit_signals.py): 10 pass / 6 FAIL — same collision coupling.
recalls (pipeline/tests/test_recalls_feed.py): BROKEN AT ITS COMMITTED LOCATION. PROJECT = Path(__file__).parent.parent resolves to pipeline/, so 9 of 12 static tests look for pipeline/datasheet/, pipeline/quality/, pipeline/feed/ — can never pass as placed. The other 2 call live feed.main() (openFDA + ~248 NHTSA calls, hang >300s) and would mutate real deliverables if new recalls appear mid-run. Never been green as committed.

================================================================
4. ARCHITECTURE — shared feed/ namespace
================================================================
Confirmed collision with real data loss: all four write feed/<date>.csv+md and share one .signal_seen.json. On 2026-12-05 the permits run (4 rows) and usaspending run (12+ rows) wrote first; recalls' run at 15:26 overwrote both with its 721 rows. The 6-line feed/2026-12-04.csv is EDGAR's backfill in the same namespace. Worse: .signal_seen.json marks ~4,830 permit IDs + 16 award IDs + 721 recall keys as seen (5,589 total) — the destroyed rows are now permanently suppressed; rerun cannot recover them.
Secondary collision: data/raw/fetch_meta.json is written by BOTH permits and usaspending (currently holds permits' meta; usaspending's was clobbered).
VERDICT: feed/<feed>/<date>.csv per-feed subdirectories are the correct fix — but insufficient alone. Required: per-feed .signal_seen.json (recalls' "::"-prefixed keys dodge collisions today by luck, not design), per-feed raw evidence dirs (data/raw/<feed>/ or evidence/raw/<feed>/<date>/), and the shared quality/LEDGER.csv kept shared but unified on one schema (suggest date,signal_id,action_taken,contacted,disposition).

================================================================
5. PACKAGING DRAFTS
================================================================
Price tags: present in all 4 (edgar 0.05/0.15/0.50; permits 0.05/0.15; usaspending 0.05/0.15/0.25; recalls 0.03/0.10/0.25).
Honest-zero: usaspending ✓ with verifiable count (33 records as of 2026-12-05 — matches raw evidence). recalls: rule stated, no count. edgar + permits: no honest-zero statement at all.
Invented/unsupported claims:
- recalls draft: "Monthly Subscription — prior 30 days, FULL ARCHIVE" (no archive exists), "Weekly Rollup" (no rollup builder), "~100KB per daily digest" (actual: 412KB md + 316KB csv), "~60s runtime" in datasheet vs "~2 minutes" in packaging.
- edgar draft: "Pro: 2x daily refresh", "Enterprise: intraday/Continuous" — pipeline is single daily run; capability doesn't exist. No honest-zero clause.
- permits draft: "usually ~150–300 rows/day" vs actual run delivering 4 new rows (and delivery model is global seen-state — every buyer after day 1 gets near-empty feeds); "SHA-256 integrity" on a hash of counts.

================================================================
6. CATALOG-CANDIDATES.md — 3 endpoint spot-checks
================================================================
1. Census "free key now REQUIRED (May 2026)": VERIFIED — keyless call returns a "Missing Key" page (sneakily with HTTP 200).
2. CPSC "no pagination, returns ALL matching": VERIFIED — 2026 date range returned 10,111 records / 27.9MB in one response. But the summary table and detail section give DIFFERENT endpoint URLs (…/Recall/Recall vs …/Recall); the table's variant with its param returned 1 record. Fix the URL.
3. Federal Register "per_page max 1000": VERIFIED — per_page=1000 returns 200 with full results.
Parked/blocked flags: internally consistent with the detail sections; Census PARKED-reason independently confirmed. Others (OpenSanctions/HMDA/HUD/OSHA/Ohio/Wikipedia/SE auth states) not independently verified. Doc-quality flags: table lists NHTSA twice (#2, #5), openFDA appears as #1 table + #7 detail and again as BUILD-NEXT #1 despite drug+food already being built into the recalls feed — the "already building" flags are stale.

================================================================
FIX LIST (numbered, in priority order)
================================================================
1. Namespace: move all four to feed/<feed>/<date>.csv + per-feed seen-state + per-feed raw evidence; migrate surviving files. (architecture fix above)
2. Delete/replace the fabricated hash rows in root LEDGER.csv; recompute real SHA-256s or drop the column; fold EDGAR rows into quality/LEDGER.csv and delete the duplicate root LEDGER.csv.
3. Fix recalls test suite PROJECT root (parent.parent → parent.parent.parent or anchor to repo root); remove live main() calls from tests (fixture or mock) so the suite runs offline in <10s and can't mutate deliverables.
4. Give edgar + permits exit codes 2 (honest-zero) and 3 (anomaly); recalls add 3. Match reference semantics exactly.
5. Replace the no-op test_does_not_overwrite_without_allow_empty (edgar) with a real non-destructive test.
6. Fix filings.sha256 label (hash the gz file it names, or rename to filings.json.sha256); stop hashing counts in permits fetch_meta — persist raw rows or drop the integrity claim.
7. Unify quality/LEDGER.csv schema; fix the recalls row shape; add missing EDGAR rows; write rows programmatically from each pipeline's run.
8. Bring datasheet/EDGAR.md to AIF spec (add Refresh Schedule, CANNOT Tell You, Data Quality).
9. Packaging: remove recalls "full archive"/"weekly rollup" claims or build them; add honest-zero clauses + real counts to edgar/permits drafts; correct permits "~150–300 rows" and recalls storage/runtime figures; mark edgar Pro/Enterprise refresh rates as roadmap, not product.
10. CATALOG-CANDIDATES.md: fix CPSC endpoint URL, de-dup NHTSA rows, refresh the openFDA "BUILDING" flags.
11. Rerun permits + usaspending for 2026-12-05 after fix #1 with seen-state surgically removed for the destroyed IDs (or accept the loss and log it) — currently those rows are seen-but-never-delivered.

DEPLOY-BLOCKING (must clear before any x402 listing goes live)
A. Fix #1 — feeds destroy each other's deliverables; two of four 2026-12-05 feeds are already lost.
B. Fix #2 — fabricated ledger hashes violate the honest-ledger rule; nothing ships with invented provenance.
C. Fix #3 — recalls suite can't run; "tests pass" is currently unverifiable for it, and running it risks destroying the 721-row deliverable.
D. Fix #4 — honest-zero must be distinguishable (x402 "serve empty 200" rule depends on it); edgar/permits can't tell a zero day from a good day in exit status.
E. Per-feed seen-state (part of #1) — without it, the global monotonic seen-set permanently suppresses rows buyers never received.
