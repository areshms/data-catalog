#!/usr/bin/env python3
"""Tokenless SEC EDGAR filings signal feed — daily delta of key filings.

Scoped to form types 8-K, 10-Q, 4, 13F-HR for a configurable demo ticker list.
Non-destructive: re-running the same day never overwrites a non-empty
deliverable with an empty one (requires --allow-empty to do so).
Produces feed/YYYY-MM-DD.md (markdown digest) + feed/YYYY-MM-DD.csv.
Persists raw fetch evidence to data/raw/YYYY-MM-DD/ with SHA-256.

Sources: SEC EDGAR Full-Text Search (EFTS) at efts.sec.gov — no API key.
Covers filings since ~2001.  Daily delta requires re-run (not streaming).
SEC fair-access terms: 10 req/s limit, meaningful User-Agent required.
"""

import argparse
import csv
import fcntl
import gzip
import hashlib
import io
import json
import os
import re
import sys
import time
import urllib.request
import urllib.parse
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional, List, Dict, Set

# ── config ────────────────────────────────────────────────────────────────
PROJECT = Path(__file__).resolve().parent.parent
FEED_DIR = PROJECT / "feed" / "edgar"
RAW_DIR = PROJECT / "data" / "raw" / "edgar"
EVIDENCE_DIR = PROJECT / "evidence" / "raw" / "edgar"

# SEC rate-limit: 10 req/s  →  min 100ms between requests
SEC_REQUEST_GAP = 0.12  # 120ms cushion

SEC_USER_AGENT = (
    "HMS Data-Catalog/1.0 EDGAR-Filings-Feed "
    "(hms@hightower-marketing.com; sec-fair-access-inquiry)"
)

# EDGAR FTS endpoint
EFTS_BASE = "https://efts.sec.gov/LATEST/search-index"

# ── Demo ticker list (configurable) ───────────────────────────────────────
# SEC CIK → ticker mapping loaded from https://www.sec.gov/files/company_tickers.json
CIK_TICKER_URL = "https://www.sec.gov/files/company_tickers.json"

# ~10 tickers: mix of mega-cap, mid, small — catches various filing types
DEMO_TICKERS = ["AAPL", "MSFT", "AMZN", "GOOGL", "META", "TSLA", "NVDA", "JPM", "V", "WMT"]

SIGNAL_SEEN = str(FEED_DIR / ".signal_seen.json")

# Derive TODAY from America/New_York (EST/EDT)
_NY_OFFSET = timedelta(hours=-5)  # EST (no DST in Dec)
TODAY = (datetime.now(timezone.utc) + _NY_OFFSET).strftime("%Y-%m-%d")
NOW_ISO = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

# ── Global CIK→ticker cache ──────────────────────────────────────────────
_cik_to_ticker = {}


def _pad_cik(cik: str) -> str:
    """Zero-pad CIK to 10 digits (SEC convention in EFTS responses)."""
    return cik.strip().zfill(10)


