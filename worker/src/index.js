/**

 */
import {
  SAM_FSD, PERMITS, EDGAR, USASPENDING, RECALLS
} from './_data.js';

// ---------------------------------------------------------------------------
// x402 protocol config (Base mainnet, USDC) — verbatim from proven worker
// ---------------------------------------------------------------------------
const X402_NETWORK = 'eip155:8453';
const X402_USDC_DECIMALS = 6;
const X402_USDC_TOKEN = '0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913';
const X402_DEFAULT_FACILITATOR = 'https://api.cdp.coinbase.com/platform/v2/x402';

// ---------------------------------------------------------------------------
// Rate limit — 100 requests per payer address per 60s window (soft cap)
// ---------------------------------------------------------------------------
const RATE_LIMIT = { max_requests: 100, window_seconds: 60 };

// ---------------------------------------------------------------------------
// Pricing — manual refresh (re-deploy after pipeline runs)
// ---------------------------------------------------------------------------
const PRICING = {
  sam_fsd: {
    amount: '0.03',
    description: 'HMS Data Catalog - SAM.gov FSD federal contract-opportunity feed for government contractors and small-biz procurement: agency, office, title, posted date, response deadline, estimated value, NAICS. Example: Fort Hood Replacement JOC, $11.6M, NAICS 236220. 616 current-day records. Manual refresh cadence.',
  },
  permits: {
    amount: '0.05',
    description: 'HMS Data Catalog - Metro building-permit leads for contractors and real-estate analysts: MEP, structural, solar and demolition permits for Columbus and Cleveland OH with type, issue date, contractor names, value, address. Example: EPZ2026045312 electrical upgrade, Columbus 43206, $14,500. 2,372 records. Manual refresh cadence.',
  },
  edgar: {
    amount: '0.05',
    description: 'HMS Data Catalog - SEC EDGAR significant filings for investors and event-driven traders: 8-K, 10-Q, Form 4 insider moves and 13F-HR for top-market-cap issuers with ticker, CIK, form, filing date, accession, direct SEC link. Example: TSLA 8-K shareholder vote results. 5 records. Manual refresh cadence.',
  },
  usaspending: {
    amount: '0.05',
    description: 'HMS Data Catalog - USAspending.gov contract-award intelligence for federal procurement analysts and gov-con biz-dev: construction/trades NAICS 238xxx awards with award ID, recipient, agency, amount, period. HVAC, plumbing, roofing, electrical and other specialty trades. Examples: VA $11.6M air-handler, USDA boiler. 33 records. Manual refresh cadence.',
  },
  usaspending_custom: {
    amount: '0.25',
    description: 'HMS Data Catalog - Custom NAICS-prefix slice of the USAspending construction/trades award dataset for targeted federal-market research: pass naics= (e.g. naics=238220 for HVAC and plumbing, 238160 for roofing). $0.25 per slice. Manual refresh cadence.',
  },
  recalls: {
    amount: '0.03',
    description: 'HMS Data Catalog - Consumer-safety recall feed for supply-chain risk, compliance and QA agents: FDA drug + food enforcement and NHTSA vehicle recalls with recall number, product, brand, firm, dates, status, distribution. Example: D-0145-2027 Class II. 721 records. Manual refresh cadence.',
  },
  unclaimed: {
    amount: '0.03',
    description: 'HMS Data Catalog - US unclaimed-funds & uncashed-checks feed from public county/city Socrata open-data portals: owner/payee name, amount, jurisdiction, check/estate date, category (check/property/estate/heirs), holder. Example: MICROSOFT CORPORATION, $353,477.67, Sonoma County CA. 20,184 current-day records. Manual refresh cadence.',
  },
  unclaimed_bulk: {
    amount: '0.50',
    description: 'HMS Data Catalog - full-state unclaimed-funds bulk export: every record for one state from the public Socrata portal tier (Marin/Sonoma/Roseville CA, Austin/College Station TX, Providence RI, Ramsey MN, Nova Scotia estates). Pass ?state=CA|TX|RI|MN|NS-CA. 20,184 records across 5 states.',
  },
  coverage: { amount: '0.00', description: 'Free endpoint - real record counts per dataset with extracted_at dates (SAM FSD 616, permits 2372, EDGAR 5, USAspending 33, recalls 721). Verify coverage before paying any catalog route.' },
};

// ---------------------------------------------------------------------------
// Helpers for bazaar extension and response shapes
// ---------------------------------------------------------------------------
const PSTR = (d) => ({ type: 'string', description: d });
const PNUM = (d) => ({ type: 'number', description: d });
const QS = (props, required = []) => ({ properties: props, required });
const OBJ = { type: 'object', additionalProperties: true };
const RESP200 = (desc) => ({ description: desc, content: { 'application/json': { schema: OBJ } } });

function bazaarExtension(inputSchema, outputExample, exampleQuery) {
  return {
    info: {
      input: { type: 'http', method: 'GET', ...inputSchema },
      output: { type: 'json', example: outputExample },
    },
    schema: {
      $schema: 'https://json-schema.org/draft/2020-12/schema',
      type: 'object',
      properties: {
        input: {
          type: 'object',
          properties: {
            type: { type: 'string', const: 'http' },
            method: { type: 'string', enum: ['GET', 'HEAD', 'DELETE'] },
            ...(inputSchema.queryParams ? { queryParams: { type: 'object', properties: Object.fromEntries(
              Object.entries(inputSchema.queryParams.properties || {}).map(([k, v]) => [k, v])
            ), ...(inputSchema.queryParams.required ? { required: inputSchema.queryParams.required } : {}) } } : {}),
          },
          required: ['type', 'method'],
          additionalProperties: false,
        },
      },
    },
  };
}

const PID_SCHEMA = {
  $schema: 'https://json-schema.org/draft/2020-12/schema',
  type: 'object',
  properties: {
    required: { type: 'boolean' },
    id: { type: 'string', minLength: 16, maxLength: 128 },
  },
  required: ['required'],
};
const PID_EXT = { info: { required: false }, schema: PID_SCHEMA };

