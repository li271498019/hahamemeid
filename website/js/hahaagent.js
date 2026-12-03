/**
 * HahaAgent livestream page (Phase 1, demo).
 * Loads the HahaAgentV6 weights, plays a live game from a random seed at 4 steps/s
 * with the local int8 model, and shows the live trajectory hash.
 * No NFT. HahaAgent is deployed on BNB Chain mainnet (addresses in
 * hahaagent.html); the livestream still runs the model locally for now,
 * on-chain infer is the next step. Data comes from on-chain reads and
 * anyone can replay and verify the trajectory hashes.
 */
import * as E from "./hahaagent-engine.js?v=3";
import { mountBoard } from "./hahaagent-render.js";

const $ = (id) => document.getElementById(id);
const MODEL_URL = "/hahachain-model/weights-int8.json";
const EXPECTED_MODEL_HASH =
  "0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550";
const HAHAAGENT_ADDRESS = "0x5EbfAAB62168C4349391ba8c3285320A906dD026";
const HAHAAGENT_WEIGHTS_ADDRESS =
  "0x122d18B815008B8743CaFBC769d037B1a240320A";
const OUTCOME_ZH = { 1: "碰墙", 2: "碰障碍", 3: "碰自身", 4: "通关胜利" };

// Data-panel + I/O-panel labels follow the site language (zh/en).
const HA_I18N = {
  zh: {
    "ha.seed": "种子",
    "ha.modelHash": "模型哈希",
    "ha.score": "分数",
    "ha.length": "长度",
    "ha.steps": "步数",
    "ha.time": "时间",
    "ha.result": "结果",
    "ha.trajHash": "轨迹哈希",
    "ha.resultHash": "终局哈希",
    "ha.dataNote": "数据每步更新；resultHash 终盘时给出。",
    "ha.ioTitle": "轨迹哈希与实时输入输出",
    "ha.latest": "查看最新",
  },
  en: {
    "ha.seed": "SEED",
    "ha.modelHash": "MODEL HASH",
    "ha.score": "SCORE",
    "ha.length": "LENGTH",
    "ha.steps": "STEPS",
    "ha.time": "TIME",
    "ha.result": "RESULT",
    "ha.trajHash": "TRAJ HASH",
    "ha.resultHash": "RESULT HASH",
    "ha.dataNote": "Data updates every step; resultHash is shown at the end.",
    "ha.ioTitle": "TRAJ HASH & Live I/O",
    "ha.latest": "Latest",
  },
};
if (window.HahaI18n) {
  HahaI18n.add("zh", HA_I18N.zh);
  HahaI18n.add("en", HA_I18N.en);
  HahaI18n.apply(document);
}

function currentLang() {
  return window.HahaI18n ? HahaI18n.lang() : "zh";
}
const RAND_NOTE = "32 个真随机字节种子。";

let model = null;
let sim = null;
let timer = null;
const IO_LOG_MAX = 30;
const IO_LOG_MAX_PAUSED = 1200;
let lastLoggedStep = -1;
let followLatest = true;
let skipping = false;
let paused = false;
let speed = 1; // 1 = 4/s, 4 = 16/s
let board = null;
let currentSeedHex = "";
let modelHashHex = "";
let traceSteps = [];
let traceOpening = null;

function randomSeedBytes() {
  const b = new Uint8Array(32);
  crypto.getRandomValues(b);
  return b;
}

function parseSeed(text) {
  const s = String(text || "").trim();
  if (!s) return { seed: randomSeedBytes(), src: "rand" };
  if (/^(0x)?[0-9a-fA-F]{64}$/.test(s))
    return { seed: E.hexToBytes(s), src: "hex" };
  return { seed: E.keccak256(E.utf8(s)), src: "text", text: s };
}

function hex(bytes) {
  return E.bytesToHex(bytes);
}

function shortHash(h) {
  return h.slice(0, 10) + "\u2026" + h.slice(-6);
}

