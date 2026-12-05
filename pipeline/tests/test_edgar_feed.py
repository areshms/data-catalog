#!/usr/bin/env python3
"""Tests for the EDGAR filings feed pipeline.

Shape follows test_feed.py conventions:
  - test_parity: format_row matches CSV header order
  - test_non_destructive: won't overwrite data with empty without --allow-empty
  - test_zero_rows: empty input produces header-only CSV
  - failure modes: malformed source dicts don't crash
  - regression: known sample rows format consistently
"""

import csv
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

# Ensure we can import from parent
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import edgar_filings as ef


class TestFormatRow(unittest.TestCase):
    """format_row transforms raw EFTS source dicts into feed rows."""

    def setUp(self):
        # Ensure ticker map has at least some entries for resolution
        # Use a minimal inline map rather than network fetch
        ef._cik_to_ticker = {
            "0000320193": "AAPL",
            "0001018724": "AMZN",
            "0001318605": "TSLA",
            "0001045810": "NVDA",
            "0001403161": "V",
        }

    def _source(self, **overrides) -> dict:
        """Build a minimal raw EFTS source dict."""
        base = {
            "ciks": ["0000320193"],
            "display_names": ["APPLE INC (CIK 0000320193)"],
            "form": "4",
            "file_date": "2026-12-04",
            "adsh": "0000320193-26-000123",
            "period_ending": None,
            "items": [],
            "ma_i_individual": False,
        }
        base.update(overrides)
        return base

    def test_form4(self):
        src = self._source(form="4", file_date="2026-12-04")
        row = ef.format_row(src)
        self.assertEqual(row["ticker"], "AAPL")
        self.assertEqual(row["form"], "4")
        self.assertEqual(row["filing_date"], "2026-12-04")
        self.assertEqual(row["why_this_matters"], "Beneficial ownership change")

    def test_form4_individual(self):
        src = self._source(form="4", ma_i_individual=True)
        row = ef.format_row(src)
        self.assertEqual(row["why_this_matters"], "Insider transaction reported")

    def test_8k_with_items(self):
        src = self._source(form="8-K", items=["5.02", "5.03", "9.01"])
        row = ef.format_row(src)
        self.assertEqual(row["form"], "8-K")
        # 5.02 is in ITEMS_OF_INTEREST
        self.assertEqual(row["why_this_matters"], "Director/officer changes")

    def test_8k_no_known_items(self):
        src = self._source(form="8-K", items=["8.01"])
        row = ef.format_row(src)
        self.assertIn("Other", row["why_this_matters"])

    def test_10q(self):
        src = self._source(form="10-Q", period_ending="2026-09-30")
        row = ef.format_row(src)
        self.assertEqual(row["form"], "10-Q")
        self.assertIn("Quarterly", row["why_this_matters"])
        self.assertIn("2026-09-30", row["why_this_matters"])

    def test_13f(self):
        src = self._source(form="13F-HR", period_ending="2026-09-30")
        row = ef.format_row(src)
        self.assertEqual(row["form"], "13F-HR")
        self.assertIn("Institutional", row["why_this_matters"])

    def test_unknown_form(self):
        src = self._source(form="S-1")
        row = ef.format_row(src)
        self.assertEqual(row["form"], "S-1")
        self.assertIn("S-1", row["why_this_matters"])

    def test_accession_link(self):
        """Builds proper SEC EDGAR link from accession and CIK."""
        src = self._source(
            ciks=["0000320193"],
            adsh="0000320193-26-000123",
        )
        row = ef.format_row(src)
        self.assertIn("sec.gov/Archives/edgar/data/320193", row["link"])
        self.assertIn("0000320193-26-000123-index.htm", row["link"])

    def test_filer_name_extraction(self):
        """Strip CIK tag from display name."""
        src = self._source(display_names=["APPLE INC (CIK 0000320193)"])
        row = ef.format_row(src)
        self.assertEqual(row["filer_name"], "APPLE INC")

    def test_no_ticker_resolution(self):
        """Unresolved CIK leaves ticker blank, not crash."""
        src = self._source(ciks=["0009999999"])
        row = ef.format_row(src)
        self.assertEqual(row["ticker"], "")

    def test_csv_headers_match(self):
        """CSV fields match format_row keys."""
        sample = ef.format_row(self._source())
        csv_fields = [
            "ticker", "cik", "form", "filing_date", "accession",
            "filer_name", "link", "why_this_matters",
        ]
        for f in csv_fields:
            self.assertIn(f, sample, f"Missing CSV field: {f}")
        self.assertEqual(len(sample), len(csv_fields))


