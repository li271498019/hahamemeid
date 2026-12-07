/**
 * HahaAgent page: live Snake game played by the HahaAgentV6 model.
 *
 * The board and the model run in the browser with the bit-exact integer
 * engine (hahaagent-engine.js, same math as HahaAgent.infer on BSC). Any move
 * can be checked against the deployed contract with a real eth_call
 * ("Check this move on-chain"), and "On-chain drive" asks the contract for
 * every move before it is played. Read-only: no wallet, no transactions.
 */
import * as E from "./hahaagent-engine.js?v=3";
import { mountBoard } from "./hahaagent-render.js";

const $ = (id) => document.getElementById(id);
const MODEL_URL = "/hahachain-model/weights-int8.json";
const EXPECTED_MODEL_HASH =
  "0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550";
const HAHAAGENT_ADDRESS =
  (window.HAHA_ADDRESSES && window.HAHA_ADDRESSES.hahaAgent) ||
  "0x5EbfAAB62168C4349391ba8c3285320A906dD026";
const INFER_SELECTOR = "67e950a8"; // infer(bytes)
const CALL_GAS = "0x1c9c380"; // 30M cap for eth_call (free; infer uses ~12M)
const OUTCOME_ZH = { 1: "碰墙", 2: "碰障碍", 3: "碰自身", 4: "通关胜利" };
const WORLD_NAMES = ["up", "right", "down", "left"];
const ARROWS = ["↑", "→", "↓", "←"];
const SPEEDS = [
  { label: "1x (4/s)", ms: 250 },
  { label: "4x (16/s)", ms: 62 },
  { label: "16x", ms: 16 },
];

// ---------- i18n helpers ----------
function lang() {
  return window.HahaI18n ? HahaI18n.lang() : "zh";
}
function t(key, vars) {
  let s = window.HahaI18n ? HahaI18n.t(key) : key;
  if (vars) s = s.replace(/\{(\w+)\}/g, (_, k) => (vars[k] == null ? "" : String(vars[k])));
  return s;
}
function fmtInt(n) {
  return Number(n).toLocaleString("en-US");
}

// ---------- state ----------
let model = null;
let sim = null;
let board = null;
let timer = null;
let paused = false;
let speedIdx = 0;
let skipping = false;
let currentSeedHex = "";
let modelHashHex = "";
let traceSteps = [];
let traceOpening = null;
let seedSrc = { kind: "rand" };
let gen = 0; // bumps on every new game, so stale RPC answers are ignored
let chainDrive = false;
let driveBusy = false;
let driveCount = 0;
let verifyView = null; // last verify/drive message for re-render on language switch
let dirty = false;
let lastMindKey = -1;

// ---------- seeds ----------
function randomSeedBytes() {
  const b = new Uint8Array(32);
  crypto.getRandomValues(b);
  return b;
}
function parseSeed(text) {
  const s = String(text || "").trim();
  if (!s) return { seed: randomSeedBytes(), src: { kind: "rand" } };
  if (/^(0x)?[0-9a-fA-F]{64}$/.test(s)) return { seed: E.hexToBytes(s), src: { kind: "hex" } };
  return { seed: E.keccak256(E.utf8(s)), src: { kind: "text", text: s } };
}
const hex = (bytes) => E.bytesToHex(bytes);
function shortHash(h) {
  return h ? h.slice(0, 10) + "\u2026" + h.slice(-6) : "\u2014";
}
function paintSeedSrc() {
  const el = $("seed-src");
  if (!el) return;
  if (seedSrc.kind === "error") el.textContent = t(seedSrc.key);
  else if (seedSrc.kind === "text") {
    const tx = seedSrc.text.length > 40 ? seedSrc.text.slice(0, 40) + "\u2026" : seedSrc.text;
    el.textContent = t("ha.srcText", { text: tx });
  } else el.textContent = t(seedSrc.kind === "hex" ? "ha.srcHex" : "ha.srcRand");
}

// ---------- RPC (read-only eth_call, raced across the site's endpoints) ----------
const RPC_URLS = [
  window.HAHA_RPC_URL || "/rpc/",
  "https://bsc-dataseed.binance.org",
  "https://bsc-dataseed1.defibit.io",
  "https://bsc-rpc.publicnode.com",
];
let rpcPreferred = null;

