/**
 * HahaChain explorer page controller.
 * Talks only to a data source (hahachain-data.js). Today that source is the clearly labelled
 * simulation; after deployment it is the live indexer/contract source with the same interface.
 * Read-only: no wallet, no transactions. The only network call besides static files is the
 * optional "check this move on-chain" eth_call to the deployed HahaAgent.infer.
 */
import * as E from "./hahaagent-engine.js?v=3";
import { mountBoard } from "./hahaagent-render.js";
import { createSource } from "./hahachain-data.js?v=2";
import { TAGS, TRAIT_TIERS, SCORE_TIERS, scoreTier, traitTier, bitsToTags } from "./hahachain-tags.js?v=1";

const $ = (id) => document.getElementById(id);
const I = () => window.HahaI18n;
const t = (k) => (I() ? I().t(k) : k);
const tf = (k, v) => t(k).replace(/\{(\w+)\}/g, (_, n) => (v && v[n] != null ? String(v[n]) : ""));
const lang = () => (I() ? I().lang() : "zh");
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const fmtInt = (n) => Math.round(n).toLocaleString("en-US");
const short = (h, a = 6, b = 4) => (h ? h.slice(0, a + 2) + "…" + h.slice(-b) : "—");
// Live data may have no .ai handle cached for a miner: show the address
// instead of "null.ai" (site convention: .ai first, address as fallback).
const dispHandle = (handle, addr) => (handle ? handle + ".ai" : short(addr));
const SCORE_TIER_COLORS = ["#a8784a", "#c3cad3", "#f5c542", "#7fe0e6", "#d8f3ff"];
const TYPE_COLORS = { share: "#f5c542", finalize: "#fbf7ee", swap: "#4fd1c5", draw: "#b48cff", settle: "#6aa9ff", donate: "#f08da0" };
const FEE_STOPS = [[0.05, "#2f8f5b"], [0.1, "#8fc23a"], [0.2, "#f5c542"], [0.5, "#ff8a3d"], [1, "#e0457b"]];
const HAHAAGENT = (window.HAHA_ADDRESSES && window.HAHA_ADDRESSES.hahaAgent) || "0x5EbfAAB62168C4349391ba8c3285320A906dD026";

const src = createSource();
let C = null;
let snap = null;
let colorMode = "fee";
let selHeight = null; // null = current window
let lastMapKeys = new Set();
let lastTip = -1;
let lastVaultEv = -1;
let lastPendingKey = ""; // pendingProof heights joined; a change means a proof landed
let gallerySet = "all", gallerySort = "height", galleryN = 24;
let model = null;

// ---------- formatting ----------
function fmtLog2(l) { return "2^" + l.toFixed(1); }
function fmtRate(h) {
  const u = ["H/s", "kH/s", "MH/s", "GH/s", "TH/s", "PH/s"];
  let i = 0;
  while (h >= 1000 && i < u.length - 1) { h /= 1000; i++; }
  return (h >= 100 ? h.toFixed(0) : h >= 10 ? h.toFixed(1) : h.toFixed(2)) + " " + u[i];
}
function fmtDur(blocks) {
  const s = Math.max(0, Math.round(blocks * (C ? C.BSC_BLOCK_SEC : 0.45)));
  const m = Math.floor(s / 60), r = s % 60;
  return lang() === "zh" ? (m ? m + " 分 " + r + " 秒" : r + " 秒") : (m ? m + "m " + r + "s" : r + "s");
}
function ago(ms) {
  const s = Math.max(0, Math.round((snap.nowMs - ms) / 1000));
  if (s < 60) return tf("hc.agoS", { n: s });
  const m = Math.round(s / 60);
  if (m < 60) return tf("hc.agoM", { n: m });
  return tf("hc.agoH", { n: (m / 60).toFixed(1) });
}
function outcomeName(o) { return t("hc.out" + o); }
function feeColor(g) { let c = FEE_STOPS[0][1]; for (const [v, col] of FEE_STOPS) if (g >= v) c = col; return c; }
function qualityColor(q) {
  const x = Math.max(0, Math.min(1, q / 8));
  const a = [58, 42, 12], b = [255, 222, 120];
  return "rgb(" + a.map((v, i) => Math.round(v + (b[i] - v) * Math.sqrt(x))).join(",") + ")";
}
function txColor(tx) {
  if (colorMode === "type") return TYPE_COLORS[tx.type] || "#888";
  if (colorMode === "quality") return tx.type === "share" ? qualityColor(tx.qualityBits) : "#3a3a3a";
  return feeColor(tx.gasPriceGwei);
}
function tierChip(score) { const s = scoreTier(score); return '<span class="hc-tierchip st' + s + '">' + SCORE_TIERS[s] + "</span>"; }
function traitChip(points) { const tt = traitTier(points); return '<span class="hc-tchip tt' + tt + '">' + TRAIT_TIERS[tt] + "</span>"; }
function tagName(tg) { return lang() === "zh" ? tg[7] : tg[8]; }

// ---------- mini board ----------
const obstCache = new Map();
function obstOf(seedHex) {
  let o = obstCache.get(seedHex);
  if (!o) { o = E.newGame(E.hexToBytes(seedHex)).obst; obstCache.set(seedHex, o); }
  return o;
}
function paintMini(canvas, seedHex, body, food, px = 3) {
  const n = 32 * px;
  canvas.width = n; canvas.height = n;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#0d0b09"; ctx.fillRect(0, 0, n, n);
  const obst = obstOf(seedHex);
  ctx.fillStyle = "#3b3540";
  for (let c = 0; c < 1024; c++) if (obst[c]) ctx.fillRect((c & 31) * px, (c >> 5) * px, px, px);
  const L = body.length;
  for (let i = L - 1; i >= 0; i--) {
    const c = body[i], f = L > 1 ? i / (L - 1) : 0;
    ctx.fillStyle = i === 0 ? "#fff6d0" : "rgb(" + Math.round(245 - 90 * f) + "," + Math.round(190 - 95 * f) + "," + Math.round(50 - 30 * f) + ")";
    ctx.fillRect((c & 31) * px, (c >> 5) * px, px, px);
  }
  if (food != null && food >= 0 && food < 1024) { ctx.fillStyle = "#f08da0"; ctx.fillRect((food & 31) * px, (food >> 5) * px, px, px); }
}

// ---------- tooltip ----------
const tip = () => $("hc-tip");
function showTip(e, html) {
  const el = tip();
  el.innerHTML = html;
  el.hidden = false;
  const x = Math.min(window.innerWidth - el.offsetWidth - 8, e.clientX + 14);
  const y = Math.min(window.innerHeight - el.offsetHeight - 8, e.clientY + 14);
  el.style.left = Math.max(8, x) + "px";
  el.style.top = Math.max(8, y) + "px";
}
function hideTip() { tip().hidden = true; }
function txTipHtml(tx) {
  const rows = [];
  rows.push("<b>" + esc(t("hc.ty_" + tx.type)) + "</b>" + (tx.status === "pending" ? " · " + esc(t("hc.unconfirmed")) : ""));
  if (tx.handle) rows.push(esc(tx.handle) + ".ai · <code>" + short(tx.from) + "</code>");
  else if (tx.from) rows.push("<code>" + short(tx.from) + "</code>");
  rows.push(tf("hc.tipGas", { gas: fmtInt(tx.gasUsed), price: tx.gasPriceGwei }));
  rows.push(tf("hc.tipBsc", { n: fmtInt(tx.bscBlock) }));
  if (tx.type === "share") {
    rows.push(tf("hc.tipQuality", { q: tx.qualityBits.toFixed(2) }));
    if (tx.penalty) rows.push(tf("hc.tipPenalty", { w: tx.penalty, m: tx.penalty + 1 }));
    if (tx.isBest) rows.push('<b style="color:#ffd56a">' + esc(t("hc.tipBest")) + "</b>");
    else if (tx.wasBest) rows.push(esc(t("hc.tipWasBest")));
  }
  if (tx.type === "draw") rows.push(tf("hc.tipDraw", { n: tx.n, h: tx.resolveHeight, paid: tx.n * 44 }));
  if (tx.type === "swap") rows.push(tf("hc.tipSwap", { ids: tx.ids.map((i) => "#" + i).join(" "), p: tx.score }));
  if (tx.type === "settle") rows.push(tf("hc.tipSettle", { n: tx.n }));
  if (tx.type === "finalize") rows.push(tf("hc.tipFinalize", { h: tx.height }));
  if (tx.type === "donate") rows.push(tf("hc.tipDonate", { n: tx.score }));
  rows.push("<code>" + short(tx.hash, 10, 6) + "</code>");
  return rows.join("<br>");
}

