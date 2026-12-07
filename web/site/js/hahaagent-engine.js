/**
 * HahaAgent in-browser engine (HahaAgentV6 model).
 *
 * Bit-for-bit port of hahachain-continued/rules.py and
 * hahachain-continued/infer_int.py. Same seed and the same int8 weights
 * produce the same observation, the same logits, the same final board,
 * and the same trajHash / resultHash. No floats in the forward pass.
 * No chain, no NFT: this engine only plays the game and hashes the
 * trajectory. The model contract only runs infer(); the page does the rest.
 *
 * Network: 153 → 96 → 56 → 4, 20,444 parameters, SH = 24.
 * Relative actions: 0 straight, 1 right, 2 back, 3 left.
 * World direction = (heading + relative) & 3.
 */

import { keccak256 } from "./hahaagent-keccak.js";

export { keccak256 };

export const MAP = 32;
export const CENTER = 16;
export const IN_DIM = 153;
export const PARAMS = 20444;
export const SH = 24;
export const HALF = 1 << (SH - 1);
export const PACE = 4;
export const MAX_STEPS = 12600;
export const FOOD_DIV = 31;

export const IN_WALL = -112;
export const IN_HEAD = -127;
export const IN_NEAR_TAIL = -48;
export const IN_FOOD = 127;

export const G_EMPTY = 0;
export const G_OBSTACLE = 1;
export const G_FOOD = 2;
export const G_BODY = 3;

export const DEATH_WALL = 1;
export const DEATH_OBSTACLE = 2;
export const DEATH_BODY = 3;
export const CLEARED = 4;

export const OUTCOME_NAME = {
  1: "wall",
  2: "obstacle",
  3: "body",
  4: "cleared",
};
export const OUTCOME_ZH = {
  1: "碰墙",
  2: "碰障碍",
  3: "碰自身",
  4: "通关胜利",
};
export const NAME_TO_OUTCOME = {
  wall: 1,
  obstacle: 2,
  body: 3,
  cleared: 4,
};

/** 0 up, 1 right, 2 down, 3 left. y grows downward. */
export const DIRS = [
  [0, -1],
  [1, 0],
  [0, 1],
  [-1, 0],
];

const TAG_DIR = utf8("dir");
const TAG_NOBS = utf8("nobs");
const TAG_FUR = utf8("fur");
const TAG_OBS = utf8("obstacle");
const TAG_FOOD = utf8("food");

export function utf8(s) {
  return new TextEncoder().encode(s);
}

export function concatBytes(...parts) {
  let n = 0;
  for (const p of parts) n += p.length;
  const out = new Uint8Array(n);
  let o = 0;
  for (const p of parts) {
    out.set(p, o);
    o += p.length;
  }
  return out;
}

export function hexToBytes(hex) {
  const h = hex.startsWith("0x") || hex.startsWith("0X") ? hex.slice(2) : hex;
  if (h.length % 2) throw new Error("odd hex");
  const out = new Uint8Array(h.length / 2);
  for (let i = 0; i < out.length; i++) out[i] = parseInt(h.slice(i * 2, i * 2 + 2), 16);
  return out;
}

export function bytesToHex(bytes, prefixed = true) {
  let s = "";
  for (let i = 0; i < bytes.length; i++) s += bytes[i].toString(16).padStart(2, "0");
  return prefixed ? "0x" + s : s;
}

export function bytesEqual(a, b) {
  if (!a || !b || a.length !== b.length) return false;
  for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return false;
  return true;
}

export function u256Bytes(n) {
  let x = BigInt(n);
  const out = new Uint8Array(32);
  for (let i = 31; i >= 0; i--) {
    out[i] = Number(x & 0xffn);
    x >>= 8n;
  }
  return out;
}

export function u32Bytes(n) {
  const x = n >>> 0;
  return Uint8Array.of((x >>> 24) & 255, (x >>> 16) & 255, (x >>> 8) & 255, x & 255);
}

export function u16Bytes(n) {
  const x = n & 0xffff;
  return Uint8Array.of((x >>> 8) & 255, x & 255);
}

export function zeroHash() {
  return new Uint8Array(32);
}

export function isZeroHash(bytes) {
  for (let i = 0; i < bytes.length; i++) if (bytes[i]) return false;
  return true;
}

