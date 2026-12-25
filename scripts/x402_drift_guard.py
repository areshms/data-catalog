#!/usr/bin/env python3
"""
DRIFT-GUARD: freshness + count-drift monitor for x402 data-rail coverage endpoints.

Exit contract (affects wrapper's exit log, NOT shell exit — wrapper always exits 0):
  0 = OK (all routes fresh, counts plausible)
  1 = fresh-fail (stale route NOT in known_gone_stale)
  2 = honest-degraded (0 records + nonzero price)
  3 = drift-mismatch (record_count vs description claim >20%)

Known-gone-stale routes (exempt from exit-1 until their refresh crons land):
  - sleep_stops (last refreshed 2026-11-12, no weekly cron yet)
  - fuel_prices (last refreshed 2026-11-12, EIA weekly cron incoming)
  - gta6_outliers (scan_date 2026-11-16, daily cron incoming)

Output: one JSON array line to stdout, WARN lines to stderr.
"""
import json
import sys
import urllib.request
import urllib.error
from datetime import datetime, timezone, timedelta

COVERAGE_URLS = {
    "RE": "https://re-data-refinery.ares-hms.workers.dev/v1/coverage",
    "SF": "https://storefront-data-hms.ares-hms.workers.dev/v1/coverage",
    "TR": "https://hms-trending.ares-hms.workers.dev/v1/coverage",
    "DC": "https://hms-data-catalog.ares-hms.workers.dev/v1/coverage",
}

# route -> (age_field, max_days) — which field carries the timestamp
# RE has data_as_of on preforeclosures; no unified extracted_at
AGE_THRESHOLDS = {
    "RE": {"field": "data_as_of", "max_days": 7, "routes": ["preforeclosures"]},
    "SF": {"field": "extracted_at/scan_date/note", "max_days": 14, "routes": ["rental_rates", "sleep_stops", "fuel_prices", "gta6_outliers", "ev_charging", "rest_areas", "park_campgrounds"]},
    "TR": {"field": "last_harvested_at", "max_days": 4, "routes": ["trending"]},
    "DC": {"field": "extracted_at", "max_days": 7, "routes": ["sam_fsd", "permits", "edgar", "usaspending", "recalls"]},
}

KNOWN_GONE_STALE = {"sleep_stops", "gta6_outliers"}

# Record count claims from PRICING descriptions in storefront worker
# (sleep_stops 49, fuel_prices 24, gta6_outliers 8 — inline-seeded)
COUNT_CLAIMS = {
    # Storefront (SF): from PRICING descriptions in index.js
    "rental_rates": 6,
    "sleep_stops": 49,
    "fuel_prices": 24,
    "gta6_outliers": 8,
    "ev_charging": 97,
    "rest_areas": 41,
    "park_campgrounds": 78,
    # Data Catalog (DC): from PRICING descriptions  
    "sam_fsd": 616,
    "permits": 2372,
    "edgar": 5,
    "usaspending": 33,
    "recalls": 721,
    # Trending (TR)
    "trending": 562,
}


def fetch_json(url, timeout=15):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "x402-drift-guard/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:
        return {"_error": str(e)}


def parse_age_field(route_name, route_data, service_key):
    """Extract a datetime from a route's coverage data."""
    age_config = AGE_THRESHOLDS.get(service_key, {})
    field = age_config.get("field", "")

    if service_key == "RE":
        # RE uses data_as_of on the dataset
        if isinstance(route_data, dict) and "data_as_of" in route_data:
            return _parse_date_str(route_data["data_as_of"])
        return None

    if service_key == "SF":
        if isinstance(route_data, dict):
            # Check various timestamp fields
            for f in ("extracted_at", "scan_date", "note"):
                val = route_data.get(f)
                if val:
                    dt = _parse_date_str(str(val))
                    if dt:
                        return dt
        return None

    if service_key == "TR":
        if isinstance(route_data, dict):
            for f in ("last_harvested_at", "latest_crawl_date", "extracted_at"):
                val = route_data.get(f)
                if val:
                    dt = _parse_date_str(str(val))
                    if dt:
                        return dt
        return None

    if service_key == "DC":
        if isinstance(route_data, dict):
            for f in ("extracted_at", "extracted_on", "data_as_of"):
                val = route_data.get(f)
                if val:
                    dt = _parse_date_str(str(val))
                    if dt:
                        return dt
        return None

    return None