function paint() {
  if (!sim || !board) return;
  const st = sim.state;
  board.paint({ obst: st.obst, snake: st.snake, food: st.food });
  $("d-score").textContent = st.score;
  $("d-length").textContent = st.snake.length;
  $("d-steps").textContent = st.steps;
  $("d-time").textContent = E.fmtClock(Math.floor(st.steps / 4));
  $("ha-bar").style.width = Math.min(100, (st.steps / 12600) * 100) + "%";
  if (sim.done) {
    const r = sim.result();
    $("d-result").textContent = OUTCOME_ZH[r.outcome] || "\u2014";
    $("d-resulthash").textContent = shortHash(hex(r.resultHash));
    $("d-resulthash").title = hex(r.resultHash);
    $("ha-progress-text").textContent =
      "\u7ec8\u76d8 " +
      r.steps +
      " \u6b65\uff0c\u5f97\u5206 " +
      r.score +
      "\uff0c" +
      (OUTCOME_ZH[r.outcome] || "") +
      "\u3002";
    $("btn-pause").textContent = "\u5df2\u7ed3\u675f";
    $("btn-pause").disabled = true;
  } else {
    $("d-result").textContent = "\u76f4\u64ad\u4e2d";
    $("ha-progress-text").textContent =
      "\u76f4\u64ad " + st.steps + " \u6b65\uff0c\u5f97\u5206 " + st.score + "\u3002";
  }

  // Real-time I/O log (one entry per new step).
  if (sim.state.steps !== lastLoggedStep && sim.lastInput && sim.lastLogits) {
    lastLoggedStep = sim.state.steps;
    appendIoLine(sim);
  }
}

function ioRow(label, text, isCode) {
  const row = document.createElement("div");
  row.className = "io-line";
  const lab = document.createElement("span");
  lab.textContent = label;
  row.appendChild(lab);
  const val = document.createElement(isCode ? "code" : "span");
  val.textContent = text;
  row.appendChild(val);
  return row;
}

// Input as a 9 x 17 aligned grid (153 = 9 x 17). Each number is a cell,
// right-aligned in a monospace font so the columns line up.
function inputGrid(numbers) {
  const grid = document.createElement("div");
  grid.className = "io-input-grid";
  for (const n of numbers) {
    const cell = document.createElement("span");
    cell.className = "io-num-cell";
    cell.textContent = String(n);
    grid.appendChild(cell);
  }
  return grid;
}

function appendIoLine(sim) {
  const log = $("ha-io-log");
  if (!log || !sim.lastInput || !sim.lastLogits) return;
  const lang = currentLang();
  const entry = document.createElement("div");
  entry.className = "io-entry";
  const num = document.createElement("b");
  num.className = "io-num";
  num.textContent = "#" + String(sim.state.steps).padStart(3, "0");
  entry.appendChild(num);
  entry.appendChild(ioRow(lang === "en" ? "TRAJ HASH" : "轨迹哈希", hex(sim.trajHash), true));
  const inBlock = document.createElement("div");
  inBlock.className = "io-input-block";
  const inLab = document.createElement("span");
  inLab.className = "io-input-label";
  inLab.textContent = lang === "en" ? "CONTRACT IN" : "合约输入";
  inBlock.appendChild(inLab);
  inBlock.appendChild(inputGrid(sim.lastInput));
  entry.appendChild(inBlock);
  entry.appendChild(ioRow(lang === "en" ? "CONTRACT OUT" : "合约输出", sim.lastLogits.join(" ") + " → " + E.relName(sim.lastRel, lang), false));
  log.appendChild(entry);
  // Trim old entries. While the user has scrolled up to read, keep up to 1200
  // entries (5 minutes of buffer at 4 steps/s) so the entry they are reading
  // is not deleted; when following the latest, trim back to 30. When an entry
  // is removed from the top, pre-compensate scrollTop by its height BEFORE
  // removing it, otherwise the log shrinks, the browser clamps scrollTop to
  // the bottom, and follow resumes.
  const cap = followLatest ? IO_LOG_MAX : IO_LOG_MAX_PAUSED;
  while (log.querySelectorAll(".io-entry").length > cap) {
    const first = log.querySelector(".io-entry");
    if (!first) break;
    const h = first.offsetHeight || 0;
    if (!followLatest && h > 0) log.scrollTop = Math.max(0, log.scrollTop - h);
    first.remove();
  }
  if (followLatest) log.scrollTop = log.scrollHeight;
}

