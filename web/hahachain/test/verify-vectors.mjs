/**
 * Bit-for-bit check of the JS HahaChainModel and simulator.
 *
 *   node web/hahachain/test/verify-vectors.mjs
 *
 * Proves, against hahachain/weights/test-vectors.json:
 *   - first-step 147-int observation
 *   - hidden layers h1 (64) and h2 (32)
 *   - int256 logits and argmax action (lowest index on ties)
 *   - full-game score, length, steps, time, outcome, result hash
 *
 * Also checks the packed weights blob, the model hash, and the three
 * published chained blocks in hahachain/previews/chain.json.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import * as E from "../js/engine.js";
import { l1ForHeight, playChained } from "../js/hahachain-adapter.js";
import { HahaChainConfig } from "../js/hahachain-config.js";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "../../..");
const weights = JSON.parse(fs.readFileSync(path.join(root, "hahachain/weights/weights-int8.json"), "utf8"));
const vectors = JSON.parse(fs.readFileSync(path.join(root, "hahachain/weights/test-vectors.json"), "utf8"));
const bin = fs.readFileSync(path.join(root, "hahachain/weights/weights-int8.bin"));
const chain = JSON.parse(fs.readFileSync(path.join(root, "hahachain/previews/chain.json"), "utf8"));

let failed = 0;
function check(name, cond, detail) {
  if (cond) {
    console.log("  ok  " + name);
    return;
  }
  failed += 1;
  console.error("  FAIL " + name + (detail ? " — " + detail : ""));
}

function firstMismatch(got, exp) {
  const n = Math.max(got.length, exp.length);
  for (let i = 0; i < n; i++) {
    if (got[i] !== exp[i]) return "index " + i + " got " + got[i] + " expected " + exp[i];
  }
  return "length " + got.length + " vs " + exp.length;
}

function sameHex(a, b) {
  return String(a).toLowerCase() === String(b).toLowerCase();
}

console.log("keccak");
check(
  "keccak256 empty",
  E.bytesToHex(E.keccak256(new Uint8Array()), false) === "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470",
);
check(
  "keccak256 abc",
  E.bytesToHex(E.keccak256(E.utf8("abc")), false) === "4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45",
);
const selector = E.bytesToHex(E.keccak256(E.utf8("mintBlock(uint256)")).slice(0, 4), false);
check("mintBlock selector", selector === "5b706838", selector);

console.log("weights");
const packed = E.packWeights(weights);
check("packed length", packed.length === vectors.packed_len, String(packed.length));
check("packed bytes == weights-int8.bin", Buffer.compare(packed, bin) === 0);
const modelHash = E.modelHashOf(weights);
check("model hash", sameHex(E.bytesToHex(modelHash), chain[0].model_hash), E.bytesToHex(modelHash));
check("param count", weights.params === E.PARAMS && weights.architecture.join(",") === "147,64,32,4");

const model = E.createModel(weights);
const obs = new Int32Array(E.IN_DIM);

console.log("test vectors (" + vectors.cases.length + ")");
for (let c = 0; c < vectors.cases.length; c++) {
  const row = vectors.cases[c];
  const seed = E.hexToBytes(row.seed);
  const st = E.newGame(seed);
  E.encode(st, obs);
  const gotIn = Array.from(obs);
  const fwd = E.forward(model, obs);
  const label = "case " + c + " " + row.seed.slice(0, 8);

  check(label + " input", gotIn.length === 147 && gotIn.every((v, i) => v === row.input[i]), firstMismatch(gotIn, row.input));
  check(label + " h1", fwd.h1.every((v, i) => v === row.h1[i]), firstMismatch(fwd.h1, row.h1));
  check(label + " h2", fwd.h2.every((v, i) => v === row.h2[i]), firstMismatch(fwd.h2, row.h2));
  check(label + " logits", fwd.logits.every((v, i) => v === row.logits[i]), firstMismatch(fwd.logits, row.logits));
  check(label + " action", fwd.action === row.action, "got " + fwd.action);

  const t0 = Date.now();
  const result = E.play(seed, model);
  const ms = Date.now() - t0;
  const outcome = E.OUTCOME_NAME[result.outcome];
  check(
    label + " final",
    result.score === row.final.score &&
      result.length === row.final.length &&
      result.steps === row.final.steps &&
      result.gameTime === row.final.game_time &&
      outcome === row.final.outcome &&
      sameHex(E.bytesToHex(result.resultHash), row.final.hash),
    JSON.stringify({
      score: result.score,
      length: result.length,
      steps: result.steps,
      gameTime: result.gameTime,
      outcome,
      hash: E.bytesToHex(result.resultHash),
      ms,
    }),
  );
  console.log("       played in " + ms + "ms  score " + result.score + " steps " + result.steps);
}

console.log("published chain");
let parent = E.zeroHash();
for (const row of chain) {
  const anchor = E.hexToBytes(row.l1_anchor);
  const seed = E.gameSeed(parent, anchor, row.height);
  check("block " + row.height + " seed", sameHex(E.bytesToHex(seed), row.seed), E.bytesToHex(seed));
  const result = E.play(seed, model);
  const built = E.buildBlock({
    height: row.height,
    parent,
    l1Anchor: anchor,
    startL1: row.start_l1,
    endL1: row.end_l1,
    model: modelHash,
    result,
  });
  check("block " + row.height + " score/steps/outcome",
    result.score === row.score && result.steps === row.steps && result.outcome === row.outcome,
    JSON.stringify({ score: result.score, steps: result.steps, outcome: result.outcome }));
  check("block " + row.height + " stateRoot", sameHex(E.bytesToHex(built.stateRoot), row.state_root), E.bytesToHex(built.stateRoot));
  check("block " + row.height + " blockHash", sameHex(E.bytesToHex(built.blockHash), row.block_hash), E.bytesToHex(built.blockHash));
  check("block " + row.height + " parent", sameHex(E.bytesToHex(parent), row.parent));
  parent = built.blockHash;
}

console.log("adapter schedule");
{
  const cfg = HahaChainConfig;
  let parent = E.bytesToHex(E.zeroHash());
  for (const row of chain) {
    const l1 = l1ForHeight(row.height, cfg, chain);
    check("adapter l1 " + row.height, l1.l1Anchor.toLowerCase() === row.l1_anchor.toLowerCase() && l1.startL1 === row.start_l1, JSON.stringify(l1));
    const block = playChained(model, modelHash, parent, row.height, cfg, chain);
    check("adapter block " + row.height, block.blockHash.toLowerCase() === row.block_hash.toLowerCase(), block.blockHash);
    parent = block.blockHash;
  }
  const l4 = l1ForHeight(4, cfg, chain);
  const expectAnchor = E.bytesToHex(E.keccak256(E.concatBytes(E.utf8(cfg.demo.anchorTag), E.u256Bytes(l4.startL1 - 1))));
  check("demo anchor height 4", l4.l1Anchor === expectAnchor && l4.startL1 === 136519725 + 120, l4.l1Anchor);
}

if (failed) {
  console.error("\n" + failed + " check(s) failed");
  process.exit(1);
}
console.log("\nALL CHECKS PASSED — JS HahaChainModel matches test-vectors.json bit-for-bit");