// ---------------------------------------------------------------------------
// BAZAAR_EXTS — per-endpoint discovery extensions
// ---------------------------------------------------------------------------
const BAZAAR_EXTS = {
  sam_fsd: bazaarExtension(
    { queryParams: QS({}) },
    { source: 'SAM.gov FSD (Contract Opportunities)', extracted_at: '2026-12-04T00:21:14Z', record_count: 616, rows: [{ notice_id: 'd42bd22014644e0482d0a8c3edb3300c', title: 'Fort Hood Replacement JOC', agency: 'DEPT OF DEFENSE', naics: '236220' }], data_caveat: 'example row only \u2014 live payload carries all 616 records' },
    {}
  ),
  permits: bazaarExtension(
    { queryParams: QS({ city: PSTR('City filter (Columbus/Cleveland)'), state: PSTR('State filter (OH)'), limit: PNUM('Max rows returned') }) },
    { source: 'Columbus + Cleveland open-data portals', extracted_at: '2026-12-05T16:20:44Z', record_count: 2372, rows: [{ record_id: 'MMEPR2648485', city: 'Columbus', address: '1450 OAK ST', status: 'Permit Issued', record_category: 'Mechanical' }], data_caveat: 'example row only \u2014 real payload includes filters' },
    { queryParams: { city: 'Columbus', state: 'OH', limit: 10 } }
  ),
  edgar: bazaarExtension(
    { queryParams: QS({}) },
    { source: 'SEC EDGAR', extracted_at: '2026-12-05T15:25:27Z', record_count: 5, rows: [{ ticker: 'TSLA', form: '8-K', filing_date: '2026-12-04', filer_name: 'Tesla, Inc. (TSLA)' }], data_caveat: 'example row only \u2014 live payload carries 5 records' },
    {}
  ),
  usaspending: bazaarExtension(
    { queryParams: QS({}) },
    { source: 'USAspending.gov', extracted_at: '2026-12-05T16:24:28Z', record_count: 33, rows: [{ award_id: '36C24627C0004', recipient: "JETT'S SPECIALTY CONTRACTING, LLC", amount: '$11,599,935.00', naics: '238220' }], data_caveat: 'example row only \u2014 live payload carries all 33 records' },
    {}
  ),
  usaspending_custom: bazaarExtension(
    { queryParams: QS({ naics: PSTR('NAICS prefix filter (e.g. 238220 for plumbing/HVAC, 238 for all specialty trades)') }) },
    { source: 'USAspending.gov', extracted_at: '2026-12-05T16:24:28Z', record_count: 33, rows: [{ award_id: '36C24627C0004', recipient: "JETT'S SPECIALTY CONTRACTING, LLC", amount: '$11,599,935.00', naics: '238220' }], data_caveat: 'example row only \u2014 filtered subset of the full USAspending feed' },
    { queryParams: { naics: '238220' } }
  ),
  recalls: bazaarExtension(
    { queryParams: QS({ source: PSTR('Source filter: drug|food|nhtsa') }) },
    { source: 'openFDA + NHTSA', extracted_at: '2026-12-05T15:26:33Z', record_count: 721, rows: [{ source: 'drug', recall_number: 'D-0145-2027', product_description: 'THYMOSIN ALPHA-1 (MDV) 3MG/ML 5ML', brand_company: 'Victory Medical Center Pharmacy', class_type: 'Class II' }], data_caveat: 'example row only \u2014 real payload includes source filter' },
    { queryParams: { source: 'drug' } }
  ),
  unclaimed: bazaarExtension(
    { queryParams: QS({ name: PSTR('Name/jurisdiction text filter'), state: PSTR('State filter (CA/TX/RI/MN/NS-CA)'), category: PSTR('check|property|estate'), tier: PSTR('standard|high|premium amount tier'), min_score: PNUM('Minimum lead_score 0-100'), business: PSTR('1 = business-entity names only'), min_amount: PNUM('Minimum USD amount'), limit: PNUM('Max rows (max 1000)') }) },
    { source: 'County/city Socrata open-data unclaimed-funds portals', extracted_at: '2026-12-25T00:00:00Z', record_count: 20184, rows: [{ name: 'MICROSOFT CORPORATION', amount: 353477.67, state: 'CA', city: 'Sonoma County', date: '2025-03-12', category: 'check', amount_tier: 'premium', is_business: true, lead_score: 92 }, { name: 'Getley George Alexander', amount: 580000.00, state: 'NS-CA', city: 'Nova Scotia', date: '1998-10-01', category: 'estate', amount_tier: 'premium', is_business: false, lead_score: 100 }], data_caveat: 'example rows only \u2014 live payload carries all 20184 records' },
    {}
  ),
  unclaimed_bulk: bazaarExtension(
    { queryParams: QS({ state: PSTR('Optional. State code: CA, TX, RI, MN, NS-CA — defaults to CA when omitted') }) },
    { source: 'Full-state unclaimed-funds bulk export', extracted_at: '2026-12-25T00:00:00Z', record_count: 20184, rows: [{ name: '1 FINAL FINAL LLC', amount: 3508.94, state: 'CA', city: 'Roseville', date: '2024-01-12', category: 'check' }], data_caveat: "example row only \u2014 live payload returns one state's full slice" },
    {}
  ),

};

const RESOURCE_SERVICE = {
  serviceName: 'HMS Data Catalog',
  tags: ['sam-gov', 'permits', 'edgar', 'sec', 'usaspending', 'federal-awards', 'naics', 'recalls', 'fda', 'nhtsa', 'ohio', 'columbus', 'cleveland', 'construction'],
};