function u256mod(digest, m) {
  let x = 0n;
  for (let i = 0; i < digest.length; i++) x = (x << 8n) | BigInt(digest[i]);
  return Number(x % BigInt(m));
}

function tagged(seed, tag, i = null) {
  if (i == null) return keccak256(concatBytes(seed, tag));
  return keccak256(concatBytes(seed, tag, u256Bytes(i)));
}

export function bodyCode(index, length) {
  if (index === length - 1) return 0;
  if (length <= 3 || index <= 1) return IN_HEAD;
  return IN_HEAD + Math.floor(((index - 1) * (IN_NEAR_TAIL - IN_HEAD)) / (length - 3));
}

function fromHeading(cx, cy, heading) {
  let ox = cx;
  let oy = cy;
  const n = heading & 3;
  for (let i = 0; i < n; i++) {
    const nox = -oy;
    oy = ox;
    ox = nox;
  }
  return [ox, oy];
}

function toHeading(ox, oy, heading) {
  let x = ox;
  let y = oy;
  const n = heading & 3;
  for (let i = 0; i < n; i++) {
    const nx = y;
    y = -x;
    x = nx;
  }
  return [x, y];
}

export function absoluteAction(heading, relative) {
  return (heading + relative) & 3;
}

export function idxOf(x, y) {
  return (y << 5) | x;
}

function inSpawn(cell) {
  const x = cell & 31;
  const y = cell >> 5;
  return x >= 15 && x <= 17 && y >= 15 && y <= 17;
}

export function facingOf(st) {
  const h = st.snake[0];
  const n = st.snake[1];
  const dx = (h & 31) - (n & 31);
  const dy = (h >> 5) - (n >> 5);
  if (dx === 1) return 1;
  if (dx === -1) return 3;
  if (dy === 1) return 2;
  return 0;
}

function spawnFood(seed, grid, k) {
  for (let t = 0; t < 8192; t++) {
    const digest = tagged(seed, TAG_FOOD, k);
    k += 1;
    const x = digest[0] % MAP;
    const y = digest[1] % MAP;
    const i = idxOf(x, y);
    if (grid[i] === G_EMPTY) return [i, k];
  }
  return [-1, k];
}

export function rebuildGrid(st) {
  const g = st.grid;
  const obst = st.obst;
  for (let i = 0; i < 1024; i++) g[i] = obst[i] ? G_OBSTACLE : G_EMPTY;
  if (st.food >= 0 && !obst[st.food]) g[st.food] = G_FOOD;
  for (let i = 0; i < st.snake.length; i++) g[st.snake[i]] = G_BODY;
}

export function newGame(seed) {
  if (seed.length !== 32) throw new Error("seed must be 32 bytes");
  const st = {
    seed,
    obst: new Uint8Array(1024),
    snake: [],
    grid: new Uint8Array(1024),
    food: -1,
    foodK: 0,
    score: 0,
    steps: 0,
    outcome: 0,
    fatal: 255,
    fur: u256mod(tagged(seed, TAG_FUR), 7),
    drySteps: 0,
    lastRel: 0,
  };
  const facing = u256mod(tagged(seed, TAG_DIR), 4);
  const od = DIRS[(facing + 2) & 3];
  for (let i = 0; i < 3; i++) {
    const x = CENTER + od[0] * i;
    const y = CENTER + od[1] * i;
    const cell = idxOf(x, y);
    st.snake.push(cell);
    st.grid[cell] = G_BODY;
  }
  const spawned = spawnFood(seed, st.grid, 0);
  st.food = spawned[0];
  st.foodK = spawned[1];
  if (st.food >= 0) st.grid[st.food] = G_FOOD;
  const n = 50 + u256mod(tagged(seed, TAG_NOBS), 51);
  let placed = 0;
  let i = 0;
  while (placed < n) {
    const digest = tagged(seed, TAG_OBS, i);
    i += 1;
    const x = digest[0] % MAP;
    const y = digest[1] % MAP;
    const cell = idxOf(x, y);
    if (inSpawn(cell) || cell === st.food || st.grid[cell] !== G_EMPTY) {
      if (i > 200000) throw new Error("obstacle placement did not converge");
      continue;
    }
    st.grid[cell] = G_OBSTACLE;
    st.obst[cell] = 1;
    placed += 1;
  }
  return st;
}

