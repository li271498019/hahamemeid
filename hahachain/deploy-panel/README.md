# HahaChain 部署面板

本地网页，给 L 以后在 BSC 主网（chainId 56）签名用。面板、脚本和仓库里没有私钥。这次按当前 main 的 v1.2 ABI 重做。不要合并 #185。

本目录不会发主网或测试网交易。唯一的链上演练是本机 anvil。

## 部署顺序

1. **HahaDecode**：外部库。HahaChain 的创建字节码要链接它。它不是第六个业务合约，部署在预测 nonce 之前，不改变后面两笔的相对 nonce。
2. **HahaTags**：无构造参数。
3. **HahaChainRunner**：`hahaAgent` 必填，不能填 0。`chain_` 可以先填 0。HahaChain 和 Vault 都落地之后，由部署者再调一次 `setChain(HahaChain)`。不要把这笔插在 HahaChain 和 Vault 之间。
4. **HahaChainRenderer**：`chain` 可以先填 0（骨架）。CREATE2 回填以后再做。
5. **预测 Vault**：不发交易。HahaChain 是下一笔时，Vault 的 CREATE 地址是 `nonce + 1`。
6. **HahaChain**：15 个构造参数，第 8 个是预测出的 `vault`。
7. **HahaChainVault**：`chain` 为刚部署的 HahaChain。实际地址必须等于第 5 步预测、并写进 HahaChain 的那个地址。

## HahaChain 的 15 个构造参数

序号从 1 开始，和第 8 个参数 `vault` 对齐。ABI 里它的下标是 7。

| # | 参数 | 类型 | 面板里的值 |
|---|---|---|---|
| 1 | hahaAgent | address | `0x5EbfAAB62168C4349391ba8c3285320A906dD026` |
| 2 | sp1Verifier | address | `0xb69f2584CBcFf99a58C4e7002E8b89Af54a6f4e2` |
| 3 | programVkey | bytes32 | **留空**。等冻结后粘贴 |
| 4 | aiRegistry | address | `0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F` |
| 5 | renderer | address | 已部署的 HahaChainRenderer |
| 6 | runner | address | 已部署的 HahaChainRunner，必填 |
| 7 | tags | address | 已部署的 HahaTags |
| 8 | vault | address | CREATE 预测，只读 |
| 9 | windowBlocks | uint256 | `1333` |
| 10 | targetShares | uint256 | `64` |
| 11 | maxShareSubmissions | uint256 | `256` |
| 12 | initialTarget | uint256 | `6901746346790563787434755862277025452451108972170386555162524223799296`（2^232） |
| 13 | minTarget | uint256 | `4294967296`（2^32） |
| 14 | maxTarget | uint256 | `57896044618658097711785492504343953926634992332820282019728792003956564819968`（2^255） |
| 15 | penaltyN | uint256 | `32` |

HahaChainVault 另外两个参数：`chain` = HahaChain 地址，`maxSwapBatch` = `20`。

## 硬性阻止

这些情况不会弹「仍然继续」，交易也不会发出：

- `runner` 或 `renderer` 为空、为 address(0)、或链上没有代码。v1.2 构造函数会拒绝。
- `programVkey` 为空，或不是 32 字节，或 32 字节全是 0。
- `vault` 不是当前部署者 `nonce + 1` 的 CREATE 地址。预测地址还没有代码，面板不对它做无代码检查。
- 钱包不在 chainId 56。
- 核对之后 nonce 变了。必须重新核对。

`programVkey` 不预填。不要把还没冻结的本机或 docker vkey 写进面板。

## 本地打开

```bash
cd hahachain/contracts
forge build
cd ..
python3 deploy-panel/export_artifacts.py
cd deploy-panel
python3 -m http.server 8080 --bind 127.0.0.1
```

浏览器打开 `http://127.0.0.1:8080/`。ethers 5.7.2 已放在 `vendor/`，不从 CDN 加载。

导出脚本会对照 Foundry ABI。HahaChain 不是 15 个参数，或第 8 个不是 `vault`，导出直接失败。

## 本机 anvil 演练

只连 `127.0.0.1` 且 chainId 必须是 31337。脚本拒绝主网和测试网。

```bash
anvil --host 127.0.0.1 --port 8545 --chain-id 31337
cd hahachain/deploy-panel
npm install
node dry-run-anvil.mjs
```

演练使用和面板相同的 `ContractFactory(abi, 原始字节码, signer).deploy(...参数)`。空白 anvil 上没有 BSC 状态，所以会在生产 HahaAgent 地址写入一个只返回 `modelHash()` 的本地桩，让 HahaChain 构造函数能过。`programVkey` 用演练占位值，不写进面板。

## 部署之后

面板列出地址、交易哈希和 ABI 编码后的构造参数。BscScan 验证 HahaChain 时要带上已部署的库：

```text
--libraries src/HahaDecode.sol:HahaDecode:<HahaDecode 地址>
```

BscScan API key 放在操作者本机，不要写进仓库。
