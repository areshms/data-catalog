CATALOG RE-AUDIT (leg 5 — final) @ 5eef76a (07aaf71+). No file edits; all mutation work done in a scratch copy under .hermes/cache/scratch.

ITEM RESULTS

(1) B3 — PASS, mutation-verified live by me.
Tests exist as claimed: TestMainLevelGuards::test_non_destructive_no_overwrite + ::test_anomaly_exits_3 (pipeline/tests/test_edgar_feed.py), test_non_destructive_start + test_anomaly_exits_3 (pipeline/tests/test_recalls_feed.py). All four call main() with tmp-path-patched module attrs (FEED_DIR/RAW_DIR/EVIDENCE_DIR/SIGNAL_SEEN) and stubbed fetch (fetch_ticker_rows / fetch_all_sources). Guards are real in code: edgar anomaly return 3 at pipeline/edgar_filings.py:538, non-destructive return 0 at :565; recalls anomaly at pipeline/recalls_feed.py:512, non-destructive at :525 — both in the reference order (anomaly first).
Live mutation run (scratch copy, repo pristine copy compared byte-for-byte): deleting each guard individually —
  edgar-anomaly ............ test FAILS (good)
  edgar-non-destructive .... test FAILS (good)
  recalls-anomaly .......... test FAILS (good)
  recalls-non-destructive .. test FAILS (good)
pytest over find . -name 'test_*.py' -q: 76 passed in 7.74s (expected 76). Post-restore copy: 76 passed.

(2) B4 — PASS. quality/LEDGER.csv: 27 rows, header is the exact 6 fields (date, feed, signal_id, action_taken, contacted, disposition), every row has 6 non-null fields via csv.DictReader, zero 'unknown' feeds, zero duplicate (date,feed,signal_id) tuples and zero identical rows. recalls rows present: honest-zero "0 new recall rows" + "721 rows recorded: FDA drug 145 + food 137 + NHTSA 439".

(3) N1 — PASS. Recomputed sha256 over data/raw/company_tickers.json.gz bytes = c8f3f8fa8cae40c5ced09a82c51a67b76650edcdce06f66d281d62f62d0fa5c6, byte-identical to data/raw/company_tickers.sha256.

(4) N4 — PASS (one benign note). feed/recalls/.signal_seen.json: 719 keys, zero bare-prefix keys of any kind (drug::/food::/nhtsa:: all absent). Hash derivation live-verified per code: normalize_fda_row with empty recall_number yields drug::__<sha256(product)[:16]> exactly (pipeline/recalls_feed.py:257), e.g. drug::__cec1fc16e65467d1.
  Note (not blocking): the 2 CSV rows with empty recall_number (1 drug — Succinylcholine, 1 food — Sanniu biscuits) had their bare keys purged but their hash replacements were not backfilled into seen (0 hash keys present). Effect: next run reports those 2 rows as new once, then records them under hash keys — self-healing, no bare-key regression.

(5) N7/N8 — PASS. CATALOG-CANDIDATES Top 8 table: exactly 10 lines = header + 1 separator + 8 data rows; every line has exactly 9 pipes; no blank line inside the table; zero stray |--- lines. BUILD-LOG.md contains "76/76 pass ✓ (mutant-verified: deleting the non-destructive guard FAILS its main()-level test in edgar + r…)".

DEPLOY-BLOCKING LIST: EMPTY.

FINAL PER-FEED VERDICTS
  usaspending .... READY (2026-12-05 live-regenerated, 33 rows, 12 ledger signals)
  permits ........ COMMIT (4 signals recorded, honest pipeline rows)
  edgar .......... COMMIT (guard tests mutation-verified, 5-row demo deliverable + 22 tests, guard kills all 2)
  recalls ........ COMMIT (721 rows, seen-state clean of bare keys, guard kills all 2)

Ship it. Only residual is the 2-row one-time repeat on the next recalls run (backfill those two hash keys into .signal_seen.json at next run's save — or leave it; it costs nothing).
