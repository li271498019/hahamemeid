// HahaAgent 部署面板逻辑（2 合约：SSTORE2 数据合约 + 逻辑合约）。
const ethers = window.ethers;

const CHAIN_MAINNET = 56;
const CHAIN_TESTNET = 97;

const MODEL_HASH = "0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550";
// test-vectors.json 首个 case 的首步输入与期望 logits（链上 infer 自检用）。
const VECTOR0_INPUT =
  "000000000000900000000000000000000000000000909000000000000000000000000000000000008100000000000000008100900000000000000000000000000000000000000000000000000000000000c9e1d9e1d9d1d9e1d9f9f1f900f1f9f1d1e9f9f1f9f9f1e9d9f97ff9f100f9f9d9000000e100f1e1c900f90000f9f9f1e1e9f900f9e9f1f9d1f9f90000f9e9e9ecf47f7f7f7f0000";
const VECTOR0_LOGITS = [6988, -3390, -27599, 19480];

const CONTRACTS = [
  { name: "HahaAgentWeights", ctorTypes: [], isSstore2: true },
  { name: "HahaAgent", ctorTypes: ["address"], args: (ctx) => [ctx.weightsAddr] },
];

const state = {
  provider: null,
  signer: null,
  address: null,
  chainId: 0,
  mode: "mainnet",
  verifyKey: "",
  handoff: null,
  verified: {},
  selfCheck: [],
  stepState: {},
};

function $(id) {
  return document.getElementById(id);
}

async function init() {
  const handoff = await (await fetch("public/agent/handoff.json")).json();
  state.handoff = handoff;
  $("meta-commit").textContent = "commit: " + handoff.specCommit;
  $("p-modelhash").textContent = handoff.modelHash;
  $("p-weights").textContent = handoff.weightsBytes + " bytes";
  $("hint-modelhash").textContent = handoff.modelHash.slice(0, 10) + "…" + handoff.modelHash.slice(-4);

  setMode(localStorage.getItem("hahaagent-mode") || "mainnet");
  loadStepState();
  bindEvents();
  renderSteps();

  if (window.ethereum) {
    try {
      const accounts = await window.ethereum.request({ method: "eth_accounts" });
      if (accounts && accounts.length) {
        await connectWallet("metamask");
      }
    } catch (e) {
      /* ignore */
    }
  }
}

function bindEvents() {
  $("btn-connect").addEventListener("click", () => connectWallet("metamask"));
  $("btn-connect-okx").addEventListener("click", () => connectWallet("okx"));
  $("btn-switch-net").addEventListener("click", switchNetwork);
  $("btn-mainnet").addEventListener("click", () => setMode("mainnet"));
  $("btn-testnet").addEventListener("click", () => setMode("testnet"));
  $("btn-export").addEventListener("click", exportState);
  $("btn-import").addEventListener("click", () => $("import-file").click());
  $("import-file").addEventListener("change", importState);
  $("verify-key").addEventListener("input", (e) => (state.verifyKey = e.target.value.trim()));
  $("btn-verify").addEventListener("click", verifyLogic);
  $("btn-selfcheck").addEventListener("click", runSelfCheck);
  $("btn-infer").addEventListener("click", callInfer);
  $("btn-receipt-copy").addEventListener("click", () => copyReceipt("json"));
  $("btn-receipt-md").addEventListener("click", () => copyReceipt("md"));
  $("btn-receipt-download").addEventListener("click", downloadReceipt);
  if (window.ethereum) {
    window.ethereum.on("accountsChanged", () => location.reload());
    window.ethereum.on("chainChanged", () => location.reload());
  }
}

function injectedProvider(type) {
  if (type === "okx" && window.okxwallet) return window.okxwallet;
  return window.ethereum;
}