export function relativeAction(heading, world) {
  return (world - heading) & 3;
}

function floodCount(st, sx, sy, maxCells = 64) {
  if (sx < 0 || sy < 0 || sx >= MAP || sy >= MAP) return 0;
  const start = idxOf(sx, sy);
  const g = st.grid;
  const tail = st.snake[st.snake.length - 1];
  if (g[start] === G_OBSTACLE) return 0;
  if (g[start] === G_BODY && start !== tail) return 0;
  const seen = new Set([start]);
  let frontier = [start];
  while (frontier.length > 0 && seen.size < maxCells) {
    const nxt = [];
    for (const cell of frontier) {
      const x = cell & 31;
      const y = cell >> 5;
      for (const d of DIRS) {
        const nx = x + d[0];
        const ny = y + d[1];
        if (nx < 0 || ny < 0 || nx >= MAP || ny >= MAP) continue;
        const ncell = idxOf(nx, ny);
        if (seen.has(ncell)) continue;
        const v = g[ncell];
        if (v === G_OBSTACLE) continue;
        if (v === G_BODY && ncell !== tail) continue;
        seen.add(ncell);
        nxt.push(ncell);
        if (seen.size >= maxCells) break;
      }
      if (seen.size >= maxCells) break;
    }
    frontier = nxt;
  }
  return Math.min(seen.size, maxCells);
}

function floodDirs(st, hx, hy, heading) {
  const out = [];
  for (const rel of [3, 0, 1]) { // left, straight, right
    const a = absoluteAction(heading, rel);
    const d = DIRS[a];
    out.push(Math.floor((floodCount(st, hx + d[0], hy + d[1], 64) * 127) / 64));
  }
  return out;
}

function canReachTail(st, cap = 128) {
  const h = st.snake[0];
  const tail = st.snake[st.snake.length - 1];
  const g = st.grid;
  const seen = new Set([h]);
  let frontier = [h];
  while (frontier.length > 0 && seen.size < cap) {
    const nxt = [];
    for (const cell of frontier) {
      if (cell === tail) return 127;
      const x = cell & 31;
      const y = cell >> 5;
      for (const d of DIRS) {
        const nx = x + d[0];
        const ny = y + d[1];
        if (nx < 0 || ny < 0 || nx >= MAP || ny >= MAP) continue;
        const ncell = idxOf(nx, ny);
        if (seen.has(ncell)) continue;
        const v = g[ncell];
        if (v === G_OBSTACLE) continue;
        if (v === G_BODY && ncell !== tail) continue;
        seen.add(ncell);
        nxt.push(ncell);
        if (seen.size >= cap) break;
      }
      if (seen.size >= cap) break;
    }
    frontier = nxt;
  }
  return seen.has(tail) ? 127 : 0;
}

function int8Bytes(arr) {
  const out = new Uint8Array(arr.length);
  for (let i = 0; i < arr.length; i++) out[i] = arr[i] & 255;
  return out;
}

function i64LeBytes(n) {
  let x = BigInt(n);
  if (x < 0n) x += 1n << 64n;
  const out = new Uint8Array(8);
  for (let i = 0; i < 8; i++) {
    out[i] = Number(x & 0xffn);
    x >>= 8n;
  }
  return out;
}

function logitsLe64(logits) {
  return concatBytes(i64LeBytes(logits[0]), i64LeBytes(logits[1]), i64LeBytes(logits[2]), i64LeBytes(logits[3]));
}

/**
 * Trajectory hash (Phase 1 verification design).
 * trajHash[-1] = keccak256(seed); per step
 * trajHash = keccak256(prevHash ‖ input(153 B) ‖ logits(4×int64 LE) ‖ action(1 B)).
 * Computed here and in the Python reference; NOT in the model contract.
 */
export function trajStep(prevHash, input, logits, action) {
  return keccak256(concatBytes(prevHash, int8Bytes(input), logitsLe64(logits), Uint8Array.of(action & 255)));
}

