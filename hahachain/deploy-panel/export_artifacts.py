#!/usr/bin/env python3
"""Export HahaChain v1.2 artifacts for the local deploy panel.

Reads Foundry out/ and writes ABI, creation bytecode, and a manifest.
No secrets, no RPC, no private keys. Fails if the HahaChain constructor
is not the 15-arg v1.2 ABI with vault as argument 8 (1-based).
"""
import hashlib
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "contracts", "out")
DST = os.path.join(ROOT, "deploy-panel", "artifacts")

HAHA_AGENT = "0x5EbfAAB62168C4349391ba8c3285320A906dD026"
SP1_VERIFIER = "0xb69f2584CBcFf99a58C4e7002E8b89Af54a6f4e2"
AI_REGISTRY = "0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F"
ZERO = "0x0000000000000000000000000000000000000000"

# Prefixes of unfrozen vkeys. They must not appear in the manifest.
FORBIDDEN_VKEY_PREFIXES = ("0092f0f3", "00ac48dc")

CONTRACTS = [
    ("HahaDecode", "HahaDecode.sol"),
    ("HahaTags", "HahaTags.sol"),
    ("HahaChainRunner", "HahaChainRunner.sol"),
    ("HahaChainRenderer", "HahaChainRenderer.sol"),
    ("HahaChain", "HahaChain.sol"),
    ("HahaChainVault", "HahaChainVault.sol"),
]