async function connectWallet(type) {
  const inj = injectedProvider(type);
  if (!inj) {
    alert(type === "okx" ? "未检测到 OKX 钱包。" : "未检测到 MetaMask。");
    return;
  }
  try {
    await inj.request({ method: "eth_requestAccounts" });
  } catch (e) {
    alert("连接被拒绝：" + (e.message || e));
    return;
  }
  state.provider = new ethers.BrowserProvider(inj);
  state.signer = await state.provider.getSigner();
  state.address = await state.signer.getAddress();
  const net = await state.provider.getNetwork();
  state.chainId = Number(net.chainId);
  renderWallet();
  refreshOverview();
  onNetworkChanged();
}

function renderWallet() {
  $("addr").textContent = state.address ? shorten(state.address) : "—";
  if (state.chainId === CHAIN_MAINNET) {
    $("net-badge").textContent = "BSC 主网";
    $("net-badge").className = "badge badge-green";
  } else if (state.chainId === CHAIN_TESTNET) {
    $("net-badge").textContent = "BSC 测试网";
    $("net-badge").className = "badge badge-green";
  } else {
    $("net-badge").textContent = "错误网络";
    $("net-badge").className = "badge badge-red";
  }
  refreshBalance();
}

async function refreshBalance() {
  if (!state.provider || !state.address) {
    $("balance").textContent = "—";
    return;
  }
  const bal = await state.provider.getBalance(state.address);
  $("balance").textContent = ethers.formatEther(bal).slice(0, 8) + " BNB";
}

async function onNetworkChanged() {
  const target = targetChainId();
  const mismatch = state.chainId !== 0 && state.chainId !== target;
  $("net-warning").classList.toggle("hidden", !mismatch);
  refreshOverview();
}

async function switchNetwork() {
  const inj = window.ethereum || window.okxwallet;
  if (!inj) return;
  const target = targetChainId();
  const params =
    target === CHAIN_MAINNET
      ? { chainId: "0x38", chainName: "BNB Smart Chain", rpcUrls: ["https://bsc-dataseed.binance.org"], nativeCurrency: { name: "BNB", symbol: "BNB", decimals: 18 }, blockExplorerUrls: ["https://bscscan.com"] }
      : { chainId: "0x61", chainName: "BNB Testnet", rpcUrls: ["https://data-seed-prebsc-1-s1.binance.org:8545"], nativeCurrency: { name: "BNB", symbol: "BNB", decimals: 18 }, blockExplorerUrls: ["https://testnet.bscscan.com"] };
  try {
    await inj.request({ method: "wallet_switchEthereumChain", params: [{ chainId: params.chainId }] });
  } catch (e) {
    if (e.code === 4902) {
      await inj.request({ method: "wallet_addEthereumChain", params: [params] });
    }
  }
}

function targetChainId() {
  return state.mode === "mainnet" ? CHAIN_MAINNET : CHAIN_TESTNET;
}

function setMode(mode) {
  state.mode = mode;
  localStorage.setItem("hahaagent-mode", mode);
  $("btn-mainnet").className = mode === "mainnet" ? "btn btn-active" : "btn btn-outline";
  $("btn-testnet").className = mode === "testnet" ? "btn btn-active" : "btn btn-outline";
  $("p-chain").textContent = mode === "mainnet" ? "56 (BSC 主网)" : "97 (BSC 测试网)";
  loadStepState();
  renderSteps();
  onNetworkChanged();
}

function storageKey() {
  return "hahaagent-progress-" + targetChainId();
}

function loadStepState() {
  try {
    state.stepState = JSON.parse(localStorage.getItem(storageKey()) || "{}");
  } catch {
    state.stepState = {};
  }
}

function saveStepState() {
  localStorage.setItem(storageKey(), JSON.stringify(state.stepState));
}

function stepOf(name) {
  return state.stepState[name] || {};
}