// ---------- packing (mempool.space style: squares, first fit) ----------
function sideOf(gas) { return Math.max(2, Math.min(14, Math.round(Math.sqrt(gas / 4000)))); }
function pack(items) {
  const area = items.reduce((a, it) => a + it.s * it.s, 0);
  let G = Math.max(24, Math.ceil(Math.sqrt(area * 1.18)));
  for (let tries = 0; tries < 8; tries++) {
    const occ = new Uint8Array(G * G);
    let ok = true;
    const pos = [];
    for (const it of items) {
      let placed = false;
      for (let y = 0; y + it.s <= G && !placed; y++) {
        for (let x = 0; x + it.s <= G && !placed; x++) {
          let free = true;
          for (let dy = 0; dy < it.s && free; dy++) for (let dx = 0; dx < it.s; dx++) if (occ[(y + dy) * G + x + dx]) { free = false; break; }
          if (free) {
            for (let dy = 0; dy < it.s; dy++) for (let dx = 0; dx < it.s; dx++) occ[(y + dy) * G + x + dx] = 1;
            pos.push({ x, y });
            placed = true;
          }
        }
      }
      if (!placed) { ok = false; break; }
    }
    if (ok) return { G, pos };
    G = Math.ceil(G * 1.12);
  }
  return { G, pos: items.map(() => ({ x: 0, y: 0 })) };
}

// ---------- block row ----------
function cubeMined(b, isNew) {
  const el = document.createElement("div");
  el.dataset.h = b.height;
  if (b.proven === false) {
    // Sealed, awaiting GameProven: no score/body/seed to draw yet.
    el.className = "hc-cube tier0" + (isNew ? " enter" : "") + (selHeight === b.height ? " sel" : "");
    el.style.setProperty("--tier", SCORE_TIER_COLORS[0]);
    el.innerHTML =
      '<div class="hc-face"><canvas></canvas><div class="hc-shade"></div><div class="hc-cubetxt">' +
      '<div class="h">#' + fmtInt(b.height) + "<em>" + esc(ago(b.sealedMs)) + "</em></div>" +
      '<div><div class="sc">' + esc(t("hc.pendingProof")) + "</div></div>" +
      '<div><div class="ln"><b>' + esc(dispHandle(b.handle, b.miner)) + "</b></div>" +
      '<div class="ln">' + tf("hc.cubeShares", { n: b.shareCount }) + " · " + fmtLog2(b.workLog2) + "</div></div>" +
      "</div></div>";
    el.addEventListener("click", () => selectBlock(b.height));
    el.addEventListener("mousemove", (e) => showTip(e, blockTip(b)));
    el.addEventListener("mouseleave", hideTip);
    return el;
  }
  const st = scoreTier(b.score);
  el.className = "hc-cube tier" + st + (isNew ? " enter" : "") + (selHeight === b.height ? " sel" : "");
  el.style.setProperty("--tier", SCORE_TIER_COLORS[st]);
  const tt = traitTier(b.traitPoints);
  el.innerHTML =
    '<div class="hc-face"><canvas></canvas><div class="hc-shade"></div><div class="hc-cubetxt">' +
    '<div class="h">#' + fmtInt(b.height) + "<em>" + esc(ago(b.sealedMs)) + "</em></div>" +
    '<div><div class="sc">' + b.score + "<small>" + esc(t("hc.pts")) + "</small></div>" +
    '<div class="ln">' + tierChip(b.score) + (tt >= 2 ? " " + traitChip(b.traitPoints) : "") + "</div></div>" +
    '<div><div class="ln"><b>' + esc(dispHandle(b.handle, b.miner)) + "</b></div>" +
    '<div class="ln">' + tf("hc.cubeShares", { n: b.shareCount }) + " · " + fmtLog2(b.workLog2) + "</div></div>" +
    "</div></div>";
  paintMini(el.querySelector("canvas"), b.seed, b.body, b.finalFood === 0xffff ? -1 : b.finalFood, 3);
  el.addEventListener("click", () => selectBlock(b.height));
  el.addEventListener("mousemove", (e) => showTip(e, blockTip(b)));
  el.addEventListener("mouseleave", hideTip);
  return el;
}
function blockTip(b) {
  if (b.proven === false) {
    return "<b>HAT #" + fmtInt(b.height) + "</b> · " + esc(t("hc.pendingProof")) +
      "<br>" + esc(t("hc.miner")) + " " + esc(dispHandle(b.handle, b.miner)) +
      "<br>" + tf("hc.tipShares", { n: b.shareCount, w: fmtLog2(b.targetLog2 ? 256 - b.targetLog2 : 0) }) +
      "<br><code>" + short(b.blockHash, 10, 6) + "</code>";
  }
  const tags = bitsToTags(b.tags).filter((x) => x[2] === "SI").sort((a, c) => c[4] - a[4]).slice(0, 4);
  return "<b>HAT #" + fmtInt(b.height) + "</b> · " + b.score + " " + esc(t("hc.pts")) + " · " + fmtInt(b.steps) + " " + esc(t("hc.stepsU")) + " · " + esc(outcomeName(b.outcome)) +
    "<br>" + esc(t("hc.miner")) + " " + esc(dispHandle(b.handle, b.miner)) +
    "<br>" + tf("hc.tipShares", { n: b.shareCount, w: fmtLog2(b.targetLog2 ? 256 - b.targetLog2 : 0) }) +
    (b.extensions ? "<br>" + tf("hc.tipExt", { n: b.extensions }) : "") +
    "<br>" + tags.map((x) => esc(tagName(x))).join(" · ") +
    "<br><code>" + short(b.blockHash, 10, 6) + "</code>";
}
function cubeProjected(p, w) {
  const el = document.createElement("div");
  const mining = p.kind === "mining" || p.kind === "proving";
  el.className = "hc-cube proj" + (mining ? "" : " queued") + (mining && selHeight == null ? " sel" : "");
  const pct = mining ? Math.min(100, (w.elapsed / C.WINDOW_BLOCKS) * 100) : 0;
  const head = p.kind === "proving" ? t("hc.proving") : mining ? t("hc.mining") : t("hc.queued");
  let lines;
  if (mining) {
    lines =
      '<div class="ln"><b>' + (p.kind === "proving" ? esc(t("hc.windowClosed")) : tf("hc.leftBlocks", { n: fmtInt(w.remaining), d: fmtDur(w.remaining) })) + "</b></div>" +
      '<div class="ln">' + tf("hc.cubeSharesOf", { n: w.shareCount, m: C.TARGET_SHARES }) + "</div>" +
      '<div class="ln">' + esc(t("hc.lead")) + " <b>" + (w.best ? esc(dispHandle(w.best.handle, w.best.miner)) : "—") + "</b></div>";
  } else {
    lines = '<div class="ln">' + tf("hc.ticketsN", { n: p.tickets.reduce((a, x) => a + x.n, 0) }) + "</div>" + '<div class="ln">' + esc(t("hc.afterNext")) + "</div>";
  }
  el.innerHTML =
    '<div class="hc-face"><canvas></canvas><div class="hc-fill" style="height:' + pct.toFixed(1) + '%"></div><div class="hc-shade"></div><div class="hc-cubetxt">' +
    '<div class="h">#' + fmtInt(p.height) + "<em>" + esc(head) + "</em></div>" +
    (p.preview ? '<div><div class="sc">' + p.preview.score + "<small>" + esc(t("hc.ptsPreview")) + "</small></div></div>" : "<div></div>") +
    "<div>" + lines + "</div></div></div>";
  const cv = el.querySelector("canvas");
  if (p.preview) { paintMini(cv, previewSeed(p), p.preview.body, -1, 3); cv.style.opacity = ".28"; }
  el.addEventListener("click", () => selectBlock(null));
  el.addEventListener("mousemove", (e) => showTip(e, "<b>#" + p.height + "</b> · " + esc(head) + "<br>" + esc(t("hc.previewTip"))));
  el.addEventListener("mouseleave", hideTip);
  return el;
}
function previewSeed(p) { return p.preview.seed; }