DEPLOY_ORDER = [
    {
        "name": "HahaDecode",
        "kind": "deploy",
        "role": "library-link",
        "title": "HahaDecode（外部库，链接进 HahaChain）",
        "args": [],
    },
    {
        "name": "HahaTags",
        "kind": "deploy",
        "role": "protocol",
        "title": "HahaTags（标签引擎）",
        "args": [],
    },
    {
        "name": "HahaChainRunner",
        "kind": "deploy",
        "role": "protocol",
        "title": "HahaChainRunner（硬核路径，必填）",
        "args": [
            {
                "name": "hahaAgent",
                "type": "address",
                "default": HAHA_AGENT,
                "check": "linked-code",
                "help": "已部署的 HahaAgent。address(0) 或没有代码会被硬性阻止。",
            },
            {
                "name": "chain_",
                "type": "address",
                "default": ZERO,
                "check": "address-or-zero",
                "help": "可以先填 0。HahaChain 和 Vault 部署完后，由部署者调用一次 setChain(HahaChain)。不要插在 HahaChain 和 Vault 两笔之间，否则 Vault 的 CREATE nonce 会错。",
            }
        ],
    },
    {
        "name": "HahaChainRenderer",
        "kind": "deploy",
        "role": "protocol",
        "title": "HahaChainRenderer（可先用 chain=0 的骨架）",
        "args": [
            {
                "name": "chain",
                "type": "address",
                "default": ZERO,
                "check": "address-or-zero",
                "help": "可以先填 0。真正把预测的 HahaChain 地址用 CREATE2 接上，留到以后。这个 0 只属于 Renderer，不是 HahaChain 的 renderer 参数。",
            }
        ],
    },
    {
        "name": "PredictVault",
        "kind": "predict",
        "role": "predict",
        "title": "预测 Vault 的 CREATE 地址（HahaChain 的下一笔 nonce + 1）",
        "args": [],
    },
    {
        "name": "HahaChain",
        "kind": "deploy",
        "role": "protocol",
        "title": "HahaChain（v1.2，15 个构造参数）",
        "args": [
            {
                "name": "hahaAgent",
                "type": "address",
                "default": HAHA_AGENT,
                "check": "linked-code",
                "help": "已部署的 HahaAgent。构造函数会调用 modelHash()，没有代码会被硬性阻止。",
            },
            {
                "name": "sp1Verifier",
                "type": "address",
                "default": SP1_VERIFIER,
                "help": "SP1 Groth16 verifier v6.1.0（BSC 主网）。",
            },
            {
                "name": "programVkey",
                "type": "bytes32",
                "default": None,
                "check": "vkey",
                "help": "留空。等 vkey 冻结后由操作者粘贴。空值或全 0 会被硬性阻止。不要填未冻结的本机或 docker 结果。",
            },
            {
                "name": "aiRegistry",
                "type": "address",
                "default": AI_REGISTRY,
                "help": "BSC 主网上的 .ai 注册表。",
            },
            {
                "name": "renderer",
                "type": "address",
                "default": None,
                "source": "HahaChainRenderer",
                "check": "linked-code",
                "help": "已部署且有代码的 HahaChainRenderer。address(0) 或没有代码会被硬性阻止。",
            },
            {
                "name": "runner",
                "type": "address",
                "default": None,
                "source": "HahaChainRunner",
                "check": "linked-code",
                "help": "已部署且有代码的 HahaChainRunner。必填。address(0) 或没有代码会被硬性阻止。",
            },
            {
                "name": "tags",
                "type": "address",
                "default": None,
                "source": "HahaTags",
                "check": "linked-code",
                "help": "已部署且有代码的 HahaTags。",
            },
            {
                "name": "vault",
                "type": "address",
                "default": None,
                "source": "predictedVault",
                "check": "predicted-vault",
                "readonly": True,
                "help": "只读。HahaChain 是下一笔交易时，Vault 在 nonce+1。这个地址此刻还没有代码，面板不会对它做无代码检查。",
            },
            {
                "name": "windowBlocks",
                "type": "uint256",
                "default": "1333",
                "help": "窗口长度，约 10 分钟。",
            },
            {
                "name": "targetShares",
                "type": "uint256",
                "default": "64",
                "help": "每个窗口的目标 share 数。",
            },
            {
                "name": "maxShareSubmissions",
                "type": "uint256",
                "default": "256",
                "help": "单个窗口最多接受的 share 数。",
            },
            {
                "name": "initialTarget",
                "type": "uint256",
                "default": str(1 << 232),
                "help": "INITIAL_TARGET = 2^232。",
            },
            {
                "name": "minTarget",
                "type": "uint256",
                "default": str(1 << 32),
                "help": "MIN_TARGET = 2^32。",
            },
            {
                "name": "maxTarget",
                "type": "uint256",
                "default": str(1 << 255),
                "help": "MAX_TARGET = 2^255。",
            },
            {
                "name": "penaltyN",
                "type": "uint256",
                "default": "32",
                "help": "recentWins 环形缓冲的块数。",
            },
        ],
    },
    {
        "name": "HahaChainVault",
        "kind": "deploy",
        "role": "protocol",
        "title": "HahaChainVault（钉住上一步预测的地址）",
        "args": [
            {
                "name": "chain",
                "type": "address",
                "default": None,
                "source": "HahaChain",
                "check": "deployed-chain",
                "help": "刚刚部署的 HahaChain。部署后地址必须等于预测的 Vault。",
            },
            {
                "name": "maxSwapBatch",
                "type": "uint256",
                "default": "20",
                "help": "单笔 swap 的最大数量。",
            },
        ],
    },
]


def constructor_inputs(abi):
    for item in abi:
        if item.get("type") == "constructor":
            return [{"name": inp["name"], "type": inp["type"]} for inp in item.get("inputs", [])]
    return []


def link_refs(art, bytecode):
    refs = (art.get("bytecode") or {}).get("linkReferences") or {}
    libs = []
    for libs_in_file in refs.values():
        for lib_name in libs_in_file:
            libs.append(lib_name)
    placeholders = list(dict.fromkeys(re.findall(r"__\$[0-9a-fA-F]+\$__", bytecode)))
    if len(libs) != len(placeholders):
        raise SystemExit(
            "link reference count {} != placeholder count {}".format(len(libs), len(placeholders))
        )
    return [{"name": name, "placeholder": placeholder} for name, placeholder in zip(libs, placeholders)]


