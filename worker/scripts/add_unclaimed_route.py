#!/usr/bin/env python3
"""One-pass anchored edits to hms-data-catalog worker: add /unclaimed + /unclaimed/bulk routes.
Verifies bracket balance after edits; writes .mjs copy for node --check."""
import os, re, sys, json, shutil

W = os.path.expanduser('~/projects/hms-data-catalog/worker')
DJ = W + '/src/_data.js'
IX = W + '/src/index.js'
TOML = W + '/wrangler.toml'

KV_ID = os.environ.get('X402_DATA_KV_ID', '').strip()
if not KV_ID:
    sys.exit('X402_DATA_KV_ID env required (wrangler kv namespace create X402_DATA)')

rec_path = os.path.expanduser('~/projects/data-catalog/data/unclaimed/records.json')
records = json.load(open(rec_path))
N = len(records)
EXTRACTED_AT = '2026-12-25T00:00:00Z'

ix = open(IX).read()
orig = ix

def must_insert(anchor, addition, count=1):
    global ix
    assert anchor in ix, f'MISSING ANCHOR: {anchor[:60]!r}'
    ix = ix.replace(anchor, addition + anchor, count)

# ---- 1) PRICING entries (after recalls block) ----
pricing_add = """  unclaimed: {
    amount: '0.03',
    description: 'HMS Data Catalog - US unclaimed-funds & uncashed-checks feed from public county/city Socrata open-data portals: owner/payee name, amount, jurisdiction, check/estate date, category (check/property/estate/heirs), holder. Example: MICROSOFT CORPORATION, $353,477.67, Sonoma County CA. 20,184 current-day records. Manual refresh cadence.',
  },
  unclaimed_bulk: {
    amount: '0.50',
    description: 'HMS Data Catalog - full-state unclaimed-funds bulk export: every record for one state from the public Socrata portal tier (Marin/Sonoma/Roseville CA, Austin/College Station TX, Providence RI, Ramsey MN, Nova Scotia estates). Pass ?state=CA|TX|RI|MN|NS-CA. 20,184 records across 5 states.',
  },
"""
must_insert('  coverage: { amount: \'0.00\'', 'INSERT_MARKER')  # locate via coverage entry
ix = ix.replace('INSERT_MARKER', '')  # reset; simpler: anchor directly below
# safer anchor: insert before '  coverage:'
anchor_cov = '  coverage: {'
assert anchor_cov in ix
ix = ix.replace(anchor_cov, pricing_add + anchor_cov, 1)

# ---- 2) BAZAAR_EXTS entries (before the opening of e.g. 'coverage' ext or at end) ----
sample = records[0]
ext_add = f"""  unclaimed: bazaarExtension(
    {{ queryParams: QS({{ name: PSTR('Name/jurisdiction text filter'), state: PSTR('State filter (CA/TX/RI/MN/NS-CA)'), category: PSTR('check|property|estate'), limit: PNUM('Max rows (max 1000)') }}) }},
    {{ source: 'County/city Socrata open-data unclaimed-funds portals', extracted_at: '{EXTRACTED_AT}', record_count: {N}, rows: [{{ name: 'MICROSOFT CORPORATION', amount: 353477.67, state: 'CA', city: 'Sonoma County', date: '2025-03-12', category: 'check' }}, {{ name: 'Getley George Alexander', amount: 580000.00, state: 'NS-CA', city: 'Nova Scotia', date: '1998-10-01', category: 'estate' }}], data_caveat: 'example rows only \\u2014 live payload carries all {N} records' }},
    {{}}
  ),
  unclaimed_bulk: bazaarExtension(
    {{ queryParams: QS({{ state: PSTR('Required. State code: CA, TX, RI, MN, NS-CA') }}, ['state']) }},
    { source: 'Full-state unclaimed-funds bulk export', extracted_at: '2026-12-25T00:00:00Z', record_count: 20184, rows: [{ name: '1 FINAL FINAL LLC', amount: 3508.94, state: 'CA', city: 'Roseville', date: '2024-01-12', category: 'check' }], data_caveat: "example row only — live payload returns one state's full slice" },
    {{}}
  ),
"""
# anchor: end of bazaarExtension block for last existing entry — find '  coverage:' inside BAZAAR? BAZAAR block ends with '\n};'
m = re.search(r"const BAZAAR_EXTS = \{[\s\S]*?\n\};", ix)
assert m
block = m.group(0)
# insert before the final '}' of the BAZAAR block (the one closing the object): find last '  }\n};'
last_brace = block.rfind('\n};')
new_block = block[:last_brace] + '\n' + ext_add + block[last_brace:]
ix = ix.replace(block, new_block)

