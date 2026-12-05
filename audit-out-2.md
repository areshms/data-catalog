Drill leg 3 complete. All verification below is against the live tree at 46dca5e + 3 uncommitted file changes, with live refetches against USAspending and both ArcGIS layers. Index coverage: clean on all 8 code files relied on (codebase-memory, best-effort caveat).

================================================================
VERDICT: NOT DEPLOY-CLEAN — 4 deploy-blocking items (2 hard, 2 gate).
8 of 11 fixes cleared; fixes 5 (exit codes) and 6 (edgar test) NOT applied; fixes 2 and 8 partially.
================================================================

11-FIX SCOREBOARD
T1 namespaces + per-feed seen        CLEARED  feed/{edgar,permits,recalls,usaspending}/, each with .signal_seen.json nested {seen, updated} (+updated_tz on 2). Root feed/.signal_seen.json deleted in git. data/raw/{permits,usaspending}/fetch_meta.json now per-feed; evidence/raw/edgar/<date>/ split. Deliverables: edgar 5, permits 2372, recalls 721, usaspending 33 rows.
T2 root LEDGER deleted + one schema  PARTIAL  Root LEDGER.csv deleted (git 46dca5e). quality/LEDGER.csv header unified and all 4 pipelines now write it programmatically — BUT the writer joins 3 sample IDs with ", " unquoted (permit_signals.py:500, usaspending_awards.py:405, edgar_filings.py:578), so every run with >=2 new rows emits an 8-column row. 2 of 28 rows malformed today (lines 27, 29). Plus hygiene: "unknown" feed row, glued "code enforcement2026-12-05", 2 duplicate rows, 8 hand-written edgar rows citing pre-namespace paths, and no recalls row at all.
T3 no fabricated hashes              CLEARED  Recomputed 7 claims, 6 verify: edgar filings.sha256 x2 = sha(gz) MATCH; edgar fetch_meta x2 MATCH; permits csv_sha256 = sha(feed CSV) MATCH (counts-hash gone); usaspending fetch_meta = sha256(json.dumps(result,sort_keys)) MATCH — recomputable exactly from latest.json. Ledger has no hash column. One caveat (new find N1): data/raw/company_tickers.sha256 hashes the ephemeral download text (edgar_filings.py:108 hashes text, then :109-110 re-serializes to cache) — matches nothing stored, unverifiable by construction. Same class as leg-2's mislabeling; nothing invented.
T4 recalls tests offline+fast        CLEARED  73 passed in 8.27s. PROJECT anchored to repo root (test_recalls_feed.py:21). The single main() call stubs fetch_all_sources -> None and exits 1 before any write. No live FDA/NHTSA traffic.
T5 exit codes 0/1/2/3                NOT CLEARED (permits). usaspending 0/1/2/3 ✓ reference order (anomaly before guard). edgar/recalls 0/1/2/3 present but exit-3 is masked: the non-destructive guard returns 0 first whenever a deliverable exists (edgar_filings.py:550 vs :553; recalls_feed.py:509 vs :513). permits has NO return 3 anywhere — its comment (:433-435) and BUILD-LOG claim one that doesn't exist — and its anomaly case (sources returned rows, all seen) with no prior file falls through to Persist: writes an EMPTY deliverable, exits 0. Leg-2 blocker D unresolved.
T6 real non-destructive test (edgar)  NOT CLEARED. test_edgar_feed.py:218 is still the stub — ends in `try: pass finally:` with "skip for now". Zero calls, zero asserts. Recalls also keeps a `pass` stub (test_non_destructive_start). Guard code exists and reads correctly (edgar_filings.py:535-550) but has no test coverage.
T7 datasheet/EDGAR.md sections        CLEARED  Refresh Schedule (:55), CANNOT Tell You (:63), Data Quality (:73) — substantive, incl. "No full archive" honesty.
T8 packaging honesty                  NOT CLEARED. Honest-zero clauses present in all 4 ✓. Cleared: recalls FULL ARCHIVE gone; edgar Pro/Enterprise marked (ROADMAP); permits row-rate no longer 150–300; recalls SIZE ~412/316KB vs actual 420,098/320,385 bytes ✓; runtime 2min consistent ✓. But nonexistent-product residue: usaspending draft sells "Weekly Rollup" (no rollup builder) and "Custom NAICS Slice" (pipeline is fixed-NAICS, usaspending_awards.py:98) — unmarked; permits sells "Weekly custom slice: any city, ZIP, permit type, keyword" (3 fixed sources, no query machinery); recalls "Weekly/Monthly pass" needs retained history (1 day exists). Also both edgar+permits honest-zero clauses say "returns a header-only CSV" — both return 2 BEFORE any write; zero-day deliverable behavior misdescribed.
T9 CPSC URL + no dup NHTSA            CLEARED  Table + detail now agree on /RestWebServices/Recall with RecallDateRange and an explicit "NOT /Recall/Recall" note. NHTSA: one table row, one detail section. openFDA marked BUILT.
T10 usaspending refetch-consistent    CLEARED  Live pipeline-identical query today returns 33 raw rows (= deliverable count). 2/2 spot-checks match exactly: 36C24627C0004 JETT'S SPECIALTY CONTRACTING $11,599,935.00 / 124PCA27F0013 ETTM JV LLC $366,281.90 — recipient + amount identical to feed rows. All 12 previously-destroyed award IDs are re-delivered inside the 33.
T11 permits seen/deliverable model    CLEARED with one caveat. 4830 seen = 2458 carried-over + 2372 delivered; 2372/2372 delivered IDs ∈ seen, all unique; Columbus 1622 + Cleveland 750 = 2372 verified in-file; fetch_meta row_count 2372 matches. Model = cumulative per-feed seen-set + delta deliverable, as intended. Caveat: the 4 rows destroyed on 12-05 (ALTR2647398, MMLSR2648437, BRP26-050916, 26400-00740) are in the carried-over seen but in no deliverable — leg-2 fix #11's "accept the loss" path, only logged obliquely (BUILD-LOG FIX 11 doesn't name them).