function rpcOnce(url, method, params, timeoutMs) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  return fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }),
    signal: ctrl.signal,
  })
    .then((r) => {
      if (!r.ok) throw new Error("http " + r.status);
      return r.json();
    })
    .then((j) => {
      clearTimeout(timer);
      if (j.error) throw new Error(j.error.message || "rpc error");
      return { result: j.result, url };
    })
    .catch((e) => {
      clearTimeout(timer);
      throw e;
    });
}

async function rpc(method, params) {
  if (rpcPreferred) {
    try {
      return await rpcOnce(rpcPreferred, method, params, 5000);
    } catch (e) {
      rpcPreferred = null;
    }
  }
  const res = await Promise.any(RPC_URLS.map((u) => rpcOnce(u, method, params, 8000)));
  rpcPreferred = res.url;
  return res;
}

function inferCalldata(input) {
  let body = "";
  for (let i = 0; i < input.length; i++) body += (input[i] & 255).toString(16).padStart(2, "0");
  const padded = body.padEnd(Math.ceil(input.length / 32) * 64, "0");
  return (
    "0x" +
    INFER_SELECTOR +
    (32).toString(16).padStart(64, "0") +
    input.length.toString(16).padStart(64, "0") +
    padded
  );
}

function decodeInts(result) {
  const h = String(result || "").replace(/^0x/, "");
  if (h.length < 256) throw new Error("short result");
  const out = [];
  for (let k = 0; k < 4; k++) out.push(BigInt.asIntN(256, BigInt("0x" + h.slice(k * 64, k * 64 + 64))));
  return out;
}

async function chainInfer(input, withMeta) {
  const data = inferCalldata(input);
  const tx = { to: HAHAAGENT_ADDRESS, data, gas: CALL_GAS };
  const t0 = performance.now();
  const callP = rpc("eth_call", [tx, "latest"]);
  const blockP = withMeta ? rpc("eth_blockNumber", []).catch(() => null) : null;
  const gasP = withMeta
    ? rpc("eth_estimateGas", [{ to: HAHAAGENT_ADDRESS, data }]).catch(() => null)
    : null;
  const call = await callP;
  const ms = Math.round(performance.now() - t0);
  const logits = decodeInts(call.result);
  const block = blockP ? await blockP : null;
  const gas = gasP ? await gasP : null;
  return {
    logits,
    ms,
    block: block && block.result ? parseInt(block.result, 16) : null,
    gas: gas && gas.result ? parseInt(gas.result, 16) : null,
  };
}

function sameLogits(chain, local) {
  for (let k = 0; k < 4; k++) if (chain[k].toString() !== String(local[k])) return false;
  return true;
}

// ---------- painting ----------
function requestPaint() {
  if (dirty) return;
  dirty = true;
  requestAnimationFrame(() => {
    dirty = false;
    paint();
  });
}

function paintStatus() {
  if (!sim) return;
  const st = sim.state;
  $("d-score").textContent = st.score;
  $("d-length").textContent = st.snake.length;
  $("d-steps").textContent = fmtInt(st.steps);
  $("d-time").textContent = E.fmtClock(Math.floor(st.steps / 4));
  $("ha-bar").style.width = Math.min(100, (st.steps / E.MAX_STEPS) * 100) + "%";
  const over = $("ha-over");
  const pauseBtn = $("btn-pause");
  if (sim.done) {
    const r = sim.result();
    const oc = t("ha.out" + r.outcome);
    $("d-result").textContent = oc;
    $("d-resulthash").textContent = shortHash(hex(r.resultHash));
    $("d-resulthash").title = hex(r.resultHash);
    $("ha-over-title").textContent = t("ha.overTitle", { score: r.score });
    $("ha-over-sub").textContent = t("ha.overSub", { steps: fmtInt(r.steps), outcome: oc });
    over.hidden = false;
    pauseBtn.textContent = t("ha.ended");
    pauseBtn.disabled = true;
    $("btn-step").disabled = true;
    $("btn-skip").disabled = true;
  } else {
    $("d-result").textContent = t(paused ? "ha.paused" : "ha.live");
    over.hidden = true;
    pauseBtn.textContent = t(paused ? "ha.resume" : "ha.pause");
    pauseBtn.disabled = false;
    $("btn-step").disabled = false;
    $("btn-skip").disabled = false;
  }
  $("d-traj").textContent = shortHash(hex(sim.trajHash));
  $("d-traj").title = hex(sim.trajHash);
}