let minedKeys = [];
function renderBlockRow(sealed) {
  const proj = $("hc-projected");
  proj.textContent = "";
  for (const p of snap.projected) proj.appendChild(cubeProjected(p, snap.window));
  const mined = $("hc-mined");
  const keys = snap.recent.map((b) => b.height);
  if (sealed || keys.join() !== minedKeys.join() || mined.children.length === 0) {
    const prevTop = minedKeys[0];
    mined.textContent = "";
    for (const b of snap.recent.slice(0, 12)) mined.appendChild(cubeMined(b, sealed && prevTop != null && b.height > prevTop));
    minedKeys = keys;
  } else {
    // refresh "x min ago" only
    for (const el of mined.children) {
      const b = snap.recent.find((x) => x.height === +el.dataset.h);
      if (b) el.querySelector(".h em").textContent = ago(b.sealedMs);
      el.classList.toggle("sel", selHeight === b?.height);
    }
  }
}

// ---------- tx map ----------
async function renderMap() {
  const h = selHeight == null ? snap.window.height : selHeight;
  const txs = await src.windowTxs(h);
  const isCur = selHeight == null;
  $("map-back").hidden = isCur;
  const nShares = txs.filter((x) => x.type === "share").length;
  if (isCur) {
    $("map-title").textContent = tf("hc.mapCur", { h: fmtInt(h) });
    $("map-sub").textContent = tf("hc.mapCurSub", { n: txs.length, s: nShares });
  } else {
    $("map-title").textContent = tf("hc.mapPast", { h: fmtInt(h) });
    $("map-sub").textContent = tf("hc.mapPastSub", { n: txs.length, s: nShares });
  }
  const items = txs.map((tx) => ({ tx, s: sideOf(tx.gasUsed) }));
  const { G, pos } = pack(items);
  const box = $("map-main");
  const keys = new Set();
  const frag = document.createDocumentFragment();
  items.forEach((it, i) => {
    const d = document.createElement("div");
    const key = it.tx.hash;
    keys.add(key);
    d.className = "hc-sq" + (it.tx.isBest && (isCur ? true : true) ? " best" : "") + (isCur && !lastMapKeys.has(key) && lastMapKeys.size ? " new" : "");
    if (!isCur && it.tx.type === "share" && it.tx.isBest) d.classList.add("best");
    if (isCur && it.tx.type === "share") {
      const best = snap.window.best;
      d.classList.toggle("best", !!best && Math.abs(best.effLog2 - it.tx.effLog2) < 1e-12 && best.handle === it.tx.handle);
    }
    const pad = 100 / G;
    d.style.left = (pos[i].x * pad).toFixed(3) + "%";
    d.style.top = (pos[i].y * pad).toFixed(3) + "%";
    d.style.width = (it.s * pad).toFixed(3) + "%";
    d.style.height = (it.s * pad).toFixed(3) + "%";
    d.style.background = txColor(it.tx);
    d.addEventListener("mousemove", (e) => showTip(e, txTipHtml(it.tx)));
    d.addEventListener("mouseleave", hideTip);
    d.addEventListener("click", (e) => showTip(e, txTipHtml(it.tx)));
    frag.appendChild(d);
  });
  box.textContent = "";
  box.appendChild(frag);
  if (isCur) lastMapKeys = keys;
  renderQueue();
  renderLegend();
}
function sq(tx, px) {
  const d = document.createElement("div");
  d.className = "hc-sq" + (tx.status === "pending" ? " pend" : "");
  d.style.width = d.style.height = px + "px";
  if (tx.status !== "pending") d.style.background = txColor(tx);
  else d.style.borderColor = txColor(tx);
  d.addEventListener("mousemove", (e) => showTip(e, txTipHtml(tx)));
  d.addEventListener("mouseleave", hideTip);
  d.addEventListener("click", (e) => showTip(e, txTipHtml(tx)));
  return d;
}
function renderQueue() {
  const q = $("map-queue");
  q.textContent = "";
  const g1 = document.createElement("div");
  g1.className = "hc-qgroup";
  g1.innerHTML = "<h4>" + esc(t("hc.qPending")) + "<b>" + snap.pending.length + "</b></h4>";
  const w1 = document.createElement("div");
  w1.className = "hc-qsq";
  if (!snap.pending.length) w1.innerHTML = '<span class="hc-qempty">' + esc(t("hc.qPendingEmpty")) + "</span>";
  for (const tx of snap.pending) w1.appendChild(sq(tx, sideOf(tx.gasUsed) * 4));
  g1.appendChild(w1);
  q.appendChild(g1);
  for (const p of snap.projected) {
    const g = document.createElement("div");
    g.className = "hc-qgroup";
    const nDraws = p.tickets.reduce((a, x) => a + x.n, 0);
    g.innerHTML = "<h4>" + esc(tf("hc.qTickets", { h: fmtInt(p.height) })) + "<b>" + nDraws + "</b></h4>";
    const w = document.createElement("div");
    w.className = "hc-qsq";
    if (!p.tickets.length) w.innerHTML = '<span class="hc-qempty">' + esc(t("hc.qNoTickets")) + "</span>";
    for (const tk of p.tickets) {
      const d = document.createElement("div");
      d.className = "hc-sq";
      const s = 6 + Math.round(Math.sqrt(tk.n) * 5);
      d.style.width = d.style.height = s + "px";
      d.style.background = TYPE_COLORS.draw;
      const html = "<b>" + esc(t("hc.ticket")) + " #" + tk.ticketId + "</b><br>" + tf("hc.tipDraw", { n: tk.n, h: tk.resolveHeight, paid: tk.n * 44 }) + "<br><code>" + short(tk.owner) + "</code>";
      d.addEventListener("mousemove", (e) => showTip(e, html));
      d.addEventListener("mouseleave", hideTip);
      w.appendChild(d);
    }
    g.appendChild(w);
    if (p.preview && p.kind === "queued") {
      const pv = document.createElement("div");
      pv.className = "hc-preview";
      pv.style.marginTop = "8px";
      pv.innerHTML = "<canvas></canvas><div>" + tf("hc.previewLine", { s: p.preview.score, st: fmtInt(p.preview.steps), o: outcomeName(p.preview.outcome) }) + "<br>" + esc(t("hc.previewTip")) + "</div>";
      paintMini(pv.querySelector("canvas"), previewSeed(p), p.preview.body, -1, 2);
      g.appendChild(pv);
    }
    q.appendChild(g);
  }
}
function renderLegend() {
  const L = $("hc-legend");
  let html = "<span>" + esc(t("hc.lgSize")) + "</span>";
  if (colorMode === "fee") html += FEE_STOPS.map(([v, c]) => '<span><i style="background:' + c + '"></i>' + v + " gwei</span>").join("");
  else if (colorMode === "quality") html += "<span>" + esc(t("hc.lgQ0")) + '<span class="grad" style="background:linear-gradient(90deg,' + qualityColor(0) + "," + qualityColor(2) + "," + qualityColor(8) + ')"></span>' + esc(t("hc.lgQ8")) + "</span>";
  else html += Object.entries(TYPE_COLORS).map(([k, c]) => '<span><i style="background:' + c + '"></i>' + esc(t("hc.ty_" + k)) + "</span>").join("");
  html += '<span><i style="background:transparent;border:1.5px dashed #c4b5a0"></i>' + esc(t("hc.unconfirmed")) + "</span>";
  html += '<span><i style="background:#f5c542;box-shadow:0 0 0 2px #fff"></i>' + esc(t("hc.tipBest")) + "</span>";
  L.innerHTML = html;
}
function selectBlock(h) {
  selHeight = h;
  lastMapKeys = new Set();
  renderBlockRow(false);
  renderMap();
  if (h != null) $("hc-map").scrollIntoView({ behavior: "smooth", block: "start" });
}

