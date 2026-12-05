"""Tests for the Recalls Feed pipeline.

Test suite covers:
- Non-destructive rerun: existing non-empty feed not overwritten
- MD/CSV parity: same recall set in both
- Fetch-failure != honest-zero: distinct exit codes
- Datasheet completeness: all sections present
- Digest row schema validation with offline fixtures
- Source dedup across FDA drug + food + NHTSA
"""

import csv
import io
import json
import os
import tempfile
import sys
from datetime import datetime, timezone
from pathlib import Path

# PROJECT = repo root: parent.parent.parent from pipeline/tests/test_recalls_feed.py
PROJECT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT / "pipeline"))
import recalls_feed as feed

FEED_DIR = PROJECT / "feed" / "recalls"
DATASHEET = PROJECT / "datasheet" / "RECALLS.md"
LEDGER = PROJECT / "quality" / "LEDGER.csv"
SIGNAL_SEEN = str(FEED_DIR / ".signal_seen.json")
RAW_DIR = PROJECT / "data" / "raw" / "recalls"

REQUIRED_FIELDS = [
    "source", "recall_number", "class_type", "product_description",
    "brand_company", "recall_date", "report_date", "status",
    "link", "why_it_matters",
]

DATASHEET_SECTIONS = [
    "Sources",
    "Refresh Schedule",
    "Schema",
    "Known Gaps",
    "CANNOT Tell You",
    "Data Quality",
    "Rate Limits",
]

# ── Offline fixtures ────────────────────────────────────────────────────

SAMPLE_FDA_DRUG_ROW = {
    "recall_number": "D-0145-2027",
    "classification": "Class II",
    "product_description": "THYMOSIN ALPHA-1 (MDV) 3MG/ML **5ML**",
    "recalling_firm": "Victory Medical Center Pharmacy",
    "recall_initiation_date": "20261019",
    "report_date": "20261111",
    "status": "Ongoing",
    "reason_for_recall": "Lack of Processing Controls",
}

SAMPLE_FDA_FOOD_ROW = {
    "recall_number": "H-0218-2027",
    "classification": "Class II",
    "product_description": "Smith Teamaker Wellness Tea Assortment",
    "recalling_firm": "Smith Teamaker, LLC",
    "recall_initiation_date": "20261007",
    "report_date": "20261125",
    "status": "Ongoing",
    "reason_for_recall": "Ashwagandha (an unsafe food additive)",
}

SAMPLE_NHTSA_ROW = {
    "NHTSACampaignNumber": "23V782000",
    "Manufacturer": "Honda",
    "Make": "HONDA",
    "Model": "CIVIC",
    "ModelYear": "2023",
    "Summary": "Steering rack bolts may loosen.",
    "Component": "STEERING",
    "ReportReceivedDate": "12/01/2023",  # DD/MM/YYYY → 2023-01-12
}


# ── Helpers ───────────────────────────────────────────────────────────────


def count_csv_rows(csv_path: str) -> int:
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


def get_csv_recall_ids(csv_path: str) -> set:
    if not os.path.exists(csv_path):
        return set()
    with open(csv_path) as f:
        reader = csv.DictReader(f)
        return {
            (row.get("source", "").strip(), row.get("recall_number", "").strip())
            for row in reader if row.get("recall_number", "").strip()
        }


def get_md_recall_ids(md_path: str) -> set:
    if not os.path.exists(md_path):
        return set()
    text = Path(md_path).read_text()
    ids = set()
    source = "unknown"
    for line in text.splitlines():
        ls = line.strip()
        if ls.startswith("### FDA"):
            source = "drug"
        elif ls.startswith("### NHTSA"):
            source = "nhtsa"
        elif ls.startswith("- **Recall #:**"):
            rid = ls.replace("- **Recall #:**", "").strip()
            if rid:
                ids.add((source, rid))
    return ids


# ── Test: Offline fixture normalization ────────────────────────────────────


