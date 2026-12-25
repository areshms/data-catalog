"""pipeline/unclaimed_funds.py - ingest county/city unclaimed-funds Socrata datasets,
normalize to the unified claim-lead schema, emit feed CSV + KV payload (one JSON array)."""
import json, os, hashlib, subprocess, sys, datetime
from unclaimed_scoring import enrich_kv_row

DOMAINS = [
 ('marin_ca', 'data.marincounty.gov', 'er4x-svwp', ('CA', 'Marin County', 'County of Marin'), 'vendor_name', 'amount', 'check_date', 'check', 'County of Marin'),
 ('austin_tx', 'datahub.austintexas.gov', 'h3i4-5e5v', ('TX', 'Travis County', 'City of Austin'), 'last', None, None, 'property', 'City of Austin'),
 ('roseville_ca', 'data.roseville.ca.us', 'vtyn-52t8', ('CA', 'Placer County', 'City of Roseville'), 'name', 'amount', 'date', 'check', 'City of Roseville'),
 ('sonoma_ca', 'data.sonomacounty.ca.gov', '7zt2-w5w6', ('CA', 'Sonoma County', 'County of Sonoma'), 'payeename', 'issueamount', 'issuedate', 'check', 'County of Sonoma'),
 ('providence_ri', 'data.providenceri.gov', '4hhd-fzq6', ('RI', 'Providence County', 'City of Providence'), 'payee_name', 'payment_amount', 'check_date', 'check', 'City of Providence'),
 ('cstx_tx', 'data.cstx.gov', 'q83i-2ks8', ('TX', 'Brazos County', 'College Station'), 'last_name', 'amount', None, 'property', 'City of College Station'),
 ('ns_estates', 'data.novascotia.ca', '367t-nqiz', ('NS-CA', 'Nova Scotia', 'Nova Scotia'), 'lastname_firstname', 'amount', 'receiveddate', 'estate', 'Nova Scotia courts'),
]
ADDR_F = {'providence_ri': ('payee_address1', 'city', 'state', 'zip_code'), 'cstx_tx': ('address',)}
NS_NAME = lambda r: ' '.join(filter(None, [r.get('lastname'), r.get('firstname')]))


def iso(d):
    return d[:10] if d else None


def to_amt(v):
    try:
        return round(float(str(v).replace(',', '').replace('$', '').strip()), 2)
    except Exception:
        return None


def fetch_rows(dom, iid, cap=6000):
    rows = []
    for off in range(0, cap, 1000):
        u = f'https://{dom}/resource/{iid}.json?$limit=1000&$offset={off}'
        try:
            r = subprocess.run(['curl', '-s', '--max-time', '40', u], capture_output=True, text=True, timeout=50)
            d = json.loads(r.stdout or '[]')
        except Exception:
            break
        if not isinstance(d, list) or not d:
            break
        rows += [x for x in d if isinstance(x, dict)]
        if len(d) < 1000:
            break
    return rows


def run():
    records = []
    parts = []
    for key, dom, iid, jur, name_f, amt_f, date_f, cat, holder in DOMAINS:
        rows = fetch_rows(dom, iid)
        st, county, city = jur
        for r in rows:
            name = NS_NAME(r) if name_f == 'lastname_firstname' else r.get(name_f)
            if not name:
                continue
            amt = to_amt(r.get(amt_f)) if amt_f else None
            date = iso(r.get(date_f)) if date_f else None
            if key in ADDR_F:
                f = ADDR_F[key]
                addr = ', '.join(filter(None, [str(r.get(x) or '') for x in f])) or None
            else:
                addr = None
            seed = f'{key}|{name}|{amt}|{date}|{addr or ""}'
            rec = {'id': hashlib.sha1(seed.encode()).hexdigest()[:20], 'source': key, 'state': st,
                   'county': county, 'city': city, 'name': name.strip()[:120], 'amount': amt,
                   'date': date, 'category': cat, 'country': 'US' if st != 'NS-CA' else 'CA',
                   'holder': holder}
            if addr:
                rec['address'] = addr.strip()[:140]
            records.append(rec)
        parts.append((key, len(rows)))
    # KV payload (compact, ONE array)
    comp = [enrich_kv_row([r['name'], r['amount'], r['state'], r['city'], r['date'], r['category'], r['source'],
             r['holder'], r.get('address')]) for r in records]
    P = os.path.expanduser('~/projects/data-catalog')
    os.makedirs(P + '/data/unclaimed', exist_ok=True)
    os.makedirs(P + '/feed/unclaimed', exist_ok=True)
    json.dump(comp, open(P + '/data/unclaimed/kv_payload.json', 'w'))
    json.dump(records, open(P + '/data/unclaimed/records.json', 'w'))
    # feed CSV
    today = datetime.date.today().isoformat()
    csvp = P + f'/feed/unclaimed/{today}.csv'
    with open(csvp, 'w') as fh:
        fh.write('name,amount,state,city,date,category,source,holder,address\n')
        for c in comp:
            fh.write(','.join(json.dumps(x) if (isinstance(x, str) and (',' in x or '"' in x)) else (x or '') for x in c) + '\n')
    # datasheet note
    print('unclaimed refresh:', dict(parts), 'total:', len(records))
    print('KV bytes:', os.path.getsize(P + '/data/unclaimed/kv_payload.json'))
    return len(records)


if __name__ == '__main__':
    sys.exit(0 if run() > 1000 else 1)