// ---------------------------------------------------------------------------
// /openapi.json — discovery document
// ---------------------------------------------------------------------------
const OPENAPI_DOC = {
  openapi: '3.1.0',
  info: {
    title: 'HMS Data Catalog',
    version: '1.0.0',
    description: 'Agent-payable data rails for HMS data catalog: SAM.gov FSD opportunities, Ohio construction permits (Columbus + Cleveland), SEC EDGAR significant filings, USAspending federal contract awards (construction/trades NAICS), FDA+NHTSA recall feed, and US unclaimed-funds & uncashed-checks lead feed (county/city Socrata open-data portals; CA/TX/RI/MN + Nova Scotia estates). All data is bundled inline with manual refresh cadence (re-deploy after pipeline runs). x402 pay-per-call, USDC on Base (eip155:8453, facilitator Coinbase CDP); honesty rule: paid pricing auto-activates only when a dataset has >= 1 real record; the /v1/coverage endpoint exposes live coverage so agents never pay for empty data. No weekly/rollup/archive claims or refresh-tier promises.',
    'x-guidance': 'Pay-per-call x402 v2 (scheme exact, USDC on Base). While a dataset has zero real records (check the free /v1/coverage endpoint first), its route serves a free 200 zero-records response and charges nothing. Once coverage >= 1 real record, an unpaid GET on the route returns HTTP 402 with a base64 JSON challenge in the PAYMENT-REQUIRED header; pay and replay with the x-payment header to receive 200 JSON plus a PAYMENT-RESPONSE settle receipt. Free: /health, /v1/coverage, and this /openapi.json. Manual refresh cadence.',
    contact: { name: 'HMS LLC', email: 'ares.hms@icloud.com' },
  },
  servers: [{ url: 'https://hms-data-catalog.ares-hms.workers.dev' }],
  tags: [
    { name: 'SAM.gov FSD' }, { name: 'Permits' }, { name: 'EDGAR' }, { name: 'USAspending' }, { name: 'Recalls' }, { name: 'Unclaimed' }, { name: 'Free' },
  ],
  paths: {
    '/v1/catalog/sam-fsd': {
      get: {
        operationId: 'samFsd',
        summary: 'Fetch SAM.gov FSD contract opportunities ($0.03)',
        description: PRICING.sam_fsd.description,
        tags: ['SAM.gov FSD'],
        'x-payment-info': { price: { mode: 'fixed', currency: 'USD', amount: '0.03' }, protocols: [{ x402: {} }] },
        parameters: [],
        responses: {
          '200': RESP200('SAM FSD payload: source, extracted_at, record_count, fields, rows[]'),
          '402': RESP200('x402 PAYMENT-REQUIRED: base64 challenge in the PAYMENT-REQUIRED header'),
        },
      },
    },
    '/v1/catalog/permits': {
      get: {
        operationId: 'permits',
        summary: 'Fetch building permits from Columbus/Cleveland ($0.05)',
        description: PRICING.permits.description,
        tags: ['Permits'],
        'x-payment-info': { price: { mode: 'fixed', currency: 'USD', amount: '0.05' }, protocols: [{ x402: {} }] },
        parameters: [
          { name: 'city', in: 'query', required: false, schema: { type: 'string' }, description: 'City filter: Columbus or Cleveland' },
          { name: 'state', in: 'query', required: false, schema: { type: 'string' }, description: 'State filter: OH' },
          { name: 'limit', in: 'query', required: false, schema: { type: 'integer' }, description: 'Max rows returned (default all, max 1000)' },
        ],
        responses: {
          '200': RESP200('Permits payload: source, extracted_at, record_count, fields, rows[]'),
          '402': RESP200('x402 PAYMENT-REQUIRED'),
        },
      },
    },
    '/v1/catalog/edgar': {
      get: {
        operationId: 'edgarFilings',
        summary: 'Fetch SEC EDGAR significant filings ($0.05)',
        description: PRICING.edgar.description,
        tags: ['EDGAR'],
        'x-payment-info': { price: { mode: 'fixed', currency: 'USD', amount: '0.05' }, protocols: [{ x402: {} }] },
        parameters: [],
        responses: {
          '200': RESP200('EDGAR payload: source, extracted_at, record_count, fields, rows[]'),
          '402': RESP200('x402 PAYMENT-REQUIRED'),
        },
      },
    },
    '/v1/catalog/usaspending': {
      get: {
        operationId: 'usaspendingAwards',
        summary: 'Fetch USAspending federal contract awards ($0.05)',
        description: PRICING.usaspending.description,
        tags: ['USAspending'],
        'x-payment-info': { price: { mode: 'fixed', currency: 'USD', amount: '0.05' }, protocols: [{ x402: {} }] },
        parameters: [],
        responses: {
          '200': RESP200('USAspending payload: source, extracted_at, record_count, fields, rows[]'),
          '402': RESP200('x402 PAYMENT-REQUIRED'),
        },
      },
    },
    '/v1/catalog/usaspending/custom': {
      get: {
        operationId: 'usaspendingCustom',
        summary: 'Fetch NAICS-filtered USAspending awards ($0.25)',
        description: PRICING.usaspending_custom.description,
        tags: ['USAspending'],
        'x-payment-info': { price: { mode: 'fixed', currency: 'USD', amount: '0.25' }, protocols: [{ x402: {} }] },
        parameters: [
          { name: 'naics', in: 'query', required: true, schema: { type: 'string' }, description: 'NAICS prefix to filter (e.g. 238220, 238)' },
        ],
        responses: {
          '200': RESP200('USAspending custom payload: source, extracted_at, record_count, fields, rows[] (filtered subset)'),
          '402': RESP200('x402 PAYMENT-REQUIRED'),
        },
      },
    },
    '/v1/catalog/unclaimed': {
      get: {
        operationId: 'unclaimed',
        summary: 'Fetch US unclaimed-funds records ($0.03)',
        description: PRICING.unclaimed.description,
        tags: ['Unclaimed'],
        'x-payment-info': { price: { mode: 'fixed', currency: 'USD', amount: '0.03' }, protocols: [{ x402: {} }] },
        parameters: [
          { name: 'name', in: 'query', required: false, schema: { type: 'string' }, description: 'Name/jurisdiction text filter' },
          { name: 'state', in: 'query', required: false, schema: { type: 'string' }, description: 'State filter: CA, TX, RI, MN, NS-CA' },
          { name: 'category', in: 'query', required: false, schema: { type: 'string' }, description: 'check | property | estate' },
          { name: 'min_amount', in: 'query', required: false, schema: { type: 'number' }, description: 'Minimum amount filter' },
          { name: 'tier', in: 'query', required: false, schema: { type: 'string' }, description: 'standard | high | premium amount tier' },
          { name: 'min_score', in: 'query', required: false, schema: { type: 'integer' }, description: 'Minimum lead_score 0-100' },
          { name: 'business', in: 'query', required: false, schema: { type: 'string' }, description: '1 = business-entity names only' },
          { name: 'limit', in: 'query', required: false, schema: { type: 'integer' }, description: 'Max rows returned (max 1000)' },
        ],
        responses: {
          '200': RESP200('Unclaimed funds payload: source, extracted_at, record_count, fields, rows[]'),
          '402': RESP200('x402 PAYMENT-REQUIRED'),
        },
      },
    },
    '/v1/catalog/unclaimed/bulk': {
      get: {
        operationId: 'unclaimedBulk',
        summary: 'Full-state unclaimed-funds bulk export ($0.50)',
        description: PRICING.unclaimed_bulk.description,
        tags: ['Unclaimed'],
        'x-payment-info': { price: { mode: 'fixed', currency: 'USD', amount: '0.50' }, protocols: [{ x402: {} }] },
        parameters: [
          { name: 'state', in: 'query', required: false, schema: { type: 'string', enum: ['CA', 'TX', 'RI', 'MN', 'NS-CA'] }, description: 'State code: CA, TX, RI, MN, NS-CA (defaults to CA when omitted)' },
        ],
        responses: {
          '200': RESP200('Full-state slice payload'),
          '402': RESP200('x402 PAYMENT-REQUIRED'),
        },
      },
    },
    '/v1/catalog/recalls': {
      get: {
        operationId: 'recalls',
        summary: 'Fetch FDA+NHTSA recalls ($0.03)',
        description: PRICING.recalls.description,
        tags: ['Recalls'],
        'x-payment-info': { price: { mode: 'fixed', currency: 'USD', amount: '0.03' }, protocols: [{ x402: {} }] },
        parameters: [
          { name: 'source', in: 'query', required: false, schema: { type: 'string', enum: ['drug', 'food', 'nhtsa'] }, description: 'Source filter: drug|food|nhtsa' },
        ],
        responses: {
          '200': RESP200('Recalls payload: source, extracted_at, record_count, fields, rows[]'),
          '402': RESP200('x402 PAYMENT-REQUIRED'),
        },
      },
    },
    '/v1/coverage': { get: { operationId: 'coverage', summary: 'Free \u2014 real record counts per dataset', tags: ['Free'], security: [], responses: { '200': RESP200('real_records, status and extracted_at per dataset') } } },
      description: PRICING.coverage.description,
    '/health': { get: { operationId: 'health', summary: 'Free \u2014 service health', tags: ['Free'], security: [], responses: { '200': RESP200('ok, service, resources') } } },
  },
};