function heat(el, v) {
  // v in -127..127: negative = danger (wall, obstacle, body), positive = food.
  if (v > 0) {
    el.style.background = "rgba(157, 222, 175," + (0.25 + (0.75 * v) / 127).toFixed(3) + ")";
  } else if (v < 0) {
    el.style.background = "rgba(245, 197, 66," + (0.12 + (0.78 * -v) / 127).toFixed(3) + ")";
  } else {
    el.style.background = "";
  }
}

function foodArrow(dx, dy) {
  if (dx === 0 && dy === 0) return t("ha.noFood");
  // Heading frame: negative y is straight ahead (shown as up).
  const a = Math.atan2(dx, -dy); // 0 = ahead, +pi/2 = right
  const idx = ((Math.round(a / (Math.PI / 4)) % 8) + 8) % 8;
  return ["↑", "↗", "→", "↘", "↓", "↙", "←", "↖"][idx];
}

function paintMind() {
  const n = traceSteps.length;
  if (!sim || !sim.lastInput || n === 0) {
    $("m-step").textContent = "#0";
    $("m-rel").textContent = "\u2014";
    $("m-world").textContent = "";
    $("m-arrow").textContent = "·";
    return;
  }
  if (n === lastMindKey) return;
  lastMindKey = n;
  const input = sim.lastInput;
  const logits = sim.lastLogits;
  const rel = sim.lastRel;
  const world = sim.lastWorld;
  $("m-step").textContent = "#" + fmtInt(n);
  $("m-arrow").textContent = ARROWS[world];
  $("m-rel").textContent = t("ha.rel" + rel);
  $("m-world").textContent = " · " + t("ha.w" + world);

  // 4 score bars
  const bars = $("m-bars").children;
  let lo = Infinity;
  let hi = -Infinity;
  for (const v of logits) {
    if (v < lo) lo = v;
    if (v > hi) hi = v;
  }
  const span = hi - lo || 1;
  for (let k = 0; k < 4; k++) {
    const row = bars[k];
    row.classList.toggle("on", k === rel);
    row.querySelector("i").style.width = (6 + (94 * (logits[k] - lo)) / span).toFixed(1) + "%";
    row.querySelector("code").textContent = fmtInt(logits[k]);
  }

  // 9x9 local view
  const cells = $("m-local").children;
  for (let i = 0; i < 81; i++) heat(cells[i], input[i]);

  $("m-food").textContent = foodArrow(input[145], input[146]);
  const fl = $("m-flood").children;
  for (let k = 0; k < 3; k++) fl[k].style.height = Math.max(4, (input[147 + k] / 127) * 100) + "%";
  $("m-tail").textContent = input[150] > 0 ? t("ha.yes") : t("ha.no");
  $("m-dry").textContent = t("ha.dryN", { n: input[151] * 2 });

  // hidden activations (same integer forward pass the contract runs)
  const fwd = E.forward(model, input);
  const h1 = $("m-h1").children;
  for (let j = 0; j < h1.length; j++) h1[j].style.opacity = (0.08 + (0.92 * fwd.h1[j]) / 127).toFixed(3);
  const h2 = $("m-h2").children;
  for (let j = 0; j < h2.length; j++) h2[j].style.opacity = (0.08 + (0.92 * fwd.h2[j]) / 127).toFixed(3);

  if ($("ha-raw").open) paintRaw();
}

function paintRaw() {
  const grid = $("raw-in");
  if (!sim || !sim.lastInput) {
    $("raw-out").textContent = "\u2014";
    return;
  }
  const cells = grid.children;
  for (let i = 0; i < 153; i++) cells[i].textContent = String(sim.lastInput[i]);
  $("raw-out").textContent =
    sim.lastLogits.join("  ") + "  \u2192  " + t("ha.rel" + sim.lastRel);
}

function paint() {
  if (!sim || !board) return;
  const st = sim.state;
  board.paint({ obst: st.obst, snake: st.snake, food: st.food });
  paintStatus();
  paintMind();
}

