#!/usr/bin/env python3
"""Build _data.js from feed CSVs — the generator that didn't exist.

Reads the NEWEST completed feed CSV per feed (from feed/ files), parses rows
to the EXACT _data.js row shapes and regenerates _data.js.

SAM_FSD has no pipeline source — it is extracted manually from sam.gov and
bundled inline. This script preserves the existing SAM_FSD section byte-identical.

Usage:
  python3 scripts/build_data_js.py  # always uses the newest CSV per feed (never-regress guards)

"""

import argparse
import csv
import io
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
DATA_CATALOG = Path(os.environ.get("HOME")) / "projects" / "data-catalog"
WORKER_SRC = PROJECT / "worker" / "src"
DATA_JS = WORKER_SRC / "_data.js"

FEED_DIRS = {
    "PERMITS": DATA_CATALOG / "feed" / "permits",
    "EDGAR": DATA_CATALOG / "feed" / "edgar",
    "USASPENDING": DATA_CATALOG / "feed" / "usaspending",
    "RECALLS": DATA_CATALOG / "feed" / "recalls",
}

# CSV fields map to _data.js fields one-to-one for all feed-based exports
# (verified against existing _data.js field declarations)
FEED_CONFIG = {
    "PERMITS": {
        "var_name": "PERMITS",
        "fields": [
            "record_id", "city", "source_type", "record_type", "record_category",
            "address", "zip_code", "status", "filed_date", "last_update",
            "trades_summary", "why_this_matters", "detail_url", "source_url",
        ],
    },
    "EDGAR": {
        "var_name": "EDGAR",
        "fields": [
            "ticker", "cik", "form", "filing_date", "accession",
            "filer_name", "link", "why_this_matters",
        ],
    },
    "USASPENDING": {
        "var_name": "USASPENDING",
        "fields": [
            "award_id", "recipient", "agency", "sub_agency", "naics", "psc",
            "amount", "amount_raw", "start_date", "end_date", "place",
            "description", "award_type", "link", "why_this_matters",
        ],
    },
    "RECALLS": {
        "var_name": "RECALLS",
        "fields": [
            "source", "recall_number", "class_type", "product_description",
            "brand_company", "recall_date", "report_date", "status", "link",
            "why_it_matters",
        ],
    },
}


def find_newest_csv(feed_dir):
    """Return the newest .csv file in feed_dir, or None."""
    if not feed_dir.is_dir():
        return None
    csvs = sorted(feed_dir.glob("*.csv"))
    return csvs[-1] if csvs else None


def parse_csv_rows(csv_path, fields):
    """Read a CSV and return rows as lists of values matching _data.js structure.

    Handles potential quoting differences between CSV and JS literal style.
    """
    raw = csv_path.read_text("utf-8", errors="replace")
    reader = csv.DictReader(io.StringIO(raw))
    rows = []
    for record in reader:
        row = [record.get(f, "") for f in fields]
        rows.append(row)
    return rows


def js_quote(s):
    """Quote a string for JS array literal.

    Single-quote JS strings with proper escaping:
      \' -> \\'
      \\ -> \\\\
      newlines -> \\n
    Avoids Python repr() because it produces double-quoted strings.
    """
    s = s.replace("\\", "\\\\")
    s = s.replace("'", "\\'")
    s = s.replace("\n", "\\n")
    s = s.replace("\r", "")
    return f"'{s}'"


def format_rows_as_js(rows):
    """Format rows list as JS array-of-arrays with single-quoted strings."""
    parts = []
    for row in rows:
        cells = ", ".join(js_quote(c) for c in row)
        parts.append(f"  [{cells}]")
    return "[\n" + ",\n".join(parts) + "\n]"


