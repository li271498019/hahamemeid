// Cross-check: JS engine replay of packed actions == Python final body/score/steps for all 1000 games.
import fs from 'fs';
const E = await import('/workspace/haha-chain/sitebase/js/hahaagent-engine.js');
const G = JSON.parse(fs.readFileSync('web/hahachain-sim/games.json')).games;
const A = JSON.parse(fs.readFileSync('web/hahachain-sim/actions.json')).actions;
let bad = 0; const t0 = Date.now();
for (let n = 0; n < G.length; n++) {
  const g = G[n];
  const seed = E.keccak256(E.concatBytes(E.utf8('haha-greedy-dog-test-v2'), E.u256Bytes(BigInt(g[0]))));
  const st = E.newGame(seed);
  const b = Buffer.from(A[n], 'base64');
  const total = g[2] + (g[3] === 4 ? 0 : 1);
  for (let k = 0; k < total; k++) { const a = (b[k >> 2] >> (6 - (k & 3) * 2)) & 3; if (E.apply(st, a)) break; }
  const body = []; for (let i = 0; i < g[7].length; i += 3) body.push(parseInt(g[7].slice(i, i + 3), 16));
  if (st.score !== g[1] || st.steps !== g[2] || st.food !== g[5] || st.snake.join() !== body.join()) { bad++; if (bad < 4) console.log('mismatch', n, st.score, g[1], st.steps, g[2]); }
}
console.log('games', G.length, 'mismatch', bad, 'ms', Date.now() - t0);