function paintVerify() {
  const out = $("v-out");
  if (!verifyView) {
    out.hidden = true;
    return;
  }
  out.hidden = false;
  out.className = "ha-verify-out " + (verifyView.cls || "");
  out.textContent = "";
  const v = verifyView;
  const line = (text, cls) => {
    const p = document.createElement("div");
    if (cls) p.className = cls;
    p.textContent = text;
    out.appendChild(p);
  };
  if (v.kind === "busy") line(t("ha.verifying"));
  else if (v.kind === "none") line(t("ha.vNone"));
  else if (v.kind === "err") line(t("ha.vErr", { msg: v.msg }));
  else if (v.kind === "drive") line(t("ha.driveOn", { n: fmtInt(v.n) }), "ok");
  else if (v.kind === "driveStop") line(t("ha.driveStop", { msg: v.msg }));
  else if (v.kind === "result") {
    line(t("ha.vChain"), "muted");
    const c = document.createElement("code");
    c.textContent = v.chain.join("  ");
    out.appendChild(c);
    if (v.ok) line(t("ha.vOk"), "ok");
    else line(t("ha.vBad", { chain: v.chain.join(","), local: v.local.join(",") }), "bad");
    line(
      v.gas
        ? t("ha.vMeta", { step: fmtInt(v.step), block: v.block ? fmtInt(v.block) : "?", gas: fmtInt(v.gas), ms: v.ms })
        : t("ha.vMetaNoGas", { step: fmtInt(v.step), block: v.block ? fmtInt(v.block) : "?", ms: v.ms }),
      "muted",
    );
  }
}

// ---------- game loop ----------
// Record every decision (including the fatal one) for the downloadable hash
// package. Step numbers are 0-based decision indices, matching the Python
// reference trace: a game of N successful steps has N + 1 entries.
function stepRecorded() {
  const stepIndex = sim.state.steps;
  const headCell = sim.state.snake[0];
  const scoreBefore = sim.state.score;
  const r = sim.step();
  traceSteps.push({
    step: stepIndex,
    input: sim.lastInput.slice(),
    logits: sim.lastLogits.slice(),
    relativeAction: sim.lastRel,
    relativeActionName: E.relName(sim.lastRel, "en"),
    worldDirection: sim.lastWorld,
    worldDirectionName: WORLD_NAMES[sim.lastWorld],
    head: [headCell & 31, headCell >> 5],
    ate: sim.state.score > scoreBefore,
    score: sim.state.score,
    trajHash: hex(sim.trajHash),
  });
  return r;
}

function stepOnce() {
  if (!sim || sim.done) {
    stopTimer();
    return;
  }
  stepRecorded();
  if (sim.done) stopTimer();
  requestPaint();
}

function startTimer() {
  stopTimer();
  if (chainDrive) return;
  timer = setInterval(stepOnce, SPEEDS[speedIdx].ms);
}
function stopTimer() {
  if (timer) {
    clearInterval(timer);
    timer = null;
  }
}

function openingOf(st) {
  let obstacleCount = 0;
  for (let i = 0; i < st.obst.length; i++) if (st.obst[i]) obstacleCount += 1;
  const heading = E.facingOf(st);
  return {
    obstacleCount,
    initialHeading: heading,
    initialHeadingName: WORLD_NAMES[heading],
    snakeStart: st.snake.slice(0, 3).map((c) => [c & 31, c >> 5]),
    firstFood: st.food >= 0 ? [st.food & 31, st.food >> 5] : null,
    fur: st.fur,
  };
}

function startLive(seedBytes) {
  if (!model) return;
  stopTimer();
  gen += 1;
  skipping = false;
  driveBusy = false;
  sim = E.createSimulator(seedBytes, model);
  traceSteps = [];
  traceOpening = openingOf(sim.state);
  lastMindKey = -1;
  driveCount = 0;
  verifyView = null;
  paintVerify();
  currentSeedHex = hex(seedBytes);
  $("d-seed").textContent = shortHash(currentSeedHex);
  $("d-seed").title = currentSeedHex;
  $("d-model").textContent = shortHash(modelHashHex);
  $("d-model").title = modelHashHex;
  $("d-resulthash").textContent = "\u2014";
  $("d-resulthash").title = "";
  paused = false;
  paint();
  paintMind();
  if (chainDrive) driveLoop();
  else startTimer();
}

function setPaused(p) {
  if (!sim || sim.done) return;
  paused = p;
  if (paused) stopTimer();
  else if (chainDrive) driveLoop();
  else startTimer();
  paintStatus();
}