function renderSteps() {
  const el = $("steps");
  el.innerHTML = "";
  const prevDone = { ok: true };
  for (const c of CONTRACTS) {
    const st = stepOf(c.name);
    const status = st.status || "pending";
    const reason = cannotReason(c, status, prevDone);
    const div = document.createElement("div");
    div.className = "step";
    div.innerHTML = `
      <div class="step-head">
        <strong>${c.isSstore2 ? "①" : "②"} ${c.name}</strong>
        <span class="status ${statusClass(status)}">${statusText(status)}</span>
      </div>
      <div class="step-body">
        <div class="step-meta">
          <span>tx: ${st.txHash ? shorten(st.txHash) : "—"}</span>
          <span>地址: ${st.contractAddress ? shorten(st.contractAddress) : "—"}</span>
          <span>区块: ${st.blockNumber || "—"}</span>
        </div>
        <div class="step-actions">
          <button class="btn btn-primary" data-name="${c.name}" data-status="${status}">${status === "sent" ? "查询确认" : "执行部署"}</button>
        </div>
        ${st.error ? `<div class="error">${st.error}</div>` : ""}
      </div>`;
    el.appendChild(div);
    if (status !== "confirmed") prevDone.ok = false;
  }
  document.querySelectorAll("#steps button").forEach((b) => {
    b.addEventListener("click", () => {
      const c = CONTRACTS.find((x) => x.name === b.dataset.name);
      executeDeploy(c, b.dataset.status, cannotReason(c, b.dataset.status, prevDone));
    });
  });
}

function cannotReason(c, status, prevDone) {
  if (status === "confirmed") return "已完成";
  if (status === "sent") return "";
  const idx = CONTRACTS.indexOf(c);
  if (idx > 0) {
    const prev = CONTRACTS[idx - 1];
    const prevSt = stepOf(prev.name);
    if (prevSt.status !== "confirmed") return "请先完成上一步 " + prev.name;
  }
  if (!state.signer) return "请先连接钱包";
  if (state.chainId !== targetChainId()) return "请切换到目标网络";
  return "";
}

function statusText(s) {
  return { pending: "待部署", sent: "已发送待确认", confirmed: "已确认", failed: "失败" }[s] || s;
}

function statusClass(s) {
  return { pending: "badge-gray", sent: "badge-yellow", confirmed: "badge-green", failed: "badge-red" }[s] || "badge-gray";
}

function shorten(a) {
  return a ? a.slice(0, 6) + "…" + a.slice(-4) : "—";
}

async function loadArtifact() {
  const [abiRes, bcRes] = await Promise.all([
    fetch("public/agent/HahaAgent.abi.json"),
    fetch("public/agent/HahaAgent.bytecode.json"),
  ]);
  const abi = await abiRes.json();
  const bc = await bcRes.json();
  return { abi, bytecode: bc.bytecode };
}

function buildCtx() {
  return { weightsAddr: stepOf("HahaAgentWeights").contractAddress };
}

function encodeCreationCode(bytecode, ctorTypes, args) {
  const coder = ethers.AbiCoder.defaultAbiCoder();
  const argsHex = ctorTypes.length ? coder.encode(ctorTypes, args).slice(2) : "";
  return bytecode + argsHex;
}

function buildSstore2Initcode(binBytes) {
  const len = binBytes.length;
  const initcode = new Uint8Array(len + 14);
  initcode[0] = 0x61;
  initcode[1] = (len >> 8) & 0xff;
  initcode[2] = len & 0xff;
  initcode[3] = 0x60;
  initcode[4] = 0x0e;
  initcode[5] = 0x60;
  initcode[6] = 0x00;
  initcode[7] = 0x39;
  initcode[8] = 0x61;
  initcode[9] = (len >> 8) & 0xff;
  initcode[10] = len & 0xff;
  initcode[11] = 0x60;
  initcode[12] = 0x00;
  initcode[13] = 0xf3;
  initcode.set(binBytes, 14);
  return initcode;
}