/** 153 ints in the snake's heading frame. `out` is a length-153 array. */
export function encode(st, out, mirror = false) {
  const h = st.snake[0];
  const hx = h & 31;
  const hy = h >> 5;
  const heading = facingOf(st);
  const length = st.snake.length;
  const age = new Int16Array(1024);
  age.fill(-1);
  for (let seg = 0; seg < length; seg++) age[st.snake[seg]] = seg;
  const g = st.grid;

  function classify(x, y) {
    if (x < 0 || y < 0 || x >= MAP || y >= MAP) return IN_WALL;
    const cell = idxOf(x, y);
    const seg = age[cell];
    if (seg >= 0) return bodyCode(seg, length);
    const v = g[cell];
    if (v === G_OBSTACLE) return IN_WALL;
    if (v === G_FOOD) return IN_FOOD;
    return 0;
  }

  let k = 0;
  for (let cy = -4; cy <= 4; cy++) {
    for (let cx = -4; cx <= 4; cx++) {
      const ccx = mirror ? -cx : cx;
      const off = fromHeading(ccx, cy, heading);
      out[k++] = classify(hx + off[0], hy + off[1]);
    }
  }
  for (let gy = -4; gy < 4; gy++) {
    for (let gx = -4; gx < 4; gx++) {
      let blocked = 0;
      let hasFood = false;
      for (let ly = 0; ly < 4; ly++) {
        for (let lx = 0; lx < 4; lx++) {
          let ccx = gx * 4 + lx;
          if (mirror) ccx = -ccx;
          const off = fromHeading(ccx, gy * 4 + ly, heading);
          const x = hx + off[0];
          const y = hy + off[1];
          if (x < 0 || y < 0 || x >= MAP || y >= MAP) {
            blocked += 1;
            continue;
          }
          const v = g[idxOf(x, y)];
          if (v === G_FOOD) hasFood = true;
          else if (v === G_OBSTACLE || v === G_BODY) blocked += 1;
        }
      }
      out[k++] = hasFood ? IN_FOOD : -Math.floor((blocked * 127) / 16);
    }
  }
  if (st.food < 0) {
    out[145] = 0;
    out[146] = 0;
  } else {
    const fx = st.food & 31;
    const fy = st.food >> 5;
    let c = toHeading(fx - hx, fy - hy, heading);
    if (mirror) c = [-c[0], c[1]];
    out[145] = Math.trunc((c[0] * 127) / FOOD_DIV);
    out[146] = Math.trunc((c[1] * 127) / FOOD_DIV);
  }
  // HahaAgentV6: flood-fill dead-end vision (cap 64) + can-reach-tail + memory.
  const flood = floodDirs(st, hx, hy, heading);
  let fl = flood[0];
  const fs = flood[1];
  let fr = flood[2];
  if (mirror) { const t = fl; fl = fr; fr = t; }
  out[147] = fl;
  out[148] = fs;
  out[149] = fr;
  out[150] = canReachTail(st);
  out[151] = Math.min(127, Math.floor(st.drySteps / 2));
  out[152] = mirror ? -st.lastRel : st.lastRel;
  if (k !== 145) throw new Error("encode cursor " + k);
}

/**
 * Apply one world-direction step in place.
 * Returns true if the snake died. On death the board is unchanged.
 */
export function apply(st, action) {
  let a = action | 0;
  if (a < 0 || a > 3) a = 0;
  const h = st.snake[0];
  const hx = h & 31;
  const hy = h >> 5;
  const dir = DIRS[a];
  const nx = hx + dir[0];
  const ny = hy + dir[1];
  if (nx < 0 || ny < 0 || nx >= MAP || ny >= MAP) {
    st.outcome = DEATH_WALL;
    st.fatal = a;
    return true;
  }
  const nidx = idxOf(nx, ny);
  const eating = nidx === st.food;
  const g = st.grid[nidx];
  const tail = st.snake[st.snake.length - 1];
  if (g === G_OBSTACLE || (g === G_BODY && !(eating === false && nidx === tail))) {
    st.outcome = g === G_OBSTACLE ? DEATH_OBSTACLE : DEATH_BODY;
    st.fatal = a;
    return true;
  }
  // HahaAgentV6: record the relative action just taken, using the heading BEFORE
  // the move. lastRel is -127 (left) / 0 (straight) / +127 (right).
  st.lastRel = [0, 127, 0, -127][relativeAction(facingOf(st), a)];
  st.snake.unshift(nidx);
  st.grid[nidx] = G_BODY;
  if (eating) {
    st.drySteps = 0;
    st.score += 1;
    const spawned = spawnFood(st.seed, st.grid, st.foodK);
    st.foodK = spawned[1];
    st.food = spawned[0];
    if (st.food >= 0) st.grid[st.food] = G_FOOD;
  } else {
    st.drySteps += 1;
    const old = st.snake.pop();
    if (old !== nidx) st.grid[old] = G_EMPTY;
  }
  st.steps += 1;
  return false;
}

