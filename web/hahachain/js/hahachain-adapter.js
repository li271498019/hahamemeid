/**
 * Data adapter. The page talks only to this session object.
 *
 * demo: load weights-int8.json, run HahaChainModel, chain blocks locally.
 * live: HTTP / SSE / WebSocket as configured. Local int8 replay verifies
 *       any block that includes a seed. Missing api.baseUrl is an error,
 *       not a silent fall back to demo.
 */

import * as E from "./engine.js";
import { resolvedConfig } from "./hahachain-config.js";

export const EXPECTED_IFACE = {
  hahaChain: [
    "function mintBlock(uint256 blockHeight) external",
    "function tip() external view returns (uint256)",
    "function parentHash() external view returns (bytes32)",
    "function blockHashOf(uint256 height) external view returns (bytes32)",
    "function seedOf(uint256 height) external view returns (bytes32)",
    "function stateRootOf(uint256 height) external view returns (bytes32)",
    "function modelHash() external view returns (bytes32)",
    "function minted(uint256 height) external view returns (bool)",
    "function minterOf(uint256 height) external view returns (address)",
  ],
  hahaChainModel: [
    "function infer(int256[] calldata x) external view returns (uint8 action)",
    "function MODEL_HASH() external view returns (bytes32)",
  ],
  hahaChainRenderer: [
    "function tokenURI(uint256 blockHeight) external view returns (string)",
    "function svgOf(uint256 blockHeight) external view returns (string)",
  ],
};

const ZERO = "0x" + "00".repeat(32);

async function fetchJson(url) {
  const res = await fetch(url, { headers: { accept: "application/json" } });
  if (!res.ok) throw new Error(res.status + " " + url);
  return res.json();
}