// ---------- on-chain ----------
async function driveStep() {
  // One move whose scores come from HahaAgent.infer on BSC, checked against
  // the browser engine before the move is played.
  const myGen = gen;
  const obs = new Int32Array(E.IN_DIM);
  E.encode(sim.state, obs);
  const input = Array.from(obs);
  const local = E.forward(model, obs).logits;
  const res = await chainInfer(input, false);
  if (myGen !== gen || !sim || sim.done) return "stale";
  if (!sameLogits(res.logits, local)) {
    verifyView = {
      kind: "result",
      ok: false,
      chain: res.logits.map(String),
      local: local.map(String),
      step: traceSteps.length + 1,
      ms: res.ms,
    };
    return "mismatch";
  }
  stepRecorded();
  driveCount += 1;
  return "ok";
}

async function driveLoop() {
  if (driveBusy) return;
  driveBusy = true;
  const myGen = gen;
  try {
    while (chainDrive && !paused && sim && !sim.done && myGen === gen) {
      const t0 = performance.now();
      const r = await driveStep();
      if (r === "stale") break;
      if (r === "mismatch") {
        stopDrive(null);
        break;
      }
      verifyView = { kind: "drive", n: driveCount };
      paintVerify();
      requestPaint();
      const wait = 250 - (performance.now() - t0);
      if (wait > 0) await new Promise((res) => setTimeout(res, wait));
    }
  } catch (e) {
    if (myGen === gen) stopDrive(String((e && e.message) || e));
  } finally {
    if (myGen === gen) driveBusy = false;
  }
}

function stopDrive(msg) {
  chainDrive = false;
  $("opt-chain").checked = false;
  if (msg) verifyView = { kind: "driveStop", msg };
  paintVerify();
  if (sim && !sim.done && !paused) startTimer();
}

async function verifyCurrent() {
  if (!sim || traceSteps.length === 0) {
    verifyView = { kind: "none" };
    paintVerify();
    return;
  }
  if (!sim.done && !paused && !chainDrive) setPaused(true);
  const last = traceSteps[traceSteps.length - 1];
  const step = traceSteps.length;
  const myGen = gen;
  verifyView = { kind: "busy" };
  paintVerify();
  $("btn-verify").disabled = true;
  try {
    const res = await chainInfer(last.input, true);
    if (myGen !== gen) return;
    verifyView = {
      kind: "result",
      ok: sameLogits(res.logits, last.logits),
      chain: res.logits.map(String),
      local: last.logits.map(String),
      step,
      ms: res.ms,
      block: res.block,
      gas: res.gas,
    };
  } catch (e) {
    if (myGen !== gen) return;
    verifyView = { kind: "err", msg: String((e && e.message) || e) };
  } finally {
    $("btn-verify").disabled = false;
    paintVerify();
  }
}

// ---------- static UI built once ----------
function buildUi() {
  const bars = $("m-bars");
  for (let k = 0; k < 4; k++) {
    const row = document.createElement("div");
    row.className = "ha-bar-row";
    const lab = document.createElement("span");
    lab.setAttribute("data-i18n", "ha.rel" + k);
    lab.textContent = t("ha.rel" + k);
    const track = document.createElement("div");
    track.className = "ha-track";
    track.appendChild(document.createElement("i"));
    const val = document.createElement("code");
    val.textContent = "\u2014";
    row.append(lab, track, val);
    bars.appendChild(row);
  }
  const local = $("m-local");
  for (let i = 0; i < 81; i++) {
    const c = document.createElement("i");
    if (i === 40) c.className = "head";
    local.appendChild(c);
  }
  for (const [id, n] of [["m-h1", 96], ["m-h2", 56]]) {
    const el = $(id);
    for (let j = 0; j < n; j++) el.appendChild(document.createElement("i"));
  }
  const raw = $("raw-in");
  for (let i = 0; i < 153; i++) {
    const c = document.createElement("span");
    c.className = "io-num-cell";
    raw.appendChild(c);
  }
  buildNetSvg();
}

