// Shared checks for the local deploy panel and the anvil dry-run.
// No network, no ethers, no private keys. The browser and Node both load this file.
(function (root, factory) {
  var api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.HahaDeploy = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  var ZERO_ADDRESS = "0x0000000000000000000000000000000000000000";
  var UINT256_MAX = (1n << 256n) - 1n;

  function isHexAddress(value) {
    return /^0x[0-9a-fA-F]{40}$/.test(String(value == null ? "" : value).trim());
  }

  function isZeroAddress(value) {
    var v = String(value == null ? "" : value).trim().toLowerCase();
    return v === "" || v === "0" || v === "0x" || v === "0x0" || /^0x0{40}$/.test(v);
  }

  function hasBytecode(code) {
    if (code == null) return false;
    var c = String(code).trim().toLowerCase();
    if (c === "" || c === "0x" || c === "0x0") return false;
    if (!/^0x[0-9a-f]+$/.test(c)) return false;
    return c.length > 2;
  }

  function hexToBytes(hex) {
    var h = String(hex).replace(/^0x/i, "");
    if (h.length % 2 !== 0) throw new Error("odd hex length");
    var out = new Uint8Array(h.length / 2);
    for (var i = 0; i < out.length; i++) out[i] = parseInt(h.slice(i * 2, i * 2 + 2), 16);
    return out;
  }

  function bytesToHex(bytes) {
    var s = "0x";
    for (var i = 0; i < bytes.length; i++) s += bytes[i].toString(16).padStart(2, "0");
    return s;
  }

  function concat(parts) {
    var n = 0;
    for (var i = 0; i < parts.length; i++) n += parts[i].length;
    var out = new Uint8Array(n);
    var o = 0;
    for (var j = 0; j < parts.length; j++) {
      out.set(parts[j], o);
      o += parts[j].length;
    }
    return out;
  }

  function minimalUint(n) {
    var hex = n.toString(16);
    if (hex.length % 2) hex = "0" + hex;
    return hexToBytes(hex);
  }

  function rlpLengthPrefix(payload, shortBase, longBase) {
    if (payload.length <= 55) {
      return concat([new Uint8Array([shortBase + payload.length]), payload]);
    }
    var len = minimalUint(payload.length);
    return concat([new Uint8Array([longBase + len.length]), len, payload]);
  }

  function rlpBytes(bytes) {
    if (bytes.length === 1 && bytes[0] < 0x80) return bytes;
    return rlpLengthPrefix(bytes, 0x80, 0xb7);
  }

  function rlpNonce(nonce) {
    if (nonce === 0) return new Uint8Array([0x80]);
    return rlpBytes(minimalUint(nonce));
  }

  // CREATE address of `nonce` for `from`. keccak256 is (hex) => 0x + 64 hex.
  // Vault sits at nonce+1 when HahaChain is the next transaction.
  function predictCreateAddress(from, nonce, keccak256) {
    if (!isHexAddress(from)) throw new Error("deployer address is invalid");
    if (!Number.isInteger(nonce) || nonce < 0) throw new Error("nonce is invalid");
    var addrBytes = hexToBytes(from);
    if (addrBytes.length !== 20) throw new Error("address must be 20 bytes");
    var payload = concat([rlpBytes(addrBytes), rlpNonce(nonce)]);
    var encoded = rlpLengthPrefix(payload, 0xc0, 0xf7);
    var hash = keccak256(bytesToHex(encoded));
    if (typeof hash !== "string" || !/^0x[0-9a-fA-F]{64}$/.test(hash)) {
      throw new Error("keccak256 must return 32 bytes");
    }
    return ("0x" + hash.slice(-40)).toLowerCase();
  }

  function vaultNonce(hahaChainNonce) {
    if (!Number.isInteger(hahaChainNonce) || hahaChainNonce < 0) throw new Error("nonce is invalid");
    return hahaChainNonce + 1;
  }

  function normalizeAddr(raw) {
    var v = String(raw == null ? "" : raw).trim();
    if (!isHexAddress(v)) return { ok: false, error: "地址格式无效（需要 0x 加 40 位十六进制）: " + (v || "空") };
    return { ok: true, value: v.toLowerCase() };
  }

  function validateProgramVkey(raw) {
    var v = String(raw == null ? "" : raw).trim();
    if (v === "" || v.toLowerCase() === "0x" || v === "0") {
      return { ok: false, error: "programVkey 为空。主网部署已硬性阻止，不能跳过。" };
    }
    if (/^0x0+$/i.test(v) && v.length !== 66) {
      return { ok: false, error: "programVkey 为 0。主网部署已硬性阻止，不能跳过。" };
    }
    if (!/^0x[0-9a-fA-F]{64}$/.test(v)) {
      return { ok: false, error: "programVkey 必须是 0x 加 64 位十六进制。空值和全 0 都不能部署。" };
    }
    if (/^0x0{64}$/i.test(v)) {
      return { ok: false, error: "programVkey 为全 0。主网部署已硬性阻止，不能跳过。" };
    }
    return { ok: true, value: "0x" + v.slice(2).toLowerCase() };
  }

  function validateLinkedCode(label, raw, code) {
    var v = String(raw == null ? "" : raw).trim();
    if (v === "" || isZeroAddress(v)) {
      return { ok: false, error: label + " 是 address(0) 或为空。v1.2 构造函数会拒绝，面板已硬性阻止。" };
    }
    var addr = normalizeAddr(v);
    if (!addr.ok) return { ok: false, error: label + " 地址无效。面板已硬性阻止。" };
    if (!hasBytecode(code)) {
      return { ok: false, error: label + " 地址上没有合约代码。v1.2 构造函数会拒绝，面板已硬性阻止。" };
    }
    return { ok: true, value: addr.value };
  }

  function parseUint(label, raw) {
    var v = String(raw == null ? "" : raw).trim();
    if (v === "") return { ok: false, error: label + " 为空。面板已硬性阻止。" };
    if (!/^[0-9]+$/.test(v)) return { ok: false, error: label + " 必须是十进制非负整数。" };
    var n = BigInt(v);
    if (n > UINT256_MAX) return { ok: false, error: label + " 超过 uint256。" };
    return { ok: true, value: n.toString(10) };
  }

  function codeAt(ctx, address) {
    if (!ctx || typeof ctx.codeAt !== "function") return undefined;
    return ctx.codeAt(address);
  }

  function parseArg(arg, raw, ctx) {
    var label = arg.name;
    if (arg.type === "uint256") return parseUint(label, raw);
    if (arg.type === "bytes32") {
      if (arg.check === "vkey") return validateProgramVkey(raw);
      return { ok: false, error: label + " 缺少校验规则。" };
    }
    if (arg.type !== "address") return { ok: false, error: "不支持的参数类型 " + arg.type };

    if (arg.check === "linked-code") {
      var linkedRaw = String(raw == null ? "" : raw).trim();
      if (!isHexAddress(linkedRaw) || isZeroAddress(linkedRaw)) return validateLinkedCode(label, raw, "0x");
      return validateLinkedCode(label, raw, codeAt(ctx, linkedRaw.toLowerCase()));
    }
    if (arg.check === "predicted-vault") {
      var vault = normalizeAddr(raw);
      if (!vault.ok || isZeroAddress(raw)) {
        return { ok: false, error: "vault 必须是 CREATE 预测地址，不能为空或 address(0)。" };
      }
      var predicted = String((ctx && ctx.predictedVault) || "").toLowerCase();
      if (!isHexAddress(predicted) || vault.value !== predicted) {
        return {
          ok: false,
          error: "vault 必须等于部署者下一笔（HahaChain）之后那个 nonce 的 CREATE 地址。不能手填，也不能对它做无代码检查。"
        };
      }
      return { ok: true, value: vault.value };
    }
    if (arg.check === "address-or-zero") {
      if (isZeroAddress(raw)) return { ok: true, value: ZERO_ADDRESS };
      return normalizeAddr(raw);
    }
    if (arg.check === "deployed-chain") {
      var chain = normalizeAddr(raw);
      if (!chain.ok || isZeroAddress(raw)) {
        return { ok: false, error: "chain 必须是刚刚部署的 HahaChain，不能是 address(0)。" };
      }
      var expected = String((ctx && ctx.deployedChain) || "").toLowerCase();
      if (!isHexAddress(expected) || chain.value !== expected) {
        return { ok: false, error: "chain 必须等于本面板刚部署的 HahaChain 地址。" };
      }
      if (!hasBytecode(codeAt(ctx, chain.value))) {
        return { ok: false, error: "HahaChain 地址上没有代码，不能部署 Vault。" };
      }
      return { ok: true, value: chain.value };
    }
    var addr = normalizeAddr(raw);
    if (!addr.ok) return addr;
    if (isZeroAddress(addr.value)) return { ok: false, error: label + " 不能是 address(0)。面板已硬性阻止。" };
    return addr;
  }

  function validateStep(step, rawByName, ctx) {
    if (!step || step.kind === "predict") return { ok: true, errors: [], values: [], display: [] };
    var errors = [];
    var values = [];
    var display = [];
    var args = step.args || [];
    for (var i = 0; i < args.length; i++) {
      var parsed = parseArg(args[i], rawByName[args[i].name], ctx);
      if (!parsed.ok) errors.push(parsed.error);
      else {
        values.push(parsed.value);
        display.push({ index: i + 1, name: args[i].name, type: args[i].type, value: parsed.value });
      }
    }
    return { ok: errors.length === 0, errors: errors, values: values, display: display };
  }

  function assertManifestMatchesAbi(step, abi) {
    if (!step || step.kind !== "deploy") return { ok: true };
    var ctor = null;
    var list = abi || [];
    for (var i = 0; i < list.length; i++) {
      if (list[i].type === "constructor") ctor = list[i];
    }
    var inputs = ctor && ctor.inputs ? ctor.inputs : [];
    var args = step.args || [];
    if (inputs.length !== args.length) {
      return { ok: false, error: step.name + " 面板参数 " + args.length + " 个，ABI 构造函数 " + inputs.length + " 个。" };
    }
    for (var j = 0; j < inputs.length; j++) {
      if (inputs[j].name !== args[j].name || inputs[j].type !== args[j].type) {
        return {
          ok: false,
          error: step.name + " 第 " + (j + 1) + " 个参数不一致：面板 " + args[j].name + ":" + args[j].type +
            "，ABI " + inputs[j].name + ":" + inputs[j].type + "。"
        };
      }
    }
    return { ok: true };
  }

  function assertV12HahaChain(step) {
    if (!step || step.name !== "HahaChain") return { ok: false, error: "缺少 HahaChain 步骤。" };
    var args = step.args || [];
    if (args.length !== 15) return { ok: false, error: "HahaChain 必须是 15 个构造参数，当前 " + args.length + " 个。" };
    if (args[7].name !== "vault" || args[7].type !== "address" || args[7].check !== "predicted-vault") {
      return { ok: false, error: "第 8 个构造参数必须是 address vault（CREATE 预测，不做无代码检查）。" };
    }
    if (args[2].name !== "programVkey" || args[2].check !== "vkey" || args[2].default != null) {
      return { ok: false, error: "programVkey 必须留空，不能预填。" };
    }
    if (args[4].name !== "renderer" || args[4].check !== "linked-code") {
      return { ok: false, error: "renderer 必须做 address(0) 和无代码硬性检查。" };
    }
    if (args[5].name !== "runner" || args[5].check !== "linked-code") {
      return { ok: false, error: "runner 必须做 address(0) 和无代码硬性检查。" };
    }
    return { ok: true };
  }

  // Replace solc library placeholders. Does not accept unlinked bytecode.
  function linkLibraries(bytecode, links, addressByName) {
    var refs = links || [];
    var out = String(bytecode || "");
    if (!out.startsWith("0x")) return { ok: false, error: "bytecode 缺少 0x 前缀。" };
    if (/__\$[0-9a-fA-F]+\$__/.test(out) && refs.length === 0) {
      return { ok: false, error: "bytecode 还有未链接的库占位符。" };
    }
    for (var i = 0; i < refs.length; i++) {
      var ref = refs[i];
      var addr = addressByName ? addressByName[ref.name] : "";
      if (!isHexAddress(addr) || isZeroAddress(addr)) {
        return { ok: false, error: ref.name + " 还没部署，不能链接进 HahaChain。" };
      }
      if (!ref.placeholder || out.indexOf(ref.placeholder) === -1) {
        return { ok: false, error: "找不到 " + ref.name + " 的链接占位符。" };
      }
      out = out.split(ref.placeholder).join(addr.slice(2).toLowerCase());
    }
    if (/__\$/.test(out) || /[^0-9a-fA-Fx]/i.test(out.slice(2))) {
      return { ok: false, error: "链接后的 bytecode 不是纯十六进制。" };
    }
    return { ok: true, bytecode: out };
  }

  return {
    ZERO_ADDRESS: ZERO_ADDRESS,
    isHexAddress: isHexAddress,
    isZeroAddress: isZeroAddress,
    hasBytecode: hasBytecode,
    predictCreateAddress: predictCreateAddress,
    vaultNonce: vaultNonce,
    validateProgramVkey: validateProgramVkey,
    validateLinkedCode: validateLinkedCode,
    validateStep: validateStep,
    assertManifestMatchesAbi: assertManifestMatchesAbi,
    assertV12HahaChain: assertV12HahaChain,
    linkLibraries: linkLibraries
  };
});