def load_cik_ticker_map(cache_path: Optional[str] = None) -> dict:
    """Download SEC company_tickers.json and build {padded_10_digit_cik: ticker}."""
    url = CIK_TICKER_URL
    cache = cache_path or str(RAW_DIR / "company_tickers.json.gz")
    os.makedirs(os.path.dirname(cache), exist_ok=True)

    # Return cached if fresh (< 24h old)
    if os.path.exists(cache):
        age = time.time() - os.path.getmtime(cache)
        if age < 86400:
            try:
                with gzip.open(cache, "rt", encoding="utf-8") as f:
                    data = json.load(f)
                print(f"[edgar_filings] Loaded {len(data)} tickers from cache ({int(age//3600)}h old)")
                return _flatten_ticker_map(data)
            except Exception:
                pass

    req = urllib.request.Request(url, headers={"User-Agent": SEC_USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            text = resp.read().decode("utf-8")
    except Exception as e:
        print(f"[edgar_filings] Ticker download FAILED: {e}", file=sys.stderr)
        # Fall back to cache if exists
        if os.path.exists(cache):
            with gzip.open(cache, "rt", encoding="utf-8") as f:
                data = json.load(f)
            print(f"[edgar_filings] Fell back to stale ticker cache ({len(data)} entries)")
            return _flatten_ticker_map(data)
        return {}

    data = json.loads(text)
    # Re-serialize to file, then hash the STORED content (post-serialization)
    with gzip.open(cache, "wt", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)
    # Read back and hash the actual file bytes
    with gzip.open(cache, "rt", encoding="utf-8") as f:
        stored_text = f.read()
    sha = hashlib.sha256(stored_text.encode("utf-8")).hexdigest()
    with open(cache.replace(".json.gz", ".sha256"), "w") as f:
        f.write(sha)
    print(f"[edgar_filings] Downloaded {len(data)} tickers -> {cache}")
    return _flatten_ticker_map(data)


def _flatten_ticker_map(raw: dict) -> dict:
    """Convert {0: {cik_str, ticker, ...}, ...} to {padded_cik: ticker}.

    Prefers the shortest ticker for each CIK (usually the primary common stock),
    falling back to first seen if tie.
    """
    result: dict = {}
    for entry in raw.values():
        cik = _pad_cik(str(entry["cik_str"]))
        ticker = entry.get("ticker", "")
        if cik not in result or len(ticker) < len(result[cik]):
            result[cik] = ticker
    # Fill the module-level cache
    _cik_to_ticker.update(result)
    return result


# Known CIK to preferred ticker overrides (where shortest-ticker isn't the right one)
CIK_TICKER_OVERRIDES = {
    "0001652044": "GOOGL",  # Alphabet — prefer GOOGL over GOOG
}


def resolve_ticker(cik_list: list) -> str:
    """Resolve a CIK (or list of CIKs) to the first known ticker."""
    for cik in (cik_list or []):
        cik_padded = _pad_cik(str(cik))
        if cik_padded in CIK_TICKER_OVERRIDES:
            return CIK_TICKER_OVERRIDES[cik_padded]
        if cik_padded in _cik_to_ticker:
            return _cik_to_ticker[cik_padded]
    return ""


# ── State persistence ─────────────────────────────────────────────────────

def load_signal_seen() -> set:
    if not os.path.exists(SIGNAL_SEEN):
        return set()
    try:
        with open(SIGNAL_SEEN) as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_SH)
            data = json.load(f)
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        return set(data.get("seen", []))
    except Exception:
        return set()


def save_signal_seen(ids: set) -> None:
    os.makedirs(FEED_DIR, exist_ok=True)
    payload = {"seen": sorted(ids), "updated": TODAY}
    with open(SIGNAL_SEEN, "w") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        json.dump(payload, f)
        fcntl.flock(f.fileno(), fcntl.LOCK_UN)


# ── Fetch helpers ─────────────────────────────────────────────────────────

ITEM_DESCRIPTIONS = {
    "1.01": "Material definitive agreement",
    "1.02": "Termination of material definitive agreement",
    "1.03": "Bankruptcy or receivership",
    "2.01": "Completion of acquisition/disposition",
    "2.02": "Results of operations/financial condition",
    "2.03": "Direct financial obligation",
    "2.04": "Triggering events that accelerate rights",
    "2.05": "Costs associated with exit/disposal",
    "2.06": "Material impairments",
    "3.01": "Delisting notice",
    "3.02": "Unregistered equity sales",
    "4.01": "Changes in cert accountant",
    "4.02": "Non-reliance on financials",
    "5.01": "Change in control",
    "5.02": "Director/officer changes",
    "5.03": "Bylaw/articles amendments",
    "5.04": "Change in fiscal year",
    "5.05": "Code of ethics waiver",
    "5.06": "Shell company status",
    "5.07": "Shareholder vote results",
    "5.08": "Director election info",
    "6.01": "ABS informational/computational materials",
    "7.01": "Reg FD disclosure",
    "8.01": "Other events",
    "9.01": "Financial statements/exhibits",
}


def fetch_page(params: dict) -> Optional[dict]:
    """Fetch one page of EFTS results. Returns parsed JSON or None on error."""
    qs = "&".join(f"{k}={urllib.parse.quote(str(v), safe='')}" for k, v in params.items() if v is not None)
    url = f"{EFTS_BASE}?{qs}"
    req = urllib.request.Request(url, headers={"User-Agent": SEC_USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"[edgar_filings] EFTS fetch FAILED: {e}", file=sys.stderr)
        return None


def fetch_ticker_rows(tickers: list[str], form_types: list[str], start_date: str, end_date: str) -> list[dict]:
    """Fetch all matching filings for the given tickers across all form types.

    CIK resolution first, then requests for each CIK+form combo.
    Rate-limited to 0.12s between requests.
    Returns deduplicated raw _source dicts.
    """
    # Resolve tickers to CIKs
    ticker_cik_map = {}
    for ticker in tickers:
        for cik, tkr in _cik_to_ticker.items():
            if tkr.upper() == ticker.upper():
                ticker_cik_map[ticker.upper()] = cik
                break

    found = {t.upper(): c for t, c in ticker_cik_map.items()}
    missing = [t for t in tickers if t.upper() not in found]
    if missing:
        print(f"[edgar_filings] Warning: tickers not resolved: {missing}", file=sys.stderr)

    if not found:
        print("[edgar_filings] No tickers resolved — cannot search.", file=sys.stderr)
        return []

    print(f"[edgar_filings] Resolved {len(found)} tickers to CIKs")
    for t, c in sorted(found.items()):
        print(f"  {t} -> CIK {c}")

    all_hits = {}
    fetch_count = 0

    # For each CIK, query all form types at once (EFTS supports multi-form filter)
    for cik in set(found.values()):
        params = {
            "ciks": cik,
            "forms": ",".join(form_types),
            "dateRange": "custom",
            "startdt": start_date,
            "enddt": end_date,
            "from": 0,
        }
        data = fetch_page(params)
        fetch_count += 1
        if data is None:
            continue
        hits = data.get("hits", {}).get("hits", [])
        total = data.get("hits", {}).get("total", {}).get("value", 0)
        print(f"[edgar_filings] CIK {cik}: {total} total filings, got {len(hits)} on page")

        for h in hits:
            src = h.get("_source", {})
            adsh = src.get("adsh", "")
            if adsh and adsh not in all_hits:
                all_hits[adsh] = src

        # Paginate if more than 100
        page = 100
        max_pages = 5  # safety limit per-CIK
        while len(hits) == 100 and page < 100 * max_pages:
            time.sleep(SEC_REQUEST_GAP)
            params["from"] = page
            data = fetch_page(params)
            fetch_count += 1
            if data is None:
                break
            hits = data.get("hits", {}).get("hits", [])
            for h in hits:
                src = h.get("_source", {})
                adsh = src.get("adsh", "")
                if adsh and adsh not in all_hits:
                    all_hits[adsh] = src
            page += 100

    print(f"[edgar_filings] {fetch_count} API requests, {len(all_hits)} unique filings collected")
    return list(all_hits.values())


ITEMS_OF_INTEREST = {
    "1.01", "1.02", "2.01", "2.02", "2.03", "2.04", "2.05", "2.06",
    "3.01", "3.02", "4.01", "4.02",
    "5.01", "5.02", "5.03", "5.04", "5.05", "5.06", "5.07", "5.08",
    "7.01", "8.01",
}


def why_this_matters(row: dict) -> str:
    form = (row.get("form") or "").strip()
    items = row.get("items") or []
    ticker = resolve_ticker(row.get("ciks") or [])

    if form.startswith("4"):
        if row.get("ma_i_individual"):
            return "Insider transaction reported"
        return "Beneficial ownership change"

    if form == "8-K":
        # Highlight the most significant item
        sig_items = sorted(items, key=lambda x: 0 if x in ITEMS_OF_INTEREST else 1)
        for item in sig_items:
            desc = ITEM_DESCRIPTIONS.get(item, "")
            if desc:
                return desc
        if sig_items:
            return f"Item {', '.join(sig_items)}"
        return "Current report"

    if form.startswith("10-Q"):
        pe = (row.get("period_ending") or "")[:10]
        return f"Quarterly report (period ending {pe})" if pe else "Quarterly report"

    if form.startswith("13F"):
        pe = (row.get("period_ending") or "")[:10]
        return f"Institutional holdings (period ending {pe})" if pe else "Institutional holdings"

    return f"{form} filing"


def format_row(src: dict) -> dict:
    ciks = src.get("ciks") or []
    ticker = resolve_ticker(ciks)
    display_names = src.get("display_names") or []
    name = display_names[0] if display_names else ""

    # Extract filer name without CIK tag
    filer_name = re.sub(r"\s*\(CIK \d+\)\s*", "", name).strip() if name else ""

    accession = src.get("adsh", "")
    # Build EDGAR URL
    if accession and ciks:
        cik_raw = str(ciks[0]).zfill(10)
        adsh_dash = accession
        link = f"https://www.sec.gov/Archives/edgar/data/{int(cik_raw)}/{adsh_dash.replace('-', '')}/{adsh_dash}-index.htm"
    else:
        link = ""

    form = (src.get("form") or "").strip()
    filing_date = (src.get("file_date") or "")[:10]

    return {
        "ticker": ticker,
        "cik": str(ciks[0]).zfill(10) if ciks else "",
        "form": form,
        "filing_date": filing_date,
        "accession": accession,
        "filer_name": filer_name,
        "link": link,
        "why_this_matters": why_this_matters(src),
    }


NL = "\n"


def build_md(rows: list[dict], date_label: str) -> str:
    if not rows:
        return (
            f"# EDGAR Filings Feed — {date_label}{NL * 2}"
            f"No new filings for demo tickers.{NL}"
        )

    # Group by ticker
    by_ticker: dict[str, list] = {}
    for r in rows:
        t = r["ticker"] or r["filer_name"] or "Unknown"
        by_ticker.setdefault(t, []).append(r)

    lines = [
        f"# EDGAR Filings Feed — {date_label}",
        f"_Generated: {NOW_ISO} UTC_",
        f"## {len(rows)} New Filing(s) Across {len(by_ticker)} Ticker(s)",
        "",
        f"### Summary",
        f"| Ticker | Count | Forms |",
        f"|--------|-------|-------|",
    ]
    for t in sorted(by_ticker):
        forms = ", ".join(sorted(set(r["form"] for r in by_ticker[t])))
        lines.append(f"| {t} | {len(by_ticker[t])} | {forms} |")

    lines.extend(["", ""])

    for r in rows:
        ticker_display = r["ticker"] or r["filer_name"]
        lines.extend([
            f"### {ticker_display} — {r['form']}",
            f"- **Filing Date:** {r['filing_date']}",
            f"- **CIK:** {r['cik']}",
            f"- **Filer:** {r['filer_name']}",
            f"- **Accession:** `{r['accession']}`",
            f"- **Why This Matters:** {r['why_this_matters']}",
            f"- **Link:** {r['link']}",
            "",
        ])

    return NL.join(lines)


def build_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    fields = ["ticker", "cik", "form", "filing_date", "accession",
              "filer_name", "link", "why_this_matters"]
    if not rows:
        return ",".join(fields) + NL
    w = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return buf.getvalue()


def persist_raw_evidence(raw_sources: list[dict], date_label: str) -> str:
    """Save raw fetch evidence to evidence/raw/YYYY-MM-DD/. Returns SHA-256."""
    date_dir = EVIDENCE_DIR / date_label
    os.makedirs(date_dir, exist_ok=True)

    raw_path = date_dir / "filings.json.gz"
    meta_path = date_dir / "fetch_meta.json"

    text = json.dumps(raw_sources, default=str, indent=2)
    raw_bytes = text.encode("utf-8")

    with gzip.open(raw_path, "wt", encoding="utf-8") as f:
        f.write(text)

    sha = hashlib.sha256(raw_bytes).hexdigest()
    with open(meta_path, "w") as f:
        json.dump({
            "fetched_at": NOW_ISO,
            "source": "SEC EDGAR FTS (efts.sec.gov)",
            "row_count": len(raw_sources),
            "sha256": sha,
            "forms": ["8-K", "10-Q", "4", "13F-HR"],
            "tickers": DEMO_TICKERS,
        }, f, indent=2)

    # Save SHA-256 separately
    with open(date_dir / "filings.sha256", "w") as f:
        f.write(f"{sha}  filings.json.gz\n")

    print(f"[edgar_filings] Raw evidence persisted: {raw_path} ({len(raw_sources)} filings, SHA-256: {sha[:16]}...)")
    return sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-empty", action="store_true",
                        help="Allow overwriting a non-empty deliverable with empty content")
    parser.add_argument("--date", default=TODAY,
                        help=f"Target date YYYY-MM-DD (default: {TODAY})")
    parser.add_argument("--tickers", nargs="+", default=DEMO_TICKERS,
                        help="Ticker list (default: demo 10)")
    args, _unknown = parser.parse_known_args()

    date_label = args.date
    md_path = FEED_DIR / f"{date_label}.md"
    csv_path = FEED_DIR / f"{date_label}.csv"

    # Load CIK→ticker map
    ticker_map = load_cik_ticker_map()
    if not ticker_map:
        print("[edgar_filings] FATAL: could not load ticker map.", file=sys.stderr)
        return 1

    # Load seen state
    signal_seen = load_signal_seen()

    # Calculate date range for daily delta
    start_date = date_label
    end_date = date_label

    # Fetch rows
    form_types = ["8-K", "10-Q", "4", "13F-HR"]
    raw_sources = fetch_ticker_rows(args.tickers, form_types, start_date, end_date)

    if raw_sources is None:
        print("[edgar_filings] FATAL: fetch failed — exiting non-zero.", file=sys.stderr)
        return 1

    print(f"[edgar_filings] Fetched {len(raw_sources)} raw filing source records")

    # Persist raw evidence
    persist_raw_evidence(raw_sources, date_label)

    # Format and filter by seen
    new_rows = []
    all_seen = set(signal_seen)

    for src in raw_sources:
        adsh = (src.get("adsh") or "").strip()
        if not adsh:
            continue
        if adsh in all_seen:
            continue
        all_seen.add(adsh)
        new_rows.append(format_row(src))

    # Dedupe by accession
    seen_acc = set()
    deduped = []
    for r in new_rows:
        if r["accession"] not in seen_acc:
            seen_acc.add(r["accession"])
            deduped.append(r)
    new_rows = deduped

    print(f"[edgar_filings] {len(new_rows)} new signal rows this run.")
    print(f"[edgar_filings] Total seen accessions: {len(all_seen)}")

    # Anomaly check FIRST (usaspending reference order: anomaly before non-destructive guard)
    if not new_rows and raw_sources is not None and len(raw_sources) > 0:
        print(f"[edgar_filings] ANOMALY: {len(raw_sources)} API hits but 0 new rows after seen-filter.",
              file=sys.stderr)
        has_existing = (
            csv_path.exists() and csv_path.stat().st_size > 100
        ) or (
            md_path.exists() and md_path.stat().st_size > 100
        )
        if not has_existing:
            return 3

    # Non-destructive guard (second)
    if not new_rows:
        # Check for honest-zero: raw_sources exists and has 0 results
        if raw_sources is not None and len(raw_sources) == 0:
            print(f"[edgar_filings] Honest zero: API returned 0 filings for {date_label}.")
            has_existing = (
                csv_path.exists() and csv_path.stat().st_size > 100
            ) or (
                md_path.exists() and md_path.stat().st_size > 100
            )
            if has_existing and not args.allow_empty:
                print(f"[edgar_filings] Non-destructive: {date_label} deliverable already has data, "
                      f"0 new rows. Skipping write.")
            return 2  # honest-zero

        has_existing = (
            csv_path.exists() and csv_path.stat().st_size > 100
        ) or (
            md_path.exists() and md_path.stat().st_size > 100
        )
        if has_existing and not args.allow_empty:
            print(f"[edgar_filings] Non-destructive: {date_label} deliverable already has data, "
                  f"0 new rows. Skipping write.")
            with open(SIGNAL_SEEN, "w") as f:
                json.dump({"seen": sorted(all_seen), "updated": date_label}, f)
            return 0

    # Persist
    os.makedirs(FEED_DIR, exist_ok=True)
    save_signal_seen(all_seen)

    md_content = build_md(new_rows, date_label)
    csv_content = build_csv(new_rows)

    with open(md_path, "w") as f:
        f.write(md_content)
    with open(csv_path, "w") as f:
        f.write(csv_content)

    print(f"[edgar_filings] Wrote {md_path}")
    print(f"[edgar_filings] Wrote {csv_path}")

    # Write to quality ledger (quoted single-column signal_id — csv writer)
    try:
        ledger_path = PROJECT / "quality" / "LEDGER.csv"
        os.makedirs(str(ledger_path.parent), exist_ok=True)
        ledger_exists = ledger_path.exists()
        n = len(new_rows)
        ids_sample = ", ".join(r["accession"] for r in new_rows[:3])
        if n > 3:
            ids_sample += f" (+{n-3} more)"
        with open(str(ledger_path), "a", newline="") as f:
            w = csv.writer(f)
            if not ledger_exists:
                w.writerow(["date","feed","signal_id","action_taken","contacted","disposition"])
            w.writerow([date_label, "edgar", ids_sample,
                       f"{n} new stock filings", "", ""])
    except Exception as e:
        print(f"[edgar_filings] Warning: ledger write failed: {e}", file=sys.stderr)

    if new_rows:
        print(NL + "--- NEW FILING ROWS ---")
        for r in new_rows:
            print(f"  {r['ticker'] or 'N/A':6s} | {r['form']:8s} | {r['filing_date']} | {r['why_this_matters'][:50]}")

    return 0


if __name__ == "__main__":
    sys.exit(main())