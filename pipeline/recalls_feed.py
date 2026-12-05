#!/usr/bin/env python3
"""Recalls Feed — combined FDA + NHTSA recall signals into one daily digest.

Identity = (source, recall_number). Non-destructive: re-running the same day
never overwrites a non-empty deliverable with an empty one.
Produces feed/YYYY-MM-DD.md (markdown digest) + feed/YYYY-MM-DD.csv.

Sources:
  - openFDA Drug Enforcement (tokenless)
  - openFDA Food Enforcement (tokenless)
  - NHTSA Vehicle Recalls (tokenless, scraped by top makes/models for 2022-2025)

See datasheet/RECALLS.md for full provenance, schema, gaps, and rate-limit info.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import sys
import urllib.error
import urllib.request
import urllib.parse
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

# ── config ────────────────────────────────────────────────────────────────
PROJECT = Path(__file__).resolve().parent.parent
FEED_DIR = PROJECT / "feed" / "recalls"
RAW_DIR = PROJECT / "data" / "raw" / "recalls"

# Lookback window for FDA recall report_date
# report_date is the FDA weekly enforcement-report date, which lags 2-5 weeks
FDA_LOOKBACK_DAYS = 45

# NHTSA: sample top vehicle makes across recent model years
NHTSA_YEARS = [2022, 2023, 2024, 2025]
NHTSA_TOP_MAKES = [
    "ACURA", "AUDI", "BMW", "BUICK", "CADILLAC", "CHEVROLET", "CHRYSLER",
    "DODGE", "FORD", "GMC", "HONDA", "HYUNDAI", "INFINITI", "JAGUAR",
    "JEEP", "KIA", "LAND ROVER", "LEXUS", "LINCOLN", "MAZDA", "MERCEDES-BENZ",
    "MINI", "MITSUBISHI", "NISSAN", "PORSCHE", "RAM", "SUBARU", "TESLA",
    "TOYOTA", "VOLKSWAGEN", "VOLVO",
]
# Top 1-2 models per make (most popular)
NHTSA_MODEL_SLUGS = {
    "ACURA": ["MDX", "RDX"],
    "AUDI": ["Q5", "A4"],
    "BMW": ["3 SERIES", "X5"],
    "BUICK": ["ENCORE", "ENCLAVE"],
    "CADILLAC": ["ESCALADE", "XT5"],
    "CHEVROLET": ["SILVERADO", "EQUINOX"],
    "CHRYSLER": ["PACIFICA", "300"],
    "DODGE": ["DURANGO", "CHARGER"],
    "FORD": ["F-150", "ESCAPE"],
    "GMC": ["SIERRA", "TERRAIN"],
    "HONDA": ["CIVIC", "CR-V"],
    "HYUNDAI": ["TUCSON", "ELANTRA"],
    "INFINITI": ["QX60", "Q50"],
    "JAGUAR": ["F-PACE", "XF"],
    "JEEP": ["GRAND CHEROKEE", "WRANGLER"],
    "KIA": ["SPORTAGE", "FORTE"],
    "LAND ROVER": ["RANGE ROVER SPORT", "DISCOVERY"],
    "LEXUS": ["RX", "ES"],
    "LINCOLN": ["NAUTILUS", "CORSAIR"],
    "MAZDA": ["CX-5", "MAZDA3"],
    "MERCEDES-BENZ": ["C-CLASS", "GLC"],
    "MINI": ["HARDTOP", "COUNTRYMAN"],
    "MITSUBISHI": ["OUTLANDER", "MIRAGE"],
    "NISSAN": ["ROGUE", "ALTIMA"],
    "PORSCHE": ["CAYENNE", "MACAN"],
    "RAM": ["1500", "2500"],
    "SUBARU": ["OUTBACK", "FORESTER"],
    "TESLA": ["MODEL Y", "MODEL 3"],
    "TOYOTA": ["CAMRY", "RAV4"],
    "VOLKSWAGEN": ["TIGUAN", "JETTA"],
    "VOLVO": ["XC90", "XC60"],
}

SECONDS_BETWEEN_NHTSA_CALLS = 0.35  # ~3 calls/sec, well within any rate limit

SIGNAL_SEEN = str(FEED_DIR / ".signal_seen.json")
_NY_OFFSET = timedelta(hours=-5)  # EST (no DST in Dec)
TODAY = (datetime.now(timezone.utc) + _NY_OFFSET).strftime("%Y-%m-%d")
NOW_ISO = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ── Seen-state helpers (same pattern as SAM feed) ─────────────────────────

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


# ── openFDA fetcher ──────────────────────────────────────────────────────

OPENFDA_BASE = "https://api.fda.gov"
CATEGORY_ENDPOINTS = {
    "drug": f"{OPENFDA_BASE}/drug/enforcement.json",
    "food": f"{OPENFDA_BASE}/food/enforcement.json",
}


def fetch_openfda_rows(category: str, lookback_days: int = FDA_LOOKBACK_DAYS) -> list:
    """Fetch FDA enforcement recalls for one category.

    Returns list of parsed JSON dicts, or None on total failure.
    Persists raw fetch evidence.
    """
    start_dt = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    start_str = start_dt.strftime("%Y%m%d")
    end_str = datetime.now(timezone.utc).strftime("%Y%m%d")

    all_results = []
    # openFDA max limit = 1000; page with skip
    skip = 0
    batch_size = 1000
    max_total = 10000  # safety ceiling

    while skip < max_total:
        params = {
            "search": f"report_date:[{start_str} TO {end_str}]",
            "limit": batch_size,
            "skip": skip,
        }
        url = CATEGORY_ENDPOINTS[category] + "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(
            url, headers={"User-Agent": "RecallsFeed/1.0"}
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 404:
                # openFDA returns 404 when no results match the search
                break
            print(f"[recalls_feed] openFDA {category} HTTP {e.code}: {e}",
                  file=sys.stderr)
            return None if not all_results else all_results
        except Exception as e:
            print(f"[recalls_feed] openFDA {category} fetch error: {e}",
                  file=sys.stderr)
            return None if not all_results else all_results

        batch = data.get("results", [])
        if not batch:
            break
        all_results.extend(batch)
        total = data.get("meta", {}).get("results", {}).get("total", 0)
        skip += batch_size
        if skip >= total:
            break
        time.sleep(0.15)  # polite pause between pages

    return all_results


# ── NHTSA fetcher ────────────────────────────────────────────────────────

NHTSA_RECALL_URL = "https://api.nhtsa.gov/recalls/recallsByVehicle"


def make_models_for_year(make: str, year: int) -> list:
    """Get models for a make/year from NHTSA's product listing."""
    url = (
        f"https://api.nhtsa.gov/products/vehicle/models"
        f"?modelYear={year}&make={urllib.parse.quote(make)}&issueType=r"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "RecallsFeed/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            d = json.loads(resp.read().decode())
            return [m["model"] for m in d.get("results", []) if m.get("model")]
    except Exception as e:
        print(f"[recalls_feed] NHTSA models error {make}/{year}: {e}",
              file=sys.stderr)
        return []


def fetch_nhtsa_rows() -> list:
    """Fetch vehicle recalls by iterating common makes/models over recent years.

    Uses a preset slug list for top makes and tries their known model names.
    Falls back to NHTSA's own model listing for the rest.
    Returns a list of parsed recall dicts.
    """
    all_recalls = []
    seen_campaign = set()

    def slug_recalls(make: str, model: str, year: int) -> list:
        url = (
            f"{NHTSA_RECALL_URL}"
            f"?make={urllib.parse.quote(make)}"
            f"&model={urllib.parse.quote(model)}"
            f"&modelYear={year}"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "RecallsFeed/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                d = json.loads(resp.read().decode())
                return d.get("results", [])
        except Exception as e:
            print(f"[recalls_feed] NHTSA recall error {make}/{model}/{year}: {e}",
                  file=sys.stderr)
            return []

    for year in NHTSA_YEARS:
        for make in NHTSA_TOP_MAKES:
            models = NHTSA_MODEL_SLUGS.get(make, [])
            if not models:
                continue
            for model in models:
                recs = slug_recalls(make, model, year)
                for r in recs:
                    cid = r.get("NHTSACampaignNumber", "")
                    if cid and cid not in seen_campaign:
                        seen_campaign.add(cid)
                        all_recalls.append(r)
                time.sleep(SECONDS_BETWEEN_NHTSA_CALLS)

    print(f"[recalls_feed] NHTSA: collected {len(all_recalls)} unique campaign(s)")
    return all_recalls


# ── Row normalization ────────────────────────────────────────────────────

NL = "\n"


def normalize_fda_row(r: dict, source_label: str) -> dict:
    """Normalize an openFDA enforcement dict into the standard row shape."""
    recall_num = (r.get("recall_number") or "").strip()
    cls_raw = (r.get("classification") or "").strip()
    # When recall_number is empty, derive dedup key from product-level hash
    if recall_num:
        dedup_key = f"{source_label}::{recall_num}"
    else:
        product = (r.get("product_description") or "").strip()
        dedup_key = f"{source_label}::__{hashlib.sha256(product.encode('utf-8')).hexdigest()[:16]}"
    return {
        "source": source_label,
        "recall_number": recall_num,
        "dedup_key": dedup_key,
        "class_type": cls_raw,
        "product_description": (r.get("product_description") or "").strip(),
        "brand_company": (r.get("recalling_firm") or "").strip(),
        "recall_date": (r.get("recall_initiation_date") or "")[:10],
        "report_date": (r.get("report_date") or "")[:10],
        "status": (r.get("status") or "").strip(),
        "link": f"https://api.fda.gov/{source_label}/enforcement.json?search=recall_number:%22{urllib.parse.quote(recall_num)}%22",
        "why_it_matters": fda_why_matters(cls_raw, r.get("reason_for_recall", "")),
    }


def fda_why_matters(cls: str, reason: str) -> str:
    sev = {"Class I": "HIGH — serious health risk",
           "Class II": "MEDIUM — temporary/reversible risk",
           "Class III": "LOW — unlikely to cause adverse effects"}.get(cls, cls)
    reason_short = (reason or "")[:120]
    return f"{sev}: {reason_short}"


def normalize_nhtsa_row(r: dict) -> dict:
    """Normalize a NHTSA recall dict into the standard row shape."""
    campaign = (r.get("NHTSACampaignNumber") or "").strip()
    mfr = (r.get("Manufacturer") or "").strip()
    summary = (r.get("Summary") or "").strip()
    component = (r.get("Component") or "").strip()
    report_date = (r.get("ReportReceivedDate") or "").strip()
    # ReportReceivedDate is DD/MM/YYYY — normalize
    if report_date and len(report_date) == 10 and "/" in report_date:
        try:
            dt = datetime.strptime(report_date, "%d/%m/%Y")
            report_date = dt.strftime("%Y-%m-%d")
        except ValueError:
            pass
    make = (r.get("Make") or "").strip()
    model = (r.get("Model") or "").strip()
    mfr_yr = (r.get("ModelYear") or "").strip()
    product = f"{mfr} {make} {model} ({mfr_yr})"
    if component:
        product += f" — {component}"
    park = ""
    if r.get("parkIt"):
        park = " PARK IMMEDIATELY."
    if r.get("parkOutSide"):
        park = " PARK OUTSIDE IMMEDIATELY."

    return {
        "source": "nhtsa",
        "recall_number": campaign,
        "dedup_key": f"nhtsa::{campaign}",
        "class_type": component or "Vehicle Recall",
        "product_description": product,
        "brand_company": mfr,
        "recall_date": report_date,
        "report_date": report_date,
        "status": "Ongoing" if not summary.endswith("completed.") else "Completed",
        "link": f"https://www.nhtsa.gov/recalls?nhtsaId={campaign}",
        "why_it_matters": f"Vehicle safety recall: {summary[:200]}{park}",
    }


# ── Digest builders ──────────────────────────────────────────────────────


def build_md(rows: list, date_label: str, tz_label: str = "") -> str:
    tz_line = f"_Generated: {tz_label}_" if tz_label else ""
    if not rows:
        return (
            f"# Recalls Feed — {date_label}{NL}"
            f"{tz_line}{NL * 2}"
            f"No new recalls found.{NL}"
        )

    # Group by source
    sources = {}
    for r in rows:
        src = r.get("source", "unknown")
        sources.setdefault(src, []).append(r)

    lines = [
        f"# Recalls Feed — {date_label}",
        f"_Generated: {tz_label}_" if tz_label else "",
        f"## {len(rows)} New Recall(s)",
        "",
    ]
    for src in sorted(sources):
        src_rows = sources[src]
        label = {"drug": "FDA — Drug Recall",
                 "food": "FDA — Food Recall",
                 "nhtsa": "NHTSA — Vehicle Recall"}.get(src, src.upper())
        lines.append(f"### {label} ({len(src_rows)})")
        lines.append("")
        for r in src_rows:
            lines.extend([
                f"#### {r['brand_company']} — {r['product_description'][:80]}",
                f"- **Recall #:** {r['recall_number']}",
                f"- **Classification/Type:** {r['class_type']}",
                f"- **Brand/Company:** {r['brand_company']}",
                f"- **Recall Date:** {r['recall_date']}",
                f"- **Report Date:** {r['report_date']}",
                f"- **Status:** {r['status']}",
                f"- **Link:** {r['link']}",
                f"- **Why It Matters:** {r['why_it_matters']}",
                "",
            ])
    return NL.join(lines)


def build_csv(rows: list) -> str:
    buf = io.StringIO()
    fields = ["source", "recall_number", "class_type", "product_description",
              "brand_company", "recall_date", "report_date", "status",
              "link", "why_it_matters"]
    if not rows:
        return ",".join(fields) + NL
    w = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return buf.getvalue()


# ── Persist evidence ─────────────────────────────────────────────────────

def persist_raw(label: str, raw_json: str) -> dict:
    """Save raw fetch output to data/raw/ with metadata."""
    os.makedirs(RAW_DIR, exist_ok=True)
    sha = hashlib.sha256(raw_json.encode()).hexdigest()
    try:
        with gzip.open(RAW_DIR / f"latest_{label}.json.gz", "wt", encoding="utf-8") as f:
            f.write(raw_json)
    except OSError:
        pass
    return {"sha256": sha}


# ── Main ─────────────────────────────────────────────────────────────────


def fetch_all_sources():
    """Fetch from all sources. Returns (rows_dict, summary_steps).

    rows_dict: {source_label: [raw_rows]}
    Returns None for a source if its fetch failed (distinct from empty list).
    """
    rows_dict = {}

    # openFDA Drug
    print("[recalls_feed] Fetching FDA Drug recalls...")
    drug_raw = fetch_openfda_rows("drug")
    if drug_raw is None:
        print("[recalls_feed] FATAL: FDA Drug fetch failed.", file=sys.stderr)
        return None
    rows_dict["drug"] = drug_raw
    print(f"[recalls_feed] FDA Drug: {len(drug_raw)} raw rows")

    # openFDA Food
    print("[recalls_feed] Fetching FDA Food recalls...")
    food_raw = fetch_openfda_rows("food")
    if food_raw is None:
        print("[recalls_feed] FATAL: FDA Food fetch failed.", file=sys.stderr)
        return None
    rows_dict["food"] = food_raw
    print(f"[recalls_feed] FDA Food: {len(food_raw)} raw rows")

    # NHTSA
    print("[recalls_feed] Fetching NHTSA recalls...")
    nhtsa_raw = fetch_nhtsa_rows()
    rows_dict["nhtsa"] = nhtsa_raw
    print(f"[recalls_feed] NHTSA: {len(nhtsa_raw)} raw rows")

    return rows_dict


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

    # Fetch all sources
    sources = fetch_all_sources()
    if sources is None:
        print(f"[recalls_feed] FATAL: fetch failed — exiting non-zero.",
              file=sys.stderr)
        return 1

    # Persist raw evidence
    for label, raw_rows in sources.items():
        persist_raw(label, json.dumps(raw_rows))

    total_raw = sum(len(v) for v in sources.values())
    if total_raw == 0:
        print(f"[recalls_feed] All sources returned 0 rows.", file=sys.stderr)
        return 2

    print(f"[recalls_feed] Total raw rows across all sources: {total_raw}")

    # Normalize rows, filter by seen, dedupe
    all_seen = set(signal_seen)
    new_rows = []

    # openFDA → normalize
    for label in ["drug", "food"]:
        for r in sources.get(label, []):
            nr = normalize_fda_row(r, label)
            dk = nr["dedup_key"]
            if dk in all_seen:
                continue
            all_seen.add(dk)
            new_rows.append(nr)

    # NHTSA → normalize
    for r in sources.get("nhtsa", []):
        nr = normalize_nhtsa_row(r)
        dk = nr["dedup_key"]
        if dk in all_seen:
            continue
        all_seen.add(dk)
        new_rows.append(nr)

    # Final dedupe pass (safety)
    seen_keys = set()
    deduped = []
    for r in new_rows:
        if r["dedup_key"] not in seen_keys:
            seen_keys.add(r["dedup_key"])
            deduped.append(r)
    new_rows = deduped

    print(f"[recalls_feed] {len(new_rows)} new rows this run.")
    print(f"[recalls_feed] Total seen: {len(all_seen)}")

    # Anomaly check FIRST (usaspending reference order: anomaly before non-destructive guard)
    if not new_rows and total_raw > 0:
        print(f"[recalls_feed] ANOMALY: {total_raw} raw rows but 0 new after seen-filter.",
              file=sys.stderr)
        has_existing_data = (
            csv_path.exists() and csv_path.stat().st_size > 100
        ) or (
            md_path.exists() and md_path.stat().st_size > 100
        )
        if not has_existing_data:
            return 3

    # Non-destructive guard (second)
    if not new_rows:
        has_existing_data = (
            csv_path.exists() and csv_path.stat().st_size > 100
        ) or (
            md_path.exists() and md_path.stat().st_size > 100
        )
        if has_existing_data and not args.allow_empty:
            print(f"[recalls_feed] Non-destructive: {date_label} has data, "
                  f"0 new rows. Skipping write.")
            save_signal_seen(all_seen, tz_label)
            return 0

    # Persist
    os.makedirs(FEED_DIR, exist_ok=True)
    save_signal_seen(all_seen, tz_label)

    md_content = build_md(new_rows, date_label, tz_label)
    csv_content = build_csv(new_rows)

    with open(md_path, "w") as f:
        f.write(md_content)
    with open(csv_path, "w") as f:
        f.write(csv_content)

    print(f"[recalls_feed] Wrote {md_path}")
    print(f"[recalls_feed] Wrote {csv_path}")

    # Write to quality ledger (quoted single-column signal_id — csv writer)
    try:
        ledger_path = PROJECT / "quality" / "LEDGER.csv"
        os.makedirs(str(ledger_path.parent), exist_ok=True)
        ledger_exists = ledger_path.exists()
        n = len(new_rows)
        ids_sample = ", ".join(r["recall_number"] for r in new_rows[:3])
        if n > 3:
            ids_sample += f" (+{n-3} more)"
        with open(str(ledger_path), "a", newline="") as f:
            w = csv.writer(f)
            if not ledger_exists:
                w.writerow(["date","feed","signal_id","action_taken","contacted","disposition"])
            w.writerow([date_label, "recalls", ids_sample,
                       f"{n} new recall rows", "", ""])
    except Exception as e:
        print(f"[recalls_feed] Warning: ledger write failed: {e}", file=sys.stderr)

    if new_rows:
        print(NL + "--- NEW RECALLS ---")
        for r in new_rows:
            print(f"  {r['source']:10s} | {r['recall_number']:20s} | "
                  f"{r['brand_company'][:40]:40s} | {r['status'][:15]:15s}")

    return 0


if __name__ == "__main__":
    sys.exit(main())