def assert_order(order, artifacts):
    hc = next(step for step in order if step["name"] == "HahaChain")
    args = hc["args"]
    if len(args) != 15:
        raise SystemExit("HahaChain manifest has {} args, ABI requires 15".format(len(args)))
    if args[7]["name"] != "vault" or args[7]["type"] != "address":
        raise SystemExit("argument 8 (1-based) must be address vault, got {}".format(args[7]))
    if args[2]["name"] != "programVkey" or args[2]["default"] is not None:
        raise SystemExit("programVkey must stay empty")
    names = [step["name"] for step in order]
    expected = [
        "HahaDecode",
        "HahaTags",
        "HahaChainRunner",
        "HahaChainRenderer",
        "PredictVault",
        "HahaChain",
        "HahaChainVault",
    ]
    if names != expected:
        raise SystemExit("deploy order changed: {}".format(names))
    for step in order:
        if step["kind"] != "deploy":
            continue
        inputs = constructor_inputs(artifacts[step["name"]]["abi"])
        got = [{"name": arg["name"], "type": arg["type"]} for arg in step["args"]]
        if got != inputs:
            raise SystemExit("{} manifest args {} != ABI {}".format(step["name"], got, inputs))


def load_artifact(name, filename):
    path = os.path.join(OUT, filename, name + ".json")
    if not os.path.exists(path):
        raise SystemExit("missing {} (run forge build in hahachain/contracts)".format(path))
    with open(path) as handle:
        return json.load(handle)


def main():
    os.makedirs(DST, exist_ok=True)
    written = {}
    manifest_contracts = {}
    for name, filename in CONTRACTS:
        art = load_artifact(name, filename)
        bytecode = art.get("bytecode", {}).get("object", "")
        if not bytecode.startswith("0x"):
            raise SystemExit("{} bytecode missing 0x prefix".format(name))
        links = link_refs(art, bytecode)
        if name == "HahaChain":
            if len(links) != 1 or links[0]["name"] != "HahaDecode":
                raise SystemExit("HahaChain must link only HahaDecode, got {}".format(links))
        elif links:
            raise SystemExit("{} unexpectedly links {}".format(name, links))
        # Fingerprint the exported creation-bytecode string, including any library placeholder.
        digest = hashlib.sha256(bytecode.encode("ascii")).hexdigest()
        out = {
            "name": name,
            "abi": art.get("abi", []),
            "bytecode": bytecode,
            "linkReferences": links,
        }
        with open(os.path.join(DST, name + ".json"), "w") as handle:
            json.dump(out, handle, indent=2)
            handle.write("\n")
        written[name] = out
        manifest_contracts[name] = {
            "bytecodeBytes": (len(bytecode) - 2) // 2,
            "bytecodeSha256": digest,
            "constructor": constructor_inputs(out["abi"]),
            "linkReferences": links,
        }
        print("  {}: creation {} B, links {}".format(name, manifest_contracts[name]["bytecodeBytes"], links or "-"))

    assert_order(DEPLOY_ORDER, written)
    manifest = {
        "version": "v1.2",
        "chainId": 56,
        "note": "HahaChain constructor argument 8 (1-based, ABI index 7) is address vault. programVkey is empty on purpose.",
        "order": DEPLOY_ORDER,
        "contracts": manifest_contracts,
    }
    order_blob = json.dumps(DEPLOY_ORDER, ensure_ascii=False)
    for prefix in FORBIDDEN_VKEY_PREFIXES:
        if prefix in order_blob:
            raise SystemExit("refusing to write defaults that contain unfrozen vkey prefix " + prefix)
    with open(os.path.join(DST, "manifest.json"), "w") as handle:
        json.dump(manifest, handle, indent=2)
        handle.write("\n")
    print("done ->", DST)


if __name__ == "__main__":
    main()
