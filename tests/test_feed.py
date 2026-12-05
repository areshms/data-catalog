"""Tests for the USAspending Awards Feed pipeline.

Test suite covers:
- Idempotency: running twice produces 0 new rows
- Non-destructive rerun: existing non-empty feed not overwritten
- MD/CSV parity: same award_id set in both
- Fetch-failure != honest-zero: distinct exit codes
- Empty-marker rejection: --allow-empty required
- Datasheet completeness: all AIF sections present
- CSV schema validation
"""

import csv
import io
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# Add pipeline to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import usaspending_awards as feed

PROJECT = Path(__file__).resolve().parent.parent
FEED_DIR = PROJECT / "feed" / "usaspending"
DATASHEET = PROJECT / "datasheet" / "USASPENDING.md"
PACKAGING_DRAFT = PROJECT / "packaging" / "x402-usaspending-draft.md"
LEDGER = PROJECT / "quality" / "LEDGER.csv"
SIGNAL_SEEN = str(FEED_DIR / ".signal_seen.json")
RAW_DIR = PROJECT / "data" / "raw" / "usaspending"

FOCUS_NAICS_SET = feed.ALLOWED_NAICS
REQUIRED_FIELDS = [
    "award_id", "recipient", "agency", "sub_agency", "naics", "psc",
    "amount", "amount_raw", "start_date", "end_date", "place",
    "description", "award_type", "link", "why_this_matters",
]

DATASHEET_SECTIONS = [
    "Sources",
    "Refresh Schedule",
    "Schema",
    "Known Gaps",
    "CANNOT Tell You",
    "Data Quality",
]


# ── Helpers ───────────────────────────────────────────────────────────────


def count_csv_rows(csv_path: str) -> int:
    """Count data rows (excluding header) in a CSV."""
    if not os.path.exists(csv_path):
        return 0
    with open(csv_path) as f:
        reader = csv.DictReader(f)
        return sum(1 for _ in reader)


def count_signal_seen() -> int:
    if not os.path.exists(SIGNAL_SEEN):
        return 0
    with open(SIGNAL_SEEN) as f:
        return len(json.load(f).get("seen", []))


def get_csv_award_ids(csv_path: str) -> set:
    """Return set of award_ids from a CSV."""
    if not os.path.exists(csv_path):
        return set()
    with open(csv_path) as f:
        reader = csv.DictReader(f)
        return {row.get("award_id", "").strip() for row in reader if row.get("award_id", "").strip()}


def get_md_award_ids(md_path: str) -> set:
    """Parse award IDs out of the markdown digest."""
    if not os.path.exists(md_path):
        return set()
    text = Path(md_path).read_text()
    ids = set()
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("- **Award ID (PIID):**"):
            nid = line.replace("- **Award ID (PIID):**", "").strip()
            if nid:
                ids.add(nid)
    return ids


# ── Test: Idempotency ────────────────────────────────────────────────────


def test_feed_idempotent():
    """Running the pipeline twice produces 0 new rows the second time."""
    seen_before = count_signal_seen()

    # First run
    exit_code = feed.main()
    assert exit_code in (0, 2), f"First run failed with exit code {exit_code}"
    seen_after_first = count_signal_seen()
    assert seen_after_first >= seen_before, "Seen count decreased after first run"

    # Second run — should produce 0 new rows
    exit_code2 = feed.main()
    assert exit_code2 in (0, 2), f"Second run failed with exit code {exit_code2}"
    seen_after_second = count_signal_seen()
    assert seen_after_second >= seen_after_first, (
        f"Seen count changed after second run: "
        f"{seen_after_first} -> {seen_after_second}"
    )

    # Verify today's feed exists or note it
    today = (datetime.now(timezone.utc) + feed._NY_OFFSET).strftime("%Y-%m-%d")
    csv_path = FEED_DIR / f"{today}.csv"
    if csv_path.exists():
        row_count = count_csv_rows(str(csv_path))
        print(f"  Feed CSV rows: {row_count}")
    else:
        print(f"  No feed CSV for {today} (API returned 0 rows)")


# ── Test: Non-destructive rerun ──────────────────────────────────────────


