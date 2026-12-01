#!/usr/bin/env node
// 导出 HahaAgent 逻辑合约的 ABI + bytecode + bin（供部署面板 agent.html 使用）。
// 数据合约（SSTORE2）无 ABI：runtime code 就是 weights-int8.bin，部署走手工 initcode。
// 用法：node tools/deploy-panel/export-hahaagent.mjs
import { readFileSync, writeFileSync, copyFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { execSync } from "node:child_process";

const __dirname = dirname(fileURLToPath(import.meta.url));
const ROOT = join(__dirname, "..", "..");

const MODEL_HASH = "0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550";

const specCommit = (() => {
  try {
    return execSync("git rev-parse --short HEAD", { cwd: ROOT }).toString().trim();
  } catch {
    return "unknown";
  }
})();

const outDir = join(__dirname, "public", "agent");
mkdirSync(outDir, { recursive: true });

// 复制权重 bin（数据合约 runtime code）
const binSrc = join(ROOT, "hahachain-continued", "weights", "weights-int8.bin");
copyFileSync(binSrc, join(outDir, "weights-int8.bin"));
const binBytes = readFileSync(binSrc);

// 导出 HahaAgent 逻辑合约 ABI + bytecode
const artifact = JSON.parse(readFileSync(join(ROOT, "out", "HahaAgent.sol", "HahaAgent.json"), "utf8"));
writeFileSync(join(outDir, "HahaAgent.abi.json"), JSON.stringify(artifact.abi, null, 2));
writeFileSync(
  join(outDir, "HahaAgent.bytecode.json"),
  JSON.stringify({ bytecode: artifact.bytecode.object }, null, 2)
);

const manifest = {
  kind: "haha-agent-handoff",
  specCommit,
  compiler: "0.8.28",
  viaIr: true,
  optimizerRuns: 200,
  evmVersion: "cancun",
  modelHash: MODEL_HASH,
  weightsBytes: binBytes.length,
  weightsBinPath: "tools/deploy-panel/public/agent/weights-int8.bin",
  // 数据合约（SSTORE2）：手工 initcode 部署，无 ABI，runtime code = bin
  weightsContract: {
    name: "HahaAgentWeights",
    ctorTypes: [],
    isSstore2: true,
  },
  // 逻辑合约：构造参数 = 数据合约地址
  logicContract: {
    name: "HahaAgent",
    source: "src/hahachain/HahaAgent.sol:HahaAgent",
    ctorTypes: ["address"],
    bytecodeBytes: Math.floor(artifact.deployedBytecode.object.length / 2) - 1,
  },
};

writeFileSync(join(outDir, "handoff.json"), JSON.stringify(manifest, null, 2));

console.log("已导出 HahaAgent 面板产物 -> public/agent/");
console.log(`  weights-int8.bin (${binBytes.length} bytes)`);
console.log(`  HahaAgent.abi.json + HahaAgent.bytecode.json`);
console.log(`  HahaAgent 运行时 ${manifest.logicContract.bytecodeBytes} bytes`);
console.log(`  modelHash ${MODEL_HASH}`);
