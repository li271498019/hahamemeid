// Local anvil dry-run of the v1.2 deploy order.
// Refuses every RPC that is not loopback, and every chain id other than 31337.
import { createRequire } from "node:module";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const ethers = require("ethers");
const logic = require("./deploy-logic.js");

const HERE = dirname(fileURLToPath(import.meta.url));
const RPC = process.env.ANVIL_RPC || "http://127.0.0.1:8545";
const HAHA_AGENT = "0x5EbfAAB62168C4349391ba8c3285320A906dD026";
const MODEL_HASH = "0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550";
// Sentinel for this anvil run only. Not a frozen vkey and not a panel default.
const DRY_RUN_VKEY = "0x" + "11".repeat(32);
const FORBIDDEN_VKEY_PREFIXES = ["0092f0f3", "00ac48dc"];

function fail(message) {
  throw new Error(message);
}

function readJson(path) {
  return JSON.parse(readFileSync(path, "utf8"));
}

function stepByName(manifest, name) {
  return manifest.order.find((step) => step.name === name);
}

function keccak(hex) {
  return ethers.utils.keccak256(hex);
}

function assertLocalRpc(rpc) {
  const url = new URL(rpc);
  const host = url.hostname.replace(/^\[|\]$/g, "");
  if (host !== "127.0.0.1" && host !== "localhost" && host !== "::1") {
    fail("refusing non-local RPC host " + host);
  }
}

function scanSources() {
  const files = ["index.html", "README.md", "deploy-logic.js"];
  const manifest = readJson(join(HERE, "artifacts", "manifest.json"));
  const blobs = files.map((file) => readFileSync(join(HERE, file), "utf8"));
  blobs.push(JSON.stringify(manifest.order));
  for (const prefix of FORBIDDEN_VKEY_PREFIXES) {
    if (blobs.some((blob) => blob.includes(prefix))) {
      fail("unfrozen vkey prefix " + prefix + " is present in the panel, README, or manifest order");
    }
  }
  const html = blobs[0];
  const readme = blobs[1];
  if (html.includes("confirm(")) fail("index.html still has a confirm() bypass");
  if (/bytecode\s*\+/.test(html)) fail("index.html concatenates constructor encoding onto bytecode");
  if (!html.includes("new ethers.ContractFactory(packet.abi, packet.bytecode, state.signer)")) {
    fail("index.html does not deploy with ContractFactory(abi, raw bytecode, signer)");
  }
  if (!html.includes("factory.deploy(...packet.ethersValues)")) {
    fail("index.html does not call deploy(...values)");
  }
  if (readme.includes("13 个") || readme.includes("可选") || readme.includes("不用则填")) {
    fail("README still describes the old 13-arg list or an optional runner");
  }
  if (!readme.includes("必填") || !readme.includes("留空")) {
    fail("README does not say the runner is required and programVkey stays empty");
  }
  const chain = stepByName(manifest, "HahaChain");
  const shape = logic.assertV12HahaChain(chain);
  if (!shape.ok) fail(shape.error);
  if (chain.args[2].default !== null) fail("programVkey default is not empty");
  return manifest;
}

function assertCreateMatchesEthers() {
  const from = HAHA_AGENT;
  for (const nonce of [0, 1, 2, 127, 128, 255, 256, 1000]) {
    const ours = logic.predictCreateAddress(from, nonce, keccak);
    const theirs = ethers.utils.getContractAddress({ from, nonce }).toLowerCase();
    if (ours !== theirs) fail("CREATE mismatch at nonce " + nonce + ": " + ours + " vs " + theirs);
  }
  if (logic.vaultNonce(4) !== 5) fail("vault nonce must be the HahaChain nonce plus one");
}

function sampleRaw(manifest, overrides) {
  const step = stepByName(manifest, "HahaChain");
  const raw = {};
  for (const arg of step.args) {
    if (overrides && Object.prototype.hasOwnProperty.call(overrides, arg.name)) raw[arg.name] = overrides[arg.name];
    else if (arg.default != null) raw[arg.name] = arg.default;
    else raw[arg.name] = "";
  }
  return raw;
}