// ---------- hero + mining ----------
function renderHero() {
  const w = snap.window, v = snap.vault;
  $("s-tip").textContent = "#" + fmtInt(snap.tip);
  $("s-next").textContent = w.phase === "proving" ? t("hc.proving") : fmtDur(w.remaining);
  $("s-diff").textContent = fmtLog2(256 - w.shareTargetLog2);
  $("s-hash").textContent = fmtRate(avgHashrate());
  $("s-vault").textContent = fmtInt(v.liveCount);
  const mean = v.liveCount ? v.liveScoreSum / v.liveCount : 0;
  const ev = mean - C.DRAW_PRICE;
  const evEl = $("s-ev");
  evEl.textContent = v.liveCount ? (ev >= 0 ? "+" : "") + ev.toFixed(2) : "—";
  evEl.className = ev > 0 ? "bad" : "ok";
}
let series = [];
function avgHashrate() {
  const s = series.slice(-12);
  if (!s.length) return snap.window.hashrateEst;
  return s.reduce((a, x) => a + x.hashrate, 0) / s.length;
}
function renderWindow() {
  const w = snap.window;
  $("w-title").textContent = tf("hc.wTitle", { h: fmtInt(w.height) });
  const ph = $("w-phase");
  ph.className = "hc-pill" + (w.phase === "proving" ? " proving" : w.extensions ? " ext" : "");
  ph.textContent = w.phase === "proving" ? t("hc.proving") : w.extensions ? tf("hc.extended", { n: w.extensions }) : t("hc.mining");
  $("w-bar").style.width = Math.min(100, (w.elapsed / C.WINDOW_BLOCKS) * 100).toFixed(2) + "%";
  $("w-ext").style.display = w.extensions ? "block" : "none";
  $("w-blocks").textContent = tf("hc.wBlocks", { a: fmtInt(Math.min(w.elapsed, C.WINDOW_BLOCKS)), b: fmtInt(C.WINDOW_BLOCKS), s: fmtInt(w.end - C.WINDOW_BLOCKS), e: fmtInt(w.end) });
  $("w-eta").textContent = w.phase === "proving" ? t("hc.wProving") : tf("hc.wEta", { n: fmtInt(w.remaining), d: fmtDur(w.remaining) });
  $("w-shares").textContent = w.shareCount + " / " + C.TARGET_SHARES;
  $("w-sharesbar").style.width = Math.min(100, (w.shareCount / C.TARGET_SHARES) * 100) + "%";
  $("w-target").textContent = "2^" + w.shareTargetLog2.toFixed(2);
  const rt = $("w-retarget");
  if (w.prevTargetLog2 != null) {
    const d = w.shareTargetLog2 - w.prevTargetLog2 - 2 * w.extensions;
    const ratio = Math.pow(2, Math.abs(d));
    rt.className = d < -0.005 ? "up" : d > 0.005 ? "down" : "";
    rt.textContent = d < -0.005 ? tf("hc.harder", { x: ratio.toFixed(2) }) : d > 0.005 ? tf("hc.easier", { x: ratio.toFixed(2) }) : t("hc.same");
    if (w.extensions) rt.textContent += " · " + tf("hc.relaxed", { x: Math.pow(4, w.extensions) });
  }
  $("w-leader").textContent = w.best ? dispHandle(w.best.handle, w.best.miner) : "—";
  $("w-leadmeta").textContent = w.best ? tf("hc.leadMeta", { q: w.best.qualityBits.toFixed(2), m: w.best.penalty + 1 }) : t("hc.noShares");
  $("w-hash").textContent = fmtRate(w.hashrateEst);
}
function svgLine(points, W, H, pad, color, minY, maxY, dashed) {
  const n = points.length;
  if (!n) return "";
  const x = (i) => pad.l + (i / Math.max(1, n - 1)) * (W - pad.l - pad.r);
  const y = (v) => pad.t + (1 - (v - minY) / Math.max(1e-9, maxY - minY)) * (H - pad.t - pad.b);
  return '<polyline fill="none" stroke="' + color + '" stroke-width="1.6"' + (dashed ? ' stroke-dasharray="4 3"' : "") + ' points="' + points.map((v, i) => x(i).toFixed(1) + "," + y(v).toFixed(1)).join(" ") + '"/>';
}
function renderCharts() {
  const s = series;
  if (!s.length) return;
  const W = 520, H = 200, pad = { l: 34, r: 40, t: 10, b: 20 };
  const diff = s.map((x) => 256 - x.targetLog2);
  const hr = s.map((x) => Math.log10(Math.max(1, x.hashrate)));
  const dmin = Math.floor(Math.min(...diff)) - 1, dmax = Math.ceil(Math.max(...diff)) + 1;
  const hmin = Math.floor(Math.min(...hr)), hmax = Math.ceil(Math.max(...hr));
  let g = "";
  for (let v = dmin; v <= dmax; v += Math.max(1, Math.round((dmax - dmin) / 5))) {
    const y = pad.t + (1 - (v - dmin) / (dmax - dmin)) * (H - pad.t - pad.b);
    g += '<line x1="' + pad.l + '" x2="' + (W - pad.r) + '" y1="' + y + '" y2="' + y + '" stroke="#222"/><text x="2" y="' + (y + 3) + '">2^' + v + "</text>";
  }
  for (let v = hmin; v <= hmax; v++) {
    const y = pad.t + (1 - (v - hmin) / Math.max(1, hmax - hmin)) * (H - pad.t - pad.b);
    g += '<text x="' + (W - pad.r + 4) + '" y="' + (y + 3) + '">' + esc(fmtRate(Math.pow(10, v)).replace(" ", "")) + "</text>";
  }
  const n = s.length;
  s.forEach((x, i) => {
    if (x.extensions) {
      const xx = pad.l + (i / Math.max(1, n - 1)) * (W - pad.l - pad.r);
      g += '<rect x="' + (xx - 2) + '" y="' + pad.t + '" width="4" height="' + (H - pad.t - pad.b) + '" fill="rgba(255,138,61,.35)"/>';
    }
  });
  g += svgLine(hr, W, H, pad, "#6aa9ff", hmin, Math.max(hmin + 1, hmax), true);
  g += svgLine(diff, W, H, pad, "#f5c542", dmin, dmax);
  g += '<text x="' + pad.l + '" y="' + (H - 4) + '">#' + s[0].height + '</text><text x="' + (W - pad.r - 40) + '" y="' + (H - 4) + '">#' + s[n - 1].height + "</text>";
  $("ch-diff").innerHTML = '<svg viewBox="0 0 ' + W + " " + H + '">' + g + "</svg>" +
    '<div class="hc-legend" style="margin:2px 0 0"><span><i style="background:#f5c542"></i>' + esc(t("hc.lgDiff")) + '</span><span><i style="background:#6aa9ff"></i>' + esc(t("hc.lgHash")) + '</span><span><i style="background:rgba(255,138,61,.6)"></i>' + esc(t("hc.lgExt")) + "</span></div>";
  // intervals
  const mins = s.map((x) => (x.intervalBlocks * C.BSC_BLOCK_SEC) / 60);
  const maxM = Math.max(25, Math.ceil(Math.max(...mins) / 5) * 5);
  const bw = (W - pad.l - pad.r) / n;
  let g2 = "";
  for (let v = 0; v <= maxM; v += maxM > 30 ? 10 : 5) {
    const y = pad.t + (1 - v / maxM) * (H - pad.t - pad.b);
    g2 += '<line x1="' + pad.l + '" x2="' + (W - pad.r) + '" y1="' + y + '" y2="' + y + '" stroke="#222"/><text x="4" y="' + (y + 3) + '">' + v + "m</text>";
  }
  s.forEach((x, i) => {
    const m = mins[i];
    const hgt = (m / maxM) * (H - pad.t - pad.b);
    g2 += '<rect x="' + (pad.l + i * bw + 0.5).toFixed(1) + '" y="' + (H - pad.b - hgt).toFixed(1) + '" width="' + Math.max(1, bw - 1).toFixed(1) + '" height="' + hgt.toFixed(1) + '" fill="' + (x.extensions ? "#ff8a3d" : "#c9971c") + '"/>';
  });
  const y10 = pad.t + (1 - 10 / maxM) * (H - pad.t - pad.b);
  g2 += '<line x1="' + pad.l + '" x2="' + (W - pad.r) + '" y1="' + y10 + '" y2="' + y10 + '" stroke="#9ddeaf" stroke-dasharray="5 4"/>';
  const sh = s.map((x) => x.shareCount);
  g2 += svgLine(sh, W, H, pad, "#b48cff", 0, Math.max(128, ...sh), false);
  g2 += '<text x="' + (W - pad.r + 4) + '" y="' + (pad.t + 8) + '">' + Math.max(128, ...sh) + "</text>";
  $("ch-int").innerHTML = '<svg viewBox="0 0 ' + W + " " + H + '">' + g2 + "</svg>" +
    '<div class="hc-legend" style="margin:2px 0 0"><span><i style="background:#c9971c"></i>' + esc(t("hc.lgInt")) + '</span><span><i style="background:#9ddeaf"></i>' + esc(t("hc.lg10")) + '</span><span><i style="background:#b48cff"></i>' + esc(t("hc.lgShares")) + "</span></div>";
}
function renderWinners() {
  const last = series.slice(-C.PENALTY_N);
  const by = new Map();
  for (const x of last) {
    const k = x.handle || x.miner;
    const e = by.get(k) || { handle: x.handle, miner: x.miner, n: 0 };
    e.n++;
    by.set(k, e);
  }
  const rows = [...by.values()].sort((a, b) => b.n - a.n).slice(0, 10);
  const max = rows.length ? rows[0].n : 1;
  $("hc-winners").innerHTML = rows.map((r) =>
    '<div class="hc-wrow"><b>' + esc(dispHandle(r.handle, r.miner)) + '</b><div class="bar"><i style="width:' + ((r.n / max) * 100).toFixed(0) + '%"></i></div><code>' + r.n + '</code><code class="pen">×' + (r.n + 1) + "</code></div>").join("") +
    '<div class="hc-wrow" style="color:var(--faint)"><span>' + esc(t("hc.wrHandle")) + "</span><span></span><code>" + esc(t("hc.wrWins")) + "</code><code>" + esc(t("hc.wrPen")) + "</code></div>";
}

