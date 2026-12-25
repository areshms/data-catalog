"""Unclaimed-funds enrichment scoring (v2).

Shared by: pipeline/unclaimed_funds.py (freshness cron) and the one-off
enrichment pass of 2026-12-25. Single source of truth for the 5 added
columns: amount_tier, year, is_business, lead_score, age_days.
"""
import datetime
import re

_BIZ = re.compile(r'\b(LLC|L\.L\.C|INC|CORP|CO\b|COMPANY|CORPORATION|LTD|LLP|PLC|TRUST|FUND|ASSN|ASSOCIATION|GROUP|PARTNERS|ENTERPRISES|SOLUTIONS|HOLDINGS)\b', re.I)
_CAT_PTS = {'estate': 15, 'property': 10, 'check': 5}
_KV_NAMES = ('amount_tier', 'year', 'is_business', 'lead_score', 'age_days')


def _parse_date(date):
    try:
        return datetime.date.fromisoformat(date or '')
    except Exception:
        return datetime.date(2015, 1, 1)


def score_record(rec, today=None):
    """Return the 5 enrichment values for one record dict (amount may be None)."""
    today = today or datetime.date.today()
    amt = rec.get('amount') or 0
    try:
        amt = float(amt)
    except (TypeError, ValueError):
        amt = 0.0
    dt = _parse_date(rec.get('date'))
    age = (today - dt).days
    tier = 'premium' if amt >= 10000 else ('high' if amt >= 1000 else 'standard')
    base = 60 if amt >= 100000 else min(60, int(amt / 1000 * 0.6))
    age_pts = min(25, age // 30 * 0.5)
    cat_pts = _CAT_PTS.get(rec.get('category'), 5)
    lead_score = min(100, base + int(age_pts) + cat_pts)
    return {
        'amount_tier': tier,
        'year': dt.year,
        'is_business': bool(_BIZ.search(rec.get('name') or '')),
        'lead_score': lead_score,
        'age_days': max(0, age),
    }


def enrich_kv_row(row9, today=None):
    """KV row: 9-col [name, amount, state, city, date, category, source, holder, address]
    -> 14-col with the scored columns appended (amount None stays None)."""
    rec = {'name': row9[0], 'amount': row9[1], 'date': row9[4], 'category': row9[5]}
    s = score_record(rec, today)
    return list(row9) + [s['amount_tier'], s['year'], 1 if s['is_business'] else 0, s['lead_score'], s['age_days']]