function buildNetSvg() {
  const svg = $("ha-netsvg");
  if (!svg) return;
  const NS = "http://www.w3.org/2000/svg";
  const cols = [
    { x: 40, n: 11, label: "153" },
    { x: 160, n: 9, label: "96" },
    { x: 280, n: 7, label: "56" },
    { x: 380, n: 4, label: "4" },
  ];
  const top = 18;
  const bottom = 186;
  const pts = cols.map((c) => {
    const out = [];
    const gap = (bottom - top) / Math.max(1, c.n - 1);
    const off = c.n === 4 ? (bottom - top - gap * 0.45 * 3) / 2 : 0;
    for (let i = 0; i < c.n; i++) out.push([c.x, c.n === 4 ? top + off + i * gap * 0.45 : top + i * gap]);
    return out;
  });
  const g = document.createElementNS(NS, "g");
  g.setAttribute("stroke", "#f5c542");
  g.setAttribute("stroke-opacity", "0.16");
  g.setAttribute("stroke-width", "0.7");
  for (let L = 0; L < 3; L++) {
    for (const a of pts[L]) {
      for (const b of pts[L + 1]) {
        const ln = document.createElementNS(NS, "line");
        ln.setAttribute("x1", a[0]);
        ln.setAttribute("y1", a[1]);
        ln.setAttribute("x2", b[0]);
        ln.setAttribute("y2", b[1]);
        g.appendChild(ln);
      }
    }
  }
  svg.appendChild(g);
  pts.forEach((col, L) => {
    col.forEach((p) => {
      const c = document.createElementNS(NS, "circle");
      c.setAttribute("cx", p[0]);
      c.setAttribute("cy", p[1]);
      c.setAttribute("r", L === 3 ? 7 : 5);
      c.setAttribute("fill", L === 3 ? "#f5c542" : "#141414");
      c.setAttribute("stroke", "#f5c542");
      c.setAttribute("stroke-width", "1.4");
      svg.appendChild(c);
    });
    const tx = document.createElementNS(NS, "text");
    tx.setAttribute("x", cols[L].x);
    tx.setAttribute("y", 212);
    tx.setAttribute("text-anchor", "middle");
    tx.setAttribute("fill", "#ffd56a");
    tx.setAttribute("font-size", "15");
    tx.setAttribute("font-weight", "700");
    tx.textContent = cols[L].label;
    svg.appendChild(tx);
  });
  ["↑", "→", "↓", "←"].forEach((a, i) => {
    const p = pts[3][i];
    const tx = document.createElementNS(NS, "text");
    tx.setAttribute("x", p[0] + 14);
    tx.setAttribute("y", p[1] + 5);
    tx.setAttribute("fill", "#c4b5a0");
    tx.setAttribute("font-size", "12");
    tx.textContent = ["S", "R", "B", "L"][i];
    svg.appendChild(tx);
  });
}

function toast(msg) {
  if (window.HahaUI && HahaUI.toast) HahaUI.toast(msg);
}
function copy(text) {
  const done = () => toast(t("ha.copied"));
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(done).catch(() => {});
  } else {
    const ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand("copy");
      done();
    } catch (e) {}
    ta.remove();
  }
}

// ---------- events ----------
$("seed-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const parsed = parseSeed($("seed-in").value);
  $("seed-in").value = hex(parsed.seed);
  seedSrc = parsed.src;
  paintSeedSrc();
  startLive(parsed.seed);
});

function newRandomGame() {
  const b = randomSeedBytes();
  $("seed-in").value = hex(b);
  seedSrc = { kind: "rand" };
  paintSeedSrc();
  startLive(b);
}
$("seed-rand").addEventListener("click", newRandomGame);
$("btn-new").addEventListener("click", newRandomGame);
$("ha-over-new").addEventListener("click", newRandomGame);

$("copy-seed").addEventListener("click", () => {
  if (currentSeedHex) copy(currentSeedHex);
});
$("copy-input").addEventListener("click", () => {
  if (sim && sim.lastInput) copy(inferCalldata(sim.lastInput));
});
document.querySelectorAll("#hahaagent-page [data-copy]").forEach((b) => {
  b.addEventListener("click", () => copy(b.getAttribute("data-copy")));
});

$("btn-pause").addEventListener("click", () => setPaused(!paused));

$("btn-step").addEventListener("click", async () => {
  if (!sim || sim.done || skipping) return;
  if (!paused) setPaused(true);
  if (chainDrive) {
    if (driveBusy) return;
    driveBusy = true;
    const myGen = gen;
    try {
      const r = await driveStep();
      if (r === "mismatch") stopDrive(null);
      else if (r === "ok") verifyView = { kind: "drive", n: driveCount };
    } catch (e) {
      stopDrive(String((e && e.message) || e));
    } finally {
      if (myGen === gen) driveBusy = false;
      paintVerify();
      requestPaint();
    }
    return;
  }
  stepRecorded();
  requestPaint();
});