async function executeDeploy(c, status, reason) {
  if (reason) {
    alert(reason);
    return;
  }
  try {
    if (status === "sent") {
      await confirmSent(c);
      return;
    }
    const existing = stepOf(c.name)?.contractAddress;
    if (existing) {
      const code = await state.provider.getCode(existing);
      if (code && code !== "0x") {
        state.stepState[c.name] = { ...state.stepState[c.name], status: "confirmed" };
        saveStepState();
        renderSteps();
        refreshOverview();
        return;
      }
    }

    let data;
    if (c.isSstore2) {
      const binBuf = await (await fetch("public/agent/weights-int8.bin")).arrayBuffer();
      const initcode = buildSstore2Initcode(new Uint8Array(binBuf));
      data = ethers.hexlify(initcode);
    } else {
      const { abi, bytecode } = await loadArtifact();
      const args = c.args(buildCtx());
      data = encodeCreationCode(bytecode, c.ctorTypes, args);
    }

    const tx = await state.signer.sendTransaction({ data });
    state.stepState[c.name] = { ...state.stepState[c.name], status: "sent", txHash: tx.hash, error: "" };
    saveStepState();
    renderSteps();

    const receipt = await tx.wait();
    await handleReceipt(c, receipt);
  } catch (e) {
    console.error("部署失败:", e);
    const msg = e.shortMessage || e.message || String(e);
    if (msg.includes("user rejected") || msg.includes("denied")) {
      alert("已取消签名。");
      renderSteps();
      return;
    }
    alert("部署失败：" + msg);
    state.stepState[c.name] = { ...state.stepState[c.name], status: "failed", error: msg };
    saveStepState();
    renderSteps();
  }
}

async function handleReceipt(c, receipt) {
  if (receipt.status === 1) {
    state.stepState[c.name] = {
      status: "confirmed",
      txHash: receipt.hash,
      blockNumber: receipt.blockNumber,
      contractAddress: receipt.contractAddress,
      error: "",
    };
  } else {
    state.stepState[c.name] = { ...state.stepState[c.name], status: "failed", error: "交易 revert" };
  }
  saveStepState();
  renderSteps();
  refreshOverview();
}

async function confirmSent(c) {
  const st = stepOf(c.name);
  if (!st || !st.txHash) return;
  const receipt = await state.provider.getTransactionReceipt(st.txHash);
  if (!receipt) {
    alert("交易尚未被包含进区块，稍后再试。");
    return;
  }
  await handleReceipt(c, receipt);
}

async function refreshOverview() {
  const el = $("overview");
  if (!state.provider) {
    el.textContent = "连接钱包后显示链上状态。";
    return;
  }
  const weightsAddr = stepOf("HahaAgentWeights").contractAddress;
  const agentAddr = stepOf("HahaAgent").contractAddress;
  const lines = [];
  if (weightsAddr) {
    const code = await state.provider.getCode(weightsAddr);
    lines.push(`HahaAgentWeights: ${weightsAddr}（code ${Math.floor((code.length - 2) / 2)} bytes）`);
  } else {
    lines.push("HahaAgentWeights: 未部署");
  }
  if (agentAddr) {
    lines.push(`HahaAgent: ${agentAddr}`);
  } else {
    lines.push("HahaAgent: 未部署");
  }
  el.textContent = lines.join("\n");
  $("btn-selfcheck").disabled = !(weightsAddr && agentAddr);
}

async function readOn(addr, abi, fn, args) {
  const iface = new ethers.Interface(abi);
  const data = iface.encodeFunctionData(fn, args);
  const raw = await state.provider.call({ to: addr, data, gasLimit: 30000000 });
  return iface.decodeFunctionResult(fn, raw);
}

