# HahaChain 200 块演练报告（验收版）

日期：2026-12-06（200 块 mock 演练）+ 2026-12-07（验收演练：当前合约 + 真实证明）。底本：私密库 main（验收时 7 个核心合约与当前 main 字节一致，见 §1.1）。分支：`hahachain/c-drill-200`，PR #203，未合并。未冻 P_* 权重。未冻 vkey。

## 0. 结论先行

- **200 块 mock 演练（12-06）**：机制跑通，7 项不变式全过，但证明全是合成 pv + mock verifier，真 Groth16 0 块、Runner 0 块。**不能当上线依据。**
- **验收演练（12-07，对着当前 main 合约）**：真实证明路径跑通了。
  - Runner：4 局（h7/h11/h28/h94），真实链上 infer（每步均约 14.27M gas），分数/步数/死因与 guest 执行表一致；gameHash 用 0x...c0de 绑定重算后与执行表逐字节一致——**链上轨迹与 guest 完全相同**。
  - Groth16：h81 真证明在真实 SP1 verifier 上通过（mode=ZK），分数 45、步数 1066、死因 SELF，与夹具/执行表一致；篡改证明如预期回滚。
  - 94 个高度已封（1..94），种子链 1..95 与本地重算、执行表逐项一致。
- **分叉重测（12-07）**：仍不可行。bsc-dataseed 分叉能读、能空挖块，但一执行交易就报 `missing trie node`（EIP-2935 历史合约 `0x0000F90827F1C53a10cb7A02335B175320002935`），11 笔部署交易卡在 mempool 超 280 秒。本地 anvil + 真实主网字节码（setCode）是唯一可行路径；合约执行与主网相同（同一字节码、同一 chainId 56）。
- **vkey 注意**：验收用 programVkey `0x00ac48dc...`（main `fixtures/h81.vkey`，h81 夹具的 vkey）。当前 guest 的可复现 vkey 是 `0x0092f0f3...`（#210，两次独立 docker 构建一致），与 `0x00ac48dc` 不同。h81 夹具只验证 `0x00ac48dc` 这条 vkey 的证明路径；部署若用 `0x0092f0f3`，必须为该 vkey 新生成 Groth16 证明。Runner 与 vkey 无关（运行时读链上 programVkey），验收结论对任何 vkey 成立。vkey 未冻结。
- **可行方案（§1.3）**：全量 200 块真实证明不可行（200 Groth16 约 100 小时单机；200 Runner 约 18.6 小时）。可行的是混合子集：封 200 块 + Groth16 8 块（h81 夹具 + 7 新生成）+ Runner 12 块（最短 12 局）= 20 块真证明，180 块封而不证；总耗时约 3.7–5.2 小时（1 台 16GB 证明机 + anvil），3 台证明机并行约 1.5–2 小时。数字见 §1.3，不凑数。

## 1. 验收演练（2026-12-07）

### 1.1 环境

- 合约：main 当前 7 个核心合约与部署的字节一致（HahaChain、HahaChainRunner、HahaRunEngine、HahaRunEncode、HahaChainVault、HahaChainRenderer、HahaTags，2026-12-07 逐文件核对）。含 #198 拆分（seal/prove 分离、单一 prove）与 #204 链上 Runner（HahaChainRunner + HahaRunEngine + HahaRunEncode，一步一交易）。
- 链：本地 anvil（无分叉），chainId 56，forge/anvil 1.10.0，端口 8546，block gas limit 50,000,000。
- HahaAgent：真实主网 runtime code（1,793 字节）经 `anvil_setCode` 装在主网地址 `0x5EbfAAB62168C4349391ba8c3285320A906dD026`；HahaAgentWeights 真实 code（20,936 字节）装在 `0x122d18B815008B8743CaFBC769d037B1a240320A`；SP1 Groth16 verifier 真实 code（6,741 字节，SP1 v6.1.0）装在 `0xb69f2584CBcFf99a58C4e7002E8b89Af54a6f4e2`。`modelHash()` 实测 `0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550`（真值）。`infer()` 实测可用，零输入单次约 11,999,032 gas。
- programVkey：`0x00ac48dc18c9575ba3d959031f1ea6bf4097b0c1ed2de6b92fb41594c5d40826`（main `fixtures/h81.vkey`）。见 §0 的 vkey 注意。
- 注册：MockAiRegistry（与真实 SPACE ID 注册表同接口），3 矿工（miner-one/two/three，anvil 账户 1–3）。真实 `.ai` 持有人密钥未知，故不用真实注册表；这是已声明的局限，资格判定逻辑与真实注册表相同。
- 部署地址（本地链）：HahaChain `0xa513E6E4b8f2a923D98304ec87F64353C4D5C853`，Runner `0x0165878A594ca255338adfa4d48449f69242Eb8F`，Engine `0x440C0fCDC317D69606eabc35C0F676D1a8251Ee1`，Vault `0x2279B7A0a67DB372996a5FaB50D91eAA73d2eBe6`，HAHA `0x8aCd85898458400f7Db866d53FCFF6f0D49741FF`，MockAiRegistry `0xCf7Ed3AccA5a467e9e704C703E8D87F634fB0Fc9`，Tags `0x5FC8d32690cc91D4c39d9d3abcBD16989F875707`。
- 演练参数偏差（与主网）：WINDOW_BLOCKS 10（主网 1333）、INITIAL_TARGET `1<<248`（主网 `1<<232`）；其余与主网一致（TARGET_SHARES 64、MAX_SHARE_SUBMISSIONS 256、MIN_TARGET `1<<32`、MAX_TARGET `1<<255`、PENALTY_N 32、MAX_SWAP_BATCH 20）。
- 分叉重测（2026-12-07）：bsc-dataseed 分叉块 137880174。读正常（modelHash 真值、code 完整）、空挖块正常（`anvil_mine` 11 块），但执行交易失败：简单转账报 `missing trie node`（EIP-2935 历史合约 `0x0000F90827F1C53a10cb7A02335B175320002935`）；11 笔部署交易卡在 mempool，280 秒超时，块高不动。结论：分叉仍不可行（与 12-06 相同根因）。本地 anvil + setCode 真实字节码是唯一可行路径。

