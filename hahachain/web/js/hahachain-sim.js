/**
 * HahaChain explorer: SIMULATED source. Clearly marked on the page ("模拟数据 / Simulated").
 *
 * Contracts are not deployed (spec v1.1, M2/M3 pending). This module produces a deterministic,
 * time-driven chain that follows the v1.1 rules so the page can be built and reviewed:
 *  - Games are REAL HahaAgent v6 games (int8 model, step-by-step semantics, spec §3.1):
 *    block #1 is the real genesis game for seed keccak256("haha.meme"); later blocks replay
 *    measured test-v2 games #0–#999 (hahachain-sim/games.json, mean 42.133 = literal1000.json).
 *    On-chain the seed of block k is keccak(DOMAIN_SEED, gameHash_{k-1}, k); the simulation
 *    substitutes a measured game, so its seed is the test-v2 seed (shown as such).
 *  - Windows: WINDOW_BLOCKS = 1333 BSC blocks at 0.45 s; TARGET_SHARES 64; MAX 256 counted;
 *    retarget T' = clamp(T·64/count, T/4, 4T) within [2^32, 2^255]; empty window -> extend by
 *    1333 blocks and relax 4× (spec §6.3/§6.4). Winner = min h·(1+recentWins) (PENALTY_N 32, §8.2).
 *  - Hashrate is a made-up profile (growth, a 3.5 h outage, a 5× spike) to exercise both
 *    retarget directions and window extension, like tools/retarget_sim.py.
 *  - Vault: one-way swap (balance first, mint the gap), 44 HAHA draws, MIN_VAULT_FOR_DRAW 10,
 *    resolveHeight = tip + 2, uniform pick of the j-th live slot (spec §10). Every number the page
 *    shows is derived from the simulated event log, so the I1/I2 checks are real recomputations.
 *  - Hashes (blockHash, gameHash, share hashes, tx hashes, addresses) are simulated placeholders.
 *  - Gas per tx uses the §12.2 estimates (submitShare 40–80k, finalize 450–650k, ...).
 */
import * as E from "./hahaagent-engine.js?v=3";
import { TAG_BY_NAME, traitPoints, capBitmap, KEPT_MASK } from "./hahachain-tags.js?v=1";

const C = {
  WINDOW_BLOCKS: 1333,
  TARGET_SHARES: 64,
  MAX_SHARE_SUBMISSIONS: 256,
  PENALTY_N: 32,
  DRAW_PRICE: 44,
  MIN_VAULT_FOR_DRAW: 10,
  MAX_DRAW_BATCH: 20,
  MAX_DRAWS_PER_HEIGHT: 100,
  BSC_BLOCK_SEC: 0.45,
  INITIAL_TARGET_LOG2: 232,
  MIN_TARGET_LOG2: 32,
  MAX_TARGET_LOG2: 255,
  GENESIS_SEED: "0x98bd5f74b3de60112d763c48396460a0d4315f4042e28f16b999d79a34f40295",
};
const W = C.WINDOW_BLOCKS;
const GENESIS_MS = Date.UTC(2026, 11, 2, 16, 0, 0); // simulated genesis: 2026-12-03 00:00 (UTC+8)
const GENESIS_BSC = 137200000; // simulated BSC block at genesis
const BLOCK_MS = 450;
const SIM_BASE = "/hahachain-sim/";
const TEST_TAG = "haha-greedy-dog-test-v2";
const VAULT_ADDR = "0x7a017a017a017a017a017a017a017a017a017a01";

// ---------- deterministic helpers ----------
function rng(...keys) {
  let h = 2166136261 >>> 0;
  const s = keys.join("|");
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619) >>> 0; }
  let a = h;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