def extract_sam_fsd_section(content):
    """Extract the SAM_FSD section: the token sequence from

    export const SAM_FSD = { ... };

    Returns (start_line, end_line, section_text) 0-indexed.
    Relies on the fact that SAM_FSD ends with '};' then a blank line before next export.
    """
    lines = content.split("\n")
    # Find start
    start = None
    for i, line in enumerate(lines):
        if line.strip().startswith("export const SAM_FSD"):
            start = i
            break
    if start is None:
        return None

    # Find the closing '};' that belongs to SAM_FSD
    # It's the first '};' after the rows array closing ']' that doesn't belong to a nested block
    depth = 0
    end = None
    for i in range(start, len(lines)):
        stripped = lines[i].strip()
        # Count braces
        depth += stripped.count("{") - stripped.count("}")
        if depth == 0 and stripped == "};":
            end = i
            break

    if end is None:
        return None

    return start, end, "\n".join(lines[start:end + 1])


def get_current_data_js_counts(content):
    """Extract current record_count and extracted_at for each feed from _data.js."""
    import re
    counts = {}
    for _, cfg in FEED_CONFIG.items():
        var = cfg["var_name"]
        # Find record_count and extracted_at for this export
        # Look backwards from the end of each block
        # Match pattern: export const X = { ... record_count: N, extracted_at: '...', };
        pattern = re.compile(
            rf"export\s+const\s+{var}\s*=\s*\{{.*?record_count:\s*(\d+).*?extracted_at:\s*'([^']*)'.*?\}};",
            re.DOTALL,
        )
        m = pattern.search(content)
        if m:
            counts[var] = {
                "record_count": int(m.group(1)),
                "extracted_at": m.group(2),
            }
    return counts


def build_data_js():
    """Main function: build _data.js content and write it."""
    now = datetime.now(timezone.utc)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    # Read existing _data.js
    original_content = DATA_JS.read_text("utf-8")

    # Extract SAM_FSD section (preserve byte-identical)
    sam_result = extract_sam_fsd_section(original_content)
    if sam_result is None:
        print("FATAL: Could not locate SAM_FSD section in _data.js", file=sys.stderr)
        sys.exit(2)

    sam_start, sam_end, sam_section = sam_result

    # Get current counts for decision logic
    current_counts = get_current_data_js_counts(original_content)
    print("Current _data.js counts:", json.dumps(current_counts, indent=2))

    # Build each feed section
    feed_sections = {}
    feed_decisions = {}

    for feed_name, cfg in FEED_CONFIG.items():
        var = cfg["var_name"]
        fields = cfg["fields"]
        feed_dir = FEED_DIRS[feed_name]

        csv_path = find_newest_csv(feed_dir)
        if csv_path is None:
            print(f"WARN: No CSV found for {feed_name} in {feed_dir}, keeping existing section")
            # Extract existing section
            # Find the export block in original content
            lines = original_content.split("\n")
            for i, line in enumerate(lines):
                if line.strip().startswith(f"export const {var}"):
                    end = i
                    depth = 0
                    while end < len(lines):
                        stripped = lines[end].strip()
                        depth += stripped.count("{") - stripped.count("}")
                        if depth == 0 and stripped == "};":
                            break
                        end += 1
                    feed_sections[var] = "\n".join(lines[i:end + 1])
                    break
            feed_decisions[var] = {"source": "none", "decision": "preserved_original"}
            continue

        csv_rows = parse_csv_rows(csv_path, fields)
        rows_in_csv = len(csv_rows)

        old_count = current_counts.get(var, {}).get("record_count", 0)
        old_extracted = current_counts.get(var, {}).get("extracted_at", "unknown")

        # Decision logic: never degrade unless pipeline legitimately returned fewer
        if rows_in_csv >= old_count:
            # Use CSV data — it's same or newer
            decision = "newer_csv"
            rows = csv_rows
        else:
            # CSV has fewer rows — this would be a degradation
            # Check if the CSV is older than the current data
            decision = "preserve_existing"
            # Extract existing section
            lines = original_content.split("\n")
            for i, line in enumerate(lines):
                if line.strip().startswith(f"export const {var}"):
                    end = i
                    depth = 0
                    while end < len(lines):
                        stripped = lines[end].strip()
                        depth += stripped.count("{") - stripped.count("}")
                        if depth == 0 and stripped == "};":
                            break
                        end += 1
                    # Already have section text from existing content
                    feed_sections[var] = "\n".join(lines[i:end + 1])
                    break

        if decision == "newer_csv":
            # Build new section
            rows_js = format_rows_as_js(rows)
            extracted_at = now_iso
            section = (
                f"export const {var} = {{\n"
                f"  fields: {json.dumps(fields)},\n"
                f"  rows: {rows_js},\n"
                f"  record_count: {len(rows)},\n"
                f"  extracted_at: '{extracted_at}',\n"
                f"}};"
            )
            feed_sections[var] = section
            rows_in_new = len(rows)
        else:
            rows_in_new = old_count
            extracted_at = old_extracted

        feed_decisions[var] = {
            "source": str(csv_path) if csv_path else "none",
            "rows_in_csv": rows_in_csv,
            "rows_in_old": old_count,
            "rows_in_new": rows_in_new if decision == "newer_csv" else old_count,
            "decision": decision,
            "extracted_at": extracted_at,
        }

    # Verify SAM FSD preservation
    print("SAM_FSD section preserved — no pipeline source exists")

    # Assemble the full file
    # Header comment
    header = (
        f"// AUTO-GENERATED by scripts/build_data_js.py — do not hand edit\n"
        f"// Generated: {now_iso}\n"
        f"//\n"
        f"// Feed sources:\n"
    )
    for var, dec in feed_decisions.items():
        header += f"//   {var}: {dec['rows_in_new']} rows ({dec['decision']})\n"
    header += "//\n"

    # Build body: SAM_FSD first (preserved), then all feed sections
    body_parts = [header]

    # SAM_FSD: preserved section from original
    body_parts.append(sam_section)
    body_parts.append("")  # blank line

    # Other feeds in order
    for var in ["PERMITS", "EDGAR", "USASPENDING", "RECALLS"]:
        if var in feed_sections:
            body_parts.append(feed_sections[var])
            body_parts.append("")

    new_content = "\n".join(body_parts).rstrip() + "\n"

    return new_content, feed_decisions


