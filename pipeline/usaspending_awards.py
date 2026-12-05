#!/usr/bin/env python3
"""Tokenless USAspending.gov awards feed — construction/trades NAICS slice.

Identity = award ID (PIID). Non-destructive: re-running the same day never
overwrites a non-empty deliverable with an empty one (requires --allow-empty).
Produces feed/YYYY-MM-DD.md (markdown digest) + feed/YYYY-MM-DD.csv.
Persists raw fetch evidence to data/raw/latest.json + fetch_meta.json.

Source: USAspending.gov public POST API (no key).
Scoped to trades/construction NAICS that matter for contractors.

Endpoint: POST https://api.usaspending.gov/v2/search/spending_by_award/
"""

import argparse
import csv
import io
import json
import os
import sys
import urllib.request
import urllib.error
from datetime import datetime, timezone, timedelta
from pathlib import Path

# ── config ────────────────────────────────────────────────────────────────
PROJECT = Path(__file__).resolve().parent.parent
FEED_DIR = PROJECT / "feed" / "usaspending"
RAW_DIR = PROJECT / "data" / "raw" / "usaspending"

# Construction/trades NAICS — 238xxx subset that matches our lanes
FOCUS_NAICS = {
    "238220",  # Plumbing, Heating, and A/C Contractors
    "238290",  # Other Building Equipment Contractors
    "238320",  # Painting and Wall Covering Contractors
    "238330",  # Flooring Contractors
    "238350",  # Finish Carpentry Contractors
    "238910",  # Site Preparation Contractors
    "238990",  # All Other Specialty Trade Contractors
}

# Demo NAICS for wide testing — set to None in production
DEMO_NAICS = set()

# Combined NAICS set
ALLOWED_NAICS = FOCUS_NAICS | DEMO_NAICS

API_URL = "https://api.usaspending.gov/api/v2/search/spending_by_award/"

SIGNAL_SEEN = str(FEED_DIR / ".signal_seen.json")
# Derive TODAY from America/New_York (EST/EDT)
_NY_OFFSET = timedelta(hours=-5)  # EST (no DST in Dec)
TODAY = (datetime.now(timezone.utc) + _NY_OFFSET).strftime("%Y-%m-%d")
NOW_ISO = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")  # UTC ISO stamp

# Fields we request from the API
REQUEST_FIELDS = [
    "Award ID", "Recipient Name", "Award Amount", "Awarding Agency",
    "Awarding Sub Agency", "NAICS", "PSC",
    "Period of Performance Start Date", "Period of Performance Current End Date",
    "Place of Performance City", "Place of Performance State",
    "Description", "Contract Award Type", "generated_internal_id",
]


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


def fetch_page(page: int = 1) -> dict:
    """Fetch one page of awards from USAspending API."""
    # 7-day lookback window in EST (catches weekends/holidays)
    end_date = TODAY
    start = datetime.strptime(TODAY, "%Y-%m-%d") - timedelta(days=7)
    start_date = start.strftime("%Y-%m-%d")

    payload = {
        "fields": REQUEST_FIELDS,
        "filters": {
            "award_type_codes": ["A", "B", "C", "D"],
            "time_period": [{
                "start_date": start_date,
                "end_date": end_date,
                "date_type": "date_signed",
            }],
            "naics_codes": {"require": sorted(ALLOWED_NAICS)},
        },
        "sort": "Award Amount",
        "order": "desc",
        "limit": 100,
        "page": page,
    }

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        API_URL,
        data=data,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (compatible; AwardsFeed/1.0)",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        print(f"[usaspending_awards] HTTP {e.code}: {body[:500]}", file=sys.stderr)
        return None
    except Exception as e:
        print(f"[usaspending_awards] Request FAILED: {e}", file=sys.stderr)
        return None

    try:
        return json.loads(body)
    except json.JSONDecodeError as e:
        print(f"[usaspending_awards] JSON decode FAILED: {e}", file=sys.stderr)
        return None


def fetch_all_rows() -> list:
    """Fetch up to 100 rows (one page, cap). Returns list of result dicts."""
    result = fetch_page(page=1)
    if result is None:
        return None  # DISTINCT from empty list

    results = result.get("results", [])
    if results is None:
        results = []

    # Persist raw fetch evidence
    os.makedirs(RAW_DIR, exist_ok=True)
    try:
        with open(RAW_DIR / "latest.json", "w") as f:
            json.dump(result, f, indent=2)
    except OSError:
        print(f"[usaspending_awards] Warning: could not persist raw JSON.", file=sys.stderr)

    import hashlib
    sha = hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()
    with open(RAW_DIR / "fetch_meta.json", "w") as f:
        json.dump({
            "fetched_at": NOW_ISO,
            "row_count": len(results),
            "source_url": API_URL,
            "has_next": result.get("page_metadata", {}).get("hasNext", False),
            "sha256": sha,
        }, f)

    print(f"[usaspending_awards] Raw fetch: {len(results)} rows -> data/raw/")
    return results