function gauss(r) { let u = 0, v = 0; while (u === 0) u = r(); while (v === 0) v = r(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v); }
function poisson(lam, r) {
  if (lam <= 0) return 0;
  if (lam > 40) return Math.max(0, Math.round(lam + Math.sqrt(lam) * gauss(r)));
  const L = Math.exp(-lam); let k = 0, p = 1;
  do { k++; p *= r(); } while (p > L);
  return k - 1;
}
function hex(bytes) { return E.bytesToHex(bytes); }
function kHex(...parts) { return hex(E.keccak256(E.concatBytes(...parts.map((p) => (typeof p === "string" ? (p.startsWith("0x") ? E.hexToBytes(p) : E.utf8(p)) : typeof p === "number" || typeof p === "bigint" ? E.u256Bytes(BigInt(p)) : p))))); }
function randHex(r, nBytes) { let s = "0x"; for (let i = 0; i < nBytes; i++) s += Math.floor(r() * 256).toString(16).padStart(2, "0"); return s; }
/** 256-bit hash whose value is ≈ 2^l (l = log2). */
function hashFromLog2(l, r) {
  const e = Math.min(255, Math.max(0, Math.floor(l)));
  let bits = "0".repeat(255 - e) + "1";
  let m = Math.pow(2, l - e) - 1;
  while (bits.length < 256) {
    if (bits.length < 255 - e + 1 + 40) { m *= 2; const b = m >= 1 ? 1 : 0; if (b) m -= 1; bits += b; } else bits += r() < 0.5 ? "0" : "1";
  }
  let s = "0x";
  for (let i = 0; i < 256; i += 4) s += parseInt(bits.slice(i, i + 4), 2).toString(16);
  return s;
}
const hoursAt = (bsc) => ((bsc - GENESIS_BSC) * BLOCK_MS) / 3600000;
export const bscAtMs = (ms) => GENESIS_BSC + Math.floor((ms - GENESIS_MS) / BLOCK_MS);
export const msAtBsc = (b) => GENESIS_MS + (b - GENESIS_BSC) * BLOCK_MS;

// Made-up network hashrate (H/s): growth from ~1.5 MH/s, an outage (h 31–34.5) and a 5× spike (h 44–46.5).
function hashrate(hr) {
  const grow = 1.5e6 * (1 + 70 / (1 + Math.exp(-(hr - 22) / 5)));
  let f = 1 + 0.18 * Math.sin(hr / 2.7) + 0.08 * Math.sin(hr * 1.9);
  if (hr >= 31 && hr < 34.5) f *= 0.002;
  if (hr >= 44 && hr < 46.5) f *= 5;
  return grow * f;
}

const HANDLES = ["snakefan", "neo", "dogwhale", "gpu88", "lambo", "kaito", "moonboy", "bnbking", "hodler", "satoshi9", "pixeldog",
  "degenape", "whalewatch", "kiki", "tommy", "abba", "minerone", "zenmaster", "lucky7", "alphacat", "bobby", "sora", "mintbot",
  "rexdog", "yolofarm", "nova", "memelord", "orbit", "haha2", "520", "chainsnek", "gridrunner", "bytebard", "noodle", "tensor", "kopi"];
const DRAWERS = Array.from({ length: 24 }, (_, i) => "0x" + kHexSync("drawer" + i).slice(26));
function kHexSync(s) { return hex(E.keccak256(E.utf8(s))); }
const MINERS = HANDLES.map((h, i) => ({ handle: h, aiId: kHexSync(h), address: "0x" + kHexSync("addr:" + h).slice(26), w: 1 / Math.pow(i + 1.5, 1.05) }));
const MINER_BY_ID = new Map(MINERS.map((m) => [m.aiId, m]));
function pickMiner(r, hr) {
  const spike = hr >= 44 && hr < 46.5;
  let tot = 0;
  for (const m of MINERS) tot += m.handle === "gpu88" && spike ? 8 : m.w;
  let x = r() * tot;
  for (const m of MINERS) { x -= m.handle === "gpu88" && spike ? 8 : m.w; if (x <= 0) return m; }
  return MINERS[0];
}
function gasPrice(r) { const x = r(); return x < 0.8 ? 0.05 : x < 0.9 ? 0.1 : x < 0.95 ? 0.2 : x < 0.98 ? 0.5 : 1; }

// ---------- tag helpers (spec §9.2) ----------
const MEME = new Set([69, 420, 520, 666, 888, 1024, 1314, 1337, 2048, 4096, 8888, 9999]);
const isPal = (n) => { const s = String(n); return n >= 10 && s === [...s].reverse().join(""); };
const isRep = (n) => { const s = String(n); return n >= 11 && new Set(s).size === 1; };
const isPow2 = (n) => n > 0 && (n & (n - 1)) === 0;
const seq = (n, d) => { const s = String(n); if (s.length < 3) return false; for (let i = 1; i < s.length; i++) if (+s[i] - +s[i - 1] !== d) return false; return true; };
const FIB = new Set((() => { const a = [1, 2]; while (a[a.length - 1] < 1e7) a.push(a[a.length - 1] + a[a.length - 2]); return a; })());
const isSq = (n) => Number.isInteger(Math.sqrt(n));
const isCube = (n) => { const c = Math.round(Math.cbrt(n)); return c * c * c === n; };
const digitSum = (n) => [...String(n)].reduce((a, b) => a + +b, 0);
const bit = (name) => 1n << BigInt(TAG_BY_NAME[name][0]);