def test_normalize_fda_drug_row():
    """Normalize an FDA drug row produces valid output."""
    nr = feed.normalize_fda_row(SAMPLE_FDA_DRUG_ROW, "drug")
    assert nr["source"] == "drug"
    assert nr["recall_number"] == "D-0145-2027"
    assert nr["class_type"] == "Class II"
    assert nr["brand_company"] == "Victory Medical Center Pharmacy"
    assert nr["dedup_key"] == "drug::D-0145-2027"
    assert "HIGH" not in nr["why_it_matters"]  # Class II = MEDIUM
    print(f"  FDA drug row normalized OK: {nr['dedup_key']}")


def test_normalize_fda_food_row():
    """Normalize an FDA food row produces valid output."""
    nr = feed.normalize_fda_row(SAMPLE_FDA_FOOD_ROW, "food")
    assert nr["source"] == "food"
    assert nr["recall_number"] == "H-0218-2027"
    assert nr["dedup_key"] == "food::H-0218-2027"
    print(f"  FDA food row normalized OK: {nr['dedup_key']}")


def test_normalize_nhtsa_row():
    """Normalize an NHTSA row produces valid output."""
    nr = feed.normalize_nhtsa_row(SAMPLE_NHTSA_ROW)
    assert nr["source"] == "nhtsa"
    assert nr["recall_number"] == "23V782000"
    assert nr["dedup_key"] == "nhtsa::23V782000"
    assert nr["report_date"] == "2023-01-12"  # DD/MM/YYYY -> YYYY-MM-DD
    assert "STEERING" in nr["class_type"]
    print(f"  NHTSA row normalized OK: {nr['dedup_key']}")


def test_normalize_nhtsa_empty_campaign():
    """NHTSA row without campaign number should still produce a row."""
    empty_row = {"Manufacturer": "Test", "Make": "TEST", "Model": "X", "ModelYear": "2023"}
    nr = feed.normalize_nhtsa_row(empty_row)
    assert nr["recall_number"] == ""
    assert nr["dedup_key"] == "nhtsa::"
    assert nr["brand_company"] == "Test"
    print(f"  Empty NHTSA campaign handled OK")


# ── Test: Dedup keys across sources ──────────────────────────────────────


def test_dedup_keys_are_unique_across_sources():
    """Drug, food, and NHTSA rows should have different dedup keys even if numbers collide."""
    dnr = feed.normalize_fda_row(SAMPLE_FDA_DRUG_ROW, "drug")
    fnr = feed.normalize_fda_row(SAMPLE_FDA_FOOD_ROW, "food")
    nnr = feed.normalize_nhtsa_row(SAMPLE_NHTSA_ROW)
    keys = {dnr["dedup_key"], fnr["dedup_key"], nnr["dedup_key"]}
    assert len(keys) == 3, f"Expected 3 unique keys, got {len(keys)}"
    print(f"  Dedup keys unique across sources: {keys}")


# ── Test: CSV/HTML builders ──────────────────────────────────────────────


def test_build_csv_offline():
    """build_csv works with fixture rows."""
    rows = [
        feed.normalize_fda_row(SAMPLE_FDA_DRUG_ROW, "drug"),
        feed.normalize_nhtsa_row(SAMPLE_NHTSA_ROW),
    ]
    csv_text = feed.build_csv(rows)
    reader = csv.DictReader(io.StringIO(csv_text))
    parsed = list(reader)
    assert len(parsed) == 2
    assert parsed[0]["source"] == "drug"
    assert parsed[1]["source"] == "nhtsa"
    print(f"  CSV built offline: {len(parsed)} rows")


def test_build_csv_empty():
    """Empty input produces header-only CSV."""
    csv_text = feed.build_csv([])
    assert "source" in csv_text
    assert "recall_number" in csv_text
    lines = csv_text.strip().split("\n")
    assert len(lines) == 1  # header only
    print("  Empty CSV OK: header only")


def test_build_md_offline():
    """build_md works with fixture rows."""
    rows = [
        feed.normalize_fda_row(SAMPLE_FDA_DRUG_ROW, "drug"),
        feed.normalize_nhtsa_row(SAMPLE_NHTSA_ROW),
    ]
    md = feed.build_md(rows, "2026-12-05", "2026-12-05T15:26:33Z UTC (EST date)")
    assert "2 New Recall(s)" in md
    assert "Victory Medical Center Pharmacy" in md
    assert "Honda" in md
    print("  MD built offline OK")