export function boardBytes(st) {
  const out = new Uint8Array(1024);
  const g = st.grid;
  for (let i = 0; i < 1024; i++) {
    const v = g[i];
    if (v === G_OBSTACLE) out[i] = 2;
    else if (v === G_FOOD) out[i] = 3;
  }
  for (let n = 0; n < st.snake.length; n++) {
    out[st.snake[n]] = n === 0 ? 5 : 4;
  }
  return out;
}

export function canonicalBytes(st, board) {
  const b = board || boardBytes(st);
  const length = st.snake.length;
  const gameTime = Math.floor(st.steps / PACE);
  return concatBytes(
    st.seed,
    u32Bytes(st.score),
    u32Bytes(length),
    u32Bytes(st.steps),
    u32Bytes(gameTime),
    Uint8Array.of(st.outcome & 255, st.fatal & 255),
    b,
  );
}

export function resultHash(st, board) {
  return keccak256(canonicalBytes(st, board));
}

function makeResult(st) {
  if (st.snake.length !== 3 + st.score) throw new Error("length != 3 + score");
  const board = boardBytes(st);
  return {
    seed: st.seed,
    score: st.score,
    length: st.snake.length,
    steps: st.steps,
    gameTime: Math.floor(st.steps / PACE),
    outcome: st.outcome,
    fatal: st.fatal,
    board,
    resultHash: resultHash(st, board),
    fur: st.fur,
    snake: st.snake.slice(),
    food: st.food,
    obst: st.obst,
  };
}

/**
 * Step-wise simulator. `step()` returns "ok", "dead", or "cleared".
 * Purely stepwise, per spec section 3.1 / Q14: no loop detection, no
 * fast-forward. (An earlier docstring line claiming a fast-forward
 * was stale - this simulator never had one.)
 */
export function createSimulator(seed, model, opts = {}) {
  const st = newGame(seed);
  const limit = opts.limit ?? MAX_STEPS;
  const obs = new Int32Array(IN_DIM);
  let done = false;
  let lastRel = null;
  let lastWorld = null;
  let lastInput = null;
  let lastLogits = null;
  let trajHash = keccak256(seed);

  function step() {
    if (done) return st.outcome === CLEARED ? "cleared" : "dead";
    encode(st, obs);
    const fwd = forward(model, obs);
    lastInput = Array.from(obs);
    lastLogits = fwd.logits.slice();
    trajHash = trajStep(trajHash, obs, fwd.logits, fwd.action);
    lastRel = fwd.action;
    lastWorld = absoluteAction(facingOf(st), fwd.action);
    if (apply(st, lastWorld)) {
      done = true;
      return "dead";
    }
    if (st.steps >= limit) {
      st.outcome = CLEARED;
      st.fatal = 255;
      done = true;
      return "cleared";
    }
    return "ok";
  }

  return {
    state: st,
    step,
    get done() {
      return done;
    },
    get lastRel() {
      return lastRel;
    },
    get lastWorld() {
      return lastWorld;
    },
    get lastInput() {
      return lastInput;
    },
    get lastLogits() {
      return lastLogits;
    },
    get trajHash() {
      return trajHash;
    },
    result() {
      const r = makeResult(st);
      r.trajHash = trajHash;
      return r;
    },
  };
}

/** Play until death or `limit` living steps. No loop fast-forward: the live game plays every step. */
export function play(seed, model, opts = {}) {
  const sim = createSimulator(seed, model, opts);
  const frames = opts.record ? [snapFrame(sim.state)] : null;
  while (!sim.done) {
    sim.step();
    if (frames) frames.push(snapFrame(sim.state));
  }
  const result = sim.result();
  if (frames) result.frames = frames;
  return result;
}

function snapFrame(st) {
  return {
    snake: st.snake.slice(),
    food: st.food,
    score: st.score,
    steps: st.steps,
    length: st.snake.length,
    outcome: st.outcome,
    fatal: st.fatal,
  };
}