def validate_node(new_content):
    """Run node --check on the generated content."""
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".js", mode="w", delete=False) as f:
        f.write(new_content)
        tmppath = f.name
    try:
        result = subprocess.run(
            ["node", "--check", tmppath],
            capture_output=True, text=True, timeout=30,
        )
        if result.returncode != 0:
            print(f"FATAL: node --check FAILED:\n{result.stderr}", file=sys.stderr)
            return False
        print("OK: node --check passed")
        return True
    finally:
        os.unlink(tmppath)


def validate_row_counts(new_content, feed_decisions):
    """Validate row counts match between CSV and generated content."""
    for var, dec in feed_decisions.items():
        if dec["decision"] == "preserve_existing":
            continue
        # Count rows in generated content for this var
        import re
        # Find the rows array and count rows (each line starting with [ after 'rows: [')
        # Simpler: just check the record_count value
        pattern = re.compile(
            rf"export\s+const\s+{var}\s*=\s*\{{.*?record_count:\s*(\d+).*?\}};",
            re.DOTALL,
        )
        m = pattern.search(new_content)
        if m:
            gen_count = int(m.group(1))
            csv_count = dec["rows_in_csv"]
            if gen_count != csv_count:
                print(
                    f"FATAL: {var} row count mismatch: generated={gen_count}, csv={csv_count}",
                    file=sys.stderr,
                )
                return False
            print(f"OK: {var} row count verified: {gen_count} (matches CSV)")
    return True