// ---------- vault ----------
let vaultBlocks = [];
async function renderVault() {
  const v = snap.vault;
  const mean = v.liveCount ? v.liveScoreSum / v.liveCount : 0;
  const ev = mean - C.DRAW_PRICE;
  const circ = v.totalSupply - v.tokenBalance;
  const stats = [
    [fmtInt(v.liveCount), t("hc.vLive")],
    [mean.toFixed(2), t("hc.vMean")],
    [(ev >= 0 ? "+" : "") + ev.toFixed(2), t("hc.vEv"), ev > 0 ? "bad" : ""],
    [fmtInt(v.available) + (v.reservedCount ? " (+" + v.reservedCount + ")" : ""), t("hc.vAvail")],
    [fmtInt(v.tokenBalance) + " HAHA", t("hc.vBal")],
    [fmtInt(v.totalSupply) + " HAHA", t("hc.vSupply")],
    [fmtInt(circ) + " HAHA", t("hc.vCirc")],
    [v.D == null ? "—" : fmtInt(v.D), t("hc.vDraws")], // live: D not exposed by /v1/vault
  ];
  $("hc-vstats").innerHTML = stats.map(([b, s, c]) => '<div class="stat"><b class="' + (c || "") + '">' + esc(b) + "</b><span>" + esc(s) + "</span></div>").join("");
  const evb = $("hc-evbox");
  evb.className = "hc-evbox" + (ev > 0 ? " warn" : "");
  evb.innerHTML = v.liveCount
    ? tf(ev > 0 ? "hc.evPos" : "hc.evNeg", { mean: mean.toFixed(2), ev: '<b class="' + (ev > 0 ? "pos" : "neg") + '">' + (ev >= 0 ? "+" : "") + ev.toFixed(2) + "</b>", n: v.liveCount })
    : esc(t("hc.evEmpty"));
  // blocks in the vault
  vaultBlocks = (await Promise.all(v.ids.map((id) => src.getBlock(id)))).filter(Boolean);
  // histogram
  const bins = new Array(11).fill(0);
  for (const b of vaultBlocks) bins[Math.min(10, Math.floor(b.score / 10))]++;
  const W = 520, H = 170, pad = { l: 26, r: 8, t: 8, b: 22 };
  const mx = Math.max(1, ...bins);
  const bw = (W - pad.l - pad.r) / bins.length;
  let g = "";
  bins.forEach((c, i) => {
    const hgt = (c / mx) * (H - pad.t - pad.b);
    const col = SCORE_TIER_COLORS[scoreTier(i * 10)];
    g += '<rect x="' + (pad.l + i * bw + 2).toFixed(1) + '" y="' + (H - pad.b - hgt).toFixed(1) + '" width="' + (bw - 4).toFixed(1) + '" height="' + hgt.toFixed(1) + '" fill="' + col + '" opacity=".85"/>';
    g += '<text x="' + (pad.l + i * bw + 4).toFixed(1) + '" y="' + (H - 6) + '">' + (i === 10 ? "100+" : i * 10) + "</text>";
    if (c) g += '<text x="' + (pad.l + i * bw + bw / 2 - 4).toFixed(1) + '" y="' + (H - pad.b - hgt - 3).toFixed(1) + '">' + c + "</text>";
  });
  const xm = pad.l + (mean / 110) * (W - pad.l - pad.r), x44 = pad.l + (44 / 110) * (W - pad.l - pad.r);
  g += '<line x1="' + x44 + '" x2="' + x44 + '" y1="' + pad.t + '" y2="' + (H - pad.b) + '" stroke="#ffb4a8" stroke-dasharray="4 3"/><text x="' + (x44 + 3) + '" y="' + (pad.t + 10) + '">44</text>';
  if (v.liveCount) g += '<line x1="' + xm + '" x2="' + xm + '" y1="' + pad.t + '" y2="' + (H - pad.b) + '" stroke="#9ddeaf"/><text x="' + (xm + 3) + '" y="' + (pad.t + 22) + '">μ ' + mean.toFixed(1) + "</text>";
  $("ch-hist").innerHTML = '<svg viewBox="0 0 ' + W + " " + H + '">' + g + "</svg>";
  // lists
  const li = (b, right) => '<div class="hc-li" data-h="' + b.height + '"><canvas></canvas><div><b>HAT #' + fmtInt(b.height) + "</b> " + tierChip(b.score) + " " + traitChip(b.traitPoints) + "</div><div class=\"r\">" + right + "</div></div>";
  const topS = [...vaultBlocks].sort((a, b) => b.score - a.score || a.height - b.height).slice(0, 6);
  const topT = [...vaultBlocks].sort((a, b) => b.traitPoints - a.traitPoints || a.height - b.height).slice(0, 6);
  $("v-topscore").innerHTML = topS.map((b) => li(b, b.score + " " + esc(t("hc.pts")))).join("") || '<span class="hc-qempty">—</span>';
  $("v-toptrait").innerHTML = topT.map((b) => li(b, b.traitPoints + " pt")).join("") || '<span class="hc-qempty">—</span>';
  for (const [id, arr] of [["v-topscore", topS], ["v-toptrait", topT]]) {
    $(id).querySelectorAll(".hc-li").forEach((el, i) => {
      const b = arr[i];
      paintMini(el.querySelector("canvas"), b.seed, b.body, -1, 2);
      el.addEventListener("click", () => openHat(b.height));
    });
  }
  const tiers = new Array(6).fill(0);
  for (const b of vaultBlocks) tiers[traitTier(b.traitPoints)]++;
  const tot = Math.max(1, vaultBlocks.length);
  $("v-tiers").innerHTML = tiers.map((c, i) => '<div class="hc-tierrow tt' + i + '"><span>' + TRAIT_TIERS[i] + '</span><div class="bar"><i style="width:' + ((c / tot) * 100).toFixed(1) + '%"></i></div><code>' + c + " · " + ((c / tot) * 100).toFixed(1) + "%</code></div>").join("") +
    '<p class="hc-note">' + esc(t("hc.tierNote")) + "</p>";
  // tags in vault
  const counts = new Map();
  for (const b of vaultBlocks) for (const tg of bitsToTags(b.tags)) counts.set(tg[1], (counts.get(tg[1]) || 0) + 1);
  const tagRows = [...counts.entries()].map(([n, c]) => [TAGS.find((x) => x[1] === n), c]).sort((a, b) => b[0][4] - a[0][4] || b[1] - a[1]);
  $("v-tags").innerHTML = tagRows.slice(0, 60).map(([tg, c]) => '<span class="hc-tag ' + (tg[2] === "SC" ? "sc" : tg[4] >= 10 ? "w-hi" : tg[4] >= 6 ? "w-mid" : "") + '" title="' + esc(tagName(tg)) + " · w=" + tg[4] + (tg[5] ? " (provisional)" : "") + '">' + esc(tg[1]) + "<b>" + c + "</b></span>").join("");
  renderChecks();
  renderTickets();
  renderEvents();
}
async function renderChecks() {
  const evs = await src.vaultEvents();
  if (src.kind === "live" && !evs.length) {
    // No vault-events endpoint yet: showing the recomputation with zero
    // events would paint four red failures on a healthy chain.
    $("hc-checks").innerHTML = '<p class="hc-note">' + esc(t("hc.checksUnavailable")) + "</p>";
    return;
  }
  // recompute from events only (spec §10.6)
  let S_all = 0, D = 0, Don = 0, minted = 0, fromBal = 0, paid = 0, live = 0, liveSum = 0;
  const scoreOf = new Map();
  for (const e of evs) {
    if (e.kind === "BatchSwapped") {
      S_all += e.payout; minted += e.minted; fromBal += e.fromBalance; live += e.ids.length;
      for (const id of e.ids) { const b = await src.getBlock(id); scoreOf.set(id, b.score); liveSum += b.score; }
    } else if (e.kind === "DrawCommitted") { D += e.n; paid += e.paid; }
    else if (e.kind === "PrizeAwarded") { live -= 1; liveSum -= scoreOf.get(e.id) ?? (await src.getBlock(e.id)).score; }
    else if (e.kind === "Donation") Don += e.amount;
  }
  const v = snap.vault;
  const T = v.totalSupply, Vb = v.tokenBalance;
  const i1l = T + 44 * D + Don, i1r = S_all + Vb;
  const i2l = T - Vb, i2r = S_all - 44 * D - Don;
  const chk = (ok, name, expr) => '<div class="hc-check' + (ok ? "" : " bad") + '"><b>' + (ok ? "✓" : "✗") + " " + esc(name) + "</b><code>" + expr + "</code></div>";
  $("hc-checks").innerHTML =
    chk(i1l === i1r, t("hc.i1"), "T + 44·D + Don = " + fmtInt(T) + " + 44·" + D + " + " + Don + " = " + fmtInt(i1l) + " ; S_all + V = " + fmtInt(S_all) + " + " + fmtInt(Vb) + " = " + fmtInt(i1r)) +
    chk(i2l === i2r, t("hc.i2"), "T − V = " + fmtInt(i2l) + " ; S_all − 44·D − Don = " + fmtInt(i2r)) +
    chk(minted === T, t("hc.i3"), "Σ minted = " + fmtInt(minted) + " ; totalSupply = " + fmtInt(T)) +
    chk(live === v.liveCount && liveSum === v.liveScoreSum, t("hc.i5"), "events → liveCount " + live + ", liveScoreSum " + liveSum + " ; views → " + v.liveCount + ", " + v.liveScoreSum) +
    '<p class="hc-note">' + esc(t("hc.checkNote")) + "</p>";
}
function renderTickets() {
  const v = snap.vault;
  const box = $("v-tickets");
  let html = "";
  if (v.available <= C.MIN_VAULT_FOR_DRAW) html += '<div class="hc-paused">' + esc(tf("hc.paused", { n: v.available })) + "</div>";
  else html += '<p class="hc-note">' + esc(tf("hc.canDraw", { n: v.available - C.MIN_VAULT_FOR_DRAW, a: v.available })) + "</p>";
  if (!v.tickets.length) html += '<span class="hc-qempty">' + esc(t("hc.noTickets")) + "</span>";
  for (const tk of v.tickets) {
    const wait = Math.max(0, tk.resolveHeight - snap.tip);
    const blocksLeft = wait === 0 ? 0 : snap.window.remaining + (wait - 1) * C.WINDOW_BLOCKS;
    html += '<div class="hc-ticket"><b>#' + tk.ticketId + "</b><span>" + esc(tf("hc.ticketLine", { n: tk.n, h: fmtInt(tk.resolveHeight), a: tk.availableAtCommit })) + "</span><span>" +
      esc(wait === 0 ? t("hc.settling") : tf("hc.ticketEta", { b: fmtInt(blocksLeft), d: fmtDur(blocksLeft) })) + "</span></div>";
  }
  box.innerHTML = html;
}
async function renderEvents() {
  const evs = (await src.vaultEvents()).slice(-40).reverse();
  $("v-events").innerHTML = evs.map((e) => {
    let what = "";
    if (e.kind === "BatchSwapped") what = tf("hc.evSwap", { ids: e.ids.map((i) => "#" + i).join(" "), p: e.payout, b: e.fromBalance, m: e.minted });
    else if (e.kind === "DrawCommitted") what = tf("hc.evDraw", { id: e.ticketId, n: e.n, h: e.resolveHeight, a: e.availableAtCommit });
    else if (e.kind === "PrizeAwarded") what = tf("hc.evPrize", { id: e.ticketId, h: e.id, to: short(e.to) });
    else if (e.kind === "DrawSettled") what = tf("hc.evSettled", { id: e.ticketId });
    else if (e.kind === "Donation") what = tf("hc.evDonate", { n: e.amount });
    return '<div class="hc-ev"><code>BSC ' + fmtInt(e.bsc) + "</code><b>" + esc(e.kind) + "</b><span>" + esc(what) + "</span></div>";
  }).join("");
}
$("quote-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const ids = [...new Set(($("quote-in").value.match(/\d+/g) || []).map(Number))].sort((a, b) => a - b);
  const out = $("quote-out");
  if (!ids.length) { out.textContent = t("hc.quoteNone"); return; }
  const bs = [];
  for (const id of ids) {
    const b = await src.getBlock(id);
    if (!b) { out.textContent = tf("hc.quoteBad", { h: id }); return; }
    if (b.proven === false) { out.textContent = "#" + id + " " + t("hc.pendingProof"); return; }
    if (b.vaulted) { out.textContent = tf("hc.quoteVaulted", { h: id }); return; }
    bs.push(b);
  }
  const payout = bs.reduce((a, b) => a + b.score, 0);
  const fromBal = Math.min(snap.vault.tokenBalance, payout), minted = payout - fromBal;
  const zero = bs.filter((b) => b.score === 0).map((b) => "#" + b.height);
  out.innerHTML = tf("hc.quoteRes", { n: bs.length, p: "<b>" + payout + "</b>", b: "<b>" + fromBal + "</b>", m: "<b>" + minted + "</b>" }) +
    (zero.length ? "<br>" + esc(tf("hc.quoteZero", { ids: zero.join(" ") })) : "") + "<br>" + esc(t("hc.quoteSim"));
});