NAICS_DESC = {
    "238220": "Plumbing/HVAC",
    "238290": "Building Equipment",
    "238320": "Painting",
    "238330": "Flooring",
    "238350": "Finish Carpentry",
    "238910": "Site Prep/Excavation",
    "238990": "Specialty Trades",
}


def why_this_matters(row: dict) -> str:
    naics_code = ""
    naics_obj = row.get("NAICS") or {}
    if isinstance(naics_obj, dict):
        naics_code = (naics_obj.get("code") or "").strip()
    agency = (row.get("Awarding Agency") or "").strip()
    sub = (row.get("Awarding Sub Agency") or "").strip()
    agency_label = f"{agency}/{sub}" if sub else agency
    desc = NAICS_DESC.get(naics_code, f"NAICS {naics_code}")
    is_delivery = "delivery order" in (row.get("Contract Award Type") or "").lower()
    is_definitive = "definitive" in (row.get("Contract Award Type") or "").lower()
    if is_delivery:
        ctype = "DO (task order"
    elif is_definitive:
        ctype = "definitive contract"
    else:
        ctype = (row.get("Contract Award Type") or "contract").lower()
    amount = row.get("Award Amount")
    vs = f" — ${amount:,.2f}" if isinstance(amount, (int, float)) and amount > 0 else ""
    return f"{desc}: {ctype} via {agency_label}{vs}"


def format_row(row: dict) -> dict:
    award_id = (row.get("Award ID") or "").strip()
    gen_id = (row.get("generated_internal_id") or "").strip()
    recipient = (row.get("Recipient Name") or "").strip()
    agency = (row.get("Awarding Agency") or "").strip()
    sub = (row.get("Awarding Sub Agency") or "").strip()
    naics_obj = row.get("NAICS") or {}
    naics_code = (naics_obj.get("code") or "").strip() if isinstance(naics_obj, dict) else ""
    psc_obj = row.get("PSC") or {}
    psc_code = (psc_obj.get("code") or "").strip() if isinstance(psc_obj, dict) else ""
    amount = row.get("Award Amount")
    pp_start = (row.get("Period of Performance Start Date") or "")[:10]
    pp_end = (row.get("Period of Performance Current End Date") or "")[:10]
    city = (row.get("Place of Performance City") or "").strip()
    state = (row.get("Place of Performance State") or "").strip()
    place = f"{city}, {state}" if city and state else city or state or ""
    desc_raw = (row.get("Description") or "").strip()
    award_type = (row.get("Contract Award Type") or "").strip()

    # Build usaspending award page link
    if gen_id:
        link = f"https://www.usaspending.gov/award/{gen_id}"
    else:
        link = ""

    return {
        "award_id": award_id,
        "recipient": recipient,
        "agency": agency,
        "sub_agency": sub,
        "naics": naics_code,
        "psc": psc_code,
        "amount": f"${amount:,.2f}" if isinstance(amount, (int, float)) and amount is not None else "N/A",
        "amount_raw": amount if isinstance(amount, (int, float)) else 0,
        "start_date": pp_start or "N/A",
        "end_date": pp_end or "N/A",
        "place": place or "N/A",
        "description": desc_raw,
        "award_type": award_type,
        "link": link,
        "why_this_matters": why_this_matters(row),
    }


NL = "\n"


def build_md(rows: list, date_label: str, tz_label: str = "") -> str:
    tz_line = f"_Generated: {tz_label}_" if tz_label else ""
    if not rows:
        return (
            f"# USAspending Awards Feed — {date_label}{NL}"
            f"{tz_line}{NL * 2}"
            f"No new focus-area awards.{NL}"
        )
    lines = [
        f"# USAspending Awards Feed — {date_label}",
        tz_line if tz_label else "",
        f"## {len(rows)} New Construction/Trades Award(s)",
        "",
    ]
    for r in rows:
        lines.extend([
            f"### {r['recipient']} — ${r['amount']}",
            f"- **Award ID (PIID):** {r['award_id']}",
            f"- **Agency:** {r['agency']}",
            f"- **Sub Agency:** {r['sub_agency'] or 'N/A'}",
            f"- **NAICS:** {r['naics']} ({NAICS_DESC.get(r['naics'], '')})",
            f"- **PSC:** {r['psc'] or 'N/A'}",
            f"- **Award Type:** {r['award_type'] or 'N/A'}",
            f"- **Start Date:** {r['start_date']}",
            f"- **Place of Performance:** {r['place']}",
            f"- **Description:** {r['description'][:200] or 'N/A'}",
            f"- **Why This Matters:** {r['why_this_matters']}",
            f"- **Link:** {r['link']}",
            "",
        ])
    return NL.join(lines)