### 1.2 验收结果

- 封块：高度 1..94 全部封完（3 矿工，每窗口 1 share/人，共 282 shares）。tip=94。种子链 `seedOf(1..95)` 与本地 Python 重算、与 `hm20_execute_v12_1_100.json` 执行表逐项一致。
- Runner（4 局，真实链上 infer）：

| 高度 | 分数 | 步数 | 死因 | 步 tx 数 | 步 gas（均） | prove gas | gameHash（0x...c0de 绑定）与执行表 |
|---|---|---|---|---|---|---|---|
| h7 | 2 | 48 | 2 OBSTACLE | 49 | 696,396,625（14,212,176） | 510,050 | 一致 |
| h11 | 5 | 77 | 2 | 78 | 1,116,482,555（14,313,878） | 427,029 | 一致 |
| h28 | 4 | 103 | 2 | 104 | 1,485,175,065（14,280,529） | 424,608 | 一致 |
| h94 | 1 | 20 | 2 | 21 | 298,884,199（14,232,580） | 433,119 | 一致 |

  - 4 局的分数/步数/死因与 guest 执行表（`hm20_execute_v12_1_100.json`）完全一致；gameHash 用 0x...c0de 绑定重算后与执行表逐字节一致（链上轨迹与 guest 完全相同）；用验收链地址重算与 GameProven 事件的 gameHash 一致（内部一致）。mode=2（MODE_RUNNER），HAT 铸给封块赢家，ownerOf 核对无误。
  - 注：模型输出是相对方向（rel），世界方向 = (facing + rel) & 3；首步 argmax 与世界方向直接比较会错（h11/h28 首步即如此），按 facing 换算后一致。这不是合约问题，是检查口径问题。
- Groth16（h81，真证明）：
  - 链复制：验收链的 runtime code（18,906 字节）+ 1,285 个非零存储槽经 `anvil_setCode` / `anvil_setStorageAt` 复制到夹具链地址 `0x000000000000000000000000000000000000c0de`（h81 夹具绑定的 chain）。复制后 `seedOf(81)` 与封块赢家与原链一致。
  - 阴性：篡改证明（末字节翻转）如预期回滚（tx `0x50ff34aa305a11644d192e9da953cb6895ef7cfa71eeb1b9b30bb49e164d2081`，gas 957,949）。
  - 阳性：h81 夹具（proof 356 字节，pv 1216 字节，prove_seconds 2127.0，cycles 42,736,886）prove 成功：分数 45、步数 1066、死因 3 SELF，与夹具/执行表一致；gameHash 与执行表一致；mode=1（MODE_ZK）；HAT 铸给封块赢家；prove gas 672,484（夹具 verifierGas 264,469，其余为 prove 开销 + 铸币 + 标签）。
- 终态（验收链）：tip=94、provenCount=4、totalSupply=4（4 局 Runner）。h81 在 0x...c0de 复制链上证明，不计入验收链的 provenCount。
- gas（验收演练，从链上事件 + 回执重加，对账后）：

