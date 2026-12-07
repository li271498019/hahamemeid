// Pre-premium JS reference (120 tags). The 2026-12-06 premium rules are in
// HahaTags.sol and web/js/hahachain-tags.js. This file still matches the
// old tag-vectors.json oracle and was not regenerated.
// HahaChain rarity tags — independent JS reference (spec v1.2 §9.2). bit i = tag i. BigInt bitmap.
// Standalone: includes a small keccak-256. Names/weights are aligned with web/js/hahachain-tags.js (checked by check_tags.mjs).
const M = (1n << 64n) - 1n;
const RC = [0x0000000000000001n,0x0000000000008082n,0x800000000000808an,0x8000000080008000n,0x000000000000808bn,0x0000000080000001n,0x8000000080008081n,0x8000000000008009n,0x000000000000008an,0x0000000000000088n,0x0000000080008009n,0x000000008000000an,0x000000008000808bn,0x800000000000008bn,0x8000000000008089n,0x8000000000008003n,0x8000000000008002n,0x8000000000000080n,0x000000000000800an,0x800000008000000an,0x8000000080008081n,0x8000000000008080n,0x0000000080000001n,0x8000000080008008n];
const ROT = [[0,36,3,41,18],[1,44,10,45,2],[62,6,43,15,61],[28,55,25,21,56],[27,20,39,8,14]];
const rotl = (x, n) => n === 0 ? x : ((x << BigInt(n)) | (x >> BigInt(64 - n))) & M;
function f1600(s) {
  for (let r = 0; r < 24; r++) {
    const C = []; for (let x = 0; x < 5; x++) C[x] = s[x] ^ s[x+5] ^ s[x+10] ^ s[x+15] ^ s[x+20];
    for (let x = 0; x < 5; x++) { const d = C[(x+4)%5] ^ rotl(C[(x+1)%5], 1); for (let y = 0; y < 5; y++) s[x+5*y] ^= d; }
    const B = new Array(25);
    for (let x = 0; x < 5; x++) for (let y = 0; y < 5; y++) B[y + 5*((2*x+3*y)%5)] = rotl(s[x+5*y], ROT[x][y]);
    for (let x = 0; x < 5; x++) for (let y = 0; y < 5; y++) s[x+5*y] = B[x+5*y] ^ ((~B[(x+1)%5+5*y] & M) & B[(x+2)%5+5*y]);
    s[0] ^= RC[r];
  }
}
export function keccak256(data) {
  const rate = 136, s = new Array(25).fill(0n);
  const p = new Uint8Array(Math.ceil((data.length + 1) / rate) * rate); p.set(data); p[data.length] ^= 0x01; p[p.length-1] ^= 0x80;
  for (let o = 0; o < p.length; o += rate) {
    for (let i = 0; i < rate / 8; i++) { let v = 0n; for (let b = 7; b >= 0; b--) v = (v << 8n) | BigInt(p[o+8*i+b]); s[i] ^= v; }
    f1600(s);
  }
  const out = new Uint8Array(32);
  for (let i = 0; i < 4; i++) { let v = s[i]; for (let b = 0; b < 8; b++) { out[8*i+b] = Number(v & 0xffn); v >>= 8n; } }
  return out;
}
const hex = (u) => [...u].map((b) => b.toString(16).padStart(2, '0')).join('');
const unhex = (h) => Uint8Array.from((h.startsWith('0x') ? h.slice(2) : h).match(/../g) || [], (x) => parseInt(x, 16));
const big = (u) => BigInt('0x' + (hex(u) || '0'));
const cat = (...a) => { const o = new Uint8Array(a.reduce((n, x) => n + x.length, 0)); let k = 0; for (const x of a) { o.set(x, k); k += x.length; } return o; };
const u256 = (n) => { const o = new Uint8Array(32); let v = BigInt(n); for (let i = 31; i >= 0; i--) { o[i] = Number(v & 0xffn); v >>= 8n; } return o; };
const enc = (s) => new TextEncoder().encode(s);