async function runSelfCheck() {
  const resultsEl = $("selfcheck");
  resultsEl.innerHTML = "";
  const lines = [];
  const add = (name, ok, detail) => {
    lines.push(`${ok ? "✓" : "✗"} ${name}${detail ? "：" + detail : ""}`);
  };

  const weightsAddr = stepOf("HahaAgentWeights").contractAddress;
  const agentAddr = stepOf("HahaAgent").contractAddress;
  const abi = await (await fetch("public/agent/HahaAgent.abi.json")).json();

  try {
    const [modelHash] = await readOn(agentAddr, abi, "modelHash", []);
    add("modelHash() == 0xd7751…7550", modelHash.toLowerCase() === MODEL_HASH.toLowerCase(), modelHash);
  } catch (e) {
    add("modelHash()", false, e.message);
  }

  try {
    const code = await state.provider.getCode(weightsAddr);
    const codeHash = ethers.keccak256(code);
    add("keccak256(权重合约 code) == modelHash", codeHash.toLowerCase() === MODEL_HASH.toLowerCase(), codeHash);
  } catch (e) {
    add("keccak256(权重合约 code)", false, e.message);
  }

  try {
    const inputBytes = "0x" + VECTOR0_INPUT;
    const [l0, l1, l2, l3] = await readOn(agentAddr, abi, "infer", [inputBytes]);
    const got = [Number(l0), Number(l1), Number(l2), Number(l3)];
    const ok = got.every((v, i) => v === VECTOR0_LOGITS[i]);
    add("infer(test-vectors case0) == 期望 logits", ok, "[" + got.join(", ") + "]");
  } catch (e) {
    add("infer()", false, e.message);
  }

  try {
    const [w] = await readOn(agentAddr, abi, "weights", []);
    add("weights() == 数据合约地址", w.toLowerCase() === weightsAddr.toLowerCase(), w);
  } catch (e) {
    add("weights()", false, e.message);
  }

  state.selfCheck = lines.map((l) => ({ name: l.slice(2), ok: l.startsWith("✓") }));
  resultsEl.textContent = lines.join("\n");
}

async function callInfer() {
  const resultsEl = $("infer-result");
  resultsEl.classList.remove("hidden");
  const agentAddr = stepOf("HahaAgent").contractAddress;
  if (!agentAddr) {
    resultsEl.textContent = "请先部署 HahaAgent。";
    return;
  }
  let inputHex = $("infer-input").value.trim();
  if (!inputHex) inputHex = VECTOR0_INPUT;
  inputHex = inputHex.replace(/^0x/, "");
  if (inputHex.length !== 306) {
    resultsEl.textContent = "输入必须是 153 字节（306 个 hex 字符）。";
    return;
  }
  try {
    const abi = await (await fetch("public/agent/HahaAgent.abi.json")).json();
    const inputBytes = "0x" + inputHex;
    const [l0, l1, l2, l3] = await readOn(agentAddr, abi, "infer", [inputBytes]);
    const logits = [Number(l0), Number(l1), Number(l2), Number(l3)];
    const best = Math.max(...logits);
    const action = logits.indexOf(best);
    resultsEl.textContent = `logits = [${logits.join(", ")}]\naction (argmax) = ${action}`;
  } catch (e) {
    resultsEl.textContent = "调用失败：" + (e.shortMessage || e.message || e);
  }
}

function explorerWeb() {
  return targetChainId() === CHAIN_MAINNET ? "https://bscscan.com" : "https://testnet.bscscan.com";
}

