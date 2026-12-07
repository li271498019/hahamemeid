// v1.2 seed chain, standalone JS (own keccak from tags.mjs). usage: node equiv/seed_chain.mjs fixtures/game-vectors/seed-chain-1-100.json
import { keccak256 } from './tags.mjs';
import fs from 'node:fs';
const enc = new TextEncoder(), hex = b => '0x' + Buffer.from(b).toString('hex'), unhex = s => Uint8Array.from(Buffer.from(s.replace(/^0x/, ''), 'hex'));
const u256 = n => { const o = new Uint8Array(32); let v = BigInt(n); for (let i = 31; i >= 0; i--) { o[i] = Number(v & 255n); v >>= 8n; } return o; };
const cat = (...a) => { const o = new Uint8Array(a.reduce((s, x) => s + x.length, 0)); let p = 0; for (const x of a) { o.set(x, p); p += x.length; } return o; };
const doc = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const DOMAIN_SEED = keccak256(enc.encode('HAHA_CHAIN_SEED_V1'));
let s = keccak256(enc.encode('haha.meme')), bad = 0;
if (hex(s) !== doc.genesisSeed) { bad++; console.log('genesis mismatch'); }
if (hex(DOMAIN_SEED) !== doc.domainSeed) { bad++; console.log('DOMAIN_SEED mismatch'); }
for (const r of doc.seeds) {
  if (r.height >= 2) s = keccak256(cat(DOMAIN_SEED, s, u256(r.height)));
  if (hex(s) !== r.seed) { bad++; console.log('mismatch', r.height); }
}
console.log(`JS seed chain: ${doc.seeds.length} heights, ${bad} mismatches`);
process.exit(bad ? 1 : 0);