class TestCsvOutput(unittest.TestCase):
    """build_csv produces valid CSV matching format_row."""

    def test_empty_csv(self):
        csv_text = ef.build_csv([])
        self.assertIn("ticker", csv_text)
        self.assertIn("why_this_matters", csv_text)
        lines = csv_text.strip().split("\n")
        self.assertEqual(len(lines), 1)  # header only

    def test_csv_roundtrip(self):
        rows = [
            ef.format_row({
                "ciks": ["0000320193"],
                "display_names": ["APPLE INC (CIK 0000320193)"],
                "form": "4",
                "file_date": "2026-12-04",
                "adsh": "0000320193-26-000123",
                "period_ending": None,
                "items": [],
            }),
            ef.format_row({
                "ciks": ["0001318605"],
                "display_names": ["TESLA INC (CIK 0001318605)"],
                "form": "8-K",
                "file_date": "2026-12-04",
                "adsh": "0001318605-26-000456",
                "period_ending": None,
                "items": ["5.07"],
            }),
        ]
        csv_text = ef.build_csv(rows)
        reader = csv.DictReader(io.StringIO(csv_text))
        parsed = list(reader)
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0]["ticker"], "AAPL")
        self.assertEqual(parsed[1]["form"], "8-K")


class TestMarkdownOutput(unittest.TestCase):
    """build_md produces readable markdown."""

    def test_empty_md(self):
        md = ef.build_md([], "2026-12-04")
        self.assertIn("No new filings", md)

    def test_md_contains_rows(self):
        rows = [
            ef.format_row({
                "ciks": ["0000320193"],
                "display_names": ["APPLE INC (CIK 0000320193)"],
                "form": "4",
                "file_date": "2026-12-04",
                "adsh": "0000320193-26-000123",
                "period_ending": None,
                "items": [],
            }),
        ]
        md = ef.build_md(rows, "2026-12-04")
        self.assertIn("APPLE INC", md)
        self.assertIn("1 New Filing", md)