export function createModel(weights) {
  if (Number(weights.SH) !== SH) throw new Error("SH must be 24");
  return {
    weights,
    layers: weights.layers.map((layer) => ({
      W: layer.W,
      b: layer.b,
      M: Number(layer.M),
    })),
    W_out: weights.W_out,
    b_out: weights.b_out,
  };
}

/** Pure int8 forward. Returns hidden layers, int logits, and relative action. */
export function forward(model, x) {
  const hiddens = [];
  let h = x;
  for (const layer of model.layers) {
    const next = new Array(layer.b.length);
    const W = layer.W;
    const b = layer.b;
    const M = BigInt(layer.M);
    for (let j = 0; j < b.length; j++) {
      let acc = b[j];
      const row = W[j];
      for (let i = 0; i < h.length; i++) acc += row[i] * h[i];
      if (acc <= 0) {
        next[j] = 0;
      } else {
        let v = Number((BigInt(acc) * M + 8388608n) >> 24n);
        next[j] = v > 127 ? 127 : v;
      }
    }
    hiddens.push(next);
    h = next;
  }
  const logits = new Array(model.b_out.length);
  for (let k = 0; k < model.b_out.length; k++) {
    let acc = model.b_out[k];
    const row = model.W_out[k];
    for (let j = 0; j < h.length; j++) acc += row[j] * h[j];
    logits[k] = acc;
  }
  let action = 0;
  let best = logits[0];
  for (let i = 1; i < 4; i++) {
    if (logits[i] > best) {
      best = logits[i];
      action = i;
    }
  }
  return { h1: hiddens[0], h2: hiddens[1], logits, action };
}

export function decide(model, st, obs) {
  const rel = forward(model, obs).action;
  return absoluteAction(facingOf(st), rel);
}

/** Packed int8 blob. Magic HGD1, big-endian, matches weights-int8.bin. */
export function packWeights(w) {
  const out = [];
  function byte(v) {
    out.push(v & 255);
  }
  function u32(v) {
    const x = v >>> 0;
    out.push((x >>> 24) & 255, (x >>> 16) & 255, (x >>> 8) & 255, x & 255);
  }
  function u64(v) {
    let x = BigInt(v);
    const tmp = new Array(8);
    for (let i = 7; i >= 0; i--) {
      tmp[i] = Number(x & 0xffn);
      x >>= 8n;
    }
    for (const b of tmp) out.push(b);
  }
  function i32(v) {
    const x = v < 0 ? v + 4294967296 : v;
    u32(x);
  }
  u32(0x48474431);
  byte(1);
  byte(SH);
  out.push(0, 0);
  u64(w.layers[0].M);
  u64(w.layers[1].M);
  function emitW(rows) {
    for (const row of rows) {
      for (const v of row) {
        if (v < -128 || v > 127) throw new Error("weight out of int8");
        out.push(v & 255);
      }
    }
  }
  function emitB(bs) {
    for (const v of bs) {
      if (v < -2147483648 || v > 2147483647) throw new Error("bias out of int32");
      i32(v);
    }
  }
  emitW(w.layers[0].W);
  emitB(w.layers[0].b);
  emitW(w.layers[1].W);
  emitB(w.layers[1].b);
  emitW(w.W_out);
  emitB(w.b_out);
  return Uint8Array.from(out);
}

export function modelHashOf(weights) {
  return keccak256(packWeights(weights));
}

export function shortHash(hex, head = 8, tail = 6) {
  const h = hex.startsWith("0x") ? hex : "0x" + hex;
  if (h.length <= 2 + head + tail + 1) return h;
  return h.slice(0, 2 + head) + "…" + h.slice(-tail);
}

export function fmtClock(gameTime) {
  const t = gameTime | 0;
  const m = Math.floor(t / 60);
  const s = t % 60;
  return m + ":" + String(s).padStart(2, "0");
}

export function fmtHeight(n) {
  return "#" + String(n).padStart(5, "0");
}

const REL_ZH = ["直行", "右转", "掉头", "左转"];
const REL_EN = ["straight", "right", "back", "left"];
export function relName(action, lang) {
  if (action == null || action < 0) return "—";
  return lang === "en" ? REL_EN[action] : REL_ZH[action];
}