// ---------- gallery ----------
async function renderGallery() {
  const all = await src.listBlocks(snap.tip, snap.tip);
  let list = all;
  if (gallerySet === "vault") list = list.filter((b) => b.vaulted);
  else if (gallerySet === "rare") list = list.filter((b) => traitTier(b.traitPoints) >= 2);
  else if (gallerySet === "first") list = list.filter((b) => b.firstTags !== 0n);
  if (gallerySort === "score") list = [...list].sort((a, b) => b.score - a.score || b.height - a.height);
  else if (gallerySort === "trait") list = [...list].sort((a, b) => b.traitPoints - a.traitPoints || b.height - a.height);
  const g = $("hc-gallery");
  g.textContent = "";
  for (const b of list.slice(0, galleryN)) {
    const card = document.createElement("div");
    card.className = "hc-card";
    const pending = b.proven === false;
    const si = pending ? [] : bitsToTags(b.tags).filter((x) => x[2] === "SI").sort((a, c) => c[4] - a[4]).slice(0, 3);
    const nFirst = pending ? 0 : bitsToTags(b.firstTags).length;
    card.innerHTML = "<canvas></canvas>" +
      '<div class="hc-cardb"><div class="hc-cardh"><b>HAT #' + fmtInt(b.height) + "</b><span>" + (pending ? esc(t("hc.pendingProof")) : b.score + "<small>" + esc(t("hc.pts")) + "</small>") + "</span></div>" +
      (pending ? "" :
        '<div class="hc-chips">' + tierChip(b.score) + traitChip(b.traitPoints) + (nFirst ? '<span class="hc-tag first">★ ' + esc(tf("hc.firstN", { n: nFirst })) + "</span>" : "") + "</div>" +
        '<div class="hc-chips">' + si.map((x) => '<span class="hc-tag ' + (x[4] >= 10 ? "w-hi" : x[4] >= 6 ? "w-mid" : "") + '">' + esc(tagName(x)) + "</span>").join("") + "</div>") +
      '<div class="hc-cardm"><span>' + esc(dispHandle(b.handle, b.miner)) + "</span><span>" + (pending ? tf("hc.cubeShares", { n: b.shareCount }) : (b.vaulted ? '<span class="hc-vaulted">' + esc(t("hc.inVault")) + "</span>" : fmtInt(b.steps) + " " + esc(t("hc.stepsU")))) + "</span></div></div>";
    if (!pending) paintMini(card.querySelector("canvas"), b.seed, b.body, b.finalFood === 0xffff ? -1 : b.finalFood, 6);
    card.addEventListener("click", () => openHat(b.height));
    g.appendChild(card);
  }
  $("g-more").hidden = list.length <= galleryN;
}
function bindSeg(id, fn) {
  $(id).addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    $(id).querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b));
    fn(b.dataset.v || b.dataset.mode);
  });
}