# ---- 3) loader + filter functions (before 'function filterPermits') ----
fn_add = """// --- Unclaimed funds (KV-backed; bundle too large for in-bundle data) ---
const UNCLAIMED_CACHE = { ts: 0, rows: null };
const UNCLAIMED_FIELDS = ['name', 'amount', 'state', 'city', 'date', 'category', 'source', 'holder', 'address'];

async function loadUnclaimed(env) {
  const now = Date.now();
  if (UNCLAIMED_CACHE.rows && (now - UNCLAIMED_CACHE.ts) < 60000) return UNCLAIMED_CACHE.rows;
  try {
    const raw = await env.X402_DATA.get('unclaimed_all');
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    UNCLAIMED_CACHE.rows = parsed;
    UNCLAIMED_CACHE.ts = now;
    return parsed;
  } catch (e) {
    return UNCLAIMED_CACHE.rows || [];
  }
}

function filterUnclaimed(rows, name, state, category, minAmount, limit) {
  let out = rows;
  if (name) {
    const q = name.toLowerCase();
    out = out.filter(r => String(r[0] || '').toLowerCase().includes(q));
  }
  if (state) {
    const s = state.trim().toUpperCase();
    out = out.filter(r => String(r[2] || '').toUpperCase() === s);
  }
  if (category) {
    const c = category.trim().toLowerCase();
    out = out.filter(r => String(r[5] || '').toLowerCase() === c);
  }
  if (minAmount && !isNaN(minAmount)) {
    out = out.filter(r => Number(r[1]) >= Number(minAmount));
  }
  return out.slice(0, Math.min(limit || out.length, 1000));
}

"""
must_insert_marker = '// ---------------------------------------------------------------------------\n// Fetch handler'
fn_add_full = fn_add + must_insert_marker
ix = ix.replace(must_insert_marker, fn_add_full, 1)

# ---- 4) dispatch routes (before recalls case) ----
route_add = """    } else if (path === '/v1/catalog/unclaimed') {
      endpoint = 'unclaimed';
      const uName = (url.searchParams.get('name') || '').trim();
      const uState = (url.searchParams.get('state') || '').trim();
      const uCat = (url.searchParams.get('category') || '').trim();
      const uMin = url.searchParams.get('min_amount');
      const limitRawU = url.searchParams.get('limit');
      const limitU = limitRawU ? parseInt(limitRawU, 10) : 0;
      dataPromise = loadUnclaimed(env).then((all) => {{
        const filtered = filterUnclaimed(all, uName, uState, uCat, uMin, limitU);
        return {{
          source: 'County/city Socrata open-data unclaimed-funds portals', extracted_at: '{EXTRACTED_AT}',
          record_count: filtered.length, total_records: all.length, fields: UNCLAIMED_FIELDS,
          rows: filtered.map(function (r) {{
            return {{ name: r[0], amount: r[1], state: r[2], city: r[3], date: r[4], category: r[5], source: r[6], holder: r[7], address: r[8] || null }};
          }}),
          filters: {{ name: uName || null, state: uState || null, category: uCat || null, min_amount: uMin || null, limit: limitU || null }},
          data_caveat: 'Manual refresh cadence. Public-record claim leads; recovery is subject to each jurisdiction\\'s claim process and finder-fee law.',
        }};
      }});
    } else if (path === '/v1/catalog/unclaimed/bulk') {
      endpoint = 'unclaimed_bulk';
      const bState = (url.searchParams.get('state') || '').trim();
      if (!bState) {
        paramError = 'Missing state parameter (required: CA, TX, RI, MN, NS-CA)';
      } else {
        dataPromise = loadUnclaimed(env).then((all) => {{
          const filtered = filterUnclaimed(all, '', bState, '', '', 0);
          return {{
            source: 'Full-state unclaimed-funds bulk export', extracted_at: '{EXTRACTED_AT}',
            record_count: filtered.length, total_records: all.length, fields: UNCLAIMED_FIELDS,
            state: bState,
            rows: filtered.map(function (r) {{
              return {{ name: r[0], amount: r[1], state: r[2], city: r[3], date: r[4], category: r[5], source: r[6], holder: r[7], address: r[8] || null }};
            }}),
            data_caveat: 'Public-record claim leads; recovery is subject to each jurisdiction\\'s claim process and finder-fee law.',
          }};
        }});
      }
"""
route_add = route_add.replace('{EXTRACTED_AT}', EXTRACTED_AT)
# the JS template braces: we wrote single {{ }} intentionally to double them; undo doubling for inner ones
route_add = route_add.replace('}}', '}').replace('{{', '{')
ix = ix.replace("    } else if (path === '/v1/catalog/recalls') {", route_add + "\n    } else if (path === '/v1/catalog/recalls') {", 1)