function stepOnce() {
  if (!sim || sim.done) {
    stopTimer();
    return;
  }
  stepRecorded();
  paint();
  if (sim.done) stopTimer();
}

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
    worldDirectionName: ["up", "right", "down", "left"][sim.lastWorld],
    head: [headCell & 31, headCell >> 5],
    ate: sim.state.score > scoreBefore,
    score: sim.state.score,
    trajHash: hex(sim.trajHash),
  });
  return r;
}

function openingOf(st) {
  let obstacleCount = 0;
  for (let i = 0; i < st.obst.length; i++) if (st.obst[i]) obstacleCount += 1;
  const heading = E.facingOf(st);
  return {
    obstacleCount,
    initialHeading: heading,
    initialHeadingName: ["up", "right", "down", "left"][heading],
    snakeStart: st.snake.slice(0, 3).map((c) => [c & 31, c >> 5]),
    firstFood: st.food >= 0 ? [st.food & 31, st.food >> 5] : null,
    fur: st.fur,
  };
}

function startTimer() {
  stopTimer();
  timer = setInterval(stepOnce, speed === 1 ? 250 : 62);
}

function stopTimer() {
  if (timer) {
    clearInterval(timer);
    timer = null;
  }
}

function startLive(seedBytes) {
  if (!model) return;
  stopTimer();
  skipping = false;
  sim = E.createSimulator(seedBytes, model);
  traceSteps = [];
  traceOpening = openingOf(sim.state);
  lastLoggedStep = -1;
  const log = $("ha-io-log");
  if (log) { log.querySelectorAll(".io-entry").forEach((el) => el.remove()); }
  followLatest = true;
  const latestBtn = $("ha-latest");
  if (latestBtn) latestBtn.hidden = true;
  currentSeedHex = hex(seedBytes);
  $("d-seed").textContent = shortHash(currentSeedHex);
  $("d-seed").title = currentSeedHex;
  $("d-model").textContent = shortHash(modelHashHex);
  $("d-model").title = modelHashHex;
  $("d-resulthash").textContent = "\u2014";
  $("d-resulthash").title = "";
  $("btn-pause").disabled = false;
  $("btn-pause").textContent = "\u6682\u505c";
  paused = false;
  paint();
  startTimer();
}

function copy(text) {
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).catch(() => {});
  } else {
    const ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand("copy");
    } catch (e) {}
    ta.remove();
  }
}

$("seed-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const parsed = parseSeed($("seed-in").value);
  $("seed-in").value = hex(parsed.seed);
  $("seed-src").textContent =
    parsed.src === "text"
      ? "\u79cd\u5b50\u6765\u81ea\u6587\u5b57\u201c" +
        (parsed.text.length > 40
          ? parsed.text.slice(0, 40) + "\u2026"
          : parsed.text) +
        "\u201d\u7684 keccak256\u3002"
      : parsed.src === "hex"
        ? "\u79cd\u5b50\u6765\u81ea\u8f93\u5165\u7684 64 \u4f4d\u5341\u516d\u8fdb\u5236\u3002"
        : RAND_NOTE;
  startLive(parsed.seed);
});

$("seed-rand").addEventListener("click", () => {
  const b = randomSeedBytes();
  $("seed-in").value = hex(b);
  $("seed-src").textContent = RAND_NOTE;
  startLive(b);
});

$("copy-seed").addEventListener("click", () => {
  if (currentSeedHex) copy(currentSeedHex);
});