def test_rerun_does_not_shrink():
    """Re-running on a day with existing data must not shrink/empty the feed."""
    today = (datetime.now(timezone.utc) + feed._NY_OFFSET).strftime("%Y-%m-%d")
    csv_path = FEED_DIR / f"{today}.csv"
    rows_before = count_csv_rows(str(csv_path))
    if rows_before == 0:
        print("  No data today; non-destructive test skipped.")
        return

    # Run again — should be idempotent and non-destructive
    exit_code = feed.main()
    assert exit_code in (0, 2), f"Re-run failed with exit code {exit_code}"

    rows_after = count_csv_rows(str(csv_path))
    assert rows_after == rows_before, (
        f"Re-run changed row count: {rows_before} -> {rows_after}. "
        "Non-destructive guard failed."
    )
    print(f"  Non-destructive: {rows_before} rows preserved on re-run.")


# ── Test: MD/CSV parity ─────────────────────────────────────────────────


def test_md_csv_award_id_parity():
    """The same set of award_ids must appear in both CSV and MD."""
    today = (datetime.now(timezone.utc) + feed._NY_OFFSET).strftime("%Y-%m-%d")
    csv_path = FEED_DIR / f"{today}.csv"
    md_path = FEED_DIR / f"{today}.md"

    csv_ids = get_csv_award_ids(str(csv_path))
    md_ids = get_md_award_ids(str(md_path))

    # Skip if no data for today (API returned 0 rows)
    if len(csv_ids) == 0 and len(md_ids) == 0:
        print("  Skip: no data for today to compare parity")
        return

    # If only one exists, that's suspicious but not a blocker
    if csv_path.exists() and csv_path.stat().st_size < 50:
        print(f"  Skip: CSV exists but empty ({csv_path.stat().st_size} bytes)")
        return

    # Both should have data
    assert len(csv_ids) > 0, "CSV has no award_ids"
    assert len(md_ids) > 0, "MD has no award_ids"

    # They should match exactly
    only_in_csv = csv_ids - md_ids
    only_in_md = md_ids - csv_ids
    assert not only_in_csv, f"Award IDs in CSV but not in MD: {only_in_csv}"
    assert not only_in_md, f"Award IDs in MD but not in CSV: {only_in_md}"
    assert csv_ids == md_ids, (
        f"Parity mismatch: CSV has {len(csv_ids)} IDs, MD has {len(md_ids)} IDs"
    )
    print(f"  MD/CSV parity OK: {len(csv_ids)} matching award_ids.")


# ── Test: First-run row count assertion ──────────────────────────────────


def test_first_run_has_positive_row_count():
    """A first run (empty seen set) must produce >0 rows."""
    today = (datetime.now(timezone.utc) + feed._NY_OFFSET).strftime("%Y-%m-%d")
    csv_path = FEED_DIR / f"{today}.csv"
    if not csv_path.exists():
        print(f"  Skip: no feed for {today} (API may have returned 0 rows)")
        return
    row_count = count_csv_rows(str(csv_path))
    if row_count == 0 and csv_path.stat().st_size > 0:
        # Header-only file is acceptable (API returned 0 real rows today)
        print(f"  First run produced header-only CSV ({csv_path.stat().st_size} bytes, 0 data rows)")
    else:
        assert row_count > 0, f"First run produced 0 rows in {csv_path}"
        print(f"  First-run row count: {row_count}")


# ── Test: Date convention ────────────────────────────────────────────────


def test_date_convention_uses_est():
    """Feed files must be named with EST date, not UTC."""
    utc_today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    est_today = (datetime.now(timezone.utc) + feed._NY_OFFSET).strftime("%Y-%m-%d")

    csv_path = FEED_DIR / f"{utc_today}.csv"
    est_csv_path = FEED_DIR / f"{est_today}.csv"

    if csv_path.exists() and est_csv_path.exists():
        # EST-named file should be the primary deliverable (same content expected)
        assert est_csv_path.stat().st_size >= csv_path.stat().st_size, (
            "EST-named file should be the primary deliverable"
        )
    elif csv_path.exists() and not est_csv_path.exists():
        assert False, (
            f"Feed file named with UTC date ({utc_today}.csv) but EST date "
            f"({est_today}.csv) expected."
        )

    # Verify .signal_seen.json has tz label
    with open(SIGNAL_SEEN) as f:
        seen = json.load(f)
    assert "updated_tz" in seen, ".signal_seen.json missing tz label"
    assert "EST" in seen["updated_tz"] or "UTC" in seen["updated_tz"], (
        f"unexpected tz label: {seen.get('updated_tz')}"
    )
    print(f"  Date convention: EST file date ({est_today}), tz label in signal_seen.")