export const NAMES = ['S_ZERO','S_1_9','S_10_29','S_30_49','S_50_69','S_70_89','S_90_99','S_100_PLUS','S_PAR','S_PALINDROME','S_REPDIGIT','S_POW2','S_PRIME','S_TEN_MULT','S_RECORD','S_RECORD_TIE','T_STILLBORN','T_SPRINT','T_MARATHON','T_ULTRA','T_HUNGRY','T_GLUTTON','T_SLOW','T_STEPS_PALINDROME','T_STEPS_REPDIGIT','T_STEPS_ROUND','T_STEPS_POW2','T_WHOLE_MINUTE','T_STEPS_EQ_HEIGHT','T_RECORD_STEPS','D_WALL','D_OBSTACLE','D_SELF','D_CLEARED','D_FATAL_UP','D_FATAL_RIGHT','D_FATAL_DOWN','D_FATAL_LEFT','D_ORBITER','D_CONQUEROR','D_PERFECT','D_FOOD_ADJ','D_CORNER','D_BORDER','D_CENTER','D_OUROBOROS','G_WIDE','G_TALL','G_GIANT','G_FOUR_WALLS','G_COMPACT','G_STRAIGHT','W_OBS_50','W_OBS_100','W_FEW_OBS','W_MANY_OBS','W_START_UP','W_START_RIGHT','W_START_DOWN','W_START_LEFT','W_LUCKY_START','W_FAR_START','H_GENESIS','H_FOUNDER','H_EARLY_100','H_EARLY_1000','H_ROUND_10','H_ROUND_100','H_ROUND_1000','H_POW2','H_REPDIGIT','H_PALINDROME','H_SEQ_ASC','H_SEQ_DESC','H_FIBONACCI','H_SQUARE','H_CUBE','H_MEME','R_SCORE_EQ_HEIGHT','R_SCORE_EQ_H_SUFFIX','R_DIGITSUM','R_COMPLEMENT','R_STEPS_SUFFIX','P_LUCK_10','P_LUCK_14','P_LUCK_18','P_LUCK_24','P_LZ_32','P_LZ_40','P_LZ_48','P_LZ_56','P_LZ_64','P_SOLO','P_CROWDED','P_LATE','P_DEBUT','P_BACK_TO_BACK','P_SHORT_NAME','P_NUMERIC_NAME','P_PALINDROME_NAME','V_BLOCK_0X00','V_BLOCK_0X0000','V_BLOCK_TAIL_00','V_BLOCK_TAIL_8888','V_GAME_0X00','M_STRAIGHT8','M_SPIRAL4','M_ZIGZAG6','X_DROUGHT_100','X_DROUGHT_200','X_ORBIT_1000','X_ORBIT_5000','X_NEVER_HUNGRY','X_LONG_RUN_25','X_LONG_RUN_30','X_FEW_TURNS','X_MANY_TURNS','X_FAST_FIRST_FOOD','X_FAST_100','X_SLOW_START'];
const BIT = Object.fromEntries(NAMES.map((n, i) => [n, i]));

const ds = (n) => String(n).split('').map(Number);
const pal = (n) => n >= 10 && String(n) === String(n).split('').reverse().join('');
const rep = (n) => n >= 11 && new Set(ds(n)).size === 1;
const prime = (n) => { if (n < 2) return false; for (let k = 2; k * k <= n; k++) if (n % k === 0) return false; return true; };
const pow2 = (n) => n > 0 && (n & (n - 1)) === 0;
const isSq = (n) => { for (let r = 1; r * r <= n; r++) if (r * r === n) return true; return false; };
const isCube = (n) => { for (let r = 1; r * r * r <= n; r++) if (r * r * r === n) return true; return false; };
const fibSet = (() => { const s = new Set([1]); let a = 1, b = 2; while (b <= 1e7) { s.add(b); [a, b] = [b, a + b]; } return s; })();
const asc = (n) => { const d = ds(n); return d.length >= 3 && d.every((x, i) => i === 0 || x === d[i-1] + 1); };
const desc = (n) => { const d = ds(n); return d.length >= 3 && d.every((x, i) => i === 0 || x === d[i-1] - 1); };
const MEMES = new Set([69,420,520,666,888,1024,1314,1337,2048,4096,8888,9999]);
const lzb = (h) => { let z = 0; for (const b of h) { if (b === 0) z += 8; else { z += Math.clz32(b) - 24; break; } } return z; };

