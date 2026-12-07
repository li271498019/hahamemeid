import fs from 'fs';
global.fetch = async (u) => ({ json: async () => JSON.parse(fs.readFileSync('/workspace/haha-chain/web' + u.split('?')[0])) });
global.atob = (s) => Buffer.from(s, 'base64').toString('binary');
const { createSimSource } = await import('/workspace/haha-chain/web-preview/js/hahachain-sim.js');
const t0 = Date.now();
const s = createSimSource(); await s.init();
console.log('init ms', Date.now() - t0);
const snap = s.snapshot();
console.log('tip', snap.tip, 'bsc', snap.bscBlock, 'window', JSON.stringify({ ...snap.window, preview: undefined }));
console.log('vault', JSON.stringify({ ...snap.vault, ids: snap.vault.ids.length, tickets: snap.vault.tickets.length }));
const ser = s.chainSeries(400);
const ext = ser.filter(x => x.extensions); console.log('extensions blocks', ext.map(x => x.height + ':' + x.extensions).join(' '));
console.log('intervals min', Math.min(...ser.map(x => x.intervalBlocks)), 'max', Math.max(...ser.map(x => x.intervalBlocks)));
console.log('targets', ser.filter((_, i) => i % 25 === 0).map(x => x.height + ':' + x.targetLog2.toFixed(1) + '/' + x.shareCount).join(' '));
const b1 = s.getBlock(1); console.log('genesis', b1.score, b1.steps, b1.handle, b1.traitPoints, b1.ref);
// I1 check
const v = snap.vault; console.log('I1', v.totalSupply + 44 * v.D + v.Don, '==', v.Sall + v.tokenBalance);
console.log('txs win', s.windowTxs(snap.tip + 1).length, 'pending', snap.pending.length);
clearInterval; process.exit(0);
