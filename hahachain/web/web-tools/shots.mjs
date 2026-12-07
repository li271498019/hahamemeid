import { createRequire } from "module";
const require = createRequire("/workspace/hahaagent-redesign/tools/package.json");
const { chromium } = require("playwright-core");
const BASE = "http://127.0.0.1:8743/hahachain.html";
const OUT = "/workspace/haha-chain/web-shots/";
const only = process.argv[2];
const browser = await chromium.launch({ executablePath: "/usr/bin/google-chrome", args: ["--no-sandbox"] });
const errors = [];
async function shot(name, lang, viewport, mobile, extra) {
  const ctx = await browser.newContext({ viewport, deviceScaleFactor: mobile ? 2 : 1, isMobile: mobile, hasTouch: mobile, locale: lang === "zh" ? "zh-CN" : "en-US" });
  await ctx.addInitScript((l) => { try { localStorage.setItem("haha.lang", l); } catch (e) {} }, lang);
  const page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push(name + " pageerror " + e.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push(name + " console " + m.text()); });
  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.waitForFunction(() => window.__hahaChain && window.__hahaChain.ready, null, { timeout: 30000 });
  await page.waitForTimeout(1500);
  await page.addStyleTag({ content: "header.nav{position:static!important}" });
  if (extra) await extra(page);
  else await page.screenshot({ path: OUT + name + ".png", fullPage: true });
  await ctx.close();
}
const D = { width: 1280, height: 900 }, M = { width: 390, height: 844 };
const jobs = [
  ["desktop-zh-full", "zh", D, false],
  ["desktop-en-full", "en", D, false],
  ["mobile-zh-full", "zh", M, true],
  ["mobile-en-full", "en", M, true],
  ["desktop-zh-top", "zh", D, false, async (p) => { await p.screenshot({ path: OUT + "desktop-zh-top.png" }); }],
  ["desktop-zh-map-quality", "zh", D, false, async (p) => {
    await p.click('#hc-colormode button[data-mode="quality"]');
    await p.waitForTimeout(300);
    await (await p.$("#hc-map")).screenshot({ path: OUT + "desktop-zh-map-quality.png" });
  }],
  ["desktop-zh-tooltip", "zh", D, false, async (p) => {
    const sq = await p.$("#map-main .hc-sq.best") || await p.$("#map-main .hc-sq");
    await sq.hover();
    await p.waitForTimeout(200);
    await (await p.$("#hc-map")).screenshot({ path: OUT + "desktop-zh-map-tooltip.png" });
  }],
  ["desktop-zh-mining", "zh", D, false, async (p) => { await (await p.$("#hc-mining")).screenshot({ path: OUT + "desktop-zh-mining.png" }); }],
  ["desktop-zh-vault", "zh", D, false, async (p) => { await (await p.$("#hc-vault")).screenshot({ path: OUT + "desktop-zh-vault.png" }); }],
  ["desktop-zh-hats", "zh", D, false, async (p) => { await (await p.$("#hc-hats")).screenshot({ path: OUT + "desktop-zh-hats.png" }); }],
  ["desktop-zh-modal", "zh", D, false, async (p) => {
    await p.evaluate(() => window.__hahaChain.openHat(1));
    await p.waitForTimeout(800);
    await p.click("#r-end");
    await p.waitForTimeout(300);
    await p.screenshot({ path: OUT + "desktop-zh-modal-genesis.png" });
  }],
  ["desktop-en-pastblock", "en", D, false, async (p) => {
    await p.click("#hc-mined .hc-cube:nth-child(2)");
    await p.waitForTimeout(600);
    await (await p.$("#hc-map")).screenshot({ path: OUT + "desktop-en-map-pastblock.png" });
  }],
  ["mobile-zh-modal", "zh", M, true, async (p) => {
    await p.evaluate(() => window.__hahaChain.openHat(1));
    await p.waitForTimeout(800);
    await p.screenshot({ path: OUT + "mobile-zh-modal-genesis.png" });
  }],
];
for (const j of jobs) if (!only || j[0].includes(only)) await shot(...j);
console.log("errors:", errors.length ? errors : "none");
await browser.close();