| 项 | 笔数 | gas |
|---|---|---|
| shares | 282 | 30,894,481 |
| seal | 94 | 28,703,267 |
| Runner 步 | 252 | 3,596,938,444（均 14,273,565/步） |
| Runner prove | 4 | 1,794,806 |
| ZK 阴性（篡改回滚） | 1 | 957,949 |
| ZK prove（h81） | 1 | 672,484 |
| 合计 | 634 | 3,659,961,431 |

  口径：phase 1 在一次驱动里断点续跑，share/seal gas 是从事后链上事件 + 回执重加（不是驱动内计数器），与驱动内 Runner/ZK 计数一致。总数 3,659,961,431 各分项相加无误。

### 1.3 真实证明成本与可行方案

实测成本：

- Groth16 单局：夹具 h81 2127.0 秒、hm20_h3 1467.3 秒；B 的 M1 实测：h3（143 步）Groth16 1209 秒、core-only 407 秒，峰值 RSS 14.9GB（8 vCPU、15GB 内存、lowmem 单 worker）；均值局约 1 小时、通关局约 10 小时。取夹具区间 1467–2127 秒，均值约 1800 秒/局（均值局，约 1047 步）。步数越多越久（cycles 约 41k/步；h99 2188 步约 2 倍均值）。
- Runner 单步：均 14,273,565 gas（252 步实测，均值 14.21–14.31M）；墙钟约 0.32 秒/步（本机 anvil：h11 78 步 25.2 秒、h28 104 步 32.4 秒、h94 21 步 9.2 秒，含 cast 进程开销）。均值局约 1047 步 → 约 335 秒/局（5.6 分钟）+ prove 约 425–510k gas。
- 封块：94 高度约 63 秒（0.67 秒/高度）→ 200 高度约 134 秒（2.2 分钟）。
- prove 交易本身很快（Runner 约 425–510k gas，ZK 约 672k gas，anvil 上 <1 秒）；瓶颈是证明生成（Groth16）与步进执行（Runner）。

全量真实证明不可行——算清楚：

- 200 局全 Groth16：200 × 1800 秒 = 360,000 秒 = 100 小时（单台 16GB 证明机串行）。即使 10 台并行也要 10 小时。不可行。
- 200 局全 Runner：200 局 × 均值 1047 步 × 0.32 秒 = 约 67,000 秒 = 18.6 小时（单机 anvil 串行执行；步进是链上交易，不能跨链并行）。可作长后台任务，但一次演练会话内不可行。
- 200 局混合（一半 Groth16 + 一半 Runner）：50 小时 + 9.3 小时，仍不可行。

可行方案：混合子集——推荐：

- 封 200 块（全部，机制覆盖，约 2.2 分钟）。
- Groth16：8 块。h81 用现有夹具（0 生成时间）+ 7 块新生成，覆盖短/中/长局与不同死因（与 Runner 子集不重叠，同一高度只能证一次）。7 × 1800 秒 = 12,600 秒 = 3.5 小时（均值局；区间 2.9–4.1 小时；若含 2188 步长局，预算 4–5 小时）。3 台证明机并行约 1.2–1.7 小时。需 16GB/8vCPU 证明机（本机 8GB、生产服务器 2GB 均跑不起；须另租或用 A 的机器 / Succinct 网络）。
- Runner：12 块，取 1..100 执行表里最短的 12 局（h94 20 步、h7 48、h11 77、h28 103、h88 117、h8 118、h12 144、h18 154、h63 230、h85 240、h86 278、h59 344；合计 1,873 步），墙钟约 599 秒（10 分钟），gas 约 26.7B。12 块与 Groth16 的 8 块不重叠。
- 其余 180 块封而不证（合法链状态；积压/延迟补证的机制已由 12-06 的 200 块 mock 演练覆盖）。
- 总耗时：封块 2.2 分钟 + Groth16 生成 3.5–5 小时（1 台证明机）+ Runner 10 分钟 + prove 交易约 1 分钟 ≈ 3.7–5.2 小时（1 台 16GB 证明机 + anvil）；3 台证明机并行约 1.5–2 小时。
- 资源：1 台 16GB/8vCPU 证明机（Groth16 生成）+ 本机 anvil（Runner 步进 + 封块）。Groth16 生成是唯一需要大内存的环节；其余环节本机可跑。
- 注意：Groth16 新生成必须用当前 guest（vkey `0x0092f0f3...`，#210 可复现，未冻结），不是 h81 夹具的 vkey `0x00ac48dc...`。部署 vkey 未定；若部署用 `0x0092f0f3`，8 块里的 7 块新生成都按该 vkey 生成；h81 夹具（`0x00ac48dc`）只作路径验证，不计入部署 vkey 的证明。