function runLogicTests(manifest) {
  const runner = "0x1111111111111111111111111111111111111111";
  const renderer = "0x2222222222222222222222222222222222222222";
  const tags = "0x3333333333333333333333333333333333333333";
  const agent = HAHA_AGENT.toLowerCase();
  const predicted = "0x4444444444444444444444444444444444444444";
  const withCode = new Set([runner, renderer, tags, agent]);
  const base = {
    hahaAgent: agent,
    renderer,
    runner,
    tags,
    programVkey: DRY_RUN_VKEY,
    vault: predicted
  };
  const ctx = {
    predictedVault: predicted,
    codeAt(address) {
      return withCode.has(String(address).toLowerCase()) ? "0x60016000" : "0x";
    }
  };
  const step = stepByName(manifest, "HahaChain");
  const good = logic.validateStep(step, sampleRaw(manifest, base), ctx);
  if (!good.ok) fail("valid HahaChain args were rejected: " + good.errors.join("; "));
  if (good.values[7] !== predicted) fail("vault value was not kept at argument 8");

  const emptyVkey = logic.validateProgramVkey("");
  const zeroVkey = logic.validateProgramVkey("0x" + "00".repeat(32));
  const shortZero = logic.validateProgramVkey("0x0");
  if (emptyVkey.ok || zeroVkey.ok || shortZero.ok) fail("empty or zero programVkey was accepted");

  const zeroRunner = logic.validateStep(step, sampleRaw(manifest, { ...base, runner: logic.ZERO_ADDRESS }), ctx);
  if (zeroRunner.ok) fail("address(0) runner was accepted");
  const noCodeRunner = logic.validateStep(
    step,
    sampleRaw(manifest, { ...base, runner: "0x5555555555555555555555555555555555555555" }),
    ctx
  );
  if (noCodeRunner.ok) fail("runner with no code was accepted");
  const zeroRenderer = logic.validateStep(step, sampleRaw(manifest, { ...base, renderer: logic.ZERO_ADDRESS }), ctx);
  if (zeroRenderer.ok) fail("address(0) renderer was accepted");

  const rendererStep = stepByName(manifest, "HahaChainRenderer");
  const stub = logic.validateStep(rendererStep, { chain: logic.ZERO_ADDRESS }, {});
  if (!stub.ok) fail("Renderer chain=0 stub was rejected");

  const wrongVault = logic.validateStep(step, sampleRaw(manifest, { ...base, vault: runner }), ctx);
  if (wrongVault.ok) fail("a hand-filled vault address was accepted");
}

function revertText(error) {
  const candidates = [error?.error?.data, error?.data, error?.error?.error?.data];
  for (const data of candidates) {
    const hex = typeof data === "string" ? data : data?.data;
    if (typeof hex === "string" && hex.startsWith("0x08c379a0")) {
      try {
        return ethers.utils.defaultAbiCoder.decode(["string"], "0x" + hex.slice(10))[0];
      } catch {
        // fall through to the message text
      }
    }
  }
  return String(error?.reason || error?.error?.message || error?.message || error);
}

function toEthersValues(step, values) {
  return values.map((value, index) => (step.args[index].type === "uint256" ? ethers.BigNumber.from(value) : value));
}

function assertOldPatternThrows(artifacts) {
  const art = artifacts.HahaChainRunner;
  const iface = new ethers.utils.Interface(art.abi);
  const encoded = iface.encodeDeploy([HAHA_AGENT]);
  const broken = new ethers.ContractFactory(art.abi, art.bytecode + encoded.slice(2));
  let threw = false;
  let message = "";
  try {
    broken.getDeployTransaction();
  } catch (error) {
    threw = true;
    message = error.message;
  }
  if (!threw) fail("ethers v5 accepted a pre-encoded bytecode with deploy() and no constructor args");
  return message;
}