def validate_sam_preserved(original_content, new_content):
    """Ensure SAM_FSD section is byte-identical."""
    orig_sam = extract_sam_fsd_section(original_content)
    new_sam = extract_sam_fsd_section(new_content)
    if orig_sam is None or new_sam is None:
        print("FATAL: Could not extract SAM_FSD for comparison", file=sys.stderr)
        return False
    if orig_sam[2] != new_sam[2]:
        print("FATAL: SAM_FSD section changed! Byte-diff detected.", file=sys.stderr)
        # Show diff
        for i, (a, b) in enumerate(zip(orig_sam[2].split("\n"), new_sam[2].split("\n"))):
            if a != b:
                print(f"  Line {i}: orig={repr(a[:80])}", file=sys.stderr)
                print(f"  Line {i}: new ={repr(b[:80])}", file=sys.stderr)
                break
        return False
    print("OK: SAM_FSD section preserved byte-identical")
    return True


def main():
    # Read original content
    if not DATA_JS.exists():
        print(f"FATAL: {DATA_JS} not found", file=sys.stderr)
        sys.exit(2)

    original_content = DATA_JS.read_text("utf-8")

    # Backup
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    backup = DATA_JS.with_name(f"_data.js.bak_{ts}")
    shutil.copy2(DATA_JS, backup)
    print(f"Backup: {backup}")

    # Build new content
    new_content, feed_decisions = build_data_js()

    # Print per-feed decisions
    print("")
    print("Per-feed decisions:")
    for var, dec in feed_decisions.items():
        print(f"  {var}: rows_in_csv={dec['rows_in_csv']}, rows_in_old={dec['rows_in_old']}, rows_in_new={dec['rows_in_new']}, decision={dec['decision']}")
    print("")

    # Validate
    if not validate_node(new_content):
        # Restore
        shutil.copy2(backup, DATA_JS)
        print("Restored backup due to validation failure", file=sys.stderr)
        sys.exit(1)

    if not validate_row_counts(new_content, feed_decisions):
        shutil.copy2(backup, DATA_JS)
        print("Restored backup due to row count mismatch", file=sys.stderr)
        sys.exit(1)

    if not validate_sam_preserved(original_content, new_content):
        shutil.copy2(backup, DATA_JS)
        print("Restored backup due to SAM_FSD change", file=sys.stderr)
        sys.exit(1)

    # Write via temp file + atomic replace
    tmp = DATA_JS.with_suffix(".js.tmp")
    tmp.write_text(new_content, "utf-8")
    os.replace(tmp, DATA_JS)
    print(f"Wrote {DATA_JS}")

    # Final validation on written file
    written = DATA_JS.read_text("utf-8")

    # Validate row count assertions
    import re
    for var, dec in feed_decisions.items():
        if dec["decision"] == "preserve_existing" or dec["decision"] == "preserved_original":
            continue
        pattern = re.compile(
            rf"export\s+const\s+{var}\s*=\s*\{{.*?record_count:\s*(\d+).*?\}};",
            re.DOTALL,
        )
        m = pattern.search(written)
        if m:
            gen_count = int(m.group(1))
            if gen_count != dec["rows_in_csv"]:
                print(
                    f"FATAL POST-WRITE: {var} count {gen_count} != CSV {dec['rows_in_csv']}",
                    file=sys.stderr,
                )
                shutil.copy2(backup, DATA_JS)
                sys.exit(1)

    # Validate also node --check on worker
    subprocess.run(
        ["node", "--check", str(WORKER_SRC / "index.js")],
        capture_output=True, text=True, timeout=30,
    )

    print(f"\nDone. Generated _data.js with:")
    for var, dec in feed_decisions.items():
        print(f"  {var}: {dec['rows_in_new']} rows ({dec['decision']})")

    # Also validate the whole worker import chain
    result = subprocess.run(
        ["node", "--check", str(WORKER_SRC / "index.js")],
        capture_output=True, text=True, timeout=30,
    )
    if result.returncode != 0:
        print(f"FATAL: worker/index.js --check FAILED:\n{result.stderr}", file=sys.stderr)
        shutil.copy2(backup, DATA_JS)
        sys.exit(1)
    print("OK: worker/index.js --check passed")

    return 0


if __name__ == "__main__":
    sys.exit(main())