## 2. 200 块 mock 演练（2026-12-06）：机制基线

本节是 12-06 演练的摘要；它是“机制基线”，不是验收依据。完整细节见原报告正文与附带文件（`~/workspace/hahachain-work/fork-drill-200/`）。

- 200 块全部完成（tip=proven=supply=200），7 项不变式独立核对全过（1839 笔回执逐笔核对），标签计算与 Python 重算逐项一致，换币抽奖账目精确到 1 wei（swap 317 HAHA、draw 88 HAHA、settle 奖品 45/24）。
- 场景覆盖：空窗口顺延（h62 ext=1、h63 ext=2、h64 ext=1）、算力突变（2→5→1 矿工）、换币/抽奖/结算、证明延迟（100–104、150–154 封后 21–25 块补证；51–60 积压倒序补证）、乱序补证明（120–122、140–142）、第三方封块（h30/90/180）、阴性对照 4 项（NotAiHolder / RunnerNotDone / NotSealed / AlreadyProven，全部如预期回滚）。
- 但：不在真实分叉上（分叉死在 64 块，publicnode 归档请求 403；其余公开 RPC 全部 `missing trie node` 或无响应）；证明全是合成 pv + mock verifier（真 Groth16 0 块、Runner 0 块）；标签分布数字不能用（合成夹具形状，与 20k 对不上）；P_* 权重一个都冻不了（实测 5/5/5/0 只是 5 矿工设置下的观测值）；retarget 收紧分支未覆盖（share 最高 8 ≪ 64）。
- gas（核对员从 1839 笔回执重加）：成功交易合计 289,060,420；全部交易合计 289,198,149。口径问题已在原报告 §7 写明。

## 3. 遗留问题（按重要性）

1. **vkey 未冻结**：部署 vkey 未定（候选：当前 guest 可复现值 `0x0092f0f3...`，#210；h81 夹具值 `0x00ac48dc...` 是旧 guest）。部署前须 L/A 定 vkey，并为该 vkey 新生成 Groth16 证明（h81 夹具不覆盖）。
2. **分叉仍不可行**：公开 RPC 撑不住 anvil 分叉执行交易（EIP-2935 历史合约 `missing trie node`，12-06 与 12-07 两次验证）。以后任何“主网分叉”演练都要先解决归档 RPC（带 key 的 Ankr 或自建归档节点）。
3. **混合子集演练未跑**：§1.3 的方案（Groth16 8 + Runner 12）已算清成本，但 7 块新 Groth16 证明尚未生成（需 16GB 证明机 + 当前 guest）。跑完它才是“200 块 + 真实证明”的完整验收。
4. **retarget 收紧分支未覆盖**：验收与 mock 演练里 share 数都远小于 TARGET_SHARES=64，`_retarget` 向下收紧分支没被触发。
5. **P_* 权重一个都冻不了**：实测值仍是小样本（Runner 4 局、mock 200 块合成）；缺真实矿工规模、真实难度动态、更长的链、真实模型对局分数。
6. **totalWinsAtSeal / handleBits**：未做视图回填（按 L 的决定，等部署前给 `BlockSealed` 补字段）。
7. **演练参数与主网的偏差**：W=10（主网 1333）、INITIAL_TARGET `1<<248`（主网 `1<<232`）；结论只在机制与证明路径层面成立，时间常数与难度动态与主网不同。
8. **Vault 换币/抽奖未在验收链上重跑**：12-06 mock 演练已覆盖（swap 317 HAHA、draw 88 HAHA、settle 奖品 45/24），验收链只跑了 seal/prove（vault 未动）。

## 附：交付文件

- 本报告：`hahachain/docs/drill-report-20261206.md`（本 PR #203 的唯一文件）
- 验收演练（2026-12-07）：`~/workspace/hahachain-work/acceptance/`（`run-acceptance.py` 驱动、`DeployAcceptance.s.sol` 部署脚本、`contracts/`（main 当前合约）、`acceptance-results.json`（对账后结果）、`h81_groth16.json` / `h81.decoded.json` / `hm20_execute_v12_1_100.json`（夹具与执行表）、`logs/`、`setup-and-run.sh`）
- 200 块 mock 演练（2026-12-06）：`~/workspace/hahachain-work/fork-drill-200/`（原报告与附带文件：SETUP-REPORT.md、EXECUTION-REPORT.md、VERIFICATION.md、TAGS-ANALYSIS.md、blocks.json、scenarios.md、invariants.md、state.json、run-200.py、logs/）

---
提交人C。更新 PR #203，不合并。P_* 权重未冻。vkey 未冻。
