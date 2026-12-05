#!/usr/bin/env python3
"""Tokenless permit/code-violation signal feed — Ohio pilot (Columbus + Cleveland).

Identity = record_id (e.g. ALTR2647398). Non-destructive: re-running the same
day never overwrites a non-empty deliverable with an empty one (requires
--allow-empty to do so). Produces feed/YYYY-MM-DD.md + feed/YYYY-MM-DD.csv.

Sources (tokenless ArcGIS REST — public feature layers):
  - Columbus Building Permits  (services1.arcgis.com/…/Building_Permits/FeatureServer/0)
  - Columbus Code Enforcement   (maps2.columbus.gov/…/MapServer/23)
  - Cleveland Building Permits  (services3.arcgis.com/…/Building_Permits/FeatureServer/0)

Why these three:
  Columbus has both permits AND code-enforcement via open-data ArcGIS —
  no login, no API key. Cleveland's portal is the same tokenless type.
  Combined they give ~4000+ rows/mo across two Ohio metro areas.
"""

import argparse
import csv
import hashlib
import io
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

# ── config ────────────────────────────────────────────────────────────────
PROJECT = Path(__file__).resolve().parent.parent
FEED_DIR = PROJECT / "feed" / "permits"
RAW_DIR = PROJECT / "data" / "raw" / "permits"

_EST_OFFSET = timedelta(hours=-5)  # EST (no DST in Dec)
TODAY = (datetime.now(timezone.utc) + _EST_OFFSET).strftime("%Y-%m-%d")
NOW_ISO = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

SIGNAL_SEEN = str(FEED_DIR / ".signal_seen.json")

# ── URL builder ───────────────────────────────────────────────────────────

def _mk_url(base: str, query_params: dict) -> str:
    """Build a safe URL with query params that may contain special chars.
    
    ArcGIS accepts TIMESTAMP 'YYYY-MM-DD HH:MM:SS' and DATE 'YYYY-MM-DD'
    in WHERE clauses but these need proper encoding.
    """
    qs = urllib.parse.urlencode(query_params, quote_via=urllib.parse.quote)
    return f"{base}?{qs}"


# ── Sources ───────────────────────────────────────────────────────────────
SOURCES = {
    "columbus_permits": {
        "label": "Columbus Building Permits",
        "base_url": "https://services1.arcgis.com/9yy6msODkIBzkUXU/arcgis/rest/services/Building_Permits/FeatureServer/0/query",
        "query_params": {
            "where": "ISSUED_DT >= TIMESTAMP '{from_date} 00:00:00'",
            "outFields": "OBJECTID,B1_ALT_ID,B1_PER_GROUP,B1_PER_TYPE,B1_PER_SUB_TYPE,B1_PER_CATEGORY,SITE_ADDRESS,B1_SITUS_ZIP,PERMIT_STATUS,APPLICANT_BUS_NAME,G3_VALUE_TTL,ISSUED_DT,LAST_STATUS_DT,ACA_URL",
            "orderByFields": "ISSUED_DT DESC",
            "resultRecordCount": "{limit}",
            "f": "json",
        },
        "record_key": "B1_ALT_ID",
        "format_row": "_fmt_columbus_permit",
        "source_url_base": "https://opendata.columbus.gov/datasets/columbus::building-permits-3",
    },
    "columbus_enforcement": {
        "label": "Columbus Code Enforcement",
        "base_url": "https://maps2.columbus.gov/arcgis/rest/services/Schemas/BuildingZoning/MapServer/23/query",
        "query_params": {
            "where": "B1_FILE_DD >= TIMESTAMP '{from_date} 00:00:00'",
            "outFields": "OBJECTID,B1_ALT_ID,B1_PER_GROUP,B1_PER_TYPE,B1_PER_SUB_TYPE,B1_PER_CATEGORY,SITE_ADDRESS,B1_FILE_DD,B1_APPL_STATUS,INSP_1ST_DATE,INSP_1ST_RESULT,INSP_LAST_DATE,INSP_LAST_RESULT,ACA_URL",
            "orderByFields": "B1_FILE_DD DESC",
            "resultRecordCount": "{limit}",
            "f": "json",
        },
        "record_key": "B1_ALT_ID",
        "format_row": "_fmt_columbus_enforcement",
        "source_url_base": "https://opendata.columbus.gov/datasets/code-enforcement-cases",
    },
    "cleveland_permits": {
        "label": "Cleveland Building Permits",
        "base_url": "https://services3.arcgis.com/dty2kHktVXHrqO8i/arcgis/rest/services/Building_Permits/FeatureServer/0/query",
        "query_params": {
            "where": "ISSUE_DATE >= DATE '{from_date}'",
            "outFields": "OBJECTID,PERMIT_ID,PERMIT_TYPE,PERMIT_SUBTYPE,PERMIT_CATEGORY,PRIMARY_ADDRESS,JOB_VALUE,JOB_DESCRIPTION,ISSUE_DATE,PARCEL_NUMBER,WORK_DESCRIPTION",
            "orderByFields": "ISSUE_DATE DESC",
            "resultRecordCount": "{limit}",
            "f": "json",
        },
        "record_key": "PERMIT_ID",
        "format_row": "_fmt_cleveland_permit",
        "source_url_base": "https://data.clevelandohio.gov/datasets/c08ddeaf2d1e41679a03103ff4e9fe17_0",
    },
}