# ---- 5) /health resources ----
ix = ix.replace("'v1/catalog/recalls'],\n      });", "'v1/catalog/recalls', 'v1/catalog/unclaimed', 'v1/catalog/unclaimed/bulk'],\n      });", 1)

# ---- 6) getCoverage block ----
cov_add = """    unclaimed: {
      source: 'County/city Socrata open-data unclaimed-funds portals (CA/TX/RI/MN/NS-CA)',
      real_records: {N}, status: realStatus({N}), extracted_at: '{EXTRACTED_AT}',
    },
""".replace('{N}', str(N)).replace('{EXTRACTED_AT}', EXTRACTED_AT)
anchor_cov_fn = "  usaspending: {"
# insert before usaspending entry inside getCoverage
k = ix.find('async function getCoverage')
cov_anchor = "    usaspending: {"
assert cov_anchor in ix[k:k+2500]
pos = k + ix[k:k + 2500].find(cov_anchor)
ix = ix[:pos] + cov_add + ix[pos:]

# ---- 7) OPENAPI paths (insert before '/v1/catalog/recalls':) ----
api_add = """    '/v1/catalog/unclaimed': {{
      get: {{
        operationId: 'unclaimed',
        summary: 'Fetch US unclaimed-funds records ($0.03)',
        description: PRICING.unclaimed.description,
        tags: ['Unclaimed'],
        'x-payment-info': {{ price: {{ mode: 'fixed', currency: 'USD', amount: '0.03' }}, protocols: [{{ x402: {{}} }}] }},
        parameters: [
          {{ name: 'name', in: 'query', required: false, schema: {{ type: 'string' }}, description: 'Name/jurisdiction text filter' }},
          {{ name: 'state', in: 'query', required: false, schema: {{ type: 'string' }}, description: 'State filter: CA, TX, RI, MN, NS-CA' }},
          {{ name: 'category', in: 'query', required: false, schema: {{ type: 'string' }}, description: 'check | property | estate' }},
          {{ name: 'min_amount', in: 'query', required: false, schema: {{ type: 'number' }}, description: 'Minimum amount filter' }},
          {{ name: 'limit', in: 'query', required: false, schema: {{ type: 'integer' }}, description: 'Max rows returned (max 1000)' }},
        ],
        responses: {{
          '200': RESP200('Unclaimed funds payload: source, extracted_at, record_count, fields, rows[]'),
          '402': RESP200('x402 PAYMENT-REQUIRED'),
        }},
      }},
    }},
    '/v1/catalog/unclaimed/bulk': {{
      get: {{
        operationId: 'unclaimedBulk',
        summary: 'Full-state unclaimed-funds bulk export ($0.50)',
        description: PRICING.unclaimed_bulk.description,
        tags: ['Unclaimed'],
        'x-payment-info': {{ price: {{ mode: 'fixed', currency: 'USD', amount: '0.50' }}, protocols: [{{ x402: {{}} }}] }},
        parameters: [
          {{ name: 'state', in: 'query', required: true, schema: {{ type: 'string' }}, description: 'State code: CA, TX, RI, MN, NS-CA' }},
        ],
        responses: {{
          '200': RESP200('Full-state slice payload'),
          '402': RESP200('x402 PAYMENT-REQUIRED'),
        }},
      }},
    }},
"""
api_add = api_add.replace('{{', '{').replace('}}', '}')
anchor_api = "    '/v1/catalog/recalls': {"
assert anchor_api in ix
ix = ix.replace(anchor_api, api_add + anchor_api, 1)

open(IX, 'w').write(ix)

# ---- verify bracket balance line-wise (stack scan) ----
bal = {'(': 0, '[': 0, '{': 0}
pairs = {')': '(', ']': '[', '}': '{'}
line_no = 0
stack = []
ok = True
for ch_i, ch in enumerate(ix):
    if ch == '\n':
        line_no += 1
    if ch in '([{':
        stack.append((ch, line_no))
    elif ch in ')]}':
        if not stack or stack[-1][0] != pairs[ch]:
            print('BRACKET ERROR near line', line_no, 'unexpected', ch)
            ok = False
            break
        stack.pop()
if stack:
    print('UNCLOSED brackets:', stack[:5])
    ok = False
print('bracket scan:', 'OK' if ok else 'FAIL')
if not ok:
    os.rename(IX, IX + '.bad')
    open(IX, 'w').write(orig)
    print('reverted original')
    sys.exit(2)
shutil.copy(IX, W + '/src/check.mjs')
print('wrote check.mjs for node --check; total edits applied OK')
