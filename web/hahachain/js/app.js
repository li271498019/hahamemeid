/**
 * HahaChain companion UI.
 * Views: explorer, block replay, unminted mint hub, leaderboard, protocol.
 * Mining and verification go through hahachain-adapter.js only.
 */
import * as E from "./engine.js";
import { mountBoard, paintMark } from "./render.js";
import { EXPECTED_IFACE, createSession, endpointUrl } from "./hahachain-adapter.js";
import { resolvedConfig } from "./hahachain-config.js";

const I18N = {
  zh: {
    "tab.explorer": "链浏览器",
    "tab.block": "区块详情",
    "tab.mint": "铸造",
    "tab.board": "排行榜",
    "tab.proto": "模型与接口",
    lede: "每一块都是一局金色像素狗。左边正在以 4 步/秒出块，右边是已经接上的链。点任何一块，浏览器会用同一套 int8 模型把整局重放一遍。",
    foot: "HahaChain · HahaChainModel int8 · 11,684 参数 · 4 步/秒 · 通关 12,600 步 · 创世块是 #00001",
    miningNow: "MINING NOW",
    miningNowSub: "正在出块",
    confirmed: "CONFIRMED",
    confirmedSub: "已确认",
    miningLive: "MINING LIVE",
    paused: "PAUSED",
    score: "得分",
    length: "长度",
    "hud.title": "LIVE BLOCK HEADER",
    "hud.height": "HEIGHT",
    "hud.prev": "PREV HASH",
    "hud.seed": "SEED",
    "hud.model": "MODEL HASH",
    "hud.score": "SCORE",
    "hud.length": "LENGTH",
    "hud.steps": "STEPS",
    "hud.time": "TIME",
    "hud.anchor": "BSC ANCHOR",
    "hud.action": "ACTION",
    "ctl.pause": "Pause",
    "ctl.1": "1x (4/s)",
    "ctl.4": "4x",
    "ctl.skip": "Skip to Final",
    "kpi.tip": "链尖",
    "kpi.mining": "正在出块",
    "kpi.avg": "平均得分",
    "kpi.max": "最高得分",
    "kpi.clear": "通关局",
    "kpi.unminted": "未铸造",
    recent: "最近区块",
    searchPh: "搜索 #高度 或哈希",
    "th.height": "HEIGHT",
    "th.hash": "BLOCK HASH",
    "th.score": "SCORE",
    "th.len": "LENGTH",
    "th.steps": "STEPS",
    "th.time": "TIME",
    "th.result": "RESULT",
    "th.mint": "MINT",
    "th.prev": "PREV",
    emptySearch: "没有匹配的区块。",
    "pill.unminted": "UNMINTED",
    "pill.minted": "MINTED",
    genesis: "GENESIS",
    verifying: "重放验真中…",
    verified: "VERIFIED ✓",
    mismatch: "MISMATCH",
    verifiedNote: "浏览器用 HahaChainModel 从 seed 重放，replayed stateRoot 等于区块 stateRoot，且 prevHash 等于父块 blockHash。",
    mismatchNote: "重放结果和区块头不一致。",
    liveNote: "这一块还在出块。终盘校验会在它最终化之后运行。",
    missing: "链上还没有这个高度。",
    "check.root": "stateRoot",
    "check.parent": "prevHash",
    "check.block": "blockHash",
    "check.fields": "score/steps",
    replayStep: "回放帧",
    "nft.model": "HahaChainModel",
    "mint.title": "未铸造区块",
    "mint.lede": "只列出已经终局、Keeper 验过、还没被铸造的块。持有 .ai 的地址按先到先得调用 mintBlock。",
    "sort.latest": "最新",
    "sort.score": "最高分",
    "sort.long": "最长存活",
    "sort.clear": "通关",
    "mint.panel": "铸造面板",
    "mint.agent": ".ai 名字",
    "mint.cmd": "Agent 铸造命令",
    "mint.data": "合约调用",
    "mint.copyCmd": "复制命令",
    "mint.copyData": "复制 calldata",
    "mint.call": "mintBlock(height)",
    "mint.pending": "合约还是 Pending Mainnet Deploy。调用已接到 customMintHandler；现在它会把 calldata 留在这里，不会发送交易。",
    "mint.called": "customMintHandler 已返回。",
    "mint.none": "这个筛选下没有未铸造区块。",
    "mint.open": "打开重放",
    copied: "已复制",
    "board.score": "最高得分",
    "board.long": "最长存活",
    "board.clear": "通关（12,600 步）",
    "board.people": "铸造者与 Keeper",
    "board.minters": "Top Minters",
    "board.keepers": "Top Keepers",
    "board.noClear": "还没有通关局。活满 12,600 步会记在这里。",
    "board.noMint": "还没有铸造。铸造页对 .ai 持有人按先到先得开放。",
    "proto.title": "HahaChainModel",
    "proto.arch": "结构",
    "proto.params": "参数",
    "proto.hash": "当前 MODEL HASH",
    "proto.weights": "权重",
    "proto.mode": "连接",
    "proto.contracts": "合约",
    "proto.pending": "Pending Mainnet Deploy",
    "proto.header": "区块头",
    "proto.api": "Adapter / API",
    "proto.switch": "从 demo 切到 live",
    "ep.idle": "demo 不发请求",
    "st.demo": "DEMO · 浏览器出块",
    "st.ok": "LIVE · 已连接",
    "st.bad": "LIVE · 未连接",
    "st.warn": "LIVE · 降级",
    "outcome.live": "出块中",
    "link.genesis": "GENESIS",
    "steps.of": " / 12,600",
  },
  en: {
    "tab.explorer": "Explorer",
    "tab.block": "Block",
    "tab.mint": "Mint",
    "tab.board": "Board",
    "tab.proto": "Protocol",
    lede: "Each block is one game of the gold pixel dog. The left edge is mining at 4 steps/sec. The right edge is the confirmed chain. Open any block and the browser replays it with the same int8 model.",
    foot: "HahaChain · HahaChainModel int8 · 11,684 params · 4 steps/s · clear at 12,600 · genesis is #00001",
    miningNow: "MINING NOW",
    miningNowSub: "live",
    confirmed: "CONFIRMED",
    confirmedSub: "chained",
    miningLive: "MINING LIVE",
    paused: "PAUSED",
    score: "score",
    length: "len",
    "hud.title": "LIVE BLOCK HEADER",
    "hud.height": "HEIGHT",
    "hud.prev": "PREV HASH",
    "hud.seed": "SEED",
    "hud.model": "MODEL HASH",
    "hud.score": "SCORE",
    "hud.length": "LENGTH",
    "hud.steps": "STEPS",
    "hud.time": "TIME",
    "hud.anchor": "BSC ANCHOR",
    "hud.action": "ACTION",
    "ctl.pause": "Pause",
    "ctl.1": "1x (4/s)",
    "ctl.4": "4x",
    "ctl.skip": "Skip to Final",
    "kpi.tip": "Tip",
    "kpi.mining": "Mining",
    "kpi.avg": "Avg score",
    "kpi.max": "Best score",
    "kpi.clear": "Cleared",
    "kpi.unminted": "Unminted",
    recent: "Recent blocks",
    searchPh: "Search #height or hash",
    "th.height": "HEIGHT",
    "th.hash": "BLOCK HASH",
    "th.score": "SCORE",
    "th.len": "LENGTH",
    "th.steps": "STEPS",
    "th.time": "TIME",
    "th.result": "RESULT",
    "th.mint": "MINT",
    "th.prev": "PREV",
    emptySearch: "No block matches.",
    "pill.unminted": "UNMINTED",
    "pill.minted": "MINTED",
    genesis: "GENESIS",
    verifying: "Replaying…",
    verified: "VERIFIED ✓",
    mismatch: "MISMATCH",
    verifiedNote: "HahaChainModel replayed the seed. stateRoot matches, and prevHash equals the parent blockHash.",
    mismatchNote: "Replay does not match the header.",
    liveNote: "This block is still mining. The final check runs after it commits.",
    missing: "That height is not on this chain.",
    "check.root": "stateRoot",
    "check.parent": "prevHash",
    "check.block": "blockHash",
    "check.fields": "score/steps",
    replayStep: "Replay frame",
    "nft.model": "HahaChainModel",
    "mint.title": "Unminted blocks",
    "mint.lede": "Final, keeper-verified blocks that nobody has minted. .ai holders call mintBlock first-come.",
    "sort.latest": "Latest",
    "sort.score": "Highest score",
    "sort.long": "Longest survival",
    "sort.clear": "Cleared",
    "mint.panel": "Mint panel",
    "mint.agent": ".ai name",
    "mint.cmd": "Agent mint command",
    "mint.data": "Contract call",
    "mint.copyCmd": "Copy command",
    "mint.copyData": "Copy calldata",
    "mint.call": "mintBlock(height)",
    "mint.pending": "Contracts are still Pending Mainnet Deploy. The button is wired to customMintHandler and does not send a transaction yet.",
    "mint.called": "customMintHandler returned.",
    "mint.none": "Nothing unminted under this filter.",
    "mint.open": "Open replay",
    copied: "Copied",
    "board.score": "Top score",
    "board.long": "Longest survival",
    "board.clear": "Cleared (12,600 steps)",
    "board.people": "Minters & keepers",
    "board.minters": "Top Minters",
    "board.keepers": "Top Keepers",
    "board.noClear": "No cleared game yet. A dog still alive at step 12,600 lands here.",
    "board.noMint": "No mints yet. The mint hub is first-come for .ai holders.",
    "proto.title": "HahaChainModel",
    "proto.arch": "Shape",
    "proto.params": "Params",
    "proto.hash": "Active MODEL HASH",
    "proto.weights": "Weights",
    "proto.mode": "Link",
    "proto.contracts": "Contracts",
    "proto.pending": "Pending Mainnet Deploy",
    "proto.header": "Block header",
    "proto.api": "Adapter / API",
    "proto.switch": "Switch demo to live",
    "ep.idle": "demo sends nothing",
    "st.demo": "DEMO · in-browser",
    "st.ok": "LIVE · connected",
    "st.bad": "LIVE · offline",
    "st.warn": "LIVE · degraded",
    "outcome.live": "mining",
    "link.genesis": "GENESIS",
    "steps.of": " / 12,600",
  },
};