export function computeTags(inp) {
  const seed = unhex(inp.seed), body = unhex(inp.body), ah = unhex(inp.actionsHead);
  const { score: sc, steps: st, outcome: o, height: h } = inp;
  const st2 = inp.stats;
  const xs = [], ys = []; for (let k = 0; k < body.length; k += 2) { xs.push(body[k]); ys.push(body[k+1]); }
  const xmin = Math.min(...xs), xmax = Math.max(...xs), ymin = Math.min(...ys), ymax = Math.max(...ys);
  const hx = xs[0], hy = ys[0], tx = xs[xs.length-1], ty = ys[ys.length-1];
  // seed-derived world (independent of rules.py/Rust: spawn cells + first food only)
  const k256 = (tag, i) => keccak256(i === undefined ? cat(seed, enc(tag)) : cat(seed, enc(tag), u256(i)));
  const mod = (d, m) => Number(big(d) % BigInt(m));
  const nobs = 50 + mod(k256('nobs'), 51), heading = mod(k256('dir'), 4);
  const DIRS = [[0,-1],[1,0],[0,1],[-1,0]]; const [odx, ody] = DIRS[(heading + 2) % 4];
  const snake = new Set([0,1,2].map((i) => (16 + ody * i) * 32 + 16 + odx * i));
  let food0 = -1; for (let k = 0; k < 8192; k++) { const d = k256('food', k); const c = (d[1] % 32) * 32 + (d[0] % 32); if (!snake.has(c)) { food0 = c; break; } }
  const f0d = Math.abs(food0 % 32 - 16) + Math.abs(Math.floor(food0 / 32) - 16);
  const ff = inp.finalFood;
  const fd = ff === 0xFFFF ? -1 : Math.abs(ff % 32 - hx) + Math.abs(Math.floor(ff / 32) - hy);
  const T = {};
  const on = (n, v) => { if (!(n in BIT)) throw new Error('bad tag ' + n); T[n] = !!v; };
  on('S_ZERO', sc === 0); on('S_1_9', sc >= 1 && sc <= 9); on('S_10_29', sc >= 10 && sc <= 29); on('S_30_49', sc >= 30 && sc <= 49);
  on('S_50_69', sc >= 50 && sc <= 69); on('S_70_89', sc >= 70 && sc <= 89); on('S_90_99', sc >= 90 && sc <= 99); on('S_100_PLUS', sc >= 100);
  on('S_PAR', sc === 44); on('S_PALINDROME', pal(sc)); on('S_REPDIGIT', rep(sc)); on('S_POW2', [1,2,4,8,16,32,64].includes(sc));
  on('S_PRIME', prime(sc)); on('S_TEN_MULT', sc > 0 && sc % 10 === 0);
  on('S_RECORD', sc > inp.recordScoreBefore); on('S_RECORD_TIE', h > 1 && sc === inp.recordScoreBefore);
  on('T_STILLBORN', st === 0); on('T_SPRINT', st >= 1 && st < 100); on('T_MARATHON', st >= 3000); on('T_ULTRA', st >= 6000);
  on('T_HUNGRY', sc > 0 && st <= 20 * sc); on('T_GLUTTON', sc > 0 && st <= 16 * sc); on('T_SLOW', sc > 0 && st >= 100 * sc);
  on('T_STEPS_PALINDROME', pal(st)); on('T_STEPS_REPDIGIT', rep(st)); on('T_STEPS_ROUND', st > 0 && st % 100 === 0);
  on('T_STEPS_POW2', [64,128,256,512,1024,2048,4096,8192].includes(st)); on('T_WHOLE_MINUTE', st > 0 && st % 240 === 0);
  on('T_STEPS_EQ_HEIGHT', st === h); on('T_RECORD_STEPS', st > inp.recordStepsBefore);
  on('D_WALL', o === 1); on('D_OBSTACLE', o === 2); on('D_SELF', o === 3); on('D_CLEARED', o === 4);
  ['UP','RIGHT','DOWN','LEFT'].forEach((n, k) => on('D_FATAL_' + n, inp.fatal === k));
  on('D_ORBITER', o === 4 && sc <= 20); on('D_CONQUEROR', o === 4 && sc >= 50); on('D_PERFECT', ff === 0xFFFF);
  on('D_FOOD_ADJ', fd === 1); on('D_CORNER', (hx === 0 || hx === 31) && (hy === 0 || hy === 31));
  on('D_BORDER', hx === 0 || hx === 31 || hy === 0 || hy === 31); on('D_CENTER', hx >= 15 && hx <= 17 && hy >= 15 && hy <= 17);
  on('D_OUROBOROS', Math.abs(hx - tx) + Math.abs(hy - ty) === 1);
  const w = xmax - xmin + 1, hh = ymax - ymin + 1;
  on('G_WIDE', w >= 28); on('G_TALL', hh >= 28); on('G_GIANT', w >= 28 && hh >= 28);
  on('G_FOUR_WALLS', xmin === 0 && xmax === 31 && ymin === 0 && ymax === 31);
  on('G_COMPACT', sc >= 27 && xmax - xmin < 12 && ymax - ymin < 12); on('G_STRAIGHT', sc >= 1 && (xmax === xmin || ymax === ymin));
  on('W_OBS_50', nobs === 50); on('W_OBS_100', nobs === 100); on('W_FEW_OBS', nobs <= 55); on('W_MANY_OBS', nobs >= 95);
  ['UP','RIGHT','DOWN','LEFT'].forEach((n, k) => on('W_START_' + n, heading === k));
  on('W_LUCKY_START', f0d <= 2); on('W_FAR_START', f0d >= 25);
  on('H_GENESIS', h === 1); on('H_FOUNDER', h <= 10); on('H_EARLY_100', h <= 100); on('H_EARLY_1000', h <= 1000);
  on('H_ROUND_10', h % 10 === 0); on('H_ROUND_100', h % 100 === 0); on('H_ROUND_1000', h % 1000 === 0);
  on('H_POW2', pow2(h)); on('H_REPDIGIT', rep(h)); on('H_PALINDROME', pal(h)); on('H_SEQ_ASC', asc(h)); on('H_SEQ_DESC', desc(h));
  on('H_FIBONACCI', fibSet.has(h)); on('H_SQUARE', isSq(h)); on('H_CUBE', isCube(h)); on('H_MEME', MEMES.has(h));
  on('R_SCORE_EQ_HEIGHT', sc === h); on('R_SCORE_EQ_H_SUFFIX', h >= 100 && sc === h % 100);
  on('R_DIGITSUM', sc > 0 && sc === ds(h).reduce((a, b) => a + b, 0)); on('R_COMPLEMENT', sc + h % 100 === 100);
  on('R_STEPS_SUFFIX', st % (10 ** String(h).length) === h);
  const tg = big(unhex(inp.target)); let wh = big(unhex(inp.winningShareHash)); if (wh === 0n) wh = 1n;
  for (const n of [10, 14, 18, 24]) on('P_LUCK_' + n, (tg >> BigInt(n - 1)) >= wh);
  const lz = lzb(unhex(inp.winningShareHash));
  for (const n of [32, 40, 48, 56, 64]) on('P_LZ_' + n, lz >= n);
  on('P_SOLO', inp.shareCount === 1); on('P_CROWDED', inp.shareCount >= 64); on('P_LATE', inp.late);
  on('P_DEBUT', inp.totalWinsBefore === 0);
  const hb = enc(inp.handle);
  on('P_BACK_TO_BACK', h > 1 && hex(keccak256(hb)) === hex(unhex(inp.prevAiId)));
  on('P_SHORT_NAME', hb.length >= 1 && hb.length <= 3); on('P_NUMERIC_NAME', hb.length >= 1 && hb.every((b) => b >= 48 && b <= 57));
  on('P_PALINDROME_NAME', hb.length >= 2 && [...hb].every((b, i) => b === hb[hb.length-1-i]));
  const bh = unhex(inp.blockHash), gh = unhex(inp.gameHash);
  on('V_BLOCK_0X00', bh[0] === 0); on('V_BLOCK_0X0000', bh[0] === 0 && bh[1] === 0); on('V_BLOCK_TAIL_00', bh[31] === 0);
  on('V_BLOCK_TAIL_8888', bh[30] === 0x88 && bh[31] === 0x88); on('V_GAME_0X00', gh[0] === 0);
  const nAct = st + (o !== 4 ? 1 : 0), k8 = Math.min(8, nAct);
  const f8 = []; for (let k = 0; k < k8; k++) f8.push((ah[k >> 2] >> (6 - 2 * (k & 3))) & 3);
  on('M_STRAIGHT8', f8.length === 8 && f8.every((a) => a === f8[0]));
  const cw = f8.length >= 4 && [0,1,2].every((k) => ((f8[k+1] - f8[k]) % 4 + 4) % 4 === 1);
  const ccw = f8.length >= 4 && [0,1,2].every((k) => ((f8[k] - f8[k+1]) % 4 + 4) % 4 === 1);
  on('M_SPIRAL4', cw || ccw);
  on('M_ZIGZAG6', f8.length >= 6 && new Set(f8.slice(0, 6)).size === 2 && [0,1,2,3,4].every((k) => f8[k] !== f8[k+1]));
  const ld = st2.longestDry;
  on('X_DROUGHT_100', ld >= 100); on('X_DROUGHT_200', ld >= 200); on('X_ORBIT_1000', ld >= 1000); on('X_ORBIT_5000', ld >= 5000);
  on('X_NEVER_HUNGRY', ld <= 40 && sc >= 40); on('X_LONG_RUN_25', st2.longestStraight >= 25); on('X_LONG_RUN_30', st2.longestStraight >= 30);
  on('X_FEW_TURNS', st >= 200 && st2.turns * 10 <= 3 * st); on('X_MANY_TURNS', st >= 200 && st2.turns * 2 >= st);
  const has = st2.firstFoodStep !== 0xFFFFFFFF;
  on('X_FAST_FIRST_FOOD', has && st2.firstFoodStep <= 3); on('X_FAST_100', st2.foodsIn100 >= 8); on('X_SLOW_START', has && st2.firstFoodStep >= 30);
  let bits = 0n; for (const n of NAMES) if (T[n]) bits |= 1n << BigInt(BIT[n]);
  return bits;
}