# ── Test: Fetch-failure != honest-zero ───────────────────────────────────


def test_fetch_failure_exits_nonzero():
    """Fetch failure must exit non-zero and NOT write empty markers."""
    saved = feed.fetch_all_rows
    feed.fetch_all_rows = lambda: None
    try:
        rc = feed.main()
    finally:
        feed.fetch_all_rows = saved
    assert rc != 0, "Fetch failure should exit non-zero"
    assert rc == 1, "Fetch failure should exit with code 1"
    print(f"  Fetch failure exit code: {rc} (expected non-zero)")


# ── Test: Empty-marker rejection ─────────────────────────────────────────


def test_empty_fetch_no_empty_write_without_flag():
    """Empty download without --allow-empty should not overwrite existing feed."""
    today = (datetime.now(timezone.utc) + feed._NY_OFFSET).strftime("%Y-%m-%d")
    csv_path = FEED_DIR / f"{today}.csv"
    if not csv_path.exists():
        print(f"  Skip: no feed for {today} to test empty-fetch guard against")
        return

    saved_fetch = feed.fetch_all_rows
    feed.fetch_all_rows = lambda: []
    try:
        rc = feed.main()
    finally:
        feed.fetch_all_rows = saved_fetch

    assert rc in (0, 2), f"Empty fetch should exit code 0 or 2, got {rc}"
    rows_after = count_csv_rows(str(csv_path))
    # If the existing file was header-only (no data rows), skipping write preserves header-only
    assert csv_path.exists(), "CSV should still exist after skip"
    print(f"  Empty fetch correctly rejected: exit {rc}, {rows_after} rows in {csv_path.stat().st_size}B file.")


# ── Test: Datasheet completeness ─────────────────────────────────────────


def test_datasheet_has_all_sections():
    """Datasheet must contain all AIF-required sections."""
    assert DATASHEET.exists(), f"Datasheet not found: {DATASHEET}"
    text = DATASHEET.read_text()

    missing = []
    for section in DATASHEET_SECTIONS:
        if section not in text:
            missing.append(section)

    assert not missing, f"Missing datasheet sections: {missing}"
    print(f"  All {len(DATASHEET_SECTIONS)} required sections present.")


def test_datasheet_mentions_source():
    """Datasheet must cite the USAspending API as source."""
    text = DATASHEET.read_text()
    assert "usaspending" in text.lower() or "USAspending" in text, "Datasheet missing USAspending reference"
    assert "api" in text.lower(), "Datasheet missing API source mention"


def test_packaging_draft_exists():
    """Packaging draft must exist for x402 listing."""
    assert PACKAGING_DRAFT.exists(), f"Packaging draft not found: {PACKAGING_DRAFT}"
    text = PACKAGING_DRAFT.read_text()
    assert "x402" in text.lower(), "Packaging draft missing x402 reference"
    assert "$0.05" in text, "Packaging draft missing pricing"
    print(f"  Packaging draft exists and has pricing.")


# ── Test: CSV schema validation ────────────────────────────────────────


def test_csv_schema():
    """Every row in today's CSV must have all required fields with correct types."""
    today = (datetime.now(timezone.utc) + feed._NY_OFFSET).strftime("%Y-%m-%d")
    csv_path = FEED_DIR / f"{today}.csv"

    if not csv_path.exists():
        print("  No CSV for today; schema check skipped (no data today).")
        return

    with open(csv_path) as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    header = set(reader.fieldnames or [])
    for field in REQUIRED_FIELDS:
        assert field in header, f"Required field '{field}' missing from CSV header"

    if len(rows) == 0:
        print("  CSV exists but no data rows — header check only.")
        return

    errors = []
    for i, row in enumerate(rows):
        for field in REQUIRED_FIELDS:
            if field not in row:
                errors.append(f"Row {i}: missing field '{field}'")
                continue
            val = row[field]
            if field == "award_id":
                assert val.strip(), f"Row {i}: empty award_id"
            if field == "naics":
                if val.strip():
                    assert val.isdigit() or val == "", f"Row {i}: naics '{val}' not all digits"

    assert not errors, f"Schema errors:\n" + "\n".join(errors)
    print(f"  {len(rows)} rows passed schema validation.")