LOOKBACK_DAYS = 30
PAGE_LIMIT = 2000  # ArcGIS maxRecordCount

REQUIRED_FIELDS = [
    "record_id", "city", "source_type", "record_type", "record_category",
    "address", "zip_code", "status", "filed_date", "last_update",
    "trades_summary", "why_this_matters", "detail_url", "source_url",
]

NL = "\n"


def _epoch_ms_to_date(ms):
    """Convert epoch milliseconds to YYYY-MM-DD string."""
    if ms is None:
        return ""
    try:
        return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
    except (OSError, ValueError, OverflowError):
        return ""


def _fetch_url(url: str):
    """Fetch JSON with urllib; return parsed dict or None on failure."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "PermitSignals/1.0 (research; contact@hightower-marketing.com)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception as e:
        print(f"  [permit_signals] Fetch FAILED: {e}", file=sys.stderr)
        return None


def _get_features(data):
    """Extract features array from ArcGIS JSON response."""
    if data is None:
        return []
    return data.get("features", [])


def _attr(feature):
    """Extract attributes dict from a feature."""
    return feature.get("attributes", {})


# ── Format helpers ────────────────────────────────────────────────────────

def _fmt_columbus_permit(a):
    """Format a Columbus Building Permit feature attribute."""
    record_id = (a.get("B1_ALT_ID") or "").strip()
    addr = (a.get("SITE_ADDRESS") or "").strip()
    zip_code = (a.get("B1_SITUS_ZIP") or "").strip()
    permit_type = (a.get("B1_PER_TYPE") or "").strip()
    sub = (a.get("B1_PER_SUB_TYPE") or "").strip()
    cat = (a.get("B1_PER_CATEGORY") or "").strip()
    status = (a.get("PERMIT_STATUS") or "").strip()
    filed = _epoch_ms_to_date(a.get("ISSUED_DT"))
    last = _epoch_ms_to_date(a.get("LAST_STATUS_DT"))
    val = a.get("G3_VALUE_TTL")
    val_str = f"${val:,.0f}" if val else "N/A"
    biz = (a.get("APPLICANT_BUS_NAME") or "N/A").strip()
    aca = (a.get("ACA_URL") or "").strip()

    spec = f"{permit_type} {sub} {cat}".strip().replace("  ", " ")
    trades = biz
    why = f"{spec} permit at {addr} — {status}, val {val_str}, contractor {biz}"

    return {
        "record_id": record_id,
        "city": "Columbus",
        "source_type": "building_permit",
        "record_type": spec,
        "record_category": cat,
        "address": addr,
        "zip_code": zip_code,
        "status": status,
        "filed_date": filed,
        "last_update": last,
        "trades_summary": trades,
        "why_this_matters": why,
        "detail_url": aca,
        "source_url": SOURCES["columbus_permits"]["source_url_base"],
    }


def _fmt_columbus_enforcement(a):
    """Format a Columbus Code Enforcement case feature attribute."""
    record_id = (a.get("B1_ALT_ID") or "").strip()
    addr = (a.get("SITE_ADDRESS") or "").strip()
    etype = (a.get("B1_PER_TYPE") or "").strip()
    sub = (a.get("B1_PER_SUB_TYPE") or "").strip()
    cat = (a.get("B1_PER_CATEGORY") or "").strip()
    status = (a.get("B1_APPL_STATUS") or "").strip()
    filed = _epoch_ms_to_date(a.get("B1_FILE_DD"))
    i1d = _epoch_ms_to_date(a.get("INSP_1ST_DATE"))
    i1r = (a.get("INSP_1ST_RESULT") or "").strip()
    i2d = _epoch_ms_to_date(a.get("INSP_LAST_DATE"))
    i2r = (a.get("INSP_LAST_RESULT") or "").strip()
    aca = (a.get("ACA_URL") or "").strip()

    insp = ""
    if i2d and i2r:
        insp = f"; last insp {i2d}: {i2r}"
    elif i1d and i1r:
        insp = f"; first insp {i1d}: {i1r}"

    spec = f"{etype} {sub}".strip().replace("  ", " ")
    why = f"Code enforcement: {spec} at {addr} — {status}{insp}"

    return {
        "record_id": record_id,
        "city": "Columbus",
        "source_type": "code_enforcement",
        "record_type": spec,
        "record_category": cat,
        "address": addr,
        "zip_code": "",
        "status": status,
        "filed_date": filed,
        "last_update": i2d or i1d or filed,
        "trades_summary": "",
        "why_this_matters": why,
        "detail_url": aca,
        "source_url": SOURCES["columbus_enforcement"]["source_url_base"],
    }


def _fmt_cleveland_permit(a):
    """Format a Cleveland Building Permit feature attribute."""
    record_id = (a.get("PERMIT_ID") or "").strip()
    addr_full = (a.get("PRIMARY_ADDRESS") or "").strip()
    ptype = (a.get("PERMIT_TYPE") or "").strip()
    sub = (a.get("PERMIT_SUBTYPE") or "").strip()
    cat = (a.get("PERMIT_CATEGORY") or "").strip()
    job_desc = (a.get("JOB_DESCRIPTION") or "").strip()
    work_desc = (a.get("WORK_DESCRIPTION") or "").strip()
    val = a.get("JOB_VALUE")
    val_str = f"${val:,.0f}" if val else "N/A"
    issued = _epoch_ms_to_date(a.get("ISSUE_DATE"))

    addr_simple = addr_full
    zip_code = ""
    if ", OH" in addr_full.upper() or ", OHIO" in addr_full.upper():
        parts = addr_full.split(",")
        if len(parts) >= 1:
            addr_simple = parts[0].strip()
            for p in parts:
                p = p.strip()
                if p.isdigit() and len(p) == 5:
                    zip_code = p
                    break

    spec_parts = [ptype, sub, cat, job_desc]
    spec = " ".join(p for p in spec_parts if p).strip()
    if work_desc:
        why_suffix = f" — {work_desc[:120]}"
    else:
        why_suffix = ""
    why = f"{spec} at {addr_simple} — val {val_str}{why_suffix}"

    return {
        "record_id": record_id,
        "city": "Cleveland",
        "source_type": "building_permit",
        "record_type": spec,
        "record_category": cat,
        "address": addr_simple,
        "zip_code": zip_code,
        "status": "Issued",
        "filed_date": issued,
        "last_update": issued,
        "trades_summary": "",
        "why_this_matters": why,
        "detail_url": "",
        "source_url": SOURCES["cleveland_permits"]["source_url_base"],
    }


# ── Core logic ────────────────────────────────────────────────────────────

def load_signal_seen() -> set:
    if not os.path.exists(SIGNAL_SEEN):
        return set()
    try:
        with open(SIGNAL_SEEN) as f:
            return set(json.load(f).get("seen", []))
    except Exception:
        return set()


def save_signal_seen(ids: set, tz_label: str = "") -> None:
    os.makedirs(FEED_DIR, exist_ok=True)
    payload = {"seen": sorted(ids), "updated": TODAY}
    if tz_label:
        payload["updated_tz"] = tz_label
    with open(SIGNAL_SEEN, "w") as f:
        json.dump(payload, f)


def fetch_source(source_key: str, from_date: str, limit: int = PAGE_LIMIT) -> list:
    """Fetch records from one ArcGIS source. Returns list of formatted dicts."""
    cfg = SOURCES[source_key]

    # Build URL with interpolated params, properly URL-encoded
    params = {}
    for k, v in cfg["query_params"].items():
        if isinstance(v, str):
            v = v.replace("{from_date}", from_date).replace("{limit}", str(limit))
        params[k] = v

    url = _mk_url(cfg["base_url"], params)
    print(f"  Fetching {cfg['label']}...")
    data = _fetch_url(url)
    features = _get_features(data)

    if data is None:
        print(f"  [permit_signals] {cfg['label']}: fetch FAILED (None).", file=sys.stderr)
        return []

    if "error" in data:
        print(f"  [permit_signals] {cfg['label']}: API error: {data['error']}", file=sys.stderr)
        return []

    if not features:
        print(f"  [permit_signals] {cfg['label']}: 0 records returned.")
        return []

    fmt_fn_name = cfg["format_row"]
    fmt_fn = globals().get(fmt_fn_name)
    if not fmt_fn:
        print(f"  [permit_signals] No formatter '{fmt_fn_name}' for {source_key}.", file=sys.stderr)
        return []

    rows = []
    for f in features:
        attrs = _attr(f)
        if not attrs:
            continue
        rid = (attrs.get(cfg["record_key"]) or "").strip()
        if not rid:
            continue
        try:
            row = fmt_fn(attrs)
            rows.append(row)
        except Exception as e:
            print(f"  [permit_signals] Skip row {rid}: {e}", file=sys.stderr)
            continue

    print(f"  {cfg['label']}: {len(rows)} formatted rows.")
    return rows


def build_md(rows: list, date_label: str, tz_label: str = "") -> str:
    tz_line = f"_Generated: {tz_label}_" if tz_label else ""
    if not rows:
        return (
            f"# Permit/CVI Signal Feed — {date_label}{NL}"
            f"{tz_line}{NL * 2}"
            f"No new permit or code-enforcement signals.{NL}"
        )
    lines = [
        f"# Permit/CVI Signal Feed — {date_label}",
        f"{tz_line}" if tz_label else "",
        f"## {len(rows)} New Signal(s)",
        "",
    ]
    for r in rows:
        lines.extend([
            f"### {r['record_id']}",
            f"- **City:** {r['city']}",
            f"- **Source:** {r['source_type']}",
            f"- **Type:** {r['record_type']}",
            f"- **Category:** {r['record_category'] or 'N/A'}",
            f"- **Address:** {r['address']}",
            f"- **ZIP:** {r['zip_code'] or 'N/A'}",
            f"- **Status:** {r['status']}",
            f"- **Filed:** {r['filed_date'] or 'N/A'}",
            f"- **Last Update:** {r['last_update'] or 'N/A'}",
            f"- **Contractor/Trades:** {r['trades_summary'] or 'N/A'}",
            f"- **Why This Matters:** {r['why_this_matters']}",
            f"- **Detail:** {r['detail_url'] or r['source_url']}",
            "",
        ])
    return NL.join(lines)


def build_csv(rows: list) -> str:
    buf = io.StringIO()
    if not rows:
        return ",".join(REQUIRED_FIELDS) + NL
    w = csv.DictWriter(buf, fieldnames=REQUIRED_FIELDS, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return buf.getvalue()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-empty", action="store_true",
                        help="Allow overwriting with empty content")
    args, _unknown = parser.parse_known_args()

    date_label = TODAY
    tz_label = f"{TODAY}T{NOW_ISO.split('T')[1]} UTC (EST date)"
    md_path = FEED_DIR / f"{date_label}.md"
    csv_path = FEED_DIR / f"{date_label}.csv"

    signal_seen = load_signal_seen()
    from_date = (datetime.now(timezone.utc) + _EST_OFFSET - timedelta(days=LOOKBACK_DAYS)).strftime("%Y-%m-%d")
    print(f"[permit_signals] Fetching records since {from_date} (EST lookback {LOOKBACK_DAYS}d).")

    all_new_rows = []
    source_verdicts = {}

    for sk in SOURCES:
        raw_rows = fetch_source(sk, from_date)
        if raw_rows:
            source_verdicts[sk] = f"{len(raw_rows)} rows fetched"
        else:
            source_verdicts[sk] = "FAILED (0 rows or error)"

        for r in raw_rows:
            rid = r["record_id"]
            if rid not in signal_seen:
                signal_seen.add(rid)
                all_new_rows.append(r)

    print(f"[permit_signals] {len(all_new_rows)} new signal rows across all sources.")

    # Anomaly check: sources returned data but all were already in seen state.
    # Since this can happen legitimately (no new records today), we only flag
    # anomaly (exit 3) when there's partial or zero data from sources that normally have data.
    if not all_new_rows:
        has_failure = any("FAILED" in v for v in source_verdicts.values())
        has_dataless = any("0 rows" in v for v in source_verdicts.values())

        if has_failure and not has_dataless:
            print(f"[permit_signals] FATAL: all sources failed — exiting non-zero.", file=sys.stderr)
            return 1
        if has_failure and has_dataless:
            print(f"[permit_signals] Mixed: some sources returned 0 rows, some failed. Exiting 1.", file=sys.stderr)
            return 1

        # No special handling needed: sources returned rows, all seen, no failures
        # Falls through to anomaly check below.

    # === ANOMALY CHECK (runs BEFORE non-destructive guard: usaspending reference order) ===
    if not all_new_rows and source_verdicts:
        # Re-check source verdicts for exit-3 anomaly path
        has_failure = any("FAILED" in v for v in source_verdicts.values())
        has_dataless = any("0 rows" in v for v in source_verdicts.values())
        if not has_failure and not has_dataless:
            # Sources returned data but all were already seen — anomaly
            print("[permit_signals] ANOMALY: sources returned data but 0 new after seen-filter.",
                  file=sys.stderr)
            existing = (csv_path.exists() and csv_path.stat().st_size > 100) or \
                       (md_path.exists() and md_path.stat().st_size > 100)
            if not existing:
                # No prior file: can't protect anything, exit 3 to signal anomaly
                save_signal_seen(signal_seen, tz_label)
                return 3
            # Existing file protects against overwrite; non-destructive guard handles it
        elif not has_failure and has_dataless:
            # Honest zero: all sources returned 0 rows, no failures
            print("[permit_signals] Honest zero: all sources returned 0 new rows.", file=sys.stderr)
            existing = (csv_path.exists() and csv_path.stat().st_size > 100) or \
                       (md_path.exists() and md_path.stat().st_size > 100)
            if existing and not args.allow_empty:
                print(f"[permit_signals] Non-destructive: existing data for {date_label}, 0 new. Skip.")
                save_signal_seen(signal_seen, tz_label)
            return 2  # honest-zero

    # Non-destructive guard (only reachable if anomaly didn't return):
    # Protect existing non-empty deliverable from being overwritten
    if not all_new_rows:
        existing = (csv_path.exists() and csv_path.stat().st_size > 100) or \
                   (md_path.exists() and md_path.stat().st_size > 100)
        if existing and not args.allow_empty:
            print(f"[permit_signals] Non-destructive: existing data for {date_label}, 0 new. Skip.")
            save_signal_seen(signal_seen, tz_label)
            return 0

    # Persist
    os.makedirs(FEED_DIR, exist_ok=True)
    save_signal_seen(signal_seen, tz_label)

    md_content = build_md(all_new_rows, date_label, tz_label)
    csv_content = build_csv(all_new_rows)

    with open(md_path, "w") as f:
        f.write(md_content)
    with open(csv_path, "w") as f:
        f.write(csv_content)

    # Persist raw fetch evidence
    os.makedirs(RAW_DIR, exist_ok=True)
    # Compute sha256 of the actual deliverable (CSV content), not meta-counts
    csv_sha = hashlib.sha256(csv_content.encode()).hexdigest()
    with open(RAW_DIR / "fetch_meta.json", "w") as f:
        json.dump({
            "fetched_at": NOW_ISO,
            "date_label": date_label,
            "row_count": len(all_new_rows),
            "sources": list(SOURCES.keys()),
            "csv_sha256": csv_sha,
            "source_verdicts": source_verdicts,
        }, f, indent=2)

    print(f"[permit_signals] Wrote {md_path}")
    print(f"[permit_signals] Wrote {csv_path}")
    print(f"[permit_signals] Evidence -> data/raw/fetch_meta.json")

    # Write to quality ledger (quoted single-column signal_id — csv writer)
    try:
        ledger_path = PROJECT / "quality" / "LEDGER.csv"
        os.makedirs(str(ledger_path.parent), exist_ok=True)
        ledger_exists = ledger_path.exists()
        n = len(all_new_rows)
        ids_sample = ", ".join(r["record_id"] for r in all_new_rows[:3])
        if n > 3:
            ids_sample += f" (+{n-3} more)"
        with open(str(ledger_path), "a", newline="") as f:
            w = csv.writer(f)
            if not ledger_exists:
                w.writerow(["date","feed","signal_id","action_taken","contacted","disposition"])
            w.writerow([date_label, "permits", ids_sample,
                       f"{n} new permit/code signals", "", ""])
    except Exception as e:
        print(f"[permit_signals] Warning: ledger write failed: {e}", file=sys.stderr)

    if all_new_rows:
        print(NL + "--- NEW SIGNAL ROWS ---")
        for r in all_new_rows[:10]:
            print(f"  {r['record_id'][:32]:32s} | {r['city']:12s} | {r['source_type']:20s} | {r['address'][:40]:40s}")
        if len(all_new_rows) > 10:
            print(f"  ... and {len(all_new_rows) - 10} more")

    return 0


if __name__ == "__main__":
    sys.exit(main())