DEPLOY-BLOCKING (not empty)
B1 [hard] permits exit-code gap — no exit 3 + anomaly day writes an empty deliverable and exits 0 (permit_signals.py:433-462). Also align edgar/recalls so the anomaly gate runs before the non-destructive guard (usaspending's order is the reference).
B2 [hard] nonexistent-product claims still priced in 3 of 4 drafts — usaspending Weekly Rollup + Custom NAICS Slice, permits custom slice, recalls date-range passes with 1 day retained. Mark (ROADMAP) or remove, same as edgar's tiers.
B3 [gate] non-destructive guard untested — edgar stub at test_edgar_feed.py:218 + recalls stub; the control that prevents repeat deliverable destruction has zero coverage.
B4 [gate] ledger writer emits schema-breaking rows on every multi-row run (unquoted commas). One-line fix (csv writer or quoted field); also drop the 4 dead rows and add the missing recalls record.

NEW FINDS
N1 company_tickers.sha256 unverifiable by construction (see T3).
N2 edgar/recalls exit-3 masking (see T5) — divergence from the usaspending reference order.
N3 LEDGER hygiene: feed="unknown" row (69056727P000001), glued disposition, 2 duplicate "0 new contract awards" rows, edgar hand-rows citing pre-namespace paths.
N4 recalls seen contains bare key "drug::" — 2 rows (1 drug, 1 food) have empty recall_number and collapse to a prefix-only dedup key.
N5 no feed/edgar/2026-12-05.csv although evidence/raw/edgar/2026-12-05/ holds 5 filings — consistent with the backfill being labeled 12-04, but undocumented.
N6 BUILD-LOG drift: FIX 4 claims permits exit 3 (false); FIX 11 narrative ("re-running live APIs was not possible", "2405 IDs kept intact") contradicts the committed end state (33-row live regen, seen rebuilt to exactly 33, old 2405-ID state in .signal_seen.json.backup-1205).
N7 CATALOG-CANDIDATES residual: two "### 6" sections, no "### 9", "Top 8" table has 7 rows and a blank line splits it, 3 detail headers still say "BUILDING" (EDGAR, USAspending, NHTSA — all shipped).
N8 cosmetic: edgar draft cites stale feed/YYYY-MM-DD.csv path; permits "typical daily volume observed: 4 rows" stale vs the surviving 2372-row run (conservative direction).
N9 (positive) the post-commit usaspending rerun at 16:25:30Z hit the non-destructive skip: the 33-row CSV is byte-identical to the committed one (not in git status), only seen/fetch_meta re-stamped. Live proof the guard works in usaspending — which sharpens B3: it works, it's just untested everywhere else.

PER-FEED VERDICTS
usaspending  READY — best of the four. Only shared gates (B2 for its own draft tiers, B4) hold it.
permits      HOLD — B1 directly; 4-row accepted loss needs a log line with IDs.
edgar        HOLD (gate-only) — code/hashes/datasheet clean; B3 + B4; watch N2/N5.
recalls      HOLD (gate-only) — suite green and offline, 721=721 seen/deliverable coherent; B2's date-range passes + B3 + B4; N4 dedup keys.

Decision point: B1 and B2 must clear before any x402 listing goes live; B3/B4 are small (a real test, a quoting fix) and I'd clear them in the same pass since the leg-2 standard is that the ledger and the guard both hold. If you want the 4 destroyed permits rows logged as accepted loss by ID, say so and I'll draft the log line for approval — no file edits made this session.