// ---------- HAT modal (replay + on-chain check) ----------
let replay = null;
async function openHat(h) {
  const b = await src.getBlock(h);
  if (!b) return;
  history.replaceState(null, "", "#hat-" + h);
  $("hc-modal").hidden = false;
  document.body.style.overflow = "hidden";
  if (b.proven === false) {
    // Sealed, awaiting GameProven: no game, no replay yet.
    replay = null;
    $("r-vout").hidden = true;
    $("r-stat").textContent = t("hc.pendingProof");
    $("r-bar").style.width = "0%";
    mountBoard($("m-board"), 1).paint({ obst: new Uint8Array(1024), snake: [], food: -1 });
    $("m-info").innerHTML =
      "<h3>HAT #" + fmtInt(b.height) + "</h3>" +
      '<div class="sub">' + esc(t("hc.pendingProof")) + "</div>" +
      '<div class="hc-kv">' +
      kv(t("hc.kMiner"), "<b>" + esc(dispHandle(b.handle, b.miner)) + "</b> <code>" + short(b.miner) + "</code>") +
      kv(t("hc.kShares"), "<b>" + b.shareCount + "</b> · target 2^" + b.targetLog2.toFixed(2) + (b.extensions ? " · " + esc(tf("hc.tipExt", { n: b.extensions })) : "")) +
      kv(t("hc.kWork"), "<b>" + fmtLog2(b.workLog2) + "</b>") +
      kv(t("hc.kSealed"), "<b>BSC " + fmtInt(b.sealedAt) + "</b> · " + esc(ago(b.sealedMs))) +
      kv("blockHash", "<code>" + b.blockHash + "</code>") +
      kv("prevBlockHash", "<code>" + b.prevBlockHash + "</code>") +
      kv("winningShare", "<code>" + b.winningShareHash + "</code>") +
      kv("drawEntropy", "<code>" + b.drawEntropy + "</code>") +
      "</div>" +
      '<p class="hc-note">' + esc(t("hc.pendingProofNote")) + "</p>";
    return;
  }
  const tags = bitsToTags(b.tags);
  const first = new Set(bitsToTags(b.firstTags).map((x) => x[1]));
  const tagHtml = (grp) => tags.filter((x) => x[2] === grp).sort((a, c) => c[4] - a[4]).map((x) =>
    '<span class="hc-tag ' + (first.has(x[1]) ? "first" : x[4] >= 10 ? "w-hi" : x[4] >= 6 ? "w-mid" : grp === "SC" ? "sc" : "") + '" title="' + esc(x[1]) + " · w=" + x[4] + '">' + (first.has(x[1]) ? "★ " : "") + esc(tagName(x)) + (grp === "SI" ? "<b>" + x[4] + "</b>" : "") + "</span>").join("");
  const kv = (k, v) => "<span>" + esc(k) + "</span><div>" + v + "</div>";
  $("m-info").innerHTML =
    "<h3>HAT #" + fmtInt(b.height) + "</h3>" +
    '<div class="sub">' + tierChip(b.score) + " " + traitChip(b.traitPoints) + " · " + b.traitPoints + " pt · " + (b.vaulted ? esc(t("hc.inVault")) : esc(t("hc.owner")) + " <code>" + short(b.owner) + "</code>") + "</div>" +
    '<div class="hc-kv">' +
    kv(t("hc.kScore"), "<b>" + b.score + " · " + esc(t("hc.kLen")) + " " + b.length + "</b>") +
    kv(t("hc.kSteps"), "<b>" + fmtInt(b.steps) + " · " + esc(outcomeName(b.outcome)) + "</b>") +
    kv(t("hc.kMiner"), "<b>" + esc(dispHandle(b.handle, b.miner)) + "</b> <code>" + short(b.miner) + "</code>") +
    kv(t("hc.kShares"), "<b>" + b.shareCount + "</b> · target 2^" + b.targetLog2.toFixed(2) + (b.extensions ? " · " + esc(tf("hc.tipExt", { n: b.extensions })) : "")) +
    kv(t("hc.kWork"), "<b>" + fmtLog2(b.workLog2) + "</b>" + (b.penalty ? " · ×" + (b.penalty + 1) : "")) +
    kv(t("hc.kSealed"), "<b>BSC " + fmtInt(b.sealedAt) + "</b> · " + esc(ago(b.sealedMs))) +
    kv("seed", "<code>" + b.seed + "</code>") +
    kv("blockHash", "<code>" + b.blockHash + "</code>") +
    kv("prevBlockHash", "<code>" + b.prevBlockHash + "</code>") +
    kv("gameHash", "<code>" + b.gameHash + "</code>") +
    kv("winningShare", "<code>" + b.winningShareHash + "</code>") +
    kv("drawEntropy", "<code>" + b.drawEntropy + "</code>") +
    kv(t("hc.kSource"), "<b>" + esc(b.ref === "genesis" ? t("hc.refGenesis") : b.ref === "live" ? t("hc.refLive") : tf("hc.refTest", { r: b.ref })) + "</b>") +
    "</div>" +
    '<h4 class="hc-h3">' + esc(t("hc.tagsSI")) + '</h4><div class="hc-taglist">' + (tagHtml("SI") || "—") + "</div>" +
    '<h4 class="hc-h3">' + esc(t("hc.tagsSC")) + '</h4><div class="hc-taglist">' + (tagHtml("SC") || "—") + "</div>" +
    '<p class="hc-note">' + esc(t("hc.modalNote")) + "</p>";
  // replay
  const data = await src.loadActions(h);
  const st = E.newGame(data.seed);
  const total = b.steps + (b.outcome === 4 ? 0 : 1);
  const acts = [];
  for (let k = 0; k < total; k++) acts.push((data.packed[k >> 2] >> (6 - (k & 3) * 2)) & 3);
  const board = mountBoard($("m-board"), 1);
  replay = { b, st, acts, k: 0, board, playing: false, speed: 4, timer: 0, dead: false, seed: data.seed };
  $("r-vout").hidden = true;
  paintReplay();
}
function paintReplay() {
  const r = replay;
  r.board.paint({ obst: r.st.obst, snake: r.st.snake, food: r.st.food });
  $("r-stat").textContent = tf("hc.rStat", { k: fmtInt(r.st.steps), n: fmtInt(r.b.steps), s: r.st.score });
  $("r-bar").style.width = ((r.k / Math.max(1, r.acts.length)) * 100).toFixed(1) + "%";
  $("r-play").textContent = r.playing ? t("hc.rPause") : t("hc.rPlay");
}
function stepReplay() {
  const r = replay;
  if (r.k >= r.acts.length || r.dead) { r.playing = false; return false; }
  if (E.apply(r.st, r.acts[r.k])) { r.dead = true; r.k++; r.playing = false; return false; }
  r.k++;
  return true;
}
function tickReplay() {
  if (!replay || !replay.playing) return;
  for (let i = 0; i < replay.speed; i++) if (!stepReplay()) break;
  paintReplay();
  if (replay.playing) replay.timer = setTimeout(tickReplay, 60);
}
$("r-play").addEventListener("click", () => { if (!replay) return; replay.playing = !replay.playing; paintReplay(); if (replay.playing) tickReplay(); });
$("r-step").addEventListener("click", () => { if (!replay) return; replay.playing = false; stepReplay(); paintReplay(); });
$("r-speed").addEventListener("click", () => { if (!replay) return; replay.speed = replay.speed === 1 ? 4 : replay.speed === 4 ? 16 : 1; $("r-speed").textContent = replay.speed + "x"; });
$("r-end").addEventListener("click", () => { if (!replay) return; replay.playing = false; while (stepReplay()); paintReplay(); });
function closeModal() {
  $("hc-modal").hidden = true;
  document.body.style.overflow = "";
  if (replay) { replay.playing = false; clearTimeout(replay.timer); }
  replay = null;
  if (location.hash.startsWith("#hat-")) history.replaceState(null, "", location.pathname + location.search);
}
$("m-close").addEventListener("click", closeModal);
$("hc-modal").addEventListener("click", (e) => { if (e.target === $("hc-modal")) closeModal(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("hc-modal").hidden) closeModal(); });