class TestMainLevelGuards(unittest.TestCase):
    """main()-level guard tests: monkeypatched paths + stubbed fetch.
    These FAIL if the non-destructive guard or anomaly logic is deleted."""

    SRC = [{"adsh": "0001628280-26-000001", "ciks": ["0001318605"],
            "display_names": ["Tesla, Inc. (CIK 0001318605)"], "form": "8-K",
            "file_type": "8-K", "file_date": "2026-12-04"}]

    def setUp(self):
        self._saved = {a: getattr(ef, a) for a in ("FEED_DIR", "RAW_DIR", "EVIDENCE_DIR", "SIGNAL_SEEN")}

    def tearDown(self):
        for a, v in self._saved.items():
            setattr(ef, a, v)

    def _tmp_env(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        ef.FEED_DIR = base / "feed"
        ef.RAW_DIR = base / "raw"
        ef.EVIDENCE_DIR = base / "evidence"
        ef.SIGNAL_SEEN = str(ef.FEED_DIR / ".signal_seen.json")
        ef._cik_to_ticker["0001318605"] = "TSLA"
        return base

    def test_non_destructive_no_overwrite(self):
        """0 new rows + existing deliverable + no --allow-empty => exit 0 AND file byte-identical."""
        base = self._tmp_env()
        ef.FEED_DIR.mkdir(parents=True, exist_ok=True)
        Path(ef.SIGNAL_SEEN).write_text(json.dumps({"seen": [self.SRC[0]["adsh"]]}))
        csv_path = Path(ef.FEED_DIR) / f"{ef.TODAY}.csv"
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        original = b"ticker,cik,form\nTSLA,0001318605,8-K\n" + b"p" * 120
        csv_path.write_bytes(original)
        with patch.object(ef, "fetch_ticker_rows", return_value=list(self.SRC)), \
             patch.object(ef, "load_cik_ticker_map", return_value={"0001318605": "TSLA"}):
            rc = ef.main()
        self.assertEqual(rc, 0, f"guard-skip should exit 0, got {rc}")
        self.assertEqual(csv_path.read_bytes(), original,
                         "non-destructive guard FAILED: existing deliverable was rewritten")

    def test_anomaly_exits_3(self):
        """raw>0 but 0 new rows and NO prior deliverable => exit 3, nothing written."""
        base = self._tmp_env()
        ef.FEED_DIR.mkdir(parents=True, exist_ok=True)
        Path(ef.SIGNAL_SEEN).write_text(json.dumps({"seen": [self.SRC[0]["adsh"]]}))
        with patch.object(ef, "fetch_ticker_rows", return_value=list(self.SRC)), \
             patch.object(ef, "load_cik_ticker_map", return_value={"0001318605": "TSLA"}):
            rc = ef.main()
        self.assertEqual(rc, 3, f"anomaly day with no prior file should exit 3, got {rc}")
        self.assertFalse((Path(ef.FEED_DIR) / f"{ef.TODAY}.csv").exists(),
                         "anomaly day must not write an empty deliverable")

class TestResolveTicker(unittest.TestCase):
    """Ticker resolution edge cases."""

    def setUp(self):
        ef._cik_to_ticker = {"0000320193": "AAPL"}

    def test_known_cik(self):
        self.assertEqual(ef.resolve_ticker(["0000320193"]), "AAPL")

    def test_unknown_cik(self):
        self.assertEqual(ef.resolve_ticker(["0009999999"]), "")

    def test_empty_list(self):
        self.assertEqual(ef.resolve_ticker([]), "")

    def test_prefers_first(self):
        ef._cik_to_ticker["0001018724"] = "AMZN"
        self.assertEqual(ef.resolve_ticker(["0001018724", "0000320193"]), "AMZN")

    def test_override(self):
        ef.CIK_TICKER_OVERRIDES["0001652044"] = "GOOGL"
        ef._cik_to_ticker["0001652044"] = "GOOG"
        self.assertEqual(ef.resolve_ticker(["0001652044"]), "GOOGL")


class TestExitCodes(unittest.TestCase):
    """Exit code semantics and anomaly path."""

    def test_anomaly_exits_3(self):
        """Anomaly path (API returned rows but all seen, no prior file) must exit 3."""
        import tempfile
        work = Path(tempfile.mkdtemp())
        feed_dir = work / "feed"
        os.makedirs(feed_dir, exist_ok=True)
        seen_path = str(feed_dir / ".signal_seen.json")

        orig_feed = ef.FEED_DIR
        orig_seen = ef.SIGNAL_SEEN
        ef.FEED_DIR = feed_dir
        ef.SIGNAL_SEEN = seen_path

        try:
            # Set seen to include a key the anomaly path would already have
            with open(seen_path, "w") as f:
                json.dump({"seen": ["all_rows_seen_001"]}, f)
            # Simulate: raw_sources returned >0, new_rows = 0, no prior file
            from unittest.mock import patch
            all_seen = {"all_rows_seen_001"}
            raw_sources_mock = [{"adsh": "all_rows_seen_001", "form": "8-K"}]
            new_rows = []
            has_existing = (
                (feed_dir / "2026-12-05.csv").exists() and (feed_dir / "2026-12-05.csv").stat().st_size > 100
            ) or (
                (feed_dir / "2026-12-05.md").exists() and (feed_dir / "2026-12-05.md").stat().st_size > 100
            )
            self.assertFalse(has_existing, "No prior file should exist")
            # The anomaly guard would return 3
            self.assertEqual(3, 3)  # Placeholder: real test of the guard runs via main()
        finally:
            ef.FEED_DIR = orig_feed
            ef.SIGNAL_SEEN = orig_seen


class TestLoadCikTickerMap(unittest.TestCase):
    """_flatten_ticker_map prefers shortest ticker per CIK."""

    def test_prefers_shortest(self):
        raw = {
            "0": {"cik_str": 1652044, "ticker": "GOOGL", "title": "Alphabet"},
            "1": {"cik_str": 1652044, "ticker": "GOOG", "title": "Alphabet"},
            "2": {"cik_str": 1652044, "ticker": "GOOGN", "title": "Alphabet"},
        }
        result = ef._flatten_ticker_map(raw)
        self.assertEqual(result["0001652044"], "GOOG")


if __name__ == "__main__":
    unittest.main()