// ---------- source ----------
export function createSimSource() {
  let games = null; // rows
  let genesis = null;
  let actions = null;
  const listeners = new Set();
  // chain state (generator runs ahead of "now"; the view only shows what is <= now)
  const blocks = []; // index h-1
  const wins = []; // aiIds of winners, in order
  const totalWins = new Map();
  let bestScore = -1, bestSteps = -1, seen = 0n;
  let perm = [];
  // vault generator state
  const V = { slots: [], live: 0, reserved: 0, sum: 0, bal: 0, supply: 0, Sall: 0, D: 0, Don: 0, tickets: [], nextTicket: 1, nextSettle: 0, perHeight: new Map(), owner: new Map(), held: new Map() };
  const vEvents = []; // {bsc, kind, ...payload, post:{...}}
  const vTxs = []; // tx squares for vault actions and finalize
  const swapPlan = new Map(); // window height -> [{id, owner}]
  let timer = null;
  let lastTip = -1;

  function gameFor(k) {
    if (k === 1) return genesis;
    const idx = k - 2;
    const cyc = Math.floor(idx / games.length);
    if (!perm[cyc]) {
      const r = rng("perm", cyc);
      const p = games.map((_, i) => i);
      for (let i = p.length - 1; i > 0; i--) { const j = Math.floor(r() * (i + 1)); [p[i], p[j]] = [p[j], p[i]]; }
      perm[cyc] = p;
    }
    return games[perm[cyc][idx % games.length]];
  }
  function seedOfRow(row) {
    if (row === genesis) return E.hexToBytes(C.GENESIS_SEED);
    return E.keccak256(E.concatBytes(E.utf8(TEST_TAG), E.u256Bytes(BigInt(row[0]))));
  }
  function bodyOf(row) { const b = []; for (let i = 0; i < row[7].length; i += 3) b.push(parseInt(row[7].slice(i, i + 3), 16)); return b; }

  function recentWins(aiId) {
    let n = 0;
    for (let i = Math.max(0, wins.length - C.PENALTY_N); i < wins.length; i++) if (wins[i] === aiId) n++;
    return n;
  }

  // ----- build one window + its block (generator) -----
  function buildNext() {
    const k = blocks.length + 1;
    const prev = blocks[k - 2] || null;
    const start = prev ? prev.sealedAt : GENESIS_BSC;
    const T0 = prev ? prev.nextTargetLog2 : C.INITIAL_TARGET_LOG2;
    const r = rng("win", k);
    let end = start + W, ext = 0, T = T0, n = 0, segStart = start;
    for (;;) {
      segStart = end - W;
      const lam = (hashrate(hoursAt(segStart + W / 2)) * W * C.BSC_BLOCK_SEC) / Math.pow(2, 256 - T);
      n = poisson(lam, r);
      if (n > 0 || ext > 40) break;
      ext++; end += W; T = Math.min(T + 2, C.MAX_TARGET_LOG2);
    }
    if (n === 0) n = 1;
    // shares
    const arrivals = [];
    for (let i = 0; i < n; i++) arrivals.push(segStart + Math.floor(r() * W));
    arrivals.sort((a, b) => a - b);
    const shares = [];
    let best = null, counted = 0;
    for (let i = 0; i < n; i++) {
      const m = pickMiner(r, hoursAt(arrivals[i]));
      const hashLog2 = T + Math.log2(Math.max(1e-12, r()));
      const pen = recentWins(m.aiId);
      const effLog2 = hashLog2 + Math.log2(1 + pen);
      const improves = !best || effLog2 < best.effLog2;
      if (counted >= C.MAX_SHARE_SUBMISSIONS && !improves) continue; // would revert ShareWindowFull
      if (counted < C.MAX_SHARE_SUBMISSIONS) counted++;
      const first = shares.length === 0;
      const s = {
        hash: randHex(r, 32), type: "share", from: m.address, handle: m.handle, aiId: m.aiId, bscBlock: arrivals[i],
        gasUsed: Math.round((first ? 76000 : improves ? 61000 : 51000) + r() * 4000), gasPriceGwei: gasPrice(r),
        status: "confirmed", height: k, hashLog2, effLog2, penalty: pen, qualityBits: T - hashLog2, isBest: false, wasBest: improves, shareIndex: shares.length,
      };
      shares.push(s);
      if (improves) best = s;
    }
    best.isBest = true;
    const winner = MINER_BY_ID.get(best.aiId);
    const delay = 60 + Math.floor(r() * 140); // proof + finalize latency, BSC blocks
    const sealedAt = end + delay;
    const nextTargetLog2 = Math.min(C.MAX_TARGET_LOG2, Math.max(C.MIN_TARGET_LOG2, T + Math.max(-2, Math.min(2, Math.log2(C.TARGET_SHARES / counted)))));
    // game + hashes
    const row = gameFor(k);
    const seed = seedOfRow(row);
    const score = row[1], steps = row[2], outcome = row[3], fatal = row[4];
    const prevBlockHash = prev ? prev.blockHash : "0x" + "0".repeat(64);
    const gameHash = kHex("HAHA_CHAIN_GAME_V1/sim", k, seed, score, steps, outcome, fatal);
    const winningShareHash = hashFromLog2(best.hashLog2, r);
    const blockHash = kHex("HAHA_CHAIN_BLOCK_V1/sim", k, prevBlockHash, gameHash, best.aiId, winningShareHash, start, end, counted);
    const drawEntropy = kHex("HAHA_CHAIN_DRAW_V1", k, prevBlockHash, winningShareHash);
    // tags. The precomputed game bitmap still uses the old 120-tag rules.
    // Drop removed bits, recompute the tightened score shapes, and keep
    // death-position tags off a clear. Then the same strongest-only rules
    // and the 11-tag cap as the contract.
    let tags = BigInt(row[6]) & KEPT_MASK;
    tags &= ~((1n << 9n) | (1n << 10n));
    const scoreText = String(score);
    const repScore = score >= 111 && new Set(scoreText).size === 1;
    const palScore = score >= 100 && scoreText === [...scoreText].reverse().join("") && !repScore;
    const H = (name, cond) => { if (cond) tags |= bit(name); };
    H("S_REPDIGIT", repScore);
    H("S_PALINDROME", palScore);
    if (outcome === 4) tags &= ~((1n << 41n) | (1n << 42n) | (1n << 44n) | (1n << 45n));
    else if ((tags & (1n << 42n)) !== 0n) tags &= ~(1n << 44n);
    H("H_GENESIS", k === 1);
    H("H_FOUNDER", k >= 2 && k <= 10);
    const luck = T - best.hashLog2;
    if (luck >= 24) H("P_LUCK_24", true);
    else if (luck >= 18) H("P_LUCK_18", true);
    else if (luck >= 14) H("P_LUCK_14", true);
    const lz = 255 - Math.floor(best.hashLog2);
    if (lz >= 64) H("P_LZ_64", true);
    else if (lz >= 56) H("P_LZ_56", true);
    else if (lz >= 48) H("P_LZ_48", true);
    else if (lz >= 40) H("P_LZ_40", true);
    else if (lz >= 32) H("P_LZ_32", true);
    H("P_SOLO", counted === 1); H("P_CROWDED", counted >= 64); H("P_LATE", ext > 0);
    H("P_DEBUT", !totalWins.get(best.aiId)); H("P_BACK_TO_BACK", prev && prev.aiId === best.aiId);
    H("P_SHORT_NAME", winner.handle.length <= 3); H("P_NUMERIC_NAME", /^\d+$/.test(winner.handle));
    H("P_PALINDROME_NAME", winner.handle.length >= 2 && winner.handle === [...winner.handle].reverse().join(""));
    if (blockHash.startsWith("0x0000")) H("V_BLOCK_0X0000", true);
    else if (blockHash.startsWith("0x00")) H("V_BLOCK_0X00", true);
    if (blockHash.endsWith("8888")) H("V_BLOCK_TAIL_8888", true);
    else if (blockHash.endsWith("00")) H("V_BLOCK_TAIL_00", true);
    H("V_GAME_0X00", gameHash.startsWith("0x00"));
    H("S_RECORD", score > Math.max(0, bestScore)); H("S_RECORD_TIE", bestScore > 0 && score === bestScore); H("T_RECORD_STEPS", steps > bestSteps);
    tags = capBitmap(tags);
    bestScore = Math.max(bestScore, score); bestSteps = Math.max(bestSteps, steps);
    const firstTags = tags & ~seen; seen |= tags;
    const blk = {
      height: k, blockHash, prevBlockHash, gameHash, seed: hex(seed), stateRoot: kHex("stateRoot/sim", gameHash), actionsHash: kHex("actions/sim", gameHash),
      winningShareHash, miner: winner.address, handle: winner.handle, aiId: winner.aiId, windowStart: start, windowEnd: end, segStart,
      sealedAt, shareCount: counted, extensions: ext, targetLog2: T, startTargetLog2: T0, nextTargetLog2, workLog2: 256 - best.hashLog2,
      hashLog2: best.hashLog2, effLog2: best.effLog2, penalty: best.penalty, score, length: 3 + score, steps, outcome, fatal, finalFood: row[5] < 0 ? 0xffff : row[5],
      body: bodyOf(row), tags, firstTags, traitPoints: traitPoints(tags), mode: 1, drawEntropy, ref: row === genesis ? "genesis" : "test-v2 #" + row[0],
      gameRow: row, shares, finalizeTx: null, hashrateEst: (counted * Math.pow(2, 256 - T)) / (W * C.BSC_BLOCK_SEC),
    };
    blk.finalizeTx = { hash: kHex("tx/finalize", k).slice(0, 66), type: "finalize", from: MINERS[(k * 7) % MINERS.length].address, handle: null, bscBlock: sealedAt,
      gasUsed: Math.round(450000 + r() * 200000), gasPriceGwei: gasPrice(r), status: "confirmed", height: k };
    blocks.push(blk);
    wins.push(best.aiId);
    totalWins.set(best.aiId, (totalWins.get(best.aiId) || 0) + 1);
    V.owner.set(k, winner.address);
    vaultAfterSeal(blk, r);
    // prune old share lists
    if (k > 400) blocks[k - 401].shares = null;
    return blk;
  }

  // ----- vault generator (spec §10) -----
  function post() { return { liveCount: V.live, reservedCount: V.reserved, liveScoreSum: V.sum, tokenBalance: V.bal, totalSupply: V.supply, Sall: V.Sall, D: V.D, Don: V.Don }; }
  function pushTx(tx) { vTxs.push(tx); }
  function doSwap(owner, ids, bsc, r) {
    ids = ids.filter((id) => V.owner.get(id) === owner).sort((a, b) => a - b);
    if (!ids.length) return;
    const payout = ids.reduce((a, id) => a + blocks[id - 1].score, 0);
    const fromBalance = Math.min(V.bal, payout), minted = payout - fromBalance;
    V.bal -= fromBalance; V.supply += minted; V.Sall += payout;
    for (const id of ids) { V.slots.push({ id, live: true }); V.live++; V.sum += blocks[id - 1].score; V.owner.set(id, VAULT_ADDR); }
    const tx = { hash: randHex(r, 32), type: "swap", from: owner, bscBlock: bsc, gasUsed: Math.round(60000 + ids.length * (120000 + r() * 80000)), gasPriceGwei: gasPrice(r), status: "confirmed", ids, score: payout, n: ids.length };
    pushTx(tx);
    vEvents.push({ bsc, kind: "BatchSwapped", owner, ids, payout, fromBalance, minted, tx: tx.hash, post: post() });
  }
  function doDraw(owner, n, bsc, tip, r) {
    const available = V.live - V.reserved;
    if (available < n + C.MIN_VAULT_FOR_DRAW) return false;
    const rh = tip + 2;
    if ((V.perHeight.get(rh) || 0) + n > C.MAX_DRAWS_PER_HEIGHT) return false;
    if (V.supply - V.bal < C.DRAW_PRICE * n) return false; // drawers need circulating HAHA
    V.perHeight.set(rh, (V.perHeight.get(rh) || 0) + n);
    V.bal += C.DRAW_PRICE * n; V.D += n; V.reserved += n;
    const t = { ticketId: V.nextTicket++, owner, n, resolveHeight: rh, availableAtCommit: available, settled: 0, commitBsc: bsc, prizes: [] };
    V.tickets.push(t);
    const tx = { hash: randHex(r, 32), type: "draw", from: owner, bscBlock: bsc, gasUsed: Math.round(150000 + n * 30000), gasPriceGwei: gasPrice(r), status: "confirmed", n, ticketId: t.ticketId, resolveHeight: rh };
    pushTx(tx);
    vEvents.push({ bsc, kind: "DrawCommitted", ticketId: t.ticketId, owner, n, resolveHeight: rh, availableAtCommit: available, paid: C.DRAW_PRICE * n, tx: tx.hash, post: post() });
    return true;
  }
  function doSettle(tip, bsc, r) {
    let draws = 0;
    const awarded = [];
    while (V.nextSettle < V.tickets.length) {
      const t = V.tickets[V.nextSettle];
      if (t.resolveHeight > tip) break;
      const e = blocks[t.resolveHeight - 1].drawEntropy;
      for (let d = 0; d < t.n; d++) {
        const remaining = t.availableAtCommit - d;
        const j = Math.floor(rng("pick", e, t.ticketId, d)() * remaining);
        let c = -1, slot = null;
        for (const s of V.slots) { if (s.live) { c++; if (c === j) { slot = s; break; } } }
        slot.live = false; V.live--; V.reserved--; V.sum -= blocks[slot.id - 1].score;
        V.owner.set(slot.id, t.owner);
        t.prizes.push(slot.id);
        awarded.push({ ticketId: t.ticketId, drawIndex: d, id: slot.id, to: t.owner });
        vEvents.push({ bsc, kind: "PrizeAwarded", ticketId: t.ticketId, drawIndex: d, id: slot.id, to: t.owner, post: post() });
        draws++;
      }
      t.settled = t.n; t.settleBsc = bsc;
      vEvents.push({ bsc, kind: "DrawSettled", ticketId: t.ticketId, entropy: e, post: post() });
      V.nextSettle++;
    }
    if (draws) pushTx({ hash: randHex(r, 32), type: "settle", from: DRAWERS[0], bscBlock: bsc, gasUsed: Math.round(40000 + draws * (100000 + r() * 150000)), gasPriceGwei: gasPrice(r), status: "confirmed", n: draws });
    return awarded;
  }
  function swapProb(score) { return score < 20 ? 0.65 : score < 35 ? 0.5 : score < 50 ? 0.35 : score < 70 ? 0.2 : score < 90 ? 0.1 : 0.04; }
  function plan(h, owner, id) { if (!swapPlan.has(h)) swapPlan.set(h, []); swapPlan.get(h).push({ owner, id }); }
  function vaultAfterSeal(blk, r0) {
    const k = blk.height, S = blk.sealedAt;
    const r = rng("vault", k);
    // the new HAT: does its miner swap it, and when (window k+1 .. k+4)?
    if (r() < swapProb(blk.score)) plan(k + 1 + Math.floor(r() * 4), blk.miner, k);
    const acts = [];
    acts.push({ bsc: S + 2 + Math.floor(r() * 25), kind: "settle" });
    for (const p of swapPlan.get(k + 1) || []) acts.push({ bsc: S + 20 + Math.floor(r() * (W - 60)), kind: "swap", owner: p.owner, ids: [p.id] });
    swapPlan.delete(k + 1);
    const hr = hoursAt(S);
    const lam = 0.06 + 0.1 / (1 + Math.exp(-(hr - 18) / 6)) + 0.03 * Math.sin(hr / 3.3);
    const nd = poisson(Math.max(0.1, lam), r);
    const sizes = [1, 1, 1, 1, 1, 1, 2, 2, 3, 5, 10];
    for (let i = 0; i < nd; i++) acts.push({ bsc: S + 30 + Math.floor(r() * (W - 80)), kind: "draw", owner: DRAWERS[Math.floor(r() * DRAWERS.length)], n: sizes[Math.floor(r() * sizes.length)] });
    if (k === 77) acts.push({ bsc: S + 500, kind: "donate", amount: 5 });
    acts.sort((a, b) => a.bsc - b.bsc);
    // merge swaps by owner in the same window into one batch
    const merged = [];
    for (const a of acts) {
      const m = a.kind === "swap" && merged.find((x) => x.kind === "swap" && x.owner === a.owner);
      if (m) m.ids.push(...a.ids); else merged.push(a);
    }
    for (const a of merged) {
      if (a.kind === "settle") {
        const awarded = doSettle(k, a.bsc, r);
        for (const w of awarded) { // drawer may swap the prize back (the "loop" L calls a game mechanic)
          const sc = blocks[w.id - 1].score;
          if (r() < (sc > C.DRAW_PRICE ? 0.55 : 0.12)) plan(k + 1 + Math.floor(r() * 3), w.to, w.id);
        }
      } else if (a.kind === "swap") doSwap(a.owner, a.ids, a.bsc, r);
      else if (a.kind === "draw") doDraw(a.owner, Math.min(a.n, C.MAX_DRAW_BATCH), a.bsc, k, r);
      else if (a.kind === "donate") {
        if (V.supply - V.bal >= a.amount) {
          V.bal += a.amount; V.Don += a.amount;
          const tx = { hash: randHex(r, 32), type: "donate", from: DRAWERS[5], bscBlock: a.bsc, gasUsed: 34000, gasPriceGwei: 0.05, status: "confirmed", score: a.amount };
          pushTx(tx);
          vEvents.push({ bsc: a.bsc, kind: "Donation", from: DRAWERS[5], amount: a.amount, tx: tx.hash, post: post() });
        }
      }
    }
  }

  function ensure(nowBsc) {
    // build until the window containing "now" and the next one exist
    while (!blocks.length || blocks[blocks.length - 1].sealedAt <= nowBsc || blocks.length < tipAt(nowBsc) + 2) buildNext();
  }
  function tipAt(nowBsc) {
    let lo = 0, hi = blocks.length; // number of blocks with sealedAt <= now
    while (lo < hi) { const mid = (lo + hi) >> 1; if (blocks[mid].sealedAt <= nowBsc) lo = mid + 1; else hi = mid; }
    return lo;
  }
  function nowBsc() { return bscAtMs(Date.now()); }

  function vaultView(now, tip) {
    // replay vault events up to now (the page recomputes I1/I2 from the same events)
    let i = 0;
    const live = new Map(); // id -> true
    const tickets = new Map();
    let last = { liveCount: 0, reservedCount: 0, liveScoreSum: 0, tokenBalance: 0, totalSupply: 0, Sall: 0, D: 0, Don: 0 };
    for (; i < vEvents.length && vEvents[i].bsc <= now; i++) {
      const ev = vEvents[i];
      last = ev.post;
      if (ev.kind === "BatchSwapped") for (const id of ev.ids) live.set(id, true);
      else if (ev.kind === "PrizeAwarded") { live.delete(ev.id); const t = tickets.get(ev.ticketId); if (t) t.settled++; }
      else if (ev.kind === "DrawCommitted") tickets.set(ev.ticketId, { ticketId: ev.ticketId, owner: ev.owner, n: ev.n, resolveHeight: ev.resolveHeight, availableAtCommit: ev.availableAtCommit, settled: 0, commitBsc: ev.bsc });
      else if (ev.kind === "DrawSettled") tickets.delete(ev.ticketId);
    }
    const ids = [...live.keys()];
    const open = [...tickets.values()];
    return {
      ...last,
      available: last.liveCount - last.reservedCount,
      ids,
      tickets: open,
      eventCount: i,
      tip,
    };
  }

  function ownerAt(id, now) {
    // owner of HAT id at BSC block "now" (replay of vault events)
    const b = blocks[id - 1];
    let o = b.miner;
    for (const ev of vEvents) {
      if (ev.bsc > now) break;
      if (ev.kind === "BatchSwapped" && ev.ids.includes(id)) o = VAULT_ADDR;
      else if (ev.kind === "PrizeAwarded" && ev.id === id) o = ev.to;
    }
    return o;
  }

  function publicBlock(b, now, vaultIds) {
    if (!b) return null;
    const { gameRow, shares, ...rest } = b;
    return { ...rest, sealedMs: msAtBsc(b.sealedAt), vaulted: vaultIds ? vaultIds.has(b.height) : false, proven: true };
  }

  function windowState(h, now) {
    const b = blocks[h - 1];
    const vis = (b.shares || []).filter((s) => s.bscBlock <= now);
    // extensions visible so far
    let ext = 0, end = b.windowStart + W, T = b.startTargetLog2;
    while (ext < b.extensions && now >= end) { ext++; end += W; T = Math.min(T + 2, C.MAX_TARGET_LOG2); }
    let best = null;
    for (const s of vis) if (!best || s.effLog2 < best.effLog2) best = s;
    const phase = now < end ? "mining" : "proving";
    const counted = Math.min(vis.length, C.MAX_SHARE_SUBMISSIONS);
    const prev = blocks[h - 2];
    return {
      height: h, prevBlockHash: b.prevBlockHash, seed: b.seed, start: b.windowStart, end, origEnd: b.windowStart + W, extensions: ext,
      shareTargetLog2: T, prevTargetLog2: prev ? prev.targetLog2 : null, shareCount: counted, phase,
      elapsed: Math.max(0, now - (end - W)), remaining: Math.max(0, end - now),
      best: best ? { handle: best.handle, aiId: best.aiId, miner: best.from, hashLog2: best.hashLog2, effLog2: best.effLog2, penalty: best.penalty, qualityBits: T - best.hashLog2 } : null,
      hashrateEst: vis.length ? (vis.length * Math.pow(2, 256 - T)) / (Math.max(1, now - (end - W)) * C.BSC_BLOCK_SEC) : 0,
      preview: { score: b.score, steps: b.steps, outcome: b.outcome, ref: b.ref, body: b.body, seed: b.seed },
      sealedAt: phase === "proving" ? b.sealedAt : null,
    };
  }

  function txsInRange(a, z) { return vTxs.filter((t) => t.bscBlock >= a && t.bscBlock < z); }

  const src = {
    kind: "sim",
    label: "Simulated",
    constants: C,
    async init() {
      const [g, gen] = await Promise.all([
        fetch(SIM_BASE + "games.json?v=1").then((r) => r.json()),
        fetch(SIM_BASE + "genesis.json?v=1").then((r) => r.json()),
      ]);
      games = g.games;
      genesis = gen.row;
      genesis.actions = gen.actions;
      ensure(nowBsc());
      timer = setInterval(() => {
        const now = nowBsc();
        ensure(now);
        const tip = tipAt(now);
        const type = tip !== lastTip ? "sealed" : "tick";
        lastTip = tip;
        for (const fn of listeners) fn({ type, now, tip });
      }, 1000);
      lastTip = tipAt(nowBsc());
    },
    snapshot() {
      const now = nowBsc();
      ensure(now);
      const tip = tipAt(now);
      const vault = vaultView(now, tip);
      const vset = new Set(vault.ids);
      const recent = [];
      for (let h = tip; h >= 1 && recent.length < 16; h--) recent.push(publicBlock(blocks[h - 1], now, vset));
      const win = windowState(tip + 1, now);
      const nb = blocks[tip + 1];
      const pending = [];
      const cur = blocks[tip];
      for (const s of cur.shares || []) if (s.bscBlock > now && s.bscBlock <= now + 4) pending.push({ ...s, status: "pending" });
      for (const t of vTxs) if (t.bscBlock > now && t.bscBlock <= now + 4) pending.push({ ...t, status: "pending" });
      return {
        // The sim seals with a game immediately: there is no pending-proof
        // state, so provenCount == tip and the queue is always empty.
        simulated: true, bscBlock: now, nowMs: msAtBsc(now), tip, provenCount: tip, pendingProof: [],
        window: win,
        projected: [
          { height: tip + 1, kind: win.phase, preview: win.preview, tickets: vault.tickets.filter((t) => t.resolveHeight === tip + 1) },
          { height: tip + 2, kind: "queued", preview: nb ? { score: nb.score, steps: nb.steps, outcome: nb.outcome, ref: nb.ref, body: nb.body, seed: nb.seed } : null, tickets: vault.tickets.filter((t) => t.resolveHeight === tip + 2) },
        ],
        recent, pending, vault,
        winners: wins.slice(Math.max(0, tip - C.PENALTY_N), tip),
      };
    },
    getBlock(h) {
      const now = nowBsc();
      const tip = tipAt(now);
      if (h < 1 || h > tip) return null;
      const vault = vaultView(now, tip);
      const b = publicBlock(blocks[h - 1], now, new Set(vault.ids));
      b.owner = ownerAt(h, now);
      return b;
    },
    listBlocks(fromH, n) {
      const now = nowBsc();
      const tip = tipAt(now);
      const vset = new Set(vaultView(now, tip).ids);
      const out = [];
      for (let h = Math.min(fromH, tip); h >= 1 && out.length < n; h--) out.push(publicBlock(blocks[h - 1], now, vset));
      return out;
    },
    windowTxs(h) {
      const now = nowBsc();
      const b = blocks[h - 1];
      if (!b) return [];
      const prev = blocks[h - 2];
      const lim = Math.min(now + 1, b.sealedAt);
      const out = [];
      if (prev) out.push(prev.finalizeTx); // finalize of h-1 opens window h
      for (const s of b.shares || []) if (s.bscBlock < lim) out.push(s);
      for (const t of txsInRange(b.windowStart, lim)) out.push(t);
      out.sort((a, c) => a.bscBlock - c.bscBlock);
      return out;
    },
    vaultEvents() { const now = nowBsc(); return vEvents.filter((e) => e.bsc <= now); },
    chainSeries(n) {
      const tip = tipAt(nowBsc());
      const out = [];
      for (let h = Math.max(1, tip - n + 1); h <= tip; h++) {
        const b = blocks[h - 1], p = blocks[h - 2];
        out.push({ height: h, targetLog2: b.targetLog2, nextTargetLog2: b.nextTargetLog2, shareCount: b.shareCount, extensions: b.extensions,
          intervalBlocks: b.sealedAt - (p ? p.sealedAt : GENESIS_BSC), hashrate: b.hashrateEst, handle: b.handle, aiId: b.aiId });
      }
      return out;
    },
    async loadActions(h) {
      const b = blocks[h - 1];
      if (!b) throw new Error("no block");
      let packedB64;
      if (b.gameRow === genesis) packedB64 = genesis.actions;
      else {
        if (!actions) actions = (await fetch(SIM_BASE + "actions.json?v=1").then((r) => r.json())).actions;
        packedB64 = actions[b.gameRow[0]];
      }
      const bin = atob(packedB64);
      const packed = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) packed[i] = bin.charCodeAt(i);
      return { seed: seedOfRow(b.gameRow), packed, steps: b.steps, outcome: b.outcome };
    },
    subscribe(fn) { listeners.add(fn); return () => listeners.delete(fn); },
    _debug: { blocks, vEvents, V },
  };
  return src;
}