async function verifyLogic() {
  if (!state.verifyKey) {
    alert("请先输入 Etherscan API Key。");
    return;
  }
  const agentAddr = stepOf("HahaAgent").contractAddress;
  if (!agentAddr) {
    alert("请先部署 HahaAgent 逻辑合约。");
    return;
  }
  const resultsEl = $("verify-results");
  resultsEl.classList.remove("hidden");
  resultsEl.textContent = "验证中…";

  try {
    const stdInput = await (await fetch("public/verify/hahachain_HahaAgent.json")).text();
    const coder = ethers.AbiCoder.defaultAbiCoder();
    const weightsAddr = stepOf("HahaAgentWeights").contractAddress;
    const constructorArgsHex = coder.encode(["address"], [weightsAddr]).slice(2);

    const payload = {
      chainid: targetChainId(),
      apikey: state.verifyKey,
      form: {
        module: "contract",
        action: "verifysourcecode",
        contractaddress: agentAddr,
        sourceCode: stdInput,
        codeformat: "solidity-standard-json-input",
        contractname: "src/hahachain/HahaAgent.sol:HahaAgent",
        compilerversion: "v0.8.28+commit.7893614a",
        optimizationUsed: "1",
        runs: "200",
        licenseType: "3",
        constructorArguements: constructorArgsHex,
      },
    };
    const res = await fetch("/api/bscscan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    if (json.status === "1") {
      state.verified["HahaAgent"] = { status: "已验证", link: `${explorerWeb()}/address/${agentAddr}#code` };
      resultsEl.textContent = `✓ HahaAgent: 已验证 ${state.verified["HahaAgent"].link}\n\n数据合约（SSTORE2）不是 Solidity 合约，无法标准开源验证；其 code == weights-int8.bin，keccak256 == modelHash 由逻辑合约构造函数与自检保证。`;
    } else {
      resultsEl.textContent = `✗ HahaAgent: ${json.result}`;
    }
  } catch (e) {
    resultsEl.textContent = "验证失败：" + e.message;
  }
}

function buildReceipt() {
  const contracts = CONTRACTS.map((c) => {
    const st = stepOf(c.name);
    return {
      name: c.name,
      address: st.contractAddress || "",
      txHash: st.txHash || "",
      blockNumber: st.blockNumber || "",
      verifyStatus: state.verified[c.name]?.status || (c.isSstore2 ? "数据合约（code==bin）" : "未验证"),
      verifyLink: state.verified[c.name]?.link || "",
    };
  });
  return {
    network: state.mode === "mainnet" ? "BSC Mainnet" : "BSC Testnet",
    chainId: targetChainId(),
    commit: state.handoff?.specCommit || "",
    compiler: { version: "0.8.28+commit.7893614a", optimizerRuns: 200, viaIr: true, evmVersion: "cancun" },
    modelHash: MODEL_HASH,
    contracts,
    selfCheck: state.selfCheck || [],
  };
}

function receiptMarkdown(r) {
  const lines = [];
  lines.push(`# HahaAgent 部署回执（${r.network}）`);
  lines.push("");
  lines.push(`- chainId: ${r.chainId}`);
  lines.push(`- commit: ${r.commit}`);
  lines.push(`- modelHash: ${r.modelHash}`);
  lines.push("");
  lines.push(`| 合约 | 地址 | 交易哈希 | 开源 |`);
  lines.push(`| --- | --- | --- | --- |`);
  for (const c of r.contracts) {
    lines.push(`| ${c.name} | ${c.address || "—"} | ${c.txHash || "—"} | ${c.verifyStatus} |`);
  }
  if (r.selfCheck.length) {
    lines.push("");
    lines.push("## 自检");
    lines.push("");
    for (const s of r.selfCheck) lines.push(`- ${s.ok ? "✓" : "✗"} ${s.name}`);
  }
  return lines.join("\n");
}

async function copyReceipt(kind) {
  const r = buildReceipt();
  const text = kind === "md" ? receiptMarkdown(r) : JSON.stringify(r, null, 2);
  await navigator.clipboard.writeText(text);
  $("receipt").classList.remove("hidden");
  $("receipt").textContent = text;
  alert("已复制到剪贴板。");
}

function downloadReceipt() {
  const r = buildReceipt();
  const blob = new Blob([JSON.stringify(r, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `deployment-${targetChainId()}.json`;
  a.click();
  URL.revokeObjectURL(url);
}

function exportState() {
  const blob = new Blob([JSON.stringify(state.stepState, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `hahaagent-progress-${targetChainId()}.json`;
  a.click();
  URL.revokeObjectURL(url);
}

function importState(e) {
  const file = e.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    try {
      state.stepState = JSON.parse(reader.result);
      saveStepState();
      renderSteps();
      refreshOverview();
    } catch (err) {
      alert("导入失败：" + err.message);
    }
  };
  reader.readAsText(file);
}

init();