function loadArtifacts(manifest) {
  const artifacts = {};
  for (const step of manifest.order) {
    if (step.kind !== "deploy") continue;
    artifacts[step.name] = readJson(join(HERE, "artifacts", step.name + ".json"));
    const match = logic.assertManifestMatchesAbi(step, artifacts[step.name].abi);
    if (!match.ok) fail(match.error);
  }
  return artifacts;
}

function compileMock() {
  const forge = process.env.FORGE || "forge";
  const result = spawnSync(forge, ["build", "--root", join(HERE, "dry-run")], {
    encoding: "utf8"
  });
  if (result.status !== 0) {
    fail("forge build of MockModelHash failed: " + (result.stderr || result.stdout));
  }
  const art = readJson(join(HERE, "dry-run", "out", "MockModelHash.sol", "MockModelHash.json"));
  return art.deployedBytecode.object;
}

async function simulate(provider, signer, artifacts, manifest, name, values, links) {
  const art = artifacts[name];
  const step = stepByName(manifest, name);
  const linked = logic.linkLibraries(art.bytecode, art.linkReferences, links);
  if (!linked.ok) fail(linked.error);
  const ethersValues = toEthersValues(step, values);
  const factory = new ethers.ContractFactory(art.abi, linked.bytecode, signer);
  const tx = factory.getDeployTransaction(...ethersValues);
  const from = await signer.getAddress();
  // ethers provider.call drops a missing `to` as null, so anvil does not treat it as CREATE.
  // Send the raw request with only from+data.
  try {
    const returned = await provider.send("eth_call", [{ from, data: tx.data }, "latest"]);
    const bytes = (String(returned).length - 2) / 2;
    if (bytes < 1000) {
      return { ok: false, error: "creation eth_call returned only " + bytes + " bytes" };
    }
    return { ok: true, returnedBytes: bytes };
  } catch (error) {
    return { ok: false, error: revertText(error) };
  }
}

async function deploy(provider, signer, artifacts, manifest, name, values, links) {
  const art = artifacts[name];
  const step = stepByName(manifest, name);
  const linked = logic.linkLibraries(art.bytecode, art.linkReferences, links);
  if (!linked.ok) fail(linked.error);
  const deployer = await signer.getAddress();
  const nonce = await provider.getTransactionCount(deployer, "pending");
  const ethersValues = toEthersValues(step, values);
  const factory = new ethers.ContractFactory(art.abi, linked.bytecode, signer);
  const iface = new ethers.utils.Interface(art.abi);
  const encoded = ethersValues.length ? iface.encodeDeploy(ethersValues) : "0x";
  const expected = linked.bytecode + (encoded === "0x" ? "" : encoded.slice(2));
  const preview = factory.getDeployTransaction(...ethersValues);
  if (preview.data.toLowerCase() !== expected.toLowerCase()) {
    fail(name + " getDeployTransaction does not match one constructor encoding appended to raw bytecode");
  }
  const child = await factory.deploy(...ethersValues);
  const receipt = await child.deployTransaction.wait();
  if (receipt.status !== 1) fail(name + " deployment reverted");
  const tx = await provider.getTransaction(receipt.transactionHash);
  if (tx.data.toLowerCase() !== expected.toLowerCase()) {
    fail(name + " mined calldata is not raw bytecode plus one constructor encoding");
  }
  if (tx.data.includes("__$")) fail(name + " was sent with an unlinked placeholder");
  const address = receipt.contractAddress.toLowerCase();
  const predicted = logic.predictCreateAddress(deployer, nonce, keccak);
  if (address !== predicted) fail(name + " address " + address + " != CREATE prediction " + predicted);
  return {
    name,
    address,
    txHash: receipt.transactionHash,
    nonce,
    gasUsed: receipt.gasUsed.toString(),
    encoded,
    args: values,
    contract: child
  };
}