$("btn-speed").addEventListener("click", () => {
  speedIdx = (speedIdx + 1) % SPEEDS.length;
  $("btn-speed").textContent = SPEEDS[speedIdx].label;
  if (sim && !sim.done && !paused && !chainDrive) startTimer();
});

// Skip to the end in chunks so the page stays responsive.
$("btn-skip").addEventListener("click", () => {
  if (!sim || sim.done || skipping) return;
  if (chainDrive) stopDrive(null);
  stopTimer();
  skipping = true;
  const myGen = gen;
  const chunk = () => {
    if (myGen !== gen) return;
    if (!sim || sim.done) {
      skipping = false;
      paint();
      return;
    }
    for (let i = 0; i < 200 && !sim.done; i++) stepRecorded();
    paint();
    if (!sim.done) setTimeout(chunk, 0);
    else skipping = false;
  };
  chunk();
});

$("opt-chain").addEventListener("change", (e) => {
  chainDrive = e.target.checked;
  if (chainDrive) {
    stopTimer();
    verifyView = { kind: "busy" };
    paintVerify();
    if (sim && !sim.done && !paused) driveLoop();
  } else {
    verifyView = null;
    paintVerify();
    if (sim && !sim.done && !paused) startTimer();
  }
});

$("btn-verify").addEventListener("click", verifyCurrent);

$("ha-raw").addEventListener("toggle", () => {
  if ($("ha-raw").open) paintRaw();
});

// Download the hash package for verification: seed + opening + every step's
// input/logits/action/trajHash + the final result (with board and resultHash
// when the game is over). Same format as the Python reference trace.
$("download-trace").addEventListener("click", () => {
  if (!sim) return;
  const r = sim.done ? sim.result() : null;
  const pkg = {
    description:
      "HahaAgent live game hash package. Replay the steps from the seed with the HahaAgentV6 model to verify every trajHash and the resultHash.",
    model: "HahaAgentV6",
    architecture: "153→96→56→4",
    params: 20444,
    modelHash: modelHashHex,
    game: {
      seed: currentSeedHex,
      finished: sim.done,
      opening: traceOpening,
      steps: traceSteps,
      result: r
        ? {
            score: r.score,
            length: r.length,
            steps: r.steps,
            gameTimeSec: r.gameTime,
            outcome: r.outcome,
            outcomeZh: OUTCOME_ZH[r.outcome] || "—",
            fatal: r.fatal,
            fatalDirection: r.fatal === 255 ? "none" : WORLD_NAMES[r.fatal],
            finalHead: [r.snake[0] & 31, r.snake[0] >> 5],
            finalFood: r.food >= 0 ? [r.food & 31, r.food >> 5] : null,
            board: Array.from(r.board),
            resultHash: hex(r.resultHash),
            trajHash: hex(r.trajHash),
          }
        : null,
    },
  };
  const blob = new Blob([JSON.stringify(pkg, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "hahaagent-trace-" + currentSeedHex.slice(2, 10) + ".json";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

if (window.HahaI18n && HahaI18n.onChange) {
  HahaI18n.onChange(() => {
    lastMindKey = -1;
    paintSeedSrc();
    paint();
    paintVerify();
    if ($("ha-raw").open) paintRaw();
  });
}

// Test hook (read-only): lets automated checks replay seeds with this page's engine.
window.__hahaAgent = {
  get sim() {
    return sim;
  },
  get traceSteps() {
    return traceSteps;
  },
  start: (seedHex) => startLive(E.hexToBytes(seedHex)),
  pause: () => setPaused(true),
};

// ---------- boot ----------
buildUi();
$("btn-speed").textContent = SPEEDS[speedIdx].label;
fetch(MODEL_URL)
  .then((r) => {
    if (!r.ok) throw new Error(r.status);
    return r.json();
  })
  .then((w) => {
    model = E.createModel(w);
    modelHashHex = E.bytesToHex(E.modelHashOf(w));
    if (modelHashHex !== EXPECTED_MODEL_HASH) {
      seedSrc = { kind: "error", key: "ha.errHash" };
      paintSeedSrc();
      return;
    }
    board = mountBoard($("ha-board"), 2);
    newRandomGame();
  })
  .catch(() => {
    seedSrc = { kind: "error", key: "ha.errLoad" };
    paintSeedSrc();
  });