// Download the hash package for verification: seed + opening + every step's
// input/logits/action/trajHash + the final result (with board and resultHash
// when the game is over). Same format as the Python reference trace, so the
// package can be replayed and every hash recomputed offline.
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
            fatalDirection:
              r.fatal === 255 ? "none" : ["up", "right", "down", "left"][r.fatal],
            finalHead: [r.snake[0] & 31, r.snake[0] >> 5],
            finalFood: r.food >= 0 ? [r.food & 31, r.food >> 5] : null,
            board: Array.from(r.board),
            resultHash: hex(r.resultHash),
            trajHash: hex(r.trajHash),
          }
        : null,
    },
  };
  const blob = new Blob([JSON.stringify(pkg, null, 2)], {
    type: "application/json",
  });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "hahaagent-trace-" + currentSeedHex.slice(2, 10) + ".json";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

$("btn-pause").addEventListener("click", () => {
  if (!sim || sim.done) return;
  if (paused) {
    paused = false;
    $("btn-pause").textContent = "\u6682\u505c";
    startTimer();
  } else {
    paused = true;
    $("btn-pause").textContent = "\u7ee7\u7eed";
    stopTimer();
  }
});

$("btn-speed").addEventListener("click", () => {
  speed = speed === 1 ? 4 : 1;
  $("btn-speed").textContent = speed === 1 ? "1x (4/s)" : "4x (16/s)";
  if (sim && !sim.done && !paused) startTimer();
});

// Skip to final in chunks so the page stays responsive.
$("btn-skip").addEventListener("click", () => {
  if (!sim || sim.done || skipping) return;
  stopTimer();
  skipping = true;
  const chunk = () => {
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

$("btn-new").addEventListener("click", () => {
  const b = randomSeedBytes();
  $("seed-in").value = hex(b);
  $("seed-src").textContent = RAND_NOTE;
  startLive(b);
});

// Log follow: when the user scrolls the log up, stop auto-scrolling so they
// can read; show a "view latest" button to jump back to the newest entry.
const ioLog = $("ha-io-log");
const latestBtn = $("ha-latest");
function ioAtBottom() {
  if (!ioLog) return true;
  return ioLog.scrollHeight - ioLog.scrollTop - ioLog.clientHeight < 24;
}
if (ioLog) {
  ioLog.addEventListener("scroll", () => {
    followLatest = ioAtBottom();
    if (latestBtn) latestBtn.hidden = followLatest;
  });
}
if (latestBtn) {
  latestBtn.addEventListener("click", () => {
    followLatest = true;
    latestBtn.hidden = true;
    if (ioLog) ioLog.scrollTop = ioLog.scrollHeight;
  });
}

// Boot: load the HahaAgentV6 weights, verify modelHash, then auto-start a random game.
fetch(MODEL_URL)
  .then((r) => {
    if (!r.ok) throw new Error(r.status);
    return r.json();
  })
  .then((w) => {
    model = E.createModel(w);
    modelHashHex = E.bytesToHex(E.modelHashOf(w));
    if (modelHashHex !== EXPECTED_MODEL_HASH) {
      $("seed-src").textContent =
        "\u6743\u91cd modelHash \u4e0d\u7b26\uff0c\u9875\u9762\u5df2\u505c\u6b62\u3002\u8bf7\u68c0\u67e5 hahachain-model/weights-int8.json\u3002";
      return;
    }
    $("d-model").textContent = shortHash(modelHashHex);
    $("d-model").title = modelHashHex;
    board = mountBoard($("ha-board"), 2);
    const b = randomSeedBytes();
    $("seed-in").value = hex(b);
    $("seed-src").textContent = RAND_NOTE;
    startLive(b);
  })
  .catch(() => {
    $("seed-src").textContent =
      "\u6743\u91cd\u52a0\u8f7d\u5931\u8d25\u3002\u8bf7\u68c0\u67e5 hahachain-model/weights-int8.json\u3002";
  });