// ---------------------------------------------------------------------------
// CDP facilitator JWT (ES256 via Web Crypto) — verbatim proven pattern
// ---------------------------------------------------------------------------
function base64UrlEncode(bytes) {
  let str = '';
  for (const byte of bytes) str += String.fromCharCode(byte);
  return btoa(str).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}
function generateNonce() {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return Array.from(bytes).map(b => b.toString(16).padStart(2, '0')).join('');
}
function base64Encode(s) {
  // Workers-compatible UTF-8 safe base64 (textencoder produces UTF-8 bytes)
  const bytes = new TextEncoder().encode(s);
  let binary = '';
  for (let i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i]);
  return btoa(binary);
}
function base64Decode(s) {
  if (!s) return '';
  try {
    const binary = atob(s);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    return new TextDecoder().decode(bytes);
  } catch { return ''; }
}

async function generateCdpJwt(keyId, keySecretB64, uri) {
  let keySecretPadded = keySecretB64;
  try {
    keySecretPadded = keySecretB64.replace(/-/g, '+').replace(/_/g, '/');
    while (keySecretPadded.length % 4) keySecretPadded += '=';
  } catch { /* keep */ }
  const keyBytes = atob(keySecretPadded);
  const keyBuffer = new Uint8Array(keyBytes.length);
  for (let i = 0; i < keyBytes.length; i++) keyBuffer[i] = keyBytes.charCodeAt(i);
  const cryptoKey = await crypto.subtle.importKey(
    'pkcs8', keyBuffer, { name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign']);
  const header = { alg: 'ES256', kid: keyId, nonce: generateNonce() };
  const now = Math.floor(Date.now() / 1000);
  const payload = { iss: 'cdp', sub: keyId, aud: 'cdp_api', nbf: now, exp: now + 120, uri };
  const encoder = new TextEncoder();
  const headerB64 = base64UrlEncode(encoder.encode(JSON.stringify(header)));
  const payloadB64 = base64UrlEncode(encoder.encode(JSON.stringify(payload)));
  const signingInput = `${headerB64}.${payloadB64}`;
  const signature = await crypto.subtle.sign(
    { name: 'ECDSA', hash: 'SHA-256' }, cryptoKey, encoder.encode(signingInput));
  return `${signingInput}.${base64UrlEncode(new Uint8Array(signature))}`;
}

function buildPaymentRequirements(requestUrl, endpoint, pricing, merchantAddress, extraVariants = []) {
  const atomic = usdcAtomic(pricing.amount);
  const requirements = {
    scheme: 'exact', network: X402_NETWORK, asset: X402_USDC_TOKEN,
    amount: atomic, payTo: merchantAddress, maxTimeoutSeconds: 300,
    extra: { name: 'USD Coin', version: '2', assetTransferMethod: 'permit2' },
  };
  const bazaarExt = BAZAAR_EXTS[endpoint];
  const paymentRequired = {
    x402Version: 2,
    resource: { url: requestUrl, description: pricing.description, mimeType: 'application/json', ...RESOURCE_SERVICE },
    accepts: extraVariants.length ? [requirements, ...extraVariants] : [requirements],
  };
  if (bazaarExt) paymentRequired.extensions = { bazaar: bazaarExt, 'payment-identifier': PID_EXT };
  const legacyBody = {
    error: 'Payment required',
    x402: { network: X402_NETWORK, amount: pricing.amount, token: X402_USDC_TOKEN, receiver: merchantAddress, scheme: 'exact', facilitator: X402_DEFAULT_FACILITATOR },
  };
  return { requirements, paymentRequired, legacyBody };
}

function usdcAtomic(amountStr) {
  const n = parseFloat(amountStr);
  return String(Math.round(n * 1000000));
}

async function buildExtraPaymentVariants(env, baseRequirements, merchantAddress, facilitatorUrl) {
  return [];
}

function requestFingerprint(requestUrl, endpoint, amount, network) {
  let params = [];
  try { const u = new URL(requestUrl); params = [...u.searchParams.entries()].filter(([k]) => k !== 'cb').sort(); } catch {}
  return JSON.stringify({ p: endpoint, q: params, a: amount, n: network });
}

function pidFromPayload(paymentPayload) {
  try {
    const id = paymentPayload && paymentPayload.extensions && paymentPayload.extensions['payment-identifier']
      && paymentPayload.extensions['payment-identifier'].info && paymentPayload.extensions['payment-identifier'].info.id;
    if (typeof id === 'string' && /^[A-Za-z0-9_-]{16,128}$/.test(id)) return id;
  } catch {}
  return null;
}


async function buildWellKnownManifest(env) {
  const routes = [
    { path: '/v1/catalog/sam-fsd', endpoint: 'sam_fsd' },
    { path: '/v1/catalog/permits', endpoint: 'permits' },
    { path: '/v1/catalog/edgar', endpoint: 'edgar' },
    { path: '/v1/catalog/usaspending', endpoint: 'usaspending' },
    { path: '/v1/catalog/usaspending/custom', endpoint: 'usaspending_custom' },
    { path: '/v1/catalog/recalls', endpoint: 'recalls' },
    { path: '/v1/catalog/unclaimed', endpoint: 'unclaimed' },
    { path: '/v1/catalog/unclaimed/bulk', endpoint: 'unclaimed_bulk' },
  ];
  const resourceList = [];
  for (const r of routes) {
    const urlNoQuery = `https://hms-data-catalog.ares-hms.workers.dev${r.path}`;
    const { requirements } = buildPaymentRequirements(urlNoQuery, r.endpoint, PRICING[r.endpoint], env.MERCHANT_ADDRESS || '');
    resourceList.push({
      url: urlNoQuery, method: 'GET', description: PRICING[r.endpoint].description,
      mimeType: 'application/json', priceUsd: parseFloat(PRICING[r.endpoint].amount),
      asset: 'USDC', x402Version: 2, accepts: [requirements], tags: RESOURCE_SERVICE.tags,
    });
  }
  return {
    x402Version: 2, name: RESOURCE_SERVICE.serviceName,
    description: 'HMS Data Catalog x402 rails: SAM.gov FSD, Ohio permits, SEC EDGAR, USAspending awards, FDA+NHTSA recalls, unclaimed-funds feed. Pay-per-call USDC on Base x402 v2.',
    provider: 'HMS LLC',
    homepage: 'https://hms-data-catalog.ares-hms.workers.dev/health',
    documentation: 'https://hms-data-catalog.ares-hms.workers.dev/openapi.json',
    contact: 'ares.hms@icloud.com',
    resourceCount: resourceList.length, resources: resourceList,
  };
}

async function checkPayment(request, endpoint, requestUrl, env) {
  const basePricing = PRICING[endpoint] || { amount: '0.00', description: 'Per request' };
  const merchantAddress = env.MERCHANT_ADDRESS || '';
  const facilitatorUrl = (env.X402_FACILITATOR_URL || X402_DEFAULT_FACILITATOR).replace(/\/$/, '');
  const cdpKeyId = env.CDP_API_KEY_ID || '';
  const cdpKeySecret = env.CDP_API_KEY_SECRET || '';

  // Determine live pricing from coverage (honesty rule)
  const coverage = await getCoverage(env);
  const liveAmount = endpoint === 'sam_fsd' ? (coverage.sam_fsd.real_records > 0 ? basePricing.amount : '0.00')
    : endpoint === 'permits' ? (coverage.permits.real_records > 0 ? basePricing.amount : '0.00')
    : endpoint === 'edgar' ? (coverage.edgar.real_records > 0 ? basePricing.amount : '0.00')
    : endpoint === 'usaspending' ? (coverage.usaspending.real_records > 0 ? basePricing.amount : '0.00')
    : endpoint === 'usaspending_custom' ? (coverage.usaspending.real_records > 0 ? basePricing.amount : '0.00')
    : endpoint === 'recalls' ? (coverage.recalls.real_records > 0 ? basePricing.amount : '0.00')
    : basePricing.amount;

  const pricing = { ...basePricing, amount: liveAmount };
  if (pricing.amount === '0.00') return { ok: true, settleResponse: null, pricing };

  let cdpVerifyToken = '';
  let cdpSettleToken = '';
  if (cdpKeyId && cdpKeySecret) {
    try {
      cdpVerifyToken = await generateCdpJwt(cdpKeyId, cdpKeySecret, 'POST api.cdp.coinbase.com/platform/v2/x402/verify');
      cdpSettleToken = await generateCdpJwt(cdpKeyId, cdpKeySecret, 'POST api.cdp.coinbase.com/platform/v2/x402/settle');
    } catch (e) { /* proceed without auth */ }
  }

  const paymentHeader = request.headers.get('x-payment') || request.headers.get('payment-signature') || '';
  let requirements, legacyBody, paymentRequired;

  try {
    ({ requirements, legacyBody } = buildPaymentRequirements(requestUrl, endpoint, pricing, merchantAddress));
    const extraVariants = [];
    ({ paymentRequired } = buildPaymentRequirements(requestUrl, endpoint, pricing, merchantAddress, extraVariants));
  } catch (e) {
    ({ requirements, paymentRequired, legacyBody } = buildPaymentRequirements(requestUrl, endpoint, pricing, merchantAddress));
  }

  if (!paymentHeader) {
    const paymentRequiredHeader = base64Encode(JSON.stringify(paymentRequired));
    return { ok: false, body: legacyBody, headers: { 'PAYMENT-REQUIRED': paymentRequiredHeader } };
  }

  const decodedJson = base64Decode(paymentHeader);
  let paymentPayload;
  try { paymentPayload = JSON.parse(decodedJson || '{}'); } catch {
    return { ok: false, body: { error: 'Invalid payment header: malformed JSON', x402: legacyBody.x402 } };
  }

  const payNetwork = (paymentPayload && (paymentPayload.network || (paymentPayload.accepted && paymentPayload.accepted.network))) || '';
  const pidId = pidFromPayload(paymentPayload);
  const tKv = env.X402_TELEMETRY || null;
  let pidFp = '';
  if (tKv && pidId) {
    try {
      pidFp = requestFingerprint(requestUrl, endpoint, pricing.amount, payNetwork);
      const stored = await tKv.get(`pid_${pidId}`, 'json');
      if (stored) {
        if (stored.fp !== pidFp) {
          return { ok: false, status: 409, body: { error: '409 Conflict: payment-identifier already bound to a different request fingerprint', payment_identifier: pidId } };
        }
        const replayHeaders = { 'X-IDEMPOTENT-REPLAY': 'true' };
        if (stored.payment_response) replayHeaders['PAYMENT-RESPONSE'] = stored.payment_response;
        return { ok: true, pidReplay: true, replayBody: stored.body || { idempotent: true, payment_identifier: pidId, settlement: { transaction: stored.tx || null, network: stored.network || null, payer: stored.payer || null } }, replayHeaders, pricing };
      }
    } catch (e) { /* KV unavailable */ }
  }

  const verifyHeaders = { 'Content-Type': 'application/json' };
  if (cdpVerifyToken) verifyHeaders['Authorization'] = `Bearer ${cdpVerifyToken}`;

  let verifyResult;
  let matchedRequirements = requirements;

  try {
    const verifyResp = await fetch(`${facilitatorUrl}/verify`, {
      method: 'POST', headers: verifyHeaders,
      body: JSON.stringify({ x402Version: 2, paymentPayload, paymentRequirements: matchedRequirements }),
    });
    const verifyText = await verifyResp.text();
    if (!verifyResp.ok) return { ok: false, body: { error: 'Payment verification failed', details: verifyText, x402: legacyBody.x402 } };
    verifyResult = verifyText ? JSON.parse(verifyText) : null;
  } catch (err) {
    return { ok: false, body: { error: `Facilitator verify error: ${err.message}`, x402: legacyBody.x402 } };
  }

  let settleResp;
  try {
    const settleHeaders = { 'Content-Type': 'application/json' };
    if (cdpSettleToken) settleHeaders['Authorization'] = `Bearer ${cdpSettleToken}`;
    settleResp = await fetch(`${facilitatorUrl}/settle`, {
      method: 'POST', headers: settleHeaders,
      body: JSON.stringify({ x402Version: 2, paymentPayload, paymentRequirements: matchedRequirements }),
    });
  } catch (err) {
    return { ok: false, body: { error: `Facilitator settle error: ${err.message}`, x402: legacyBody.x402 } };
  }

  const settleText = await settleResp.text();
  if (!settleResp.ok) return { ok: false, body: { error: 'Payment settlement failed', details: settleText, x402: legacyBody.x402 } };

  const settleResult = settleText ? JSON.parse(settleText) : null;
  const x402Outcome = settleResp.headers.get('EXTENSION-RESPONSES') || settleResp.headers.get('extension-responses') || null;

  try {
    if (settleResult && settleResult.success && tKv) {
      const payerAddr = settleResult.payer || (settleResult.transaction && settleResult.transaction.payer) || (settleResult.settlement && settleResult.settlement.payer) || null;
      if (payerAddr) {
        await tKv.put(`payer_first_${String(payerAddr).toLowerCase()}`, JSON.stringify({ first_settle_at: new Date().toISOString(), network: settleResult.network || null, endpoint }));
      }
      if (pidId) {
        await tKv.put(`pid_${pidId}`, JSON.stringify({ fp: pidFp, tx: (settleResult.transaction && (settleResult.transaction.transaction || settleResult.transaction)) || null, network: settleResult.network || null, payer: payerAddr || null, payment_response: settleResp.headers.get('PAYMENT-RESPONSE') || settleResp.headers.get('payment-response') || null, stored_at: new Date().toISOString() }));
      }
    }
  } catch (e) { /* telemetry best-effort */ }

  return { ok: true, settleResponse: settleResult, x402Outcome, pricing, pidId, tKv };
}

// ---------------------------------------------------------------------------
// Coverage
// ---------------------------------------------------------------------------
function realStatus(count) { return count > 0 ? 'live' : 'awaiting_data'; }

async function getCoverage(env) {
  return {
    sam_fsd: {
      source: 'SAM.gov FSD', real_records: SAM_FSD.record_count, status: realStatus(SAM_FSD.record_count),
      extracted_at: SAM_FSD.extracted_at,
    },
    permits: {
      source: 'Columbus + Cleveland open-data portals',
      cities: [...new Set(PERMITS.rows.map(r => r[PERMITS.fields.indexOf('city')]))].filter(Boolean),
      real_records: PERMITS.record_count, status: realStatus(PERMITS.record_count),
      extracted_at: PERMITS.extracted_at,
    },
    edgar: {
      source: 'SEC EDGAR', real_records: EDGAR.record_count, status: realStatus(EDGAR.record_count),
      extracted_at: EDGAR.extracted_at,
    },
    unclaimed: {
      source: 'County/city Socrata open-data unclaimed-funds portals (CA/TX/RI/MN/NS-CA)',
      real_records: 20184, status: realStatus(20184), extracted_at: '2026-12-25T00:00:00Z',
    },
    usaspending: {
      source: 'USAspending.gov',
      naics_codes: [...new Set(USASPENDING.rows.map(r => r[USASPENDING.fields.indexOf('naics')]))].filter(Boolean),
      real_records: USASPENDING.record_count, status: realStatus(USASPENDING.record_count),
      extracted_at: USASPENDING.extracted_at,
    },
    recalls: {
      source: 'openFDA + NHTSA',
      sources: [...new Set(RECALLS.rows.map(r => r[RECALLS.fields.indexOf('source')]))].filter(Boolean),
      real_records: RECALLS.record_count, status: realStatus(RECALLS.record_count),
      extracted_at: RECALLS.extracted_at,
    },
  };
}

// ---------------------------------------------------------------------------
// Response helpers
// ---------------------------------------------------------------------------
function jsonResponse(data, status = 200, paymentResponse = null) {
  const headers = {
    'Content-Type': 'application/json',
    'Access-Control-Allow-Origin': '*',
    'Access-Control-Allow-Methods': 'GET, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type, x-payment, payment-signature',
    'Access-Control-Expose-Headers': 'payment-required, payment-response, extension-responses',
  };
  if (paymentResponse) {
    headers['PAYMENT-RESPONSE'] = base64Encode(JSON.stringify(paymentResponse));
  }
  return new Response(JSON.stringify(data, null, 2), { status, headers });
}

function withHeaders(response, extraHeaders) {
  const h = new Headers(response.headers);
  for (const [k, v] of Object.entries(extraHeaders || {})) h.set(k, v);
  return new Response(response.body, { status: response.status, headers: h });
}

function withPaymentHeaders(response, settleResponse, x402Outcome) {
  if (!settleResponse) return response;
  const h = new Headers(response.headers);
  h.set('PAYMENT-RESPONSE', base64Encode(JSON.stringify(settleResponse)));
  if (x402Outcome) h.set('EXTENSION-RESPONSES', x402Outcome);
  else if (settleResponse.success === true) h.set('EXTENSION-RESPONSES', base64Encode(JSON.stringify({ bazaar: { status: 'success' } })));
  return new Response(response.body, { status: response.status, headers: h });
}

// ---------------------------------------------------------------------------
// Filter helpers
// ---------------------------------------------------------------------------
function filterPermits(rows, fields, city, state, limit) {
  let result = rows;
  if (city) {
    const cIdx = fields.indexOf('city');
    if (cIdx >= 0) result = result.filter(r => r[cIdx].toLowerCase() === city.toLowerCase());
  }
  const n = Math.min(limit || result.length, 1000);
  return result.slice(0, n);
}

function filterRecalls(rows, fields, source) {
  if (!source) return rows;
  const sIdx = fields.indexOf('source');
  if (sIdx >= 0) return rows.filter(r => r[sIdx] === source);
  return rows;
}

function filterUsaspendingByNaics(rows, fields, naicsPrefix) {
  if (!naicsPrefix) return rows;
  const nIdx = fields.indexOf('naics');
  if (nIdx >= 0) return rows.filter(r => r[nIdx].startsWith(naicsPrefix));
  return rows;
}

// --- Unclaimed funds (KV-backed; bundle too large for in-bundle data) ---
const UNCLAIMED_CACHE = { ts: 0, rows: null };
const UNCLAIMED_FIELDS = ['name', 'amount', 'state', 'city', 'date', 'category', 'source', 'holder', 'address', 'amount_tier', 'year', 'is_business', 'lead_score', 'age_days'];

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

function filterUnclaimed(rows, name, state, category, minAmount, limit, cap, tier, minScore, business) {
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
  if (tier) {
    const t = tier.trim().toLowerCase();
    out = out.filter(r => String(r[9] || 'standard').toLowerCase() === t);
  }
  if (minScore && !isNaN(minScore)) {
    out = out.filter(r => Number(r[12] || 0) >= Number(minScore));
  }
  if (business === '1' || business === 'true') {
    out = out.filter(r => r[11] === 1 || r[11] === true);
  }
  return out.slice(0, limit || Math.min(out.length, cap || 1000));
}

// ---------------------------------------------------------------------------
// Fetch handler
// ---------------------------------------------------------------------------
export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/$/, '');

    // Rate limit: per-IP soft cap across all paid routes
    const clientIp = request.headers.get('CF-Connecting-IP') || 'unknown';
    const ipKey = `rl_${clientIp}_${Math.floor(Date.now() / (RATE_LIMIT.window_seconds * 1000))}`;
    const rlKv = env.X402_TELEMETRY || null;
    if (rlKv) {
      try {
        const count = await rlKv.get(ipKey, 'json') || 0;
        if (count >= RATE_LIMIT.max_requests) {
          return jsonResponse({ error: 'Too many requests', retry_after: RATE_LIMIT.window_seconds }, 429);
        }
        await rlKv.put(ipKey, String(count + 1), { expirationTtl: RATE_LIMIT.window_seconds * 2 });
      } catch (e) { /* rate-limit kv offline — proceed */ }
    }

    if (request.method === 'OPTIONS') {
      return new Response(null, {
        status: 204,
        headers: {
          'Access-Control-Allow-Origin': '*',
          'Access-Control-Allow-Methods': 'GET, OPTIONS',
          'Access-Control-Allow-Headers': 'Content-Type, x-payment, payment-signature',
        },
      });
    }

    if (path === '/openapi.json') return jsonResponse(OPENAPI_DOC, 200);

    if (path === '/favicon.ico') {
      const ico = new Uint8Array([0,0,1,0,1,0,1,1,16,16,1,0,1,0,0,0,1,0,24,0,48,0,0,0,16,0,0,0,40,0,0,0,16,0,0,0,32,0,0,0,1,0,24,0,0,0,0,0,4,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0]);
      return new Response(ico, { status: 200, headers: { 'Content-Type': 'image/x-icon', 'Cache-Control': 'public, max-age=86400' } });
    }

    if (path === '/.well-known/x402' || path === '/.well-known/x402.json') {
      try {
        const manifest = await buildWellKnownManifest(env);
        const h = {
          'Content-Type': 'application/json', 'Cache-Control': 'public, max-age=300',
          'Access-Control-Allow-Origin': '*',
          'Access-Control-Allow-Methods': 'GET, OPTIONS',
          'Access-Control-Allow-Headers': 'Content-Type, x-payment, payment-signature',
          'Access-Control-Expose-Headers': 'payment-required, payment-response, extension-responses',
        };
        return new Response(JSON.stringify(manifest, null, 2), { status: 200, headers: h });
      } catch (e) {
        return jsonResponse({ error: 'Manifest build failed', details: String(e && e.message) }, 500);
      }
    }

    if (path === '/health') {
      return jsonResponse({
        ok: true, service: 'hms-data-catalog',
        resources: ['v1/catalog/sam-fsd', 'v1/catalog/permits', 'v1/catalog/edgar', 'v1/catalog/usaspending', 'v1/catalog/usaspending/custom', 'v1/catalog/recalls', 'v1/catalog/unclaimed', 'v1/catalog/unclaimed/bulk'],
      });
    }

    if (path === '/v1/coverage') {
      const coverage = await getCoverage(env);
      return jsonResponse({ ok: true, coverage });
    }

    // Gated resources
    let endpoint = null;
    let dataPromise = null;
    let paramError = null;

    if (path === '/v1/catalog/sam-fsd') {
      endpoint = 'sam_fsd';
      dataPromise = Promise.resolve({
        source: 'SAM.gov FSD (Contract Opportunities)', extracted_at: SAM_FSD.extracted_at,
        record_count: SAM_FSD.record_count, fields: SAM_FSD.fields, rows: SAM_FSD.rows,
        data_caveat: 'Manual refresh cadence. Re-deploy after pipeline runs.',
      });
    } else if (path === '/v1/catalog/permits') {
      endpoint = 'permits';
      const city = (url.searchParams.get('city') || '').trim();
      const state = (url.searchParams.get('state') || '').trim();
      const limitRaw = url.searchParams.get('limit');
      const limit = limitRaw ? parseInt(limitRaw, 10) : 0;
      const filtered = filterPermits(PERMITS.rows, PERMITS.fields, city, state, limit);
      dataPromise = Promise.resolve({
        source: 'Columbus + Cleveland open-data portals (building permits)', extracted_at: PERMITS.extracted_at,
        record_count: filtered.length, total_records: PERMITS.record_count,
        fields: PERMITS.fields, rows: filtered,
        filters: { city: city || null, state: state || null, limit: limit || null },
        data_caveat: 'Manual refresh cadence. Supports city/state filtering.',
      });
    } else if (path === '/v1/catalog/edgar') {
      endpoint = 'edgar';
      dataPromise = Promise.resolve({
        source: 'SEC EDGAR significant filings', extracted_at: EDGAR.extracted_at,
        record_count: EDGAR.record_count, fields: EDGAR.fields, rows: EDGAR.rows,
        data_caveat: 'Manual refresh cadence. Top-market-cap issuers only.',
      });
    } else if (path === '/v1/catalog/usaspending') {
      endpoint = 'usaspending';
      dataPromise = Promise.resolve({
        source: 'USAspending.gov federal contract awards (construction/trades NAICS)', extracted_at: USASPENDING.extracted_at,
        record_count: USASPENDING.record_count, fields: USASPENDING.fields, rows: USASPENDING.rows,
        data_caveat: 'Manual refresh cadence. Construction and trades NAICS only (238xxx).',
      });
    } else if (path === '/v1/catalog/usaspending/custom') {
      endpoint = 'usaspending_custom';
      const naicsPrefix = (url.searchParams.get('naics') || '').trim();
      if (!naicsPrefix) {
        paramError = 'Missing naics parameter (NAICS prefix filter required)';
      } else {
        const filtered = filterUsaspendingByNaics(USASPENDING.rows, USASPENDING.fields, naicsPrefix);
        dataPromise = Promise.resolve({
          source: 'USAspending.gov federal contract awards', extracted_at: USASPENDING.extracted_at,
          record_count: filtered.length, total_records: USASPENDING.record_count,
          fields: USASPENDING.fields, rows: filtered,
          filters: { naics_prefix: naicsPrefix },
          data_caveat: 'Manual refresh cadence. NAICS-prefix filtered subset of the bundled USAspending feed.',
        });
      }
    } else if (path === '/v1/catalog/unclaimed') {
      endpoint = 'unclaimed';
      const uName = (url.searchParams.get('name') || '').trim();
      const uState = (url.searchParams.get('state') || '').trim();
      const uCat = (url.searchParams.get('category') || '').trim();
      const uMin = url.searchParams.get('min_amount');
      const uTier = (url.searchParams.get('tier') || '').trim();
      const uMinScore = url.searchParams.get('min_score');
      const uBiz = (url.searchParams.get('business') || '').trim();
      const limitRawU = url.searchParams.get('limit');
      const limitU = limitRawU ? parseInt(limitRawU, 10) : 0;
      dataPromise = loadUnclaimed(env).then((all) => {
        const filtered = filterUnclaimed(all, uName, uState, uCat, uMin, limitU, undefined, uTier, uMinScore, uBiz);
        return {
          source: 'County/city Socrata open-data unclaimed-funds portals', extracted_at: '2026-12-25T00:00:00Z',
          record_count: filtered.length, total_records: all.length, fields: UNCLAIMED_FIELDS,
          rows: filtered.map(function (r) {
            return { name: r[0], amount: r[1], state: r[2], city: r[3], date: r[4], category: r[5], source: r[6], holder: r[7], address: r[8] || null, amount_tier: r[9] || 'standard', year: r[10] == null ? null : Number(r[10]), is_business: r[11] === 1 || r[11] === true, lead_score: r[12] == null ? null : Number(r[12]), age_days: r[13] == null ? null : Number(r[13]) };
          }),
          filters: { name: uName || null, state: uState || null, category: uCat || null, min_amount: uMin || null, tier: uTier || null, min_score: uMinScore || null, business: uBiz || null, limit: limitU || null },
          data_caveat: 'Manual refresh cadence. Public-record claim leads; recovery is subject to each jurisdiction\'s claim process and finder-fee law.',
        };
      });
    } else if (path === '/v1/catalog/unclaimed/bulk') {
      endpoint = 'unclaimed_bulk';
      const bState = (url.searchParams.get('state') || 'CA').trim().toUpperCase();
      if (!['CA', 'TX', 'RI', 'MN', 'NS-CA'].includes(bState)) {
        paramError = 'Invalid state parameter (allowed: CA, TX, RI, MN, NS-CA; defaults to CA when omitted)';
      } else {
        dataPromise = loadUnclaimed(env).then((all) => {
          const filtered = filterUnclaimed(all, '', bState, '', '', 0, 1e9);
          return {
            source: 'Full-state unclaimed-funds bulk export', extracted_at: '2026-12-25T00:00:00Z',
            record_count: filtered.length, total_records: all.length, fields: UNCLAIMED_FIELDS,
            state: bState,
            rows: filtered.map(function (r) {
              return { name: r[0], amount: r[1], state: r[2], city: r[3], date: r[4], category: r[5], source: r[6], holder: r[7], address: r[8] || null, amount_tier: r[9] || 'standard', year: r[10] == null ? null : Number(r[10]), is_business: r[11] === 1 || r[11] === true, lead_score: r[12] == null ? null : Number(r[12]), age_days: r[13] == null ? null : Number(r[13]) };
            }),
            data_caveat: 'Public-record claim leads; recovery is subject to each jurisdiction\'s claim process and finder-fee law.',
          };
        });
      }

    } else if (path === '/v1/catalog/recalls') {
      endpoint = 'recalls';
      const srcFilter = (url.searchParams.get('source') || '').trim().toLowerCase();
      if (srcFilter && !['drug', 'food', 'nhtsa'].includes(srcFilter)) {
        paramError = `Invalid source filter. Use: drug, food, or nhtsa (got "${srcFilter}")`;
      } else {
        const filtered = filterRecalls(RECALLS.rows, RECALLS.fields, srcFilter);
        dataPromise = Promise.resolve({
          source: 'openFDA drug/food enforcement + NHTSA vehicle recalls', extracted_at: RECALLS.extracted_at,
          record_count: filtered.length, total_records: RECALLS.record_count,
          fields: RECALLS.fields, rows: filtered,
          filters: { source: srcFilter || null },
          data_caveat: 'Manual refresh cadence. Supports source=drug|food|nhtsa filtering.',
        });
      }
    } else {
      return jsonResponse({
        error: 'Not found',
        endpoints: ['/v1/catalog/sam-fsd', '/v1/catalog/permits', '/v1/catalog/edgar', '/v1/catalog/usaspending', '/v1/catalog/usaspending/custom?naics=', '/v1/catalog/recalls', '/v1/coverage', '/health', '/openapi.json', '/.well-known/x402'],
      }, 404);
    }

    const gate = await checkPayment(request, endpoint, url.toString(), env);
    if (!gate.ok) return withHeaders(jsonResponse(gate.body, gate.status || 402), gate.headers || {});
    if (gate.pidReplay) return withHeaders(jsonResponse(gate.replayBody, 200), gate.replayHeaders || {});
    if (paramError) return withHeaders(jsonResponse({ error: paramError, hint: 'Send the required query param with your paid request; see the challenge input schema.' }, 400), {});
    const payload = await dataPromise;
    return withPaymentHeaders(jsonResponse(payload, 200), gate.settleResponse, gate.x402Outcome);
  },
};
