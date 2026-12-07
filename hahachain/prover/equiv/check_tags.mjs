// node check_tags.mjs fixtures/tag-vectors.json [path/to/hahachain-tags.js]
import fs from 'fs';
import { computeTags, NAMES } from './tags.mjs';
const doc = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
let bad = 0;
if (JSON.stringify(doc.tags) !== JSON.stringify(NAMES)) { console.log('tag name order mismatch vs vectors'); bad++; }
for (const v of doc.vectors) {
  const got = '0x' + computeTags(v.input).toString(16).padStart(64, '0');
  if (got !== v.expected) { bad++; if (bad < 6) console.log('MISMATCH', v.name, got, v.expected); }
}
console.log(`JS vs Rust bitmap: ${doc.vectors.length} vectors, ${bad} mismatches`);
if (process.argv[3]) {
  const m = await import(process.argv[3]);
  const same = m.TAGS.length === 120 && m.TAGS.every((t, i) => t[0] === i && t[1] === NAMES[i]);
  console.log('hahachain-tags.js table aligned (bit==index, names equal):', same);
  // tier cross-check
  let tb = 0;
  for (const v of doc.vectors) {
    const bits = BigInt(v.expected); const tp = m.traitPoints(bits);
    if (tp !== v.traitPoints || m.traitTier(tp) !== v.traitTier || m.scoreTier(v.input.score) !== v.scoreTier) tb++;
  }
  console.log('traitPoints/traitTier/scoreTier JS(web) vs Rust:', tb, 'mismatches');
  bad += tb + (same ? 0 : 1);
}
process.exit(bad ? 1 : 0);
