// bulk_buyer_default.mjs — works-as-sold gate: ONE $0.50 settle on /unclaimed/bulk with NO state param (checks the new CA default path).
import { privateKeyToAccount } from 'viem/accounts';
import { x402Client } from '@x402/core/client';
import { x402HTTPClient } from '@x402/core/http';
import { registerExactEvmScheme } from '@x402/evm/exact/client';
import { readFileSync } from 'node:fs';

const TARGET = 'https://hms-data-catalog.ares-hms.workers.dev/v1/catalog/unclaimed/bulk';
const CAP = 501_000; // $0.501 (USDC 6 decimals)
if (!/^https:\/\/hms-data-catalog\.ares-hms\.workers\.dev\//.test(TARGET)) throw new Error('origin guard');
const USDC = '0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913';

const env = {};
for (const line of readFileSync('/Users/ares.hmsgmail.com/projects/re-refinery/mcp-server/.env', 'utf8').split('\n')) {
  const m = line.match(/^([A-Z_]+)=(.*)$/);
  if (m) env[m[1]] = m[2].trim().replace(/^["']|["']$/g, '');
}
const pk = env.EVM_PRIVATE_KEY.startsWith('0x') ? env.EVM_PRIVATE_KEY : '0x' + env.EVM_PRIVATE_KEY;
const acct = privateKeyToAccount(pk);
console.log('signer:', acct.address.slice(0, 10) + '…');

const USDC_CHECK = '0x70a08231000000000000000000000000' + acct.address.slice(2).toLowerCase();
const balRes = await fetch('https://mainnet.base.org', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'eth_call', params: [{ to: USDC, data: USDC_CHECK }, 'latest'] }) }).then(r => r.json());
const usdcBal = Number(BigInt(balRes.result || '0x0'));
console.log('signer USDC atomic:', usdcBal);
if (usdcBal < CAP) { console.error('BALANCE BELOW CAP — abort per skill law'); process.exit(3); }

const client = new x402Client();
registerExactEvmScheme(client, { signer: acct });
const http = new x402HTTPClient(client);

const challenge = await fetch(TARGET, { headers: { Accept: 'application/json' } });
if (challenge.status !== 402) { console.log('unexpected status', challenge.status); process.exit(2); }
let s = String(challenge.headers.get('payment-required') || challenge.headers.get('PAYMENT-REQUIRED')).replace(/-/g, '+').replace(/_/g, '/');
while (s.length % 4) s += '=';
const pr = JSON.parse(Buffer.from(s, 'base64').toString('utf8'));
const amount = Number(pr.accepts?.[0]?.amount || 0);
console.log('price atomic:', amount);
if (amount > CAP) { console.log('price exceeds cap - SKIP'); process.exit(0); }

const payload = await http.createPaymentPayload(pr);
const headers = http.encodePaymentSignatureHeader(payload);
const paid = await fetch(TARGET, { headers });
const sh = paid.headers.get('payment-response') || paid.headers.get('PAYMENT-RESPONSE') || '';
console.log('status:', paid.status, '| settled:', amount, 'atomic | receipt:', sh ? 'present' : 'none');
const body = await paid.json();
console.log('state field:', body.state, '| record_count:', body.record_count, '| total_records:', body.total_records);
console.log('sample rows:', JSON.stringify(body.rows?.slice(0, 2), null, 1).slice(0, 500));
const WORKS_AS_SOLD = body.state === 'CA' && body.record_count > 1000 && body.record_count === body.rows.length;
console.log('WORKS-AS-SOLD:', WORKS_AS_SOLD ? 'PASS (no-state buy returns full CA slice by default)' : 'FAIL — do not index further until fixed');
