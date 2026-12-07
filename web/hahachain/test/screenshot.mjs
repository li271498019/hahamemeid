/**
 * Headless shots of the companion app.
 *   node web/hahachain/test/screenshot.mjs
 * Writes /opt/cursor/artifacts/hahachain-web-*.png
 */
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { setTimeout as sleep } from "node:timers/promises";

const PORT = 8765;
const CDP = 9333;
const ROOT = new URL("../../../", import.meta.url);
const OUT = "/opt/cursor/artifacts";
const BASE = `http://127.0.0.1:${PORT}/web/hahachain/index.html`;

mkdirSync(OUT, { recursive: true });

function pollHttp(url, tries = 50) {
  return (async () => {
    for (let i = 0; i < tries; i++) {
      try {
        const res = await fetch(url);
        if (res.ok || res.status === 200) return;
      } catch { /* retry */ }
      await sleep(200);
    }
    throw new Error("timeout waiting for " + url);
  })();
}

class Cdp {
  constructor(ws) {
    this.ws = ws;
    this.id = 0;
    this.pending = new Map();
    this.ready = new Promise((resolve, reject) => {
      if (ws.readyState === 1) resolve();
      ws.addEventListener("open", () => resolve());
      ws.addEventListener("error", () => reject(new Error("websocket failed")));
    });
    ws.addEventListener("message", (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.method === "Runtime.exceptionThrown") {
        console.error("PAGE EXC", msg.params.exceptionDetails && msg.params.exceptionDetails.text, msg.params.exceptionDetails && msg.params.exceptionDetails.exception && msg.params.exceptionDetails.exception.description);
      }
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(msg.error.message || JSON.stringify(msg.error)));
        else resolve(msg.result || {});
      }
    });
  }
  async send(method, params = {}) {
    await this.ready;
    const id = ++this.id;
    this.ws.send(JSON.stringify({ id, method, params }));
    return new Promise((resolve, reject) => this.pending.set(id, { resolve, reject }));
  }
}

const server = spawn("python3", ["-m", "http.server", String(PORT), "--bind", "127.0.0.1"], {
  cwd: new URL(".", ROOT).pathname,
  stdio: "ignore",
});
const chrome = spawn("google-chrome", [
  "--headless=new",
  "--disable-gpu",
  "--no-sandbox",
  "--disable-dev-shm-usage",
  "--hide-scrollbars",
  "--force-device-scale-factor=1",
  `--remote-debugging-port=${CDP}`,
  "about:blank",
], { stdio: "ignore" });

try {
  await pollHttp(`http://127.0.0.1:${PORT}/web/hahachain/index.html`);
  await pollHttp(`http://127.0.0.1:${CDP}/json/version`);
  const version = await fetch(`http://127.0.0.1:${CDP}/json/version`).then((r) => r.json());
  const browser = new Cdp(new WebSocket(version.webSocketDebuggerUrl));
  const { targetId } = await browser.send("Target.createTarget", { url: "about:blank" });
  const targets = await fetch(`http://127.0.0.1:${CDP}/json/list`).then((r) => r.json());
  const page = targets.find((t) => t.id === targetId) || targets.find((t) => t.type === "page");
  const cdp = new Cdp(new WebSocket(page.webSocketDebuggerUrl));
  await cdp.send("Page.enable");
  await cdp.send("Runtime.enable");
  await cdp.send("Emulation.setDeviceMetricsOverride", {
    width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false,
  });

  async function evalJson(expression) {
    const result = await cdp.send("Runtime.evaluate", { expression, returnByValue: true });
    return result.result && result.result.value;
  }

  async function goto(url) {
    await cdp.send("Page.navigate", { url });
    for (let i = 0; i < 80; i++) {
      const ready = await evalJson("document.body && document.body.dataset.ready");
      if (ready === "1" || ready === "error") return ready;
      await sleep(250);
    }
    throw new Error("page did not become ready: " + url);
  }

  async function waitFor(expression, ms = 8000) {
    const start = Date.now();
    while (Date.now() - start < ms) {
      if (await evalJson(expression)) return true;
      await sleep(200);
    }
    return false;
  }

  async function shoot(name) {
    const metrics = await cdp.send("Page.getLayoutMetrics");
    const size = metrics.cssContentSize || metrics.contentSize;
    const width = Math.ceil(size.width);
    const height = Math.min(4200, Math.ceil(size.height));
    const shot = await cdp.send("Page.captureScreenshot", {
      format: "png",
      captureBeyondViewport: true,
      clip: { x: 0, y: 0, width, height, scale: 1 },
    });
    const file = `${OUT}/${name}.png`;
    writeFileSync(file, Buffer.from(shot.data, "base64"));
    console.log("wrote", file, width + "x" + height);
  }

  const ready = await goto(BASE + "#explorer");
  if (ready !== "1") throw new Error("boot failed: " + await evalJson("document.getElementById('boot-msg') && document.getElementById('boot-msg').textContent"));
  await waitFor("Number(document.body.dataset.steps) >= 4");
  console.log("explorer", JSON.stringify(await evalJson("({steps:document.body.dataset.steps,cards:document.querySelectorAll('.bcard').length,canvas:document.getElementById('arena-canvas')&&document.getElementById('arena-canvas').width,status:document.getElementById('status-text')&&document.getElementById('status-text').textContent})")));
  await shoot("hahachain-web-explorer-desktop");

  await goto(BASE + "#block/1");
  if (!await waitFor("document.body.dataset.verify === 'ok'")) {
    throw new Error("block 1 did not verify: " + await evalJson("document.body.dataset.verify"));
  }
  await shoot("hahachain-web-block-desktop");

  await goto(BASE + "#mint");
  await waitFor("document.body.dataset.view === 'mint'");
  await shoot("hahachain-web-mint-desktop");

  await goto(BASE + "#leaderboard");
  await waitFor("document.body.dataset.view === 'leaderboard'");
  await shoot("hahachain-web-leaderboard-desktop");

  await goto(BASE + "#protocol");
  await waitFor("document.body.dataset.view === 'protocol'");
  await shoot("hahachain-web-protocol-desktop");

  await cdp.send("Emulation.setDeviceMetricsOverride", {
    width: 390, height: 844, deviceScaleFactor: 1, mobile: true,
  });

  await goto(BASE + "#explorer");
  await waitFor("Number(document.body.dataset.steps) >= 1");
  await shoot("hahachain-web-explorer-mobile");

  await goto(BASE + "#block/1");
  await waitFor("document.body.dataset.verify === 'ok'");
  await shoot("hahachain-web-block-mobile");

  await goto(BASE + "#mint");
  await waitFor("document.body.dataset.view === 'mint'");
  await shoot("hahachain-web-mint-mobile");

  await goto(BASE + "#protocol");
  await waitFor("document.body.dataset.view === 'protocol'");
  await shoot("hahachain-web-protocol-mobile");

  console.log("screenshots done");
} finally {
  chrome.kill("SIGKILL");
  server.kill("SIGKILL");
}