let lang = "zh";
try { lang = localStorage.getItem("hahachain-lang") === "en" ? "en" : "zh"; } catch { /* private mode */ }

let session = null;
let arenaBoard = null;
let replay = null;
let replayTimer = 0;
let openToken = 0;
let mintSort = "latest";
let mintHeight = 0;
let agentName = "";
let lastBlock = 1;

function T(key) {
  return (I18N[lang] && I18N[lang][key]) || I18N.zh[key] || key;
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function applyLang() {
  document.documentElement.lang = lang === "en" ? "en" : "zh-Hans";
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    el.textContent = T(el.getAttribute("data-i18n"));
  });
  const search = document.getElementById("block-search");
  if (search) search.placeholder = T("searchPh");
  const langBtn = document.getElementById("lang-switch");
  if (langBtn) langBtn.textContent = lang === "en" ? "中文" : "EN";
  const titles = {
    explorer: lang === "en" ? "HahaChain · Explorer" : "HahaChain · 链浏览器",
    block: lang === "en" ? "HahaChain · Block" : "HahaChain · 区块详情",
    mint: lang === "en" ? "HahaChain · Mint" : "HahaChain · 铸造",
    leaderboard: lang === "en" ? "HahaChain · Leaderboard" : "HahaChain · 排行榜",
    protocol: lang === "en" ? "HahaChain · Protocol" : "HahaChain · 模型与接口",
  };
  document.title = titles[document.body.dataset.view] || titles.explorer;
}

function outcomeLabel(code) {
  if (!code) return T("outcome.live");
  if (lang === "en") return (E.OUTCOME_NAME[code] || "—").toUpperCase();
  return E.OUTCOME_ZH[code] || "—";
}

function pill(status) {
  if (status === "minted") return `<span class="pill minted">${esc(T("pill.minted"))}</span>`;
  return `<span class="pill unminted">${esc(T("pill.unminted"))}</span>`;
}

function paceLabel() {
  if (!session || session.speed <= 0) return T("paused");
  return "@ " + (E.PACE * session.speed) + "/s";
}