async function rpcCall(method, params) {
  const urls = [window.HAHA_RPC_URL || "/rpc/", "https://bsc-dataseed.binance.org", "https://bsc-dataseed1.defibit.io", "https://bsc-rpc.publicnode.com"];
  const one = (u) => fetch(u, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }) })
    .then((r) => { if (!r.ok) throw new Error("http " + r.status); return r.json(); })
    .then((j) => { if (j.error) throw new Error(j.error.message || "rpc"); return j.result; });
  return Promise.any(urls.map(one));
}
$("r-verify").addEventListener("click", async () => {
  if (!replay) return;
  const out = $("r-vout");
  out.hidden = false;
  const r = replay;
  if (r.k >= r.acts.length || r.dead) { out.textContent = t("hc.vEnd"); return; }
  out.textContent = t("hc.vAsking");
  try {
    if (!model) {
      const w = await fetch("/hahachain-model/weights-int8.json").then((x) => x.json());
      model = E.createModel(w);
    }
    const obs = new Int32Array(E.IN_DIM);
    E.encode(r.st, obs);
    const local = E.forward(model, obs);
    let body = "";
    for (let i = 0; i < obs.length; i++) body += (obs[i] & 255).toString(16).padStart(2, "0");
    const data = "0x67e950a8" + (32).toString(16).padStart(64, "0") + obs.length.toString(16).padStart(64, "0") + body.padEnd(Math.ceil(obs.length / 32) * 64, "0");
    const t0 = performance.now();
    const res = await rpcCall("eth_call", [{ to: HAHAAGENT, data, gas: "0x1c9c380" }, "latest"]);
    const ms = Math.round(performance.now() - t0);
    const hx = String(res).replace(/^0x/, "");
    const chain = [0, 1, 2, 3].map((k) => BigInt.asIntN(256, BigInt("0x" + hx.slice(k * 64, k * 64 + 64))));
    let best = 0;
    for (let k = 1; k < 4; k++) if (chain[k] > chain[best]) best = k;
    const world = E.absoluteAction(E.facingOf(r.st), best);
    const same = chain.every((v, k) => v.toString() === String(local.logits[k]));
    const recorded = r.acts[r.k];
    const ok = same && world === recorded;
    out.innerHTML = '<span class="' + (ok ? "ok" : "bad") + '">' + esc(ok ? tf("hc.vOk", { k: r.st.steps + 1 }) : tf("hc.vBad", { k: r.st.steps + 1 })) + "</span><br>infer() → [" + chain.join(", ") + "] · " + ms + " ms";
  } catch (e) {
    out.innerHTML = '<span class="bad">' + esc(tf("hc.vErr", { m: e.message || e })) + "</span>";
  }
});

// ---------- main loop ----------
async function refresh(type) {
  snap = await src.snapshot();
  if (!C) C = src.constants;
  const sealed = snap.tip !== lastTip;
  // A proof landing changes no height: rebuild the row/gallery when the
  // pending set changes, so a pending cube flips to scored without
  // waiting for the next seal.
  const pendingKey = (snap.pendingProof || []).join(",");
  const proved = pendingKey !== lastPendingKey;
  const changed = sealed || proved;
  if (sealed) {
    series = await src.chainSeries(144);
  }
  renderHero();
  renderWindow();
  renderBlockRow(changed && lastTip !== -1);
  await renderMap();
  if (changed) { renderCharts(); renderWinners(); }
  if (snap.vault.eventCount !== lastVaultEv || sealed) {
    lastVaultEv = snap.vault.eventCount;
    await renderVault();
  } else renderTickets();
  if (changed) await renderGallery();
  lastTip = snap.tip;
  lastPendingKey = pendingKey;
}
function rerenderAll() { lastTip = -1; lastVaultEv = -1; lastPendingKey = ""; minedKeys = []; refresh("lang"); }

bindSeg("hc-colormode", (m) => { colorMode = m; renderMap(); });
bindSeg("f-set", (v) => { gallerySet = v; galleryN = 24; renderGallery(); });
bindSeg("f-sort", (v) => { gallerySort = v; galleryN = 24; renderGallery(); });
$("g-more").addEventListener("click", () => { galleryN += 24; renderGallery(); });
$("map-back").addEventListener("click", () => selectBlock(null));
if (I() && I().onChange) I().onChange(() => { rerenderAll(); if (replay) openHat(replay.b.height); });

(async () => {
  try {
    await src.init();
    C = src.constants;
    if (src.kind !== "sim") $("hc-simbar").hidden = true;
    await refresh("init");
    src.subscribe((ev) => refresh(ev.type));
    const m = location.hash.match(/^#hat-(\d+)$/);
    if (m) openHat(+m[1]);
    window.__hahaChain = { src, snap: () => snap, openHat, selectBlock, ready: true };
  } catch (e) {
    console.error(e);
    $("hc-simbar").innerHTML = '<b class="hc-simbadge">!</b><span>' + esc(tf("hc.loadErr", { m: e.message || e })) + "</span>";
  }
})();