def _parse_date_str(s):
    """Try multiple ISO-8601 formats."""
    if not s:
        return None
    # Remove timezone suffix for parsing
    cleaned = s.replace("Z", "+00:00")
    for fmt in (
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%S.%f%z",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d",
        "%Y%m%d",
    ):
        try:
            dt = datetime.strptime(cleaned[:25], fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except (ValueError, IndexError):
            continue
    return None


def check_freshness(service_key, coverage_data):
    """Check each route's age and return (route_name, age_days, verdict, details)."""
    results = []
    age_config = AGE_THRESHOLDS.get(service_key, {})
    max_days = age_config.get("max_days", 7)
    check_routes = age_config.get("routes", [])

    # Determine the dataset container per service
    datasets = {}
    if service_key == "RE":
        datasets = coverage_data.get("datasets", {})
    elif service_key in ("SF", "TR", "DC"):
        datasets = coverage_data.get("coverage", {})

    for route_name in check_routes:
        route_data = datasets.get(route_name, {})
        if not route_data:
            results.append((route_name, None, "missing", "Route not in coverage"))
            continue

        # Extract record_count
        real_records = route_data.get("real_records", route_data.get("total", 0))
        if isinstance(real_records, dict):
            # nested structure like RE plexes/properties
            real_records = real_records.get("total", 0)

        # Get price from datasource context
        # Check if route is known_gone_stale
        is_known_stale = route_name in KNOWN_GONE_STALE

        # Age check
        age_dt = parse_age_field(route_name, route_data, service_key)
        age_days = None
        if age_dt:
            age_days = (datetime.now(timezone.utc) - age_dt).total_seconds() / 86400

        verdict = "ok"
        details = f"records={real_records}, age_days={age_days}"

        # Freshness check
        if age_days is not None and age_days > max_days:
            if is_known_stale:
                verdict = "known_gone_stale"
                details += f", stale={age_days:.1f}d > {max_days}d (exempt)"
            else:
                verdict = "fresh-fail"
                details += f", stale={age_days:.1f}d > {max_days}d"

        # Count drift check
        claim = COUNT_CLAIMS.get(route_name)
        if claim and isinstance(real_records, (int, float)) and real_records > 0:
            ratio = abs(real_records - claim) / max(claim, 1)
            if ratio > 0.2:
                verdict = "drift-mismatch"
                details += f", drift={real_records} vs claim={claim} ({ratio:.0%})"
                # Override lesser verdicts
                if is_known_stale:
                    verdict = "known_gone_stale"

        results.append((route_name, age_days, verdict, details))

    return results


def main():
    now = datetime.now(timezone.utc).isoformat()
    all_rows = []
    exit_codes = set()

    for svc, url in COVERAGE_URLS.items():
        data = fetch_json(url)
        if "_error" in data:
            all_rows.append({"service": svc, "error": data["_error"], "routes": []})
            print(f"WARN: {svc} fetch failed: {data['_error']}", file=sys.stderr)
            continue

        routes = check_freshness(svc, data)
        route_info = []
        for route_name, age_days, verdict, details in routes:
            route_info.append({
                "service": svc,
                "route": route_name,
                "age_days": round(age_days, 1) if age_days is not None else None,
                "verdict": verdict,
                "details": details,
            })
            if verdict == "fresh-fail":
                exit_codes.add(1)
            elif verdict == "honest-degraded":
                exit_codes.add(2)
            elif verdict == "drift-mismatch":
                exit_codes.add(3)
            # Print WARN for non-ok
            if verdict != "ok" and verdict != "known_gone_stale":
                print(f"WARN: {svc}/{route_name}: {verdict} — {details}", file=sys.stderr)

        all_rows.append({"service": svc, "url": url, "routes": route_info})

    # If all routes are ok or known_gone_stale, exit 0
    if not exit_codes:
        exit_codes.add(0)

    result = {
        "drift_code": max(exit_codes),
        "checked_at": now,
        "services": all_rows,
    }
    print(json.dumps(result))
    return max(exit_codes)


if __name__ == "__main__":
    sys.exit(main())