function setText(id, text) {
  const el = document.getElementById(id);
  if (el) el.textContent = text;
}

function statusLabel(st) {
  if (!st || st.api === "demo") return T("st.demo");
  if (st.api === "connected") return T("st.ok");
  if (st.api === "error") return T("st.bad");
  return T("st.warn");
}

function paintStatus() {
  const st = session.status();
  const el = document.getElementById("status-pill");
  el.className = "status-pill" + (st.api === "connected" ? " ok" : st.api === "error" ? " bad" : st.api === "degraded" ? " warn" : "");
  setText("status-text", statusLabel(st));
}

function go(hash) {
  if (location.hash === hash) route();
  else location.hash = hash;
}

function parseRoute() {
  const raw = (location.hash || "#explorer").replace(/^#\/?/, "");
  const match = raw.match(/^block\/(\d+)$/);
  if (match) return { name: "block", height: Number(match[1]) };
  if (raw === "mint" || raw === "unminted") return { name: "mint" };
  if (raw === "leaderboard" || raw === "board") return { name: "leaderboard" };
  if (raw === "protocol" || raw === "model") return { name: "protocol" };
  if (raw === "block") {
    const tip = session.blocks.length ? session.blocks[session.blocks.length - 1].height : 1;
    return { name: "block", height: lastBlock || tip };
  }
  return { name: "explorer" };
}

function show(name) {
  for (const id of ["explorer", "block", "mint", "leaderboard", "protocol"]) {
    document.getElementById("view-" + id).hidden = id !== name;
  }
  document.querySelectorAll("[data-tab]").forEach((btn) => {
    const on = btn.dataset.tab === name;
    btn.setAttribute("aria-current", on ? "page" : "false");
  });
  document.body.dataset.view = name;
  applyLang();
}

function route() {
  const token = ++openToken;
  stopReplay();
  const next = parseRoute();
  document.body.dataset.verify = "";
  if (next.name === "block") {
    openBlock(next.height, token);
    return;
  }
  show(next.name);
  if (next.name === "explorer") renderExplorer();
  else if (next.name === "mint") renderMint();
  else if (next.name === "leaderboard") renderBoard();
  else renderProtocol();
}

function explorerShell() {
  return `
    <div class="strip">
      <div>
        <p class="strip-label">${esc(T("miningNow"))} <em>${esc(T("miningNowSub"))}</em></p>
        <button type="button" class="mining-card" id="mining-card" data-open-block="">
          <div class="live-row"><i class="live-dot"></i><span id="m-pace"></span></div>
          <strong id="m-height">#00000</strong>
          <div class="sub" id="m-status"></div>
          <div class="meter"><i id="m-meter"></i></div>
          <div class="statline"><span>${esc(T("score"))} <b id="m-score">0</b></span><span>${esc(T("length"))} <b id="m-len">3</b></span></div>
          <div class="statline"><span id="m-steps">0</span></div>
          <div class="anchor-line" id="m-anchor"></div>
        </button>
      </div>
      <div class="divider" aria-hidden="true"></div>
      <div>
        <p class="strip-label">${esc(T("confirmed"))} <em>${esc(T("confirmedSub"))}</em></p>
        <div class="chain-scroll"><div class="chain-row" id="chain-row"></div></div>
      </div>
    </div>
    <section class="arena">
      <div class="stage"><canvas id="arena-canvas" aria-label="HahaChain live mining"></canvas></div>
      <div class="hud">
        <h2 data-i18n="hud.title">${esc(T("hud.title"))}</h2>
        <dl class="kv">
          <dt>${esc(T("hud.height"))}</dt><dd id="hud-height"></dd>
          <dt>${esc(T("hud.prev"))}</dt><dd id="hud-prev"></dd>
          <dt>${esc(T("hud.seed"))}</dt><dd id="hud-seed"></dd>
          <dt>${esc(T("hud.model"))}</dt><dd id="hud-model"></dd>
          <dt>${esc(T("hud.score"))}</dt><dd id="hud-score"></dd>
          <dt>${esc(T("hud.length"))}</dt><dd id="hud-len"></dd>
          <dt>${esc(T("hud.steps"))}</dt><dd id="hud-steps"></dd>
          <dt>${esc(T("hud.time"))}</dt><dd id="hud-time"></dd>
          <dt>${esc(T("hud.anchor"))}</dt><dd id="hud-anchor"></dd>
          <dt>${esc(T("hud.action"))}</dt><dd id="hud-action"></dd>
        </dl>
        <div class="controls" id="mine-controls">
          <button type="button" data-speed="0">${esc(T("ctl.pause"))}</button>
          <button type="button" data-speed="1">${esc(T("ctl.1"))}</button>
          <button type="button" data-speed="4">${esc(T("ctl.4"))}</button>
          <button type="button" data-skip="1">${esc(T("ctl.skip"))}</button>
        </div>
      </div>
    </section>
    <div class="kpis" id="kpi-row"></div>
    <section class="panel">
      <div class="toolbar">
        <h2>${esc(T("recent"))}</h2>
        <input id="block-search" spellcheck="false" autocomplete="off" placeholder="${esc(T("searchPh"))}" aria-label="${esc(T("searchPh"))}">
      </div>
      <div class="table-wrap">
        <table class="blocks">
          <thead><tr>
            <th>${esc(T("th.height"))}</th>
            <th>${esc(T("th.hash"))}</th>
            <th>${esc(T("th.score"))}</th>
            <th>${esc(T("th.len"))}</th>
            <th>${esc(T("th.steps"))}</th>
            <th>${esc(T("th.time"))}</th>
            <th>${esc(T("th.result"))}</th>
            <th>${esc(T("th.mint"))}</th>
          </tr></thead>
          <tbody id="block-rows"></tbody>
        </table>
      </div>
    </section>`;
}

function renderExplorer() {
  const root = document.getElementById("view-explorer");
  if (!root.dataset.built) {
    root.dataset.built = "1";
    root.innerHTML = explorerShell();
    arenaBoard = mountBoard(document.getElementById("arena-canvas"), 2);
  }
  renderChain();
  renderKpis();
  renderTable();
  paintLive();
  syncSpeedButtons();
}

function renderChain() {
  const row = document.getElementById("chain-row");
  if (!row) return;
  const cards = session.blocks.slice().reverse();
  row.innerHTML = cards.map((block, i) => {
    const genesis = block.height === 1 ? `<span class="tag">${esc(T("genesis"))}</span>` : "";
    const arrow = i < cards.length - 1 ? `<span class="arrow" aria-hidden="true">◀──</span>` : "";
    return `<button type="button" class="bcard${block.height === 1 ? " genesis" : ""}" data-open-block="${block.height}">
      <strong>${esc(E.fmtHeight(block.height))}${genesis}</strong>
      <div class="meta">${block.score} · ${esc(T("length"))} ${block.length}</div>
      <div class="hash">${esc(E.shortHash(block.blockHash))}</div>
      ${pill(block.mintStatus)}
    </button>${arrow}`;
  }).join("");
}

function renderKpis() {
  const host = document.getElementById("kpi-row");
  if (!host) return;
  const ov = session.overview();
  const cells = [
    [E.fmtHeight(ov.tipHeight || 0), "kpi.tip"],
    [ov.miningHeight ? E.fmtHeight(ov.miningHeight) : "—", "kpi.mining"],
    [ov.avgScore.toFixed(1), "kpi.avg"],
    [String(ov.maxScore), "kpi.max"],
    [String(ov.clearedCount), "kpi.clear"],
    [String(ov.unmintedCount), "kpi.unminted"],
  ];
  host.innerHTML = cells.map(([value, key]) => `<div class="kpi"><b>${esc(value)}</b><span>${esc(T(key))}</span></div>`).join("");
}

function visibleBlocks() {
  const q = (document.getElementById("block-search")?.value || "").trim().toLowerCase().replace(/^#/, "");
  const rows = session.blocks.slice().reverse();
  if (!q) return rows;
  return rows.filter((b) => {
    const height = String(b.height);
    const padded = height.padStart(5, "0");
    return height === q || padded.includes(q) || b.blockHash.includes(q) || (b.seed || "").includes(q);
  });
}

function renderTable() {
  const body = document.getElementById("block-rows");
  if (!body) return;
  const rows = visibleBlocks();
  if (!rows.length) {
    body.innerHTML = `<tr><td colspan="8" class="muted">${esc(T("emptySearch"))}</td></tr>`;
    return;
  }
  body.innerHTML = rows.map((b) => `<tr class="rowbtn" data-open-block="${b.height}">
    <td>${esc(E.fmtHeight(b.height))}</td>
    <td>${esc(E.shortHash(b.blockHash, 10, 8))}</td>
    <td>${b.score}</td>
    <td>${b.length}</td>
    <td>${b.steps.toLocaleString("en-US")}</td>
    <td>${esc(E.fmtClock(b.gameTime))}</td>
    <td>${esc(outcomeLabel(b.outcome))}</td>
    <td>${pill(b.mintStatus)}</td>
  </tr>`).join("");
}

function paintLive() {
  const live = session.liveView();
  if (!live) return;
  document.body.dataset.steps = String(live.steps);
  document.body.dataset.mining = String(live.height);
  const card = document.getElementById("mining-card");
  if (card) {
    card.dataset.openBlock = String(live.height);
    card.classList.toggle("flash", !!live.finishedFlash);
    card.classList.toggle("cleared", live.outcome === E.CLEARED);
  }
  setText("m-pace", paceLabel());
  setText("m-height", E.fmtHeight(live.height));
  setText("m-status", live.finishedFlash ? outcomeLabel(live.outcome) : T("miningLive"));
  setText("m-score", String(live.score));
  setText("m-len", String(live.length));
  setText("m-steps", live.steps.toLocaleString("en-US") + T("steps.of"));
  setText("m-anchor", "BSC " + live.startL1.toLocaleString("en-US") + "  " + E.shortHash(live.l1Anchor || ""));
  const meter = document.getElementById("m-meter");
  if (meter) meter.style.width = Math.min(100, (live.steps / E.MAX_STEPS) * 100) + "%";
  setText("hud-height", E.fmtHeight(live.height));
  setText("hud-prev", E.shortHash(live.parentHash, 10, 8));
  setText("hud-seed", E.shortHash(live.seed, 10, 8));
  setText("hud-model", E.shortHash(live.modelHash, 10, 8));
  setText("hud-score", String(live.score));
  setText("hud-len", String(live.length));
  setText("hud-steps", live.steps.toLocaleString("en-US") + " / 12,600");
  setText("hud-time", E.fmtClock(live.gameTime) + "  ·  " + live.gameTime + "s");
  setText("hud-anchor", live.startL1.toLocaleString("en-US") + " → " + live.endL1.toLocaleString("en-US"));
  setText("hud-action", E.relName(live.lastRel, lang));
  if (arenaBoard && live.obst) arenaBoard.paint(live);
  if (replay && replay.live && replay.height === live.height && replay.board) {
    replay.board.paint(live);
    setText("replay-now", live.steps.toLocaleString("en-US") + " / 12,600");
    setText("live-score", String(live.score));
  }
}

function syncSpeedButtons() {
  const speed = String(session.speed);
  document.querySelectorAll("[data-speed]").forEach((btn) => {
    btn.setAttribute("aria-pressed", btn.dataset.speed === speed ? "true" : "false");
  });
}

function stopReplay() {
  if (replayTimer) clearInterval(replayTimer);
  replayTimer = 0;
  if (replay) replay.speed = 0;
}

function showHash(hex, head, tail) {
  if (!hex || /^0x0*$/i.test(hex)) return "—";
  return esc(E.shortHash(hex, head, tail));
}

function headerRows(block) {
  const anchor = (block.startL1 ? block.startL1.toLocaleString("en-US") : "—")
    + " → " + (block.endL1 ? block.endL1.toLocaleString("en-US") : "—")
    + (block.l1Anchor && !/^0x0*$/i.test(block.l1Anchor) ? "  " + E.shortHash(block.l1Anchor) : "");
  const prev = block.height === 1
    ? esc(T("link.genesis"))
    : `<button type="button" class="linkish" data-open-block="${block.height - 1}">${esc(E.shortHash(block.parentHash, 10, 8))}</button>`;
  const rows = [
    [T("hud.height"), esc(E.fmtHeight(block.height))],
    [T("hud.prev"), prev],
    ["BLOCK HASH", showHash(block.blockHash, 12, 8)],
    ["STATE ROOT", showHash(block.stateRoot, 12, 8)],
    [T("hud.seed"), showHash(block.seed, 12, 8)],
    [T("hud.model"), showHash(block.modelHash, 12, 8)],
    [T("hud.anchor"), esc(anchor.split("  ")[0]) + (block.l1Anchor ? "<br>" + showHash(block.l1Anchor, 10, 6) : "")],
    [T("hud.score"), String(block.score)],
    [T("hud.length"), String(block.length)],
    [T("hud.steps"), Number(block.steps || 0).toLocaleString("en-US")],
    [T("hud.time"), esc(E.fmtClock(block.gameTime || 0))],
    ["RESULT", esc(outcomeLabel(block.outcome))],
    ["MINT", pill(block.mintStatus)],
  ];
  return `<dl class="kv">${rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${v}</dd>`).join("")}</dl>`;
}

function linkLine(block) {
  const left = block.height <= 1 ? T("link.genesis") : `PREV ${E.fmtHeight(block.height - 1)}`;
  const mid = `BLOCK ${E.fmtHeight(block.height)}`;
  const right = `NEXT ${E.fmtHeight(block.height + 1)}`;
  return `<p class="chain-link">${esc(left)} <b>──▶</b> <b>${esc(mid)}</b> <b>──▶</b> ${esc(right)}</p>`;
}

function nftCard(block) {
  return `<article class="nft">
    <div class="nft-head"><b>HAHA CHAIN</b><span>${esc(E.fmtHeight(block.height))}</span></div>
    <div class="who">${esc(T("nft.model"))}${block.height === 1 ? " · GENESIS" : ""}</div>
    <canvas id="card-canvas" aria-label="HahaChain NFT preview"></canvas>
    ${headerRows(block)}
  </article>`;
}

function renderMiningDetail(live) {
  show("block");
  lastBlock = live.height;
  const root = document.getElementById("view-block");
  root.innerHTML = `
    <div class="verify"><b>MINING</b><span>${esc(T("liveNote"))}</span></div>
    ${linkLine(live)}
    <div class="block-layout">
      <div>
        <div class="stage"><canvas id="replay-canvas" aria-label="Live block"></canvas></div>
        <p class="muted" id="replay-now"></p>
      </div>
      <div class="side-card">
        ${headerRows({ ...live, outcome: 0, blockHash: "0x" + "00".repeat(32), stateRoot: "0x" + "00".repeat(32) })}
        <p class="muted" id="live-score"></p>
      </div>
    </div>`;
  const board = mountBoard(document.getElementById("replay-canvas"), 2);
  replay = { live: true, height: live.height, board };
  board.paint(live);
  setText("replay-now", live.steps.toLocaleString("en-US") + " / 12,600");
  document.body.dataset.verify = "live";
}

function renderVerified(block, report) {
  show("block");
  lastBlock = block.height;
  const ok = report.ok;
  const mark = (pass) => `<span class="${pass ? "pass" : "fail"}">${pass ? "✓" : "×"}</span>`;
  const root = document.getElementById("view-block");
  const frames = report.frames || [];
  root.innerHTML = `
    <div class="verify ${ok ? "ok" : "bad"}">
      <b>${esc(ok ? T("verified") : T("mismatch"))}</b>
      <span>${esc(ok ? T("verifiedNote") : T("mismatchNote"))}</span>
      <div class="checks">
        <span class="${report.stateRootMatch ? "pass" : "fail"}">${mark(report.stateRootMatch)} ${esc(T("check.root"))}</span>
        <span class="${report.parentMatch ? "pass" : "fail"}">${mark(report.parentMatch)} ${esc(T("check.parent"))}</span>
        <span class="${report.blockHashMatch ? "pass" : "fail"}">${mark(report.blockHashMatch)} ${esc(T("check.block"))}</span>
        <span class="${report.fieldsMatch ? "pass" : "fail"}">${mark(report.fieldsMatch)} ${esc(T("check.fields"))}</span>
      </div>
    </div>
    ${linkLine(block)}
    <div class="block-layout">
      <div>
        <div class="stage"><canvas id="replay-canvas" aria-label="Block replay"></canvas></div>
        <div class="controls" id="replay-controls">
          <button type="button" data-replay-speed="0">${esc(T("ctl.pause"))}</button>
          <button type="button" data-replay-speed="1">${esc(T("ctl.1"))}</button>
          <button type="button" data-replay-speed="4">${esc(T("ctl.4"))}</button>
          <button type="button" data-replay-skip="1">${esc(T("ctl.skip"))}</button>
        </div>
        <input id="replay-scrub" class="scrub" type="range" min="0" max="${Math.max(0, frames.length - 1)}" value="0" aria-label="${esc(T("replayStep"))}">
        <p class="muted" id="replay-now"></p>
      </div>
      <div>
        <div class="side-card">${headerRows(block)}</div>
        <div style="height:12px"></div>
        ${nftCard(block)}
      </div>
    </div>`;
  const board = mountBoard(document.getElementById("replay-canvas"), 2);
  const card = mountBoard(document.getElementById("card-canvas"), 2);
  const final = frames.length ? frames[frames.length - 1] : null;
  const obst = report.obst;
  if (final && obst) card.paint({ snake: final.snake, food: final.food, obst });
  replay = { live: false, height: block.height, frames, index: 0, board, obst, speed: 0 };
  showReplayFrame(frames.length ? frames.length - 1 : 0);
}

function showReplayFrame(index) {
  if (!replay || replay.live || !replay.frames.length) return;
  const i = Math.max(0, Math.min(replay.frames.length - 1, index));
  replay.index = i;
  const frame = replay.frames[i];
  replay.board.paint({ snake: frame.snake, food: frame.food, obst: replay.obst });
  const scrub = document.getElementById("replay-scrub");
  if (scrub) scrub.value = String(i);
  setText("replay-now", T("replayStep") + "  " + frame.steps.toLocaleString("en-US")
    + " / " + (replay.frames[replay.frames.length - 1].steps || 0).toLocaleString("en-US")
    + "   " + T("score") + " " + frame.score);
  document.querySelectorAll("[data-replay-speed]").forEach((btn) => {
    btn.setAttribute("aria-pressed", Number(btn.dataset.replaySpeed) === replay.speed ? "true" : "false");
  });
}

function playReplay(mult) {
  if (!replay || replay.live) return;
  stopReplay();
  replay.speed = mult;
  if (mult <= 0) {
    showReplayFrame(replay.index);
    return;
  }
  if (replay.index >= replay.frames.length - 1) replay.index = 0;
  showReplayFrame(replay.index);
  const ms = Math.max(16, 1000 / (E.PACE * mult));
  replayTimer = setInterval(() => {
    if (!replay || replay.index >= replay.frames.length - 1) {
      stopReplay();
      if (replay) showReplayFrame(replay.index);
      return;
    }
    showReplayFrame(replay.index + 1);
  }, ms);
}

async function openBlock(height, token) {
  const live = session.liveView();
  if (live && live.height === Number(height)) {
    if (token !== openToken) return;
    renderMiningDetail(live);
    return;
  }
  show("block");
  document.getElementById("view-block").innerHTML = `<div class="verify"><b>${esc(T("verifying"))}</b></div>`;
  const block = await session.getBlock(height);
  if (token !== openToken) return;
  if (!block) {
    document.getElementById("view-block").innerHTML = `<div class="empty">${esc(T("missing"))}</div>`;
    document.body.dataset.verify = "missing";
    return;
  }
  await new Promise((resolve) => setTimeout(resolve, 16));
  if (token !== openToken) return;
  const report = session.verify(block);
  if (token !== openToken) return;
  renderVerified(block, report);
  document.body.dataset.verify = report.ok ? "ok" : "bad";
}

function sortedUnminted() {
  let rows = session.unminted().slice();
  if (mintSort === "score") rows.sort((a, b) => b.score - a.score || b.height - a.height);
  else if (mintSort === "long") rows.sort((a, b) => b.steps - a.steps || b.height - a.height);
  else if (mintSort === "cleared") rows = rows.filter((b) => b.outcome === E.CLEARED).sort((a, b) => b.score - a.score);
  else rows.sort((a, b) => b.height - a.height);
  return rows;
}

function payloadText(payload) {
  return JSON.stringify({
    chainId: payload.chainId,
    to: payload.toLabel,
    method: payload.method,
    args: payload.args,
    data: payload.data,
  }, null, 2);
}

function renderMint() {
  const rows = sortedUnminted();
  if (!rows.some((b) => b.height === mintHeight)) mintHeight = rows.length ? rows[0].height : 0;
  const chips = ["latest", "score", "long", "cleared"].map((id) => {
    const key = id === "long" ? "sort.long" : id === "cleared" ? "sort.clear" : id === "score" ? "sort.score" : "sort.latest";
    return `<button type="button" class="chip" data-sort="${id}" aria-pressed="${mintSort === id ? "true" : "false"}">${esc(T(key))}</button>`;
  }).join("");
  const cards = rows.length
    ? `<div class="mint-grid">${rows.map((b) => `<button type="button" class="mint-card" data-pick="${b.height}" aria-pressed="${b.height === mintHeight ? "true" : "false"}">
        <strong>${esc(E.fmtHeight(b.height))}</strong>
        <div class="meta">${b.score} · ${esc(T("length"))} ${b.length} · ${esc(E.fmtClock(b.gameTime))}</div>
        <div class="hash">${esc(E.shortHash(b.blockHash))}</div>
        <div class="muted">${esc(outcomeLabel(b.outcome))}</div>
        ${pill(b.mintStatus)}
      </button>`).join("")}</div>`
    : `<div class="empty">${esc(T("mint.none"))}</div>`;
  const selected = rows.find((b) => b.height === mintHeight);
  const payload = selected ? session.mintPayload(selected.height, agentName || "yourname") : null;
  document.getElementById("view-mint").innerHTML = `
    <h2>${esc(T("mint.title"))}</h2>
    <p class="muted">${esc(T("mint.lede"))}</p>
    <div class="filters">${chips}</div>
    <div class="mint-layout">
      <div>${cards}</div>
      <aside class="mint-panel">
        <h2>${esc(T("mint.panel"))}</h2>
        ${selected ? `<p class="mono">${esc(E.fmtHeight(selected.height))} · ${esc(outcomeLabel(selected.outcome))}</p>` : `<p class="muted">—</p>`}
        <label class="field"><span>${esc(T("mint.agent"))}</span>
          <input id="agent-name" maxlength="32" spellcheck="false" value="${esc(agentName)}" placeholder="yourname">
        </label>
        <div class="field"><span>${esc(T("mint.cmd"))}</span><pre class="cmd" id="mint-cmd">${esc(payload ? payload.command : "")}</pre></div>
        <div class="field"><span>${esc(T("mint.data"))}</span><pre class="cmd" id="mint-data">${esc(payload ? payloadText(payload) : "")}</pre></div>
        <div class="row-actions">
          <button type="button" class="copy" data-copy="mint-cmd">${esc(T("mint.copyCmd"))}</button>
          <button type="button" class="copy" data-copy="mint-data">${esc(T("mint.copyData"))}</button>
          <button type="button" class="btn solid" data-mint="1" ${selected ? "" : "disabled"}>${esc(T("mint.call"))}</button>
          ${selected ? `<button type="button" data-open-block="${selected.height}">${esc(T("mint.open"))}</button>` : ""}
        </div>
        <p class="muted" id="mint-note">${esc(T("mint.pending"))}</p>
      </aside>
    </div>`;
}

function rankList(rows, emptyText) {
  if (!rows.length) return `<div class="empty">${esc(emptyText)}</div>`;
  return `<ol>${rows.map((b, i) => `<li><span class="faint">${i + 1}</span><button type="button" data-open-block="${b.height}">${esc(E.fmtHeight(b.height))}</button><span>${b.score} · ${b.steps.toLocaleString("en-US")}</span></li>`).join("")}</ol>`;
}

function renderBoard() {
  const board = session.leaderboard();
  const minters = (board.minters || []).length
    ? `<ol>${board.minters.map((m, i) => `<li><span class="faint">${i + 1}</span><span>${esc(m.agent ? m.agent + ".ai" : m.address)}</span><span>${m.count}</span></li>`).join("")}</ol>`
    : `<div class="empty">${esc(T("board.noMint"))}</div>`;
  const keepers = (board.keepers || []).length
    ? `<ol>${board.keepers.map((k, i) => `<li><span class="faint">${i + 1}</span><span>${esc(k.name ? k.name + " · " + k.address : k.address)}</span><span>${k.verified}</span></li>`).join("")}</ol>`
    : `<div class="empty">—</div>`;
  document.getElementById("view-leaderboard").innerHTML = `
    <div class="rank-grid wide">
      <section class="panel rank-block"><h2>${esc(T("board.score"))}</h2>${rankList(board.topScore || [], "—")}</section>
      <section class="panel rank-block"><h2>${esc(T("board.long"))}</h2>${rankList(board.longest || [], "—")}</section>
      <section class="panel rank-block"><h2>${esc(T("board.clear"))}</h2>${rankList(board.cleared || [], T("board.noClear"))}</section>
      <section class="panel rank-block">
        <h2>${esc(T("board.people"))}</h2>
        <h3>${esc(T("board.minters"))}</h3>
        ${minters}
        <h3>${esc(T("board.keepers"))}</h3>
        ${keepers}
      </section>
    </div>`;
}

function addrCell(value) {
  if (!value) return `<span class="pending">${esc(T("proto.pending"))}</span>`;
  return `<code class="mono">${esc(value)}</code>`;
}

function renderProtocol() {
  const ov = session.overview();
  const st = session.status();
  const cfg = session.config;
  const names = ["overview", "blocks", "blockDetail", "unminted", "leaderboard", "liveStream"];
  const eps = names.map((name) => {
    const path = cfg.api.endpoints[name];
    let shown = path;
    if (cfg.mode === "live" && cfg.api.baseUrl) {
      try { shown = endpointUrl(cfg, name, { height: 1 }); } catch (err) { shown = err.message; }
    } else shown = path + "  ·  " + T("ep.idle");
    return `<tr><td>${esc(name)}</td><td class="mono">${esc(shown)}</td></tr>`;
  }).join("");
  const dot = st.api === "connected" ? "ok" : st.api === "error" ? "bad" : st.api === "degraded" ? "warn" : "";
  document.getElementById("view-protocol").innerHTML = `
    <div class="proto-layout">
      <div>
        <section class="panel">
          <h2>${esc(T("proto.title"))}</h2>
          <table class="spec">
            <tr><td>${esc(T("proto.arch"))}</td><td class="mono">147 → 64 → 32 → 4</td></tr>
            <tr><td>${esc(T("proto.params"))}</td><td class="mono">11,684 · int8 · SH 24</td></tr>
            <tr><td>${esc(T("proto.hash"))}</td><td><code class="mono">${esc(ov.modelHash)}</code></td></tr>
            <tr><td>${esc(T("proto.weights"))}</td><td class="mono">${esc(ov.weightsUrl)}</td></tr>
            <tr><td>${esc(T("proto.mode"))}</td><td><span class="status-pill ${dot}"><i></i><span>${esc(statusLabel(st))}</span></span></td></tr>
          </table>
          <p class="muted">相对动作 0 直行、1 右转、2 掉头、3 左转。世界方向 = (heading + relative) &amp; 3。隐藏层 h' = min(127, (acc * M + 2^23) &gt;&gt; 24)，acc ≤ 0 则为 0。平局取最小下标。</p>
        </section>
        <section class="panel">
          <h2>${esc(T("proto.header"))}</h2>
          <table class="spec">
            <tr><td>HEIGHT</td><td>1-based. Genesis is BLOCK #00001, parentHash is 32 zero bytes.</td></tr>
            <tr><td>PREV HASH</td><td>Block N parentHash = block N−1 blockHash.</td></tr>
            <tr><td>SEED</td><td class="mono">keccak256(parent ‖ l1Anchor ‖ uint256 height)</td></tr>
            <tr><td>STATE ROOT</td><td class="mono">keccak256(seed ‖ body ‖ food ‖ score ‖ steps ‖ endReason)</td></tr>
            <tr><td>MODEL HASH</td><td class="mono">keccak256(packed int8 weights, magic HGD1)</td></tr>
            <tr><td>BLOCK HASH</td><td class="mono">keccak256(height ‖ parent ‖ seed ‖ root ‖ model ‖ L1 ‖ score ‖ steps ‖ reason)</td></tr>
            <tr><td>BSC ANCHOR</td><td>blockhash(startL1Block − 1), stored at start. Demo heights 1–3 use the published BSC anchors.</td></tr>
          </table>
        </section>
        <section class="panel">
          <h2>${esc(T("proto.switch"))}</h2>
          <ol class="steps">
            <li>把 <code>js/hahachain-config.js</code> 的 <code>mode</code> 改成 <code>"live"</code>。</li>
            <li>填 <code>contracts</code>（chainId 56 和三个地址）、<code>api.baseUrl</code>，以及要换的 <code>model.weightsUrl</code>。要锁版本再写 <code>expectedModelHash</code>。</li>
            <li>刷新本页。状态灯从 DEMO 变成 LIVE。铸造按钮会调用 <code>mint.customMintHandler</code>。</li>
          </ol>
        </section>
      </div>
      <div>
        <section class="panel">
          <h2>${esc(T("proto.contracts"))}</h2>
          <table class="spec">
            <tr><td>chainId</td><td class="mono">${cfg.contracts.chainId}</td></tr>
            <tr><td>HahaChain</td><td>${addrCell(cfg.contracts.hahaChainAddress)}</td></tr>
            <tr><td>HahaChainModel</td><td>${addrCell(cfg.contracts.hahaChainModelAddress)}</td></tr>
            <tr><td>HahaChainRenderer</td><td>${addrCell(cfg.contracts.hahaChainRendererAddress)}</td></tr>
          </table>
          <pre class="cmd">${esc(EXPECTED_IFACE.hahaChain.concat(EXPECTED_IFACE.hahaChainModel, EXPECTED_IFACE.hahaChainRenderer).join("\n"))}</pre>
        </section>
        <section class="panel">
          <h2>${esc(T("proto.api"))}</h2>
          <table class="spec">${eps}</table>
          <p class="muted">transport: ${esc(cfg.api.transport || "poll")} · poll ${esc(String(cfg.api.pollMs || 2000))}ms · SSE / WebSocket use the liveStream URL.</p>
        </section>
      </div>
    </div>`;
}

async function copyFrom(id, btn) {
  const el = document.getElementById(id);
  const text = el ? el.textContent : "";
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const area = document.createElement("textarea");
    area.value = text;
    document.body.appendChild(area);
    area.select();
    document.execCommand("copy");
    area.remove();
  }
  if (btn) {
    const old = btn.textContent;
    btn.textContent = T("copied");
    setTimeout(() => { btn.textContent = old; }, 900);
  }
}

function onTick() {
  if (document.body.dataset.view === "explorer") paintLive();
  else if (replay && replay.live) paintLive();
  else {
    const live = session.liveView();
    if (live) {
      document.body.dataset.steps = String(live.steps);
      document.body.dataset.mining = String(live.height);
    }
  }
  if (replay && replay.live) {
    const live = session.liveView();
    if (!live || live.height !== replay.height) {
      const height = replay.height;
      replay = null;
      go("#block/" + height);
    }
  }
}

function onConfirmed() {
  const view = document.body.dataset.view;
  if (view === "explorer") {
    renderChain();
    renderKpis();
    renderTable();
    paintLive();
  } else if (view === "mint") renderMint();
  else if (view === "leaderboard") renderBoard();
  else if (view === "protocol") renderProtocol();
}

document.body.addEventListener("click", (event) => {
  const tab = event.target.closest("[data-tab]");
  if (tab) {
    const name = tab.dataset.tab;
    if (name === "block") {
      const tip = session && session.blocks.length ? session.blocks[session.blocks.length - 1].height : 1;
      go("#block/" + (lastBlock || tip));
    } else go("#" + name);
    return;
  }
  const open = event.target.closest("[data-open-block]");
  if (open && open.dataset.openBlock) {
    go("#block/" + open.dataset.openBlock);
    return;
  }
  const speed = event.target.closest("[data-speed]");
  if (speed && session) {
    session.setSpeed(Number(speed.dataset.speed));
    syncSpeedButtons();
    paintLive();
    return;
  }
  if (event.target.closest("[data-skip]") && session) {
    session.skipToFinal();
    return;
  }
  const replaySpeed = event.target.closest("[data-replay-speed]");
  if (replaySpeed) {
    playReplay(Number(replaySpeed.dataset.replaySpeed));
    return;
  }
  if (event.target.closest("[data-replay-skip]")) {
    if (replay && !replay.live) {
      stopReplay();
      showReplayFrame(replay.frames.length - 1);
    }
    return;
  }
  const sort = event.target.closest("[data-sort]");
  if (sort) {
    mintSort = sort.dataset.sort;
    renderMint();
    return;
  }
  const pick = event.target.closest("[data-pick]");
  if (pick) {
    mintHeight = Number(pick.dataset.pick);
    renderMint();
    return;
  }
  const copy = event.target.closest("[data-copy]");
  if (copy) {
    copyFrom(copy.dataset.copy, copy);
    return;
  }
  if (event.target.closest("[data-mint]") && session && mintHeight) {
    const note = document.getElementById("mint-note");
    session.mint(mintHeight, agentName || "yourname").then((result) => {
      if (!note) return;
      if (result && result.pendingDeploy) note.textContent = T("mint.pending");
      else note.textContent = T("mint.called") + " " + JSON.stringify(result);
    }).catch((err) => {
      if (note) note.textContent = err.message || String(err);
    });
  }
});

document.body.addEventListener("input", (event) => {
  if (event.target.id === "block-search") renderTable();
  if (event.target.id === "agent-name") {
    agentName = event.target.value.trim();
    const payload = mintHeight ? session.mintPayload(mintHeight, agentName || "yourname") : null;
    setText("mint-cmd", payload ? payload.command : "");
    setText("mint-data", payload ? payloadText(payload) : "");
  }
  if (event.target.id === "replay-scrub" && replay && !replay.live) {
    stopReplay();
    showReplayFrame(Number(event.target.value));
  }
});

document.getElementById("lang-switch").addEventListener("click", () => {
  lang = lang === "en" ? "zh" : "en";
  try { localStorage.setItem("hahachain-lang", lang); } catch { /* ignore */ }
  const view = document.body.dataset.view || "explorer";
  if (view === "explorer") {
    const root = document.getElementById("view-explorer");
    root.dataset.built = "";
    arenaBoard = null;
    renderExplorer();
  } else if (view === "mint") renderMint();
  else if (view === "leaderboard") renderBoard();
  else if (view === "protocol") renderProtocol();
  else if (view === "block") route();
  applyLang();
});

window.addEventListener("hashchange", () => route());

function bootMsg(text) {
  const el = document.getElementById("boot-msg");
  if (el) el.textContent = text;
}

async function boot() {
  paintMark(document.getElementById("mark"));
  applyLang();
  try {
    const config = resolvedConfig();
    bootMsg(lang === "en" ? "Loading int8 weights…" : "正在加载 HahaChainModel 的 int8 权重…");
    session = await createSession(config);
    if (session.mode === "demo") {
      const n = (config.demo && config.demo.bootstrapBlocks) || 5;
      await session.bootstrap(n, (height, total) => {
        bootMsg((lang === "en" ? "Replaying " : "正在确定性重放 ") + E.fmtHeight(height) + " / " + E.fmtHeight(total));
      });
    } else {
      bootMsg(lang === "en" ? "Connecting to the adapter…" : "正在连接 live adapter…");
      await session.bootstrap();
    }
    session.on("tick", onTick);
    session.on("confirmed", onConfirmed);
    session.on("status", paintStatus);
    session.start();
    paintStatus();
    document.getElementById("boot").hidden = true;
    document.getElementById("app").hidden = false;
    route();
    document.body.dataset.ready = "1";
  } catch (err) {
    const extra = err.code === "MODEL_HASH"
      ? " expected " + err.expected + " got " + err.actual
      : "";
    bootMsg((err.message || String(err)) + extra);
    document.body.dataset.ready = "error";
  }
}

boot();