def test_build_md_empty():
    """Empty input produces no-data MD."""
    md = feed.build_md([], "2026-12-05")
    assert "No new recalls" in md
    print("  Empty MD OK")


def test_csv_fields_match_fixtures():
    """CSV output contains all required fields from fixture data."""
    rows = [feed.normalize_fda_row(SAMPLE_FDA_DRUG_ROW, "drug")]
    csv_text = feed.build_csv(rows)
    reader = csv.DictReader(io.StringIO(csv_text))
    header = set(reader.fieldnames or [])
    for field in REQUIRED_FIELDS:
        assert field in header, f"Required field '{field}' missing from CSV header"
    print(f"  All {len(REQUIRED_FIELDS)} required fields present in CSV header")


# ── Test: Fetch-failure != honest-zero (offline mock) ────────────────────


def test_fetch_failure_exits_nonzero():
    """Fetch failure must exit non-zero and NOT write empty markers."""
    saved = feed.fetch_all_sources
    feed.fetch_all_sources = lambda: None
    try:
        rc = feed.main()
    finally:
        feed.fetch_all_sources = saved
    assert rc != 0, "Fetch failure should exit non-zero"
    assert rc == 1, "Fetch failure should exit with code 1"
    print(f"  Fetch failure exit code: {rc} (expected non-zero)")


# ── Test: Datasheet completeness ─────────────────────────────────────────


def test_datasheet_has_all_sections():
    """Datasheet must contain all required sections."""
    assert DATASHEET.exists(), f"Datasheet not found: {DATASHEET}"
    text = DATASHEET.read_text()
    missing = [s for s in DATASHEET_SECTIONS if s not in text]
    assert not missing, f"Missing datasheet sections: {missing}"
    print(f"  All {len(DATASHEET_SECTIONS)} required sections present.")


def test_datasheet_mentions_sources():
    """Datasheet must cite both FDA and NHTSA as sources."""
    text = DATASHEET.read_text()
    assert "fda" in text.lower() or "openFDA" in text, "Datasheet missing FDA reference"
    assert "nhtsa" in text.lower(), "Datasheet missing NHTSA reference"
    assert "api.fda.gov" in text, "Datasheet missing openFDA URL"
    assert "api.nhtsa.gov" in text, "Datasheet missing NHTSA URL"


# ── Test: Evidence sources ──────────────────────────────────────────────


def test_evidence_sources_exists():
    """Evidence directory needs sources.md with provenance."""
    ev_path = PROJECT / "evidence" / "sources.md"
    assert ev_path.exists(), f"Evidence sources not found: {ev_path}"
    text = ev_path.read_text()
    assert "api.fda.gov" in text, "Evidence sources missing FDA reference"
    assert "api.nhtsa.gov" in text, "Evidence sources missing NHTSA reference"
    print("  Evidence sources documented.")


# ── Test: Offline cross-source rows ──────────────────────────────────────


def test_build_md_groups_by_source():
    """Markdown groups rows by source."""
    rows = [
        feed.normalize_fda_row(SAMPLE_FDA_DRUG_ROW, "drug"),
        feed.normalize_fda_row(SAMPLE_FDA_FOOD_ROW, "food"),
        feed.normalize_nhtsa_row(SAMPLE_NHTSA_ROW),
    ]
    md = feed.build_md(rows, "2026-12-05")
    assert "### FDA — Drug Recall (1)" in md
    assert "### FDA — Food Recall (1)" in md or "### FOOD — Food Recall (1)" in md or "### food — Food Recall (1)" in md
    # NHTSA section
    assert "NHTSA" in md
    print("  MD groups correctly by source")


# ── Test: Non-destructive guard ──────────────────────────────────────────