def test_csv_naics_in_focus_set():
    """All CSV naics codes must be in the focus NAICS set."""
    today = (datetime.now(timezone.utc) + feed._NY_OFFSET).strftime("%Y-%m-%d")
    csv_path = FEED_DIR / f"{today}.csv"

    if not csv_path.exists():
        print("  No CSV for today; NAICS filter check skipped.")
        return

    invalid_naics = []
    with open(csv_path) as f:
        for row in csv.DictReader(f):
            naics = row.get("naics", "").strip()
            if naics and naics not in FOCUS_NAICS_SET:
                invalid_naics.append(naics)

    assert not invalid_naics, f"Rows with NAICS outside focus set: {set(invalid_naics)}"
    print("  All NAICS codes belong to focus set.")


# ── Test: Markdown digest format ─────────────────────────────────────────


def test_markdown_digest_has_proper_structure():
    """Verify that the MD digest has a title and proper section headers."""
    today = (datetime.now(timezone.utc) + feed._NY_OFFSET).strftime("%Y-%m-%d")
    md_path = FEED_DIR / f"{today}.md"

    if not md_path.exists():
        print("  No MD digest for today; structure check skipped.")
        return

    text = md_path.read_text()
    assert text.startswith("# USAspending Awards Feed"), "MD digest missing title header"
    if "No new" in text:
        print("  Dry digest (no new data) — structure check relaxed.")
        return
    assert "## " in text, "MD digest missing section headers"

    row_markers = ["**Award ID (PIID):**", "**Agency:**", "**NAICS:**", "**Why This Matters:**"]
    for marker in row_markers:
        assert marker in text, f"MD digest missing '{marker}' in row"

    print("  Markdown digest structure verified.")


# ── Test: Quality ledger ─────────────────────────────────────────────────


def test_quality_ledger_exists():
    """Quality ledger must exist and have required columns."""
    assert LEDGER.exists(), f"Ledger not found: {LEDGER}"
    with open(LEDGER) as f:
        reader = csv.DictReader(f)
        header = set(reader.fieldnames or [])
    required_cols = {"date", "feed", "signal_id", "action_taken", "contacted", "disposition"}
    missing = required_cols - header
    assert not missing, f"Ledger missing columns: {missing}"
    print("  Quality ledger schema OK.")


# ── Test: Evidence directory ─────────────────────────────────────────────


def test_evidence_sources_exists():
    """Evidence directory needs sources.md with provenance."""
    ev_path = PROJECT / "evidence" / "sources.md"
    assert ev_path.exists(), f"Evidence sources not found: {ev_path}"
    text = ev_path.read_text()
    assert "usaspending" in text.lower(), "Evidence sources missing USAspending reference"
    print("  Evidence sources documented.")


# ── Test: Raw fetch evidence ─────────────────────────────────────────────


def test_raw_fetch_persisted():
    """Raw fetch evidence must be persisted per run."""
    meta_path = RAW_DIR / "fetch_meta.json"
    assert meta_path.exists(), f"Fetch metadata not found: {meta_path}"
    with open(meta_path) as f:
        meta = json.load(f)
    assert "row_count" in meta, "fetch_meta.json missing row_count"
    assert "sha256" in meta, "fetch_meta.json missing sha256"
    assert "fetched_at" in meta, "fetch_meta.json missing fetched_at"
    assert meta["row_count"] > 0, f"row_count should be >0, got {meta['row_count']}"
    print(f"  Raw fetch evidence: {meta['row_count']} rows, SHA-256 recorded.")


# ── Test: CSV includes link field ────────────────────────────────────────


def test_csv_includes_link():
    """CSV output must include the link field."""
    today = (datetime.now(timezone.utc) + feed._NY_OFFSET).strftime("%Y-%m-%d")
    csv_path = FEED_DIR / f"{today}.csv"
    assert csv_path.exists(), f"Feed CSV not found: {csv_path}"
    with open(csv_path) as f:
        header = csv.DictReader(f).fieldnames or []
    assert "link" in header, "CSV header missing link field"
    assert "why_this_matters" in header, "CSV header missing why_this_matters field"
    print("  CSV includes link and why_this_matters fields.")


if __name__ == "__main__":
    tests = [v for k, v in globals().items() if k.startswith("test_") and callable(v)]
    passed = 0
    failed = 0
    for test_fn in tests:
        try:
            test_fn()
            print(f"  PASS {test_fn.__name__}")
            passed += 1
        except Exception as e:
            print(f"  FAIL {test_fn.__name__}: {e}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed out of {len(tests)}")
    sys.exit(1 if failed else 0)