async function main() {
  if (ethers.version !== "ethers/5.7.2") fail("expected ethers 5.7.2, got " + ethers.version);
  const manifest = scanSources();
  assertCreateMatchesEthers();
  runLogicTests(manifest);
  const artifacts = loadArtifacts(manifest);
  const oldPatternError = assertOldPatternThrows(artifacts);
  assertLocalRpc(RPC);

  const provider = new ethers.providers.JsonRpcProvider(RPC);
  const network = await provider.getNetwork();
  if (Number(network.chainId) !== 31337) {
    fail("refusing chainId " + network.chainId + "; anvil dry-run only allows 31337");
  }
  const signer = provider.getSigner(0);
  const deployer = (await signer.getAddress()).toLowerCase();
  const runtime = compileMock();
  await provider.send("anvil_setCode", [HAHA_AGENT, runtime]);
  const model = new ethers.Contract(HAHA_AGENT, ["function modelHash() view returns (bytes32)"], provider);
  const etched = (await model.modelHash()).toLowerCase();
  if (etched !== MODEL_HASH) fail("etched modelHash " + etched + " != " + MODEL_HASH);

  const deployed = {};
  const records = [];
  async function validatedValues(name, raw, extra) {
    const step = stepByName(manifest, name);
    const map = {};
    for (const arg of step.args) {
      if (arg.check !== "linked-code" && arg.check !== "deployed-chain") continue;
      const addr = raw[arg.name];
      if (logic.isHexAddress(addr) && !logic.isZeroAddress(addr)) {
        map[addr.toLowerCase()] = await provider.getCode(addr);
      }
    }
    const validated = logic.validateStep(step, raw, {
      predictedVault: extra.predictedVault || null,
      deployedChain: extra.deployedChain || null,
      codeAt(address) {
        return map[String(address || "").toLowerCase()];
      }
    });
    if (!validated.ok) fail(name + " panel checks rejected the dry-run args: " + validated.errors.join("; "));
    return validated.values;
  }

  const decode = await deploy(provider, signer, artifacts, manifest, "HahaDecode", [], deployed);
  deployed.HahaDecode = decode.address;
  records.push(decode);

  const tags = await deploy(provider, signer, artifacts, manifest, "HahaTags", [], deployed);
  deployed.HahaTags = tags.address;
  records.push(tags);

  const runnerRaw = { hahaAgent: HAHA_AGENT, chain_: logic.ZERO_ADDRESS };
  const runnerValues = await validatedValues("HahaChainRunner", runnerRaw, {});
  const runner = await deploy(provider, signer, artifacts, manifest, "HahaChainRunner", runnerValues, deployed);
  deployed.HahaChainRunner = runner.address;
  records.push(runner);

  const rendererRaw = { chain: logic.ZERO_ADDRESS };
  const rendererValues = await validatedValues("HahaChainRenderer", rendererRaw, {});
  const renderer = await deploy(provider, signer, artifacts, manifest, "HahaChainRenderer", rendererValues, deployed);
  deployed.HahaChainRenderer = renderer.address;
  records.push(renderer);

  const chainNonce = await provider.getTransactionCount(deployer, "pending");
  const vaultNonce = logic.vaultNonce(chainNonce);
  const predictedVault = logic.predictCreateAddress(deployer, vaultNonce, keccak);
  const predictedChain = logic.predictCreateAddress(deployer, chainNonce, keccak);
  const vaultCodeBefore = await provider.getCode(predictedVault);
  if (logic.hasBytecode(vaultCodeBefore)) fail("predicted vault already has code");
  const runnerCode = await provider.getCode(runner.address);
  const rendererCode = await provider.getCode(renderer.address);
  if (!logic.hasBytecode(runnerCode) || !logic.hasBytecode(rendererCode)) {
    fail("runner or renderer has no code before HahaChain");
  }

  const chainStep = stepByName(manifest, "HahaChain");
  const chainRaw = {};
  for (const arg of chainStep.args) {
    if (arg.default != null) chainRaw[arg.name] = arg.default;
  }
  chainRaw.programVkey = DRY_RUN_VKEY;
  chainRaw.renderer = renderer.address;
  chainRaw.runner = runner.address;
  chainRaw.tags = tags.address;
  chainRaw.vault = predictedVault;
  const chainValues = await validatedValues("HahaChain", chainRaw, { predictedVault });
  const chain = await deploy(provider, signer, artifacts, manifest, "HahaChain", chainValues, deployed);
  if (chain.address !== predictedChain) fail("HahaChain landed at " + chain.address + ", predicted " + predictedChain);
  if (chain.nonce !== chainNonce) fail("HahaChain nonce moved during deploy");
  deployed.HahaChain = chain.address;
  records.push(chain);

  const onchainVault = (await chain.contract.VAULT()).toLowerCase();
  const onchainRunner = (await chain.contract.RUNNER()).toLowerCase();
  const onchainRenderer = (await chain.contract.RENDERER()).toLowerCase();
  const onchainTags = (await chain.contract.TAGS()).toLowerCase();
  if (onchainVault !== predictedVault) fail("VAULT() " + onchainVault + " != predicted " + predictedVault);
  if (onchainRunner !== runner.address || onchainRenderer !== renderer.address || onchainTags !== tags.address) {
    fail("HahaChain immutables do not match the deployed Runner, Renderer, or Tags");
  }
  const runtimeCode = (await provider.getCode(chain.address)).toLowerCase();
  if (!runtimeCode.includes(DRY_RUN_VKEY.slice(2))) fail("runtime bytecode does not contain the dry-run programVkey");
  if (!runtimeCode.includes(decode.address.slice(2))) fail("runtime bytecode does not contain HahaDecode");

  const vaultRaw = { chain: chain.address, maxSwapBatch: "20" };
  const vaultValues = await validatedValues("HahaChainVault", vaultRaw, { deployedChain: chain.address });
  const vault = await deploy(provider, signer, artifacts, manifest, "HahaChainVault", vaultValues, deployed);
  if (vault.nonce !== vaultNonce) fail("Vault nonce " + vault.nonce + " != predicted " + vaultNonce);
  if (vault.address !== predictedVault) fail("Vault address " + vault.address + " != predicted " + predictedVault);
  records.push(vault);
  const vaultChain = (await vault.contract.CHAIN()).toLowerCase();
  const hahaToken = (await vault.contract.HAHA_TOKEN()).toLowerCase();
  const maxSwap = (await vault.contract.MAX_SWAP_BATCH()).toString();
  if (vaultChain !== chain.address) fail("Vault.CHAIN() is not HahaChain");
  if (maxSwap !== "20") fail("MAX_SWAP_BATCH is " + maxSwap);

  // After Vault, so the CREATE nonce between HahaChain and Vault stays consecutive.
  const setChainTx = await runner.contract.setChain(chain.address);
  const setChainReceipt = await setChainTx.wait();
  if (setChainReceipt.status !== 1) fail("runner setChain reverted");
  const bound = (await runner.contract.chain()).toLowerCase();
  if (bound !== chain.address) fail("runner.chain() is not HahaChain");

  const named = {};
  chainStep.args.forEach((arg, index) => {
    named[arg.name] = chainValues[index];
  });

  const negativeRunner = await simulate(
    provider, signer, artifacts, manifest, "HahaChain",
    chainValues.map((value, index) => (chainStep.args[index].name === "runner" ? logic.ZERO_ADDRESS : value)),
    deployed
  );
  const negativeRenderer = await simulate(
    provider, signer, artifacts, manifest, "HahaChain",
    chainValues.map((value, index) => (chainStep.args[index].name === "renderer" ? logic.ZERO_ADDRESS : value)),
    deployed
  );
  const negativeNoCode = await simulate(
    provider, signer, artifacts, manifest, "HahaChain",
    chainValues.map((value, index) => (chainStep.args[index].name === "renderer" ? deployer : value)),
    deployed
  );
  const futureVault = logic.predictCreateAddress(deployer, logic.vaultNonce(await provider.getTransactionCount(deployer, "pending")), keccak);
  const vaultNoCodeValues = chainValues.map((value, index) => (
    chainStep.args[index].name === "vault" ? futureVault : value
  ));
  const negativeVault = await simulate(provider, signer, artifacts, manifest, "HahaChain", vaultNoCodeValues, deployed);
  const zeroVkeyValues = chainValues.map((value, index) => (
    chainStep.args[index].name === "programVkey" ? "0x" + "00".repeat(32) : value
  ));
  const zeroVkeyCall = await simulate(provider, signer, artifacts, manifest, "HahaChain", zeroVkeyValues, deployed);
  const zeroVkeyPanel = logic.validateProgramVkey("0x" + "00".repeat(32));

  if (negativeRunner.ok || !negativeRunner.error.includes("runner has no code")) {
    fail("runner address(0) did not revert as expected: " + JSON.stringify(negativeRunner));
  }
  if (negativeRenderer.ok || !negativeRenderer.error.includes("renderer has no code")) {
    fail("renderer address(0) did not revert as expected: " + JSON.stringify(negativeRenderer));
  }
  if (negativeNoCode.ok || !negativeNoCode.error.includes("renderer has no code")) {
    fail("renderer without code did not revert as expected: " + JSON.stringify(negativeNoCode));
  }
  if (!negativeVault.ok) fail("constructor rejected a CREATE-predicted vault with no code: " + negativeVault.error);
  if (zeroVkeyPanel.ok) fail("panel accepted a zero programVkey");
  if (!zeroVkeyCall.ok) fail("contract rejected a zero programVkey; the panel block is the mainnet gate: " + zeroVkeyCall.error);

  const report = {
    ok: true,
    rpc: RPC,
    chainId: 31337,
    ethers: ethers.version,
    deployer,
    etchedHahaAgent: { address: HAHA_AGENT, modelHash: etched },
    programVkey: {
      value: DRY_RUN_VKEY,
      prefilledInPanel: false,
      foundInRuntime: true,
      note: "anvil sentinel only; the panel field stays empty"
    },
    order: records.map((record) => ({
      name: record.name,
      nonce: record.nonce,
      address: record.address,
      txHash: record.txHash,
      gasUsed: record.gasUsed
    })),
    prediction: {
      hahaChainNonce: chain.nonce,
      vaultNonce: vault.nonce,
      predictedHahaChain: predictedChain,
      predictedVault,
      vaultCodeBeforeHahaChain: vaultCodeBefore,
      actualVault: vault.address,
      hahaChainVaultImmutable: onchainVault,
      matched: vault.address === predictedVault && onchainVault === predictedVault
    },
    hahaChainArgs: named,
    hahaChainEncoded: chain.encoded,
    runnerArgs: { hahaAgent: runnerValues[0] },
    rendererArgs: { chain: rendererValues[0] },
    vaultArgs: { chain: vaultValues[0], maxSwapBatch: vaultValues[1], hahaToken },
    immutables: {
      HAHA_AGENT: (await chain.contract.HAHA_AGENT()).toLowerCase(),
      SP1_VERIFIER: (await chain.contract.SP1_VERIFIER()).toLowerCase(),
      AI_REGISTRY: (await chain.contract.AI_REGISTRY()).toLowerCase(),
      RENDERER: onchainRenderer,
      RUNNER: onchainRunner,
      TAGS: onchainTags,
      VAULT: onchainVault,
      WINDOW_BLOCKS: (await chain.contract.WINDOW_BLOCKS()).toString(),
      TARGET_SHARES: (await chain.contract.TARGET_SHARES()).toString(),
      INITIAL_TARGET: (await chain.contract.INITIAL_TARGET()).toString(),
      MODEL_HASH: (await chain.contract.MODEL_HASH()).toLowerCase()
    },
    negative: {
      oldEthersPatternThrows: true,
      oldEthersPatternError: oldPatternError,
      runnerZero: negativeRunner.error,
      rendererZero: negativeRenderer.error,
      rendererNoCode: negativeNoCode.error,
      vaultWithoutCodeAcceptedByConstructor: negativeVault.ok,
      zeroProgramVkeyRejectedByPanel: !zeroVkeyPanel.ok,
      zeroProgramVkeyAcceptedByContract: zeroVkeyCall.ok
    }
  };
  console.log(JSON.stringify(report, null, 2));
}

main().catch((error) => {
  console.error(JSON.stringify({ ok: false, error: error.stack || error.message }, null, 2));
  process.exit(1);
});