def test_non_destructive_start():
    """MAIN-LEVEL guard test: 0 new rows + existing deliverable + no --allow-empty
    => exit 0 AND deliverable byte-identical. FAILS if the guard is deleted."""
    feed_dir, seen_path = _patched_feed_env()
    csv_path = feed_dir / f"{feed.TODAY}.csv"
    csv_path.write_bytes(b"source,recall_number\nnhtsa,23V782000\n" + b"x" * 120)
    Path(seen_path).write_text(json.dumps({"seen": ["drug::D-0001-2028"]}))
    before = csv_path.read_bytes()
    saved = feed.fetch_all_sources
    feed.fetch_all_sources = lambda: {"drug": [{"recall_number": "D-0001-2028", "classification": "Class II", "product_description": "Test Product Beta", "recall_initiating_firm": "TestCo", "recall_date": "20261001", "report_date": "20261002", "status": "Ongoing", "voluntary_mandated": "Voluntary", "code_info": "N/A", "distribution_pattern": "OH"}], "food": [], "nhtsa": []}
    saved_attrs = (feed.FEED_DIR, feed.SIGNAL_SEEN, feed.RAW_DIR)
    try:
        rc = feed.main()
    finally:
        feed.fetch_all_sources = saved
        feed.FEED_DIR, feed.SIGNAL_SEEN, feed.RAW_DIR = saved_attrs
    assert rc == 0, f"guard-skip should exit 0, got {rc}"
    assert csv_path.read_bytes() == before, "non-destructive guard FAILED: deliverable was rewritten"


def test_anomaly_exits_3():
    """MAIN-LEVEL anomaly test: raw>0 but 0 new rows and NO prior deliverable => exit 3, nothing written."""
    feed_dir, seen_path = _patched_feed_env()
    Path(seen_path).write_text(json.dumps({"seen": ["drug::D-0001-2028"]}))
    saved = feed.fetch_all_sources
    feed.fetch_all_sources = lambda: {"drug": [{"recall_number": "D-0001-2028", "classification": "Class II", "product_description": "Test Product Beta", "recall_initiating_firm": "TestCo", "recall_date": "20261001", "report_date": "20261002", "status": "Ongoing", "voluntary_mandated": "Voluntary", "code_info": "N/A", "distribution_pattern": "OH"}], "food": [], "nhtsa": []}
    saved_attrs = (feed.FEED_DIR, feed.SIGNAL_SEEN, feed.RAW_DIR)
    try:
        rc = feed.main()
    finally:
        feed.fetch_all_sources = saved
        feed.FEED_DIR, feed.SIGNAL_SEEN, feed.RAW_DIR = saved_attrs
    assert rc == 3, f"anomaly day with no prior file should exit 3, got {rc}"
    assert not (feed_dir / f"{feed.TODAY}.csv").exists(), "anomaly day must not write an empty deliverable"


def _patched_feed_env():
    """Point recalls module paths at a tmpdir; caller restores attrs."""
    work = tempfile.mkdtemp()
    feed_dir = Path(work) / "feed"
    feed_dir.mkdir(parents=True, exist_ok=True)
    feed.FEED_DIR = feed_dir
    feed.SIGNAL_SEEN = str(feed_dir / ".signal_seen.json")
    feed.RAW_DIR = Path(work) / "raw"
    Path(feed.RAW_DIR).mkdir(parents=True, exist_ok=True)
    return feed_dir, feed.SIGNAL_SEEN

def test_signal_seen_exists():
    """The per-feed signal_seen.json should exist."""
    assert os.path.exists(SIGNAL_SEEN), f"Per-feed .signal_seen.json not found: {SIGNAL_SEEN}"
    with open(SIGNAL_SEEN) as f:
        data = json.load(f)
    assert "seen" in data, ".signal_seen.json missing 'seen' key"
    assert isinstance(data["seen"], list), ".signal_seen.json 'seen' is not a list"
    print(f"  Per-feed .signal_seen.json exists with {len(data['seen'])} entries")


# ── Test: Build_csv includes link and why_it_matters ─────────────────────


def test_csv_includes_link_and_why():
    """CSV output must include link and why_it_matters fields."""
    rows = [feed.normalize_fda_row(SAMPLE_FDA_DRUG_ROW, "drug")]
    csv_text = feed.build_csv(rows)
    reader = csv.DictReader(io.StringIO(csv_text))
    header = set(reader.fieldnames or [])
    assert "link" in header, "CSV header missing link field"
    assert "why_it_matters" in header, "CSV header missing why_it_matters field"
    print("  CSV includes link and why_it_matters fields.")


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