export function endpointUrl(config, name, vars = {}) {
  let path = (config.api.endpoints && config.api.endpoints[name]) || "";
  for (const [key, value] of Object.entries(vars)) {
    path = path.replaceAll("{" + key + "}", String(value));
  }
  if (/^[a-z]+:\/\//i.test(path) || path.startsWith("ws:") || path.startsWith("wss:")) return path;
  const base = config.api.baseUrl || "";
  if (!base) {
    const err = new Error("live mode requires api.baseUrl");
    err.code = "NO_BASE_URL";
    throw err;
  }
  return new URL(path.replace(/^\//, ""), base.endsWith("/") ? base : base + "/").href;
}

export function l1ForHeight(height, config, published) {
  const demo = config.demo || {};
  const rows = published || [];
  const row = rows.find((b) => Number(b.height) === Number(height));
  if (row && (row.l1_anchor || row.l1Anchor)) {
    return {
      startL1: Number(row.start_l1 ?? row.startL1),
      endL1: Number(row.end_l1 ?? row.endL1),
      l1Anchor: String(row.l1_anchor ?? row.l1Anchor).toLowerCase(),
    };
  }
  const start0 = demo.l1Start ?? 136519725;
  const gap = demo.l1Gap ?? 40;
  const span = demo.l1Span ?? 24;
  const startL1 = start0 + (height - 1) * gap;
  const endL1 = startL1 + span;
  const tag = E.utf8(demo.anchorTag || "hahachain-demo-anchor-v1");
  const anchor = E.keccak256(E.concatBytes(tag, E.u256Bytes(startL1 - 1)));
  return { startL1, endL1, l1Anchor: E.bytesToHex(anchor) };
}

function viewFromBuilt(built, extra = {}) {
  const r = built.result;
  return {
    height: built.height,
    parentHash: E.bytesToHex(built.parent),
    blockHash: E.bytesToHex(built.blockHash),
    stateRoot: E.bytesToHex(built.stateRoot),
    seed: E.bytesToHex(built.seed),
    modelHash: E.bytesToHex(built.modelHash),
    l1Anchor: E.bytesToHex(built.l1Anchor),
    startL1: built.startL1,
    endL1: built.endL1,
    score: r.score,
    length: r.length,
    steps: r.steps,
    gameTime: r.gameTime,
    outcome: r.outcome,
    fatal: r.fatal,
    resultHash: E.bytesToHex(r.resultHash),
    snake: r.snake.slice(),
    food: r.food,
    obst: r.obst,
    repeated: !!r.repeated,
    mintStatus: extra.mintStatus || "unminted",
    minter: extra.minter || "",
    keeper: extra.keeper || "demo-keeper",
    agent: extra.agent || "",
    mining: false,
  };
}

export function playChained(model, modelHashBytes, parentHex, height, config, published, extra) {
  const l1 = l1ForHeight(height, config, published);
  const parent = E.hexToBytes(parentHex);
  const anchor = E.hexToBytes(l1.l1Anchor);
  const seed = E.gameSeed(parent, anchor, height);
  const result = E.play(seed, model);
  const built = E.buildBlock({
    height,
    parent,
    l1Anchor: anchor,
    startL1: l1.startL1,
    endL1: l1.endL1,
    model: modelHashBytes,
    result,
  });
  return viewFromBuilt(built, extra);
}

export function normalizeBlock(raw, modelHashFallback) {
  if (!raw || raw.height == null) return null;
  const outcome = typeof raw.outcome === "string"
    ? (E.NAME_TO_OUTCOME[raw.outcome] ?? 0)
    : Number(raw.outcome || 0);
  const steps = Number(raw.steps || 0);
  const minted = raw.minted === true || raw.mintStatus === "minted" || raw.mint_status === "minted";
  return {
    height: Number(raw.height),
    parentHash: String(raw.parentHash || raw.parent || raw.prevHash || raw.prev_hash || "").toLowerCase(),
    blockHash: String(raw.blockHash || raw.block_hash || "").toLowerCase(),
    stateRoot: String(raw.stateRoot || raw.state_root || "").toLowerCase(),
    seed: String(raw.seed || "").toLowerCase(),
    modelHash: String(raw.modelHash || raw.model_hash || modelHashFallback || "").toLowerCase(),
    l1Anchor: String(raw.l1Anchor || raw.l1_anchor || "").toLowerCase(),
    startL1: Number(raw.startL1 ?? raw.start_l1 ?? 0),
    endL1: Number(raw.endL1 ?? raw.end_l1 ?? 0),
    score: Number(raw.score || 0),
    length: Number(raw.length || (raw.score != null ? Number(raw.score) + 3 : 0)),
    steps,
    gameTime: Number(raw.gameTime ?? raw.game_time ?? Math.floor(steps / E.PACE)),
    outcome,
    fatal: raw.fatal == null ? 255 : Number(raw.fatal),
    resultHash: String(raw.resultHash || raw.result_hash || raw.hash || "").toLowerCase(),
    snake: Array.isArray(raw.snake) ? raw.snake.slice() : null,
    food: raw.food == null ? null : Number(raw.food),
    obst: raw.obst || null,
    repeated: !!raw.repeated,
    mintStatus: minted ? "minted" : "unminted",
    minter: raw.minter || "",
    keeper: raw.keeper || "",
    agent: raw.agent || "",
    mining: false,
  };
}

export function mintCalldata(height) {
  const sel = E.keccak256(E.utf8("mintBlock(uint256)")).subarray(0, 4);
  return E.bytesToHex(E.concatBytes(sel, E.u256Bytes(height)));
}

function mintPayload(config, blocks, height, agent) {
  const addr = (config.contracts && config.contracts.hahaChainAddress) || "";
  const template = (config.mint && config.mint.agentMintCommandTemplate) || "";
  const command = template
    .replaceAll("{blockHeight}", String(height))
    .replaceAll("{agent}", agent || "yourname")
    .replaceAll("{rpcUrl}", (config.contracts && config.contracts.rpcUrl) || "<BSC_RPC>");
  return {
    chainId: config.contracts.chainId,
    to: addr || null,
    toLabel: addr || "Pending Mainnet Deploy",
    method: "mintBlock(uint256)",
    args: [height],
    data: mintCalldata(height),
    command,
    block: blocks.find((b) => b.height === height) || null,
  };
}

function leaderboardFrom(blocks) {
  const byScore = blocks.slice().sort((a, b) => b.score - a.score || a.height - b.height);
  const bySteps = blocks.slice().sort((a, b) => b.steps - a.steps || b.score - a.score);
  const cleared = blocks.filter((b) => b.outcome === E.CLEARED).sort((a, b) => b.score - a.score || a.height - b.height);
  const minterMap = new Map();
  for (const b of blocks) {
    if (b.mintStatus !== "minted" || !b.minter) continue;
    const row = minterMap.get(b.minter) || { address: b.minter, count: 0, agent: b.agent || "" };
    row.count += 1;
    minterMap.set(b.minter, row);
  }
  const keeperMap = new Map();
  for (const b of blocks) {
    const id = b.keeper || "unknown";
    const row = keeperMap.get(id) || { address: id, name: id === "demo-keeper" ? "browser" : "", verified: 0 };
    row.verified += 1;
    keeperMap.set(id, row);
  }
  return {
    topScore: byScore.slice(0, 12),
    longest: bySteps.slice(0, 12),
    cleared: cleared.slice(0, 12),
    minters: [...minterMap.values()].sort((a, b) => b.count - a.count).slice(0, 12),
    keepers: [...keeperMap.values()].sort((a, b) => b.verified - a.verified).slice(0, 12),
  };
}

function overviewFrom(config, blocks, miningHeight, modelHash, weights, apiStatus) {
  const scores = blocks.map((b) => b.score);
  const avg = scores.length ? scores.reduce((a, b) => a + b, 0) / scores.length : 0;
  return {
    mode: config.mode,
    chainId: config.contracts.chainId,
    tipHeight: blocks.length ? blocks[blocks.length - 1].height : 0,
    miningHeight: miningHeight || 0,
    blockCount: blocks.length,
    avgScore: avg,
    maxScore: scores.length ? Math.max(...scores) : 0,
    clearedCount: blocks.filter((b) => b.outcome === E.CLEARED).length,
    unmintedCount: blocks.filter((b) => b.mintStatus !== "minted").length,
    modelHash,
    pace: E.PACE,
    maxSteps: E.MAX_STEPS,
    contracts: config.contracts,
    apiStatus,
    weightsUrl: config.model.weightsUrl,
    architecture: (weights && weights.architecture) || [147, 64, 32, 4],
    params: (weights && weights.params) || E.PARAMS,
    sh: E.SH,
  };
}

function makeEmitter() {
  const map = new Map();
  return {
    on(name, fn) {
      const list = map.get(name) || [];
      list.push(fn);
      map.set(name, list);
      return () => {
        const cur = map.get(name) || [];
        map.set(name, cur.filter((f) => f !== fn));
      };
    },
    emit(name, payload) {
      for (const fn of map.get(name) || []) fn(payload);
    },
  };
}

function makeVerifier(model, modelHashBytes, blocks) {
  return function verify(block) {
    if (!block || !block.seed) {
      return { ok: false, error: "missing seed", frames: [], result: null };
    }
    const seed = E.hexToBytes(block.seed);
    const result = E.play(seed, model, { record: true });
    const root = E.stateRoot(seed, result.snake, result.food, result.score, result.steps, result.outcome);
    const rootHex = E.bytesToHex(root);
    const stateRootMatch = !!block.stateRoot && rootHex.toLowerCase() === block.stateRoot.toLowerCase();
    let parentMatch = false;
    if (block.height === 1) parentMatch = /^0x0+$/.test(block.parentHash || "");
    else {
      const prev = blocks.find((b) => b.height === block.height - 1);
      parentMatch = !!prev && !!block.parentHash && prev.blockHash.toLowerCase() === block.parentHash.toLowerCase();
    }
    let blockHashMatch = false;
    let replayedHash = "";
    if (block.parentHash && block.l1Anchor && block.modelHash) {
      const bh = E.blockHash({
        height: block.height,
        parent: E.hexToBytes(block.parentHash),
        seed,
        root,
        model: E.hexToBytes(block.modelHash || E.bytesToHex(modelHashBytes)),
        startL1: block.startL1,
        endL1: block.endL1,
        score: result.score,
        steps: result.steps,
        endReason: result.outcome,
      });
      replayedHash = E.bytesToHex(bh);
      blockHashMatch = !!block.blockHash && replayedHash.toLowerCase() === block.blockHash.toLowerCase();
    }
    const fieldsMatch = result.score === block.score
      && result.steps === block.steps
      && result.outcome === block.outcome
      && result.length === block.length;
    return {
      ok: stateRootMatch && parentMatch && blockHashMatch && fieldsMatch,
      stateRootMatch,
      parentMatch,
      blockHashMatch,
      fieldsMatch,
      replayedRoot: rootHex,
      replayedHash,
      frames: result.frames,
      result,
      obst: result.obst,
    };
  };
}

function createDemoSession(config, model, modelHashBytes, modelHash, weights, published) {
  const bus = makeEmitter();
  const blocks = [];
  let speed = 1;
  let sim = null;
  let meta = null;
  let running = false;
  let holding = false;
  let acc = 0;
  let last = 0;
  let rafId = 0;
  const raf = globalThis.requestAnimationFrame
    ? (fn) => requestAnimationFrame(fn)
    : (fn) => setTimeout(() => fn(Date.now()), 16);
  const caf = globalThis.cancelAnimationFrame
    ? (id) => cancelAnimationFrame(id)
    : (id) => clearTimeout(id);

  function beginMining(parentHex, height) {
    const l1 = l1ForHeight(height, config, published);
    const parent = E.hexToBytes(parentHex);
    const anchor = E.hexToBytes(l1.l1Anchor);
    const seed = E.gameSeed(parent, anchor, height);
    sim = E.createSimulator(seed, model);
    meta = {
      height,
      parentHash: parentHex.toLowerCase(),
      seed: E.bytesToHex(seed),
      l1Anchor: l1.l1Anchor.toLowerCase(),
      startL1: l1.startL1,
      endL1: l1.endL1,
      modelHash,
    };
  }

  function commit() {
    const result = sim.result();
    const built = E.buildBlock({
      height: meta.height,
      parent: E.hexToBytes(meta.parentHash),
      l1Anchor: E.hexToBytes(meta.l1Anchor),
      startL1: meta.startL1,
      endL1: meta.endL1,
      model: modelHashBytes,
      result,
    });
    const block = viewFromBuilt(built, { keeper: "demo-keeper", mintStatus: "unminted" });
    blocks.push(block);
    beginMining(block.blockHash, block.height + 1);
    bus.emit("confirmed", block);
    bus.emit("tick");
  }

  function stepOnce() {
    const result = sim.step();
    if (result === "ok") return true;
    holding = true;
    bus.emit("tick");
    setTimeout(() => {
      if (!holding) return;
      holding = false;
      commit();
    }, 640);
    return false;
  }

  function frame(now) {
    rafId = raf(frame);
    if (!running || holding || !sim) {
      last = now;
      return;
    }
    if (!last) last = now;
    const dt = Math.min(80, now - last);
    last = now;
    if (speed <= 0) return;
    acc += dt * speed;
    const stepMs = 1000 / E.PACE;
    let moved = false;
    let guard = 0;
    while (acc >= stepMs && guard < 6) {
      acc -= stepMs;
      guard += 1;
      moved = true;
      if (!stepOnce()) {
        acc = 0;
        break;
      }
    }
    if (moved) bus.emit("tick");
  }

  async function bootstrap(n = (config.demo && config.demo.bootstrapBlocks) || 5, onProgress) {
    let parent = ZERO;
    const count = Math.max(0, n | 0);
    for (let height = 1; height <= count; height++) {
      if (onProgress) onProgress(height, count);
      await new Promise((resolve) => setTimeout(resolve, 0));
      const block = playChained(model, modelHashBytes, parent, height, config, published, {
        keeper: "demo-keeper",
        mintStatus: "unminted",
      });
      blocks.push(block);
      parent = block.blockHash;
    }
    beginMining(parent, count + 1);
    bus.emit("status", { api: "demo" });
  }

  function liveView() {
    if (!sim || !meta) return null;
    const st = sim.state;
    return {
      ...meta,
      score: st.score,
      length: st.snake.length,
      steps: st.steps,
      gameTime: Math.floor(st.steps / E.PACE),
      maxSteps: E.MAX_STEPS,
      snake: st.snake.slice(),
      food: st.food,
      obst: st.obst,
      outcome: holding ? st.outcome : 0,
      fatal: st.fatal,
      lastRel: sim.lastRel,
      speed,
      finishedFlash: holding,
      mining: true,
      mintStatus: "unminted",
    };
  }

  return {
    mode: "demo",
    config,
    modelHash,
    weights,
    blocks,
    on: bus.on,
    bootstrap,
    start() {
      if (running) return;
      running = true;
      last = 0;
      rafId = raf(frame);
    },
    stop() {
      running = false;
      caf(rafId);
    },
    setSpeed(v) {
      speed = v;
      bus.emit("tick");
    },
    skipToFinal() {
      if (holding || !sim || sim.done) return;
      while (!sim.done) {
        const result = sim.step();
        if (result !== "ok") break;
      }
      commit();
    },
    liveView,
    getBlock(height) {
      return Promise.resolve(blocks.find((b) => b.height === Number(height)) || null);
    },
    verify: makeVerifier(model, modelHashBytes, blocks),
    mintPayload: (height, agent) => mintPayload(config, blocks, height, agent),
    async mint(height, agent) {
      const payload = mintPayload(config, blocks, height, agent);
      const handler = config.mint && config.mint.customMintHandler;
      if (typeof handler === "function") {
        return handler(height, {
          payload,
          command: payload.command,
          block: payload.block,
          contracts: config.contracts,
          config,
        });
      }
      return { pendingDeploy: true, payload };
    },
    overview() {
      return overviewFrom(config, blocks, meta && meta.height, modelHash, weights, "demo");
    },
    leaderboard() {
      return leaderboardFrom(blocks);
    },
    unminted() {
      return blocks.filter((b) => b.mintStatus !== "minted");
    },
    get speed() {
      return speed;
    },
    status() {
      return { api: "demo", transport: "local", error: "" };
    },
  };
}

function createLiveSession(config, model, modelHashBytes, modelHash, weights) {
  const bus = makeEmitter();
  const blocks = [];
  let speed = 1;
  let running = false;
  let rafId = 0;
  let acc = 0;
  let last = 0;
  let sim = null;
  let simSeed = "";
  let targetSteps = 0;
  let serverLive = null;
  let pollTimer = 0;
  let source = null;
  let remoteBoard = null;
  const status = { api: "connecting", transport: (config.api && config.api.transport) || "poll", error: "" };

  const raf = globalThis.requestAnimationFrame
    ? (fn) => requestAnimationFrame(fn)
    : (fn) => setTimeout(() => fn(Date.now()), 16);

  function applyRows(rows) {
    const next = [];
    for (const raw of rows || []) {
      const block = normalizeBlock(raw, modelHash);
      if (block) next.push(block);
    }
    next.sort((a, b) => a.height - b.height);
    blocks.splice(0, blocks.length, ...next);
  }

  function catchUp(target, snap) {
    if (!serverLive || !serverLive.seed) return;
    const seed = serverLive.seed.toLowerCase();
    if (seed !== simSeed) {
      sim = E.createSimulator(E.hexToBytes(seed), model);
      simSeed = seed;
    }
    if (snap || target - sim.state.steps > 48) {
      let guard = 0;
      while (sim.state.steps < target && !sim.done && guard < 20000) {
        sim.step();
        guard += 1;
      }
    }
    targetSteps = target;
  }

  function applyLive(raw) {
    if (!raw) return;
    const body = raw.mining || raw.block || raw;
    if (raw.type === "final" && raw.block) {
      const block = normalizeBlock(raw.block, modelHash);
      if (block && !blocks.some((b) => b.height === block.height)) blocks.push(block);
      blocks.sort((a, b) => a.height - b.height);
      bus.emit("confirmed", block);
      return;
    }
    if (!body.seed && body.steps == null) return;
    serverLive = normalizeBlock({ ...body, outcome: 0, mintStatus: "unminted" }, modelHash);
    if (serverLive.seed) catchUp(Number(body.steps || 0), false);
  }

  async function refresh() {
    const [overview, listed, unmintedRaw, boardRaw] = await Promise.all([
      fetchJson(endpointUrl(config, "overview")),
      fetchJson(endpointUrl(config, "blocks")),
      fetchJson(endpointUrl(config, "unminted")).catch(() => null),
      fetchJson(endpointUrl(config, "leaderboard")).catch(() => null),
    ]);
    applyRows(Array.isArray(listed) ? listed : (listed.blocks || []));
    const extras = !unmintedRaw ? [] : (Array.isArray(unmintedRaw) ? unmintedRaw : (unmintedRaw.blocks || []));
    for (const raw of extras) {
      const block = normalizeBlock(raw, modelHash);
      if (!block) continue;
      block.mintStatus = "unminted";
      const at = blocks.findIndex((row) => row.height === block.height);
      if (at >= 0) blocks[at] = { ...blocks[at], ...block, mintStatus: blocks[at].mintStatus === "minted" ? "minted" : "unminted" };
      else blocks.push(block);
    }
    blocks.sort((a, b) => a.height - b.height);
    remoteBoard = boardRaw && (boardRaw.topScore || boardRaw.minters) ? boardRaw : null;
    const mining = (overview && (overview.mining || overview.live)) || null;
    if (mining) applyLive(mining);
    status.api = "connected";
    status.error = "";
    bus.emit("status", status);
    bus.emit("tick");
  }

  function frame(now) {
    rafId = raf(frame);
    if (!running || !sim || speed <= 0) {
      last = now;
      return;
    }
    if (sim.state.steps >= targetSteps || sim.done) return;
    if (!last) last = now;
    acc += Math.min(80, now - last) * speed;
    last = now;
    const stepMs = 1000 / E.PACE;
    let moved = false;
    let guard = 0;
    while (acc >= stepMs && sim.state.steps < targetSteps && !sim.done && guard < 6) {
      acc -= stepMs;
      sim.step();
      moved = true;
      guard += 1;
    }
    if (moved) bus.emit("tick");
  }

  function liveView() {
    if (!serverLive) return null;
    if (sim && simSeed === (serverLive.seed || "").toLowerCase()) {
      const st = sim.state;
      return {
        ...serverLive,
        score: st.score,
        length: st.snake.length,
        steps: st.steps,
        gameTime: Math.floor(st.steps / E.PACE),
        maxSteps: E.MAX_STEPS,
        snake: st.snake.slice(),
        food: st.food,
        obst: st.obst,
        outcome: 0,
        lastRel: sim.lastRel,
        speed,
        mining: true,
      };
    }
    return { ...serverLive, mining: true, maxSteps: E.MAX_STEPS, speed };
  }

  async function connect() {
    if (!config.api.baseUrl) {
      status.api = "error";
      status.error = "live mode requires api.baseUrl";
      bus.emit("status", status);
      const err = new Error(status.error);
      err.code = "NO_BASE_URL";
      throw err;
    }
    try {
      await refresh();
      if ((config.api.transport === "poll" || !config.api.transport) && config.api.endpoints.liveStream) {
        try {
          applyLive(await fetchJson(endpointUrl(config, "liveStream")));
        } catch (err) {
          status.api = "degraded";
          status.error = String(err.message || err);
        }
      }
      const transport = config.api.transport || "poll";
      if (transport === "sse" && globalThis.EventSource) {
        source = new EventSource(endpointUrl(config, "liveStream"));
        source.onmessage = (ev) => {
          try { applyLive(JSON.parse(ev.data)); bus.emit("tick"); } catch { /* ignore malformed */ }
        };
        source.onerror = () => {
          status.api = "degraded";
          status.error = "sse disconnected, polling";
          bus.emit("status", status);
        };
      } else if (transport === "websocket" && globalThis.WebSocket) {
        const url = endpointUrl(config, "liveStream");
        source = new WebSocket(url);
        source.onmessage = (ev) => {
          try { applyLive(JSON.parse(ev.data)); bus.emit("tick"); } catch { /* ignore */ }
        };
        source.onerror = () => {
          status.api = "degraded";
          status.error = "websocket error";
          bus.emit("status", status);
        };
      }
      const pollMs = config.api.pollMs || 2000;
      pollTimer = setInterval(() => {
        refresh().catch((err) => {
          status.api = "degraded";
          status.error = String(err.message || err);
          bus.emit("status", status);
        });
      }, pollMs);
      status.api = status.api === "degraded" ? "degraded" : "connected";
      bus.emit("status", status);
    } catch (err) {
      status.api = "error";
      status.error = String(err.message || err);
      bus.emit("status", status);
      throw err;
    }
  }

  return {
    mode: "live",
    config,
    modelHash,
    weights,
    blocks,
    on: bus.on,
    bootstrap: connect,
    start() {
      if (running) return;
      running = true;
      last = 0;
      rafId = raf(frame);
    },
    stop() {
      running = false;
      if (pollTimer) clearInterval(pollTimer);
      if (source && source.close) source.close();
    },
    setSpeed(v) { speed = v; bus.emit("tick"); },
    skipToFinal() {
      if (!sim) return;
      let guard = 0;
      while (sim.state.steps < targetSteps && !sim.done && guard < 20000) {
        sim.step();
        guard += 1;
      }
      bus.emit("tick");
    },
    liveView,
    verify: makeVerifier(model, modelHashBytes, blocks),
    mintPayload: (height, agent) => mintPayload(config, blocks, height, agent),
    async mint(height, agent) {
      const payload = mintPayload(config, blocks, height, agent);
      const handler = config.mint && config.mint.customMintHandler;
      if (typeof handler === "function") {
        return handler(height, { payload, command: payload.command, block: payload.block, contracts: config.contracts, config });
      }
      return { pendingDeploy: !config.contracts.hahaChainAddress, payload };
    },
    async getBlock(height) {
      const local = blocks.find((b) => b.height === Number(height));
      if (local && local.seed) return local;
      const raw = await fetchJson(endpointUrl(config, "blockDetail", { height }));
      const block = normalizeBlock(raw.block || raw, modelHash);
      if (block) {
        const at = blocks.findIndex((row) => row.height === block.height);
        if (at >= 0) blocks[at] = { ...blocks[at], ...block };
        else blocks.push(block);
      }
      return block;
    },
    overview() {
      return overviewFrom(config, blocks, serverLive && serverLive.height, modelHash, weights, status.api);
    },
    leaderboard() {
      if (!remoteBoard) return leaderboardFrom(blocks);
      const mapList = (rows) => (rows || []).map((row) => normalizeBlock(row, modelHash) || row).filter(Boolean);
      return {
        topScore: mapList(remoteBoard.topScore),
        longest: mapList(remoteBoard.longest || remoteBoard.longestSurvival),
        cleared: mapList(remoteBoard.cleared),
        minters: remoteBoard.minters || [],
        keepers: remoteBoard.keepers || [],
      };
    },
    unminted() {
      return blocks.filter((b) => b.mintStatus !== "minted");
    },
    get speed() { return speed; },
    status() { return status; },
  };
}

export async function createSession(config = resolvedConfig()) {
  const weights = await fetchJson(config.model.weightsUrl);
  const model = E.createModel(weights);
  const modelHashBytes = E.modelHashOf(weights);
  const modelHash = E.bytesToHex(modelHashBytes);
  const expected = (config.model.expectedModelHash || "").trim();
  if (expected && expected.toLowerCase() !== modelHash.toLowerCase()) {
    const err = new Error("model hash mismatch");
    err.code = "MODEL_HASH";
    err.expected = expected;
    err.actual = modelHash;
    throw err;
  }
  if (config.mode === "live") {
    return createLiveSession(config, model, modelHashBytes, modelHash, weights);
  }
  let published = [];
  try {
    if (config.demo && config.demo.publishedChainUrl) {
      published = await fetchJson(config.demo.publishedChainUrl);
    }
  } catch {
    published = [];
  }
  return createDemoSession(config, model, modelHashBytes, modelHash, weights, published);
}

export { E };