def build_csv(rows: list) -> str:
    buf = io.StringIO()
    # Cast amount_raw to string for CSV export
    display_rows = []
    for r in rows:
        dr = dict(r)
        dr["amount_raw"] = f"{dr['amount_raw']:.2f}" if isinstance(dr['amount_raw'], (int, float)) else ""
        display_rows.append(dr)

    fields = ["award_id", "recipient", "agency", "sub_agency", "naics", "psc",
              "amount", "amount_raw", "start_date", "end_date", "place",
              "description", "award_type", "link", "why_this_matters"]
    if not display_rows:
        return ",".join(fields) + NL
    w = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    w.writeheader()
    for r in display_rows:
        w.writerow(r)
    return buf.getvalue()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-empty", action="store_true",
                        help="Allow overwriting a non-empty deliverable with empty content")
    args, _unknown = parser.parse_known_args()

    date_label = TODAY
    tz_label = f"{TODAY}T{NOW_ISO.split('T')[1]} UTC (EST date)"
    md_path = FEED_DIR / f"{date_label}.md"
    csv_path = FEED_DIR / f"{date_label}.csv"

    # Load seen state
    signal_seen = load_signal_seen()

    # Fetch rows from API
    rows = fetch_all_rows()
    if rows is None:
        print(f"[usaspending_awards] FATAL: fetch failed — exiting non-zero, no write.", file=sys.stderr)
        return 1

    if len(rows) == 0:
        print(f"[usaspending_awards] API returned 0 raw rows.", file=sys.stderr)
        return 2  # distinct exit code: honest-zero detection

    print(f"[usaspending_awards] Loaded {len(rows)} raw award rows.")

    # Filter to focus NAICS (should already be filtered by API, but enforce)
    focus_rows = []
    for r in rows:
        naics_obj = r.get("NAICS") or {}
        naics_code = (naics_obj.get("code") or "").strip() if isinstance(naics_obj, dict) else ""
        if naics_code in ALLOWED_NAICS:
            focus_rows.append(r)

    print(f"[usaspending_awards] {len(focus_rows)} match focus NAICS.")

    if len(focus_rows) == 0:
        print(f"[usaspending_awards] ANOMALY: 0 focus-NAICS rows from {len(rows)} raw rows.", file=sys.stderr)
        return 3

    # Filter by not seen
    all_seen = set(signal_seen)
    new_rows = []

    for r in focus_rows:
        award_id = (r.get("Award ID") or "").strip()
        if not award_id:
            continue
        if award_id in all_seen:
            continue
        all_seen.add(award_id)
        new_rows.append(format_row(r))

    # Dedupe by award_id
    seen_ids = set()
    deduped = []
    for r in new_rows:
        if r["award_id"] not in seen_ids:
            seen_ids.add(r["award_id"])
            deduped.append(r)
    new_rows = deduped

    print(f"[usaspending_awards] {len(new_rows)} new award rows this run.")
    print(f"[usaspending_awards] Total seen IDs: {len(all_seen)}")

    # --- NON-DESTRUCTIVE guard ---
    if not new_rows:
        has_existing_data = (
            csv_path.exists() and csv_path.stat().st_size > 100
        ) or (
            md_path.exists() and md_path.stat().st_size > 100
        )
        if has_existing_data and not args.allow_empty:
            print(f"[usaspending_awards] Non-destructive: {date_label} deliverable already has data, "
                  f"0 new rows. Skipping write. (Pass --allow-empty to force overwrite.)")
            with open(SIGNAL_SEEN, "w") as f:
                json.dump({"seen": sorted(all_seen), "updated": TODAY,
                           "updated_tz": tz_label}, f)
            return 0

    # Persist
    os.makedirs(FEED_DIR, exist_ok=True)
    with open(SIGNAL_SEEN, "w") as f:
        json.dump({"seen": sorted(all_seen), "updated": TODAY,
                   "updated_tz": tz_label}, f)

    md_content = build_md(new_rows, date_label, tz_label)
    csv_content = build_csv(new_rows)

    with open(md_path, "w") as f:
        f.write(md_content)
    with open(csv_path, "w") as f:
        f.write(csv_content)

    print(f"[usaspending_awards] Wrote {md_path}")
    print(f"[usaspending_awards] Wrote {csv_path}")

    # Write to quality ledger (quoted single-column signal_id — csv writer)
    try:
        ledger_path = PROJECT / "quality" / "LEDGER.csv"
        os.makedirs(str(ledger_path.parent), exist_ok=True)
        ledger_exists = ledger_path.exists()
        n = len(new_rows)
        ids_sample = ", ".join(r["award_id"] for r in new_rows[:3])
        if n > 3:
            ids_sample += f" (+{n-3} more)"
        with open(str(ledger_path), "a", newline="") as f:
            w = csv.writer(f)
            if not ledger_exists:
                w.writerow(["date","feed","signal_id","action_taken","contacted","disposition"])
            w.writerow([date_label, "usaspending", ids_sample,
                       f"{n} new contract awards", "", ""])
    except Exception as e:
        print(f"[usaspending_awards] Warning: ledger write failed: {e}", file=sys.stderr)

    if new_rows:
        print(NL + "--- NEW AWARD ROWS ---")
        for r in new_rows:
            print(f"  {r['award_id']:40s} | ${r['amount_raw']:>10,.2f} | {r['recipient'][:50]:50s}")

    return 0


if __name__ == "__main__":
    sys.exit(main())