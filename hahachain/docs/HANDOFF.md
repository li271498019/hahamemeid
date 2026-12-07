# HahaChain 交接文档（B → C / D）

> **UNDEPLOYED / 未部署 / SIMULATION。** 本文是协议 v1.2 的交接，不是上线记录。HahaChain 没有部署。`hahachain/web` 的 `DEFAULT_SOURCE` 仍是 `"sim"`。vkey 没有冻结。浏览器页没有进站点导航、sitemap 或 skill 的操作范围。已上线的 HahaAgent 是模型合约 `0x5EbfAAB62168C4349391ba8c3285320A906dD026`，不是这条协议链。

写于 2026-12-06（北京时间）。L 在 t219u 决定：B 手上剩余工作全部交给 C 和 D；拆分完成后的完整审计和 vkey 冻结交给 C。
本文是后来人接手的入口：现状、已定的规格决定、没做完的事（带负责人、输入、验收、顺序）、上线门槛、规则。

## 0. 规则（不能破）
- 没有 L 同意不改规则、不部署。主网部署由 L 通过本地开源网页部署面板自己签名；**不走测试网**；前提是反复审计和测试没有 bug。
- 浏览器页 `hahachain/web/` 是**未部署的源码**：没有 L 同意，不进站点导航、sitemap、skill.md，也不部署到服务器。
- 仓库里不放任何密钥、密码、服务器 IP、API key（Etherscan、Ankr、Vultr 等）、`.env`、管理员签名器。全部开源，唯一例外是密码和密钥。
- C、D 不直接联系对方以外的人，消息由 L 转达。

## 1. 现状
- main = `bdf44fae`（#192 合入之后）。PR：#178–#184、#186–#192 已合；**#185（部署面板）未合**。
- 合约是 v1.1（含 #184 的 6 项审查修复和 §13 fuzz/不变式测试）。fixtures、prover、spec 已是 v1.2。所以 CI 的 `HahaChainEquivalence` 有 **7 个失败是预期的**（`test_chainBlock3_matchesH3Fixture`、`test_seedChain_heights_1_to_32`、`test_testv2_sample0`、`seed84/230/402/999`）。#184 带着红灯合并，因为这 7 个在 main 上本来就红。D 做完 v1.2 拆分后应当全绿。
- CI 的 Slither 任务退出码 255：有发现就退出 255，没有严重度门槛、没有 `slither.config.json`。当前 High 1 个、Medium 1 个（见 `docs/b/hm23/README.md`，未分诊）。
- CI 的大小检查仍是 `HahaChain` ≤ 20,480 B；已定的新门槛是 **23,500 B**，还没改 workflow。
- **最终 v1.2 vkey**：`0x00ac48dc18c9575ba3d959031f1ea6bf4097b0c1ed2de6b92fb41594c5d40826`；guest ELF sha256 `5ab60156a9ca729bb5294685607a61365d2d2cd7d5e0cb21ecd44e2490f51ad4`。是在 B 的机器上本地构建的，**没有冻结**，也不是 docker 可复现构建。冻结前必须过审计并且 docker 构建的 vkey 一致（§4 C8、C9）。
- 规格：`docs/HAHA_CHAIN_SPEC.md`（v1.2，已含 t210u 标签冻结）。注意：规格正文还写着 `prove` + `proveFromRunner` 两个入口，而已定决定是单一入口（见 §2），D 在实现 PR 里同步改规格 §6.5/§7。
- B 的历史、备份、实验：`docs/b/`（`PUSH_MANIFEST.txt` 是上一次入库清单；本次新增 `docs/b/hm22r2/`、`hm23/`、`hm25/`）。

## 2. 规格 v1.2 的关键决定（改动要问 L）
1. **封块与证明拆开**（t208u）：`seal(k)` 只靠 PoW，约每 10 分钟一块；窗口结束任何人可封块并立刻开 k+1 窗口。证明没有截止时间，任何人、任何顺序、任何时候都能交；成功时才铸 HAT#k，给封块时定下的赢家。
2. **种子链 A′**（t209u 批准，Q26）：`seed_1 = GENESIS_SEED`（`keccak256("haha.meme")`），`seed_k = keccak256(abi.encode(DOMAIN_SEED, seed_{k-1}, k))`，与 PoW 和对局结果无关。用 winningShareHash 做种子被否决（赢家可以磨种子，约 log2(1/(1-p)) 位）。`PublicValues` 删掉 `prevGameHash`，guest 输入直接给 `seed`。
3. **记录类标签按证明顺序算**（Q28）：`S_RECORD`、`S_RECORD_TIE`、`T_RECORD_STEPS`、firstTags。其余（`P_DEBUT`、`P_LATE`、`P_SOLO/P_CROWDED`、handleBits、recentWins）在封块时快照。标签函数是纯函数。
4. **标签冻结**（t210u，用 2 万局数据）：§9.2 用 2 万局数字；从未触发的标签权重 13；`W_FEW_OBS` 移到与得分相关的组（75 SI / 45 SC）；`S_70_89` 权重 3，`S_REPDIGIT` 权重 4。
5. **空窗懒顺延规则**：只有 `shareCount == 0 && block.number >= end` 的窗口才顺延；每次顺延 `end += WINDOW_BLOCKS`、target ×4，上限 `MAX_TARGET`。乘之前先比较（`target > MAX_TARGET/4 ? MAX_TARGET : target*4`），否则 target > 2^254 时回绕。第一笔成功的 `submitShare` 必须把 `(end, shareTarget, extended, extensions)` 写进存储并 emit `WindowExtended`（#183/#184 之前声明了事件却不写，`P_LATE` 永远不触发，retarget 也用了没放宽的 target；补丁见 `docs/b/hm22r2/B_patch_HahaChain.diff`）。已有 share 的窗口到期后不顺延，`submitShare` 回滚 `WindowClosed`，等 `seal`。`extensions > 0` 即 `P_LATE`。
6. **单一 `prove` 入口**：空证明 = Runner（硬核）路径，非空 = SP1 Groth16；不再有 `proveFromRunner`。
7. **CI 大小门槛 23,500 B**（`HahaChain` 运行时），其余合约受 EIP-170 的 24,576 B 限制。v1.1 基线约 20.4 KB（数据在 `docs/b/hm22r2/README.md`）。
8. **Runner / Renderer 不能部署在 address(0)**：构造函数要拒绝零地址和无代码地址；这是主网门槛 M3。
9. 部署：GENESIS_SEED=`haha.meme`；HAHA 18 位小数，得分 1 分 = 1 HAHA；NFT=HAT；一局一块，0 分也算；抽奖 44 HAHA；HAT→HAHA 单向兑换。

## 3. 证明器：数字和重建
- SP1 v6.1.0（`Cargo.lock` 把所有 `sp1-*`/`slop-*` 固定在 6.1.0，要和 BSC 上的 v6.1.0 Groth16 verifier 一致）。BSC verifier：`0xb69f2584CBcFf99a58C4e7002E8b89Af54a6f4e2`。HahaAgent：`0x5EbfAAB62168C4349391ba8c3285320A906dD026`，modelHash `0xd7751bf5…6550`。
- HM-20 优化后：每步约 40.7k cycles（原来 150k）；均值局（h81：1066 步）42.74M cycles。
- 均值局 Groth16，16 GB 内存 / 8 vCPU 的机器，用 `prover/lowmem.env.example`（所有 `SP1_WORKER_*=1`）+ 48 GB swap：prove 1467 s（24.5 分钟，旧 vkey 的 h3）到 2127 s（h81，机器有别的任务争用）；整个进程 1899–2355 s；峰值 RSS 约 14.9 GB，swap 峰值 25–26 GB；本地验证 0.33 s。
- 链上验证：有效证明 `eth_call` 返回 `0x`，gas 约 264–265k；篡改 publicValues 回滚 `0x7fcdd1f4`。
- 消费级显卡需要 ≥ 24 GB 显存；L 的笔记本（i5-8250U、8 GB）按现在的 SP1 方案**跑不了证明**——所以挖矿和证明分开：家用电脑只挖矿，证明可以慢慢交、可以别人代交。
- 重建：
```
curl -L https://sp1up.succinct.xyz | bash && sp1up -v v6.1.0
apt-get install protobuf-compiler clang libclang-dev   # 还要 Go（native-gnark）
cd hahachain/prover
cargo build --release -p hahachain-script               # 同时构建 guest ELF
CARGO_TARGET_DIR=target-tools cargo build --release -p hahachain-tools
# swap（示例，需要 root）：fallocate -l 48G /swapfile && mkswap /swapfile && swapon /swapfile
source lowmem.env.example && ./run_measured2.sh logs/p.log ./target/release/haha-prove prove --height 81 --mode groth16 --out proofs/p.json
python equiv/verify_onchain.py proofs/p.json r.json     # 只读 eth_call
```
  ELF 在 `target/elf-compilation/riscv64im-succinct-zkvm-elf/release/hahachain-program`。详细笔记：`prover/HM20_NOTES.md`、`prover/M1_NOTES.md`、`prover/README.md`、`docs/prover-interface.md`、`docs/equivalence-vectors.md`。
- 本地专有、不在仓库里的东西：48 GB swap 文件、`target*/` 构建目录、>5 MB 的证明二进制（`h3_core.json.bin`）。需要时按上面重建。

## 4. 没做完的事（谁做、输入、验收、顺序）

### D（合约）
| # | 事项 | 输入 / 文件 | 验收 | 依赖 / 顺序 |
|---|---|---|---|---|
| D1 | **v1.2 合约拆分**：`seal/prove`、种子链、头部拆成封块部分/证明部分、懒顺延写入存储（§2.5）、`PublicValues` 无 `prevGameHash`、事件 `BlockSealed/GameProven/WindowOpened/WindowExtended/TargetRetargeted`、不变式 I5 只计已证明的 HAT、新增 P1–P7 和 §13.12 七项测试 | 规格 §4.1、§5、§6、§6.5、§8；`docs/spec-v1.2-contract-changes.md`；`docs/b/hm20/spec12/MSG_TO_D.md`；fixtures `h81*`、`game-vectors/seed-chain-1-100.json`；`docs/prover-interface.md`；补丁 `docs/b/hm22r2/B_patch_*.diff` | `forge test` 全绿（含现在失败的 7 个 Equivalence）；种子链前 100 个值与 Rust/Python 一致；target 在 2^254、MAX/4 附近不回滚 | **第一个做**，C 的索引器、矿工、演练都依赖它的 ABI |
| D2 | 单一 `prove` 入口（空证明=Runner）并同步改规格 §6.5/§7 | §2.6 | 无 `proveFromRunner`；Runner 路径测试保留 | 随 D1 |
| D3 | **M3：真实 Runner + Renderer**，构造函数拒绝零地址/无代码地址 | spec §7、`HahaChainRunner.sol`、`HahaChainRenderer.sol`（目前是桩） | 测试覆盖拒绝 address(0)；Runner 能把已封块的一局跑完 | D1 之后 |
| D4 | **NFT Renderer 链上 SVG 实现** | C 的 NFT 视觉规格（C7）、`docs/b/hm25/` | `tokenURI` 输出 SVG，大小和 gas 有测试卡住（样例 15–24 KB）；未证明的 id 回滚 | C7 → D4；和 D3 同一个合约，注意字节码和 CI 大小 |
| D5 | CI：大小门槛改 23,500 B；Slither 加 `slither.config.json` 和严重度门槛（High/Medium 失败）；分诊现有 High（`Vault.settle` 的 `arbitrary-send-erc20`）和 Medium（`reentrancy-no-eth`） | `.github/workflows/hahachain-contracts.yml`、`docs/b/hm23/` | CI 在 main 上全绿；Slither 的每条发现要么修要么写明忽略理由 | 可和 D1 并行 |
| D6 | **#185 部署面板**：**不合并，修好再合**（head `80844b66`，无冲突）。阻塞项：(1) `confirmDeploy` 把 calldata 拼到 bytecode 后再调 `ContractFactory.deploy()` 不带参数，在 ethers v5 里是坏的——用 `deploy(...values)` 或 `sendTransaction`，别两个都用；(2) 和 #184 不同步：`HahaChain` 现在 15 个构造参数，第 8 个是 `address vault`，必须用 CREATE 预测 Vault 地址（部署者 nonce+1），传进去，紧接着部署 Vault 并断言地址一致；README 的「13 个参数」是错的；(3) runner/renderer 为 address(0) 时硬阻止（M3）；(4) `programVkey` 为空或全 0 时硬阻止，确认页显示编码后的值，保持可配置，**不要预填未冻结的 vkey**。后续：v1.2 拆分后重做；最终 Renderer 用 CREATE2，传预测的 HahaChain 地址（不要 chain=0）；ethers 5.7.2 本地 vendoring 或加 SRI；用当前 forge build 重新导出 artifacts；可选：监听 chainChanged、切到 56、做冒烟测试 | PR #185、`hahachain/deploy-panel/README.md` | 面板里没有私钥；在分叉链上（anvil fork）能完整部署 HahaChain+Vault+Runner+Renderer，地址断言通过 | D1、D3 之后最终定型；阻塞项修复可先做 |

### C（索引器、工具、数据、文档、审计）
| # | 事项 | 输入 / 文件 | 验收 | 依赖 / 顺序 |
|---|---|---|---|---|
| C1 | **索引器 v1.2**：新事件、`seal/prove` 状态、头部拆分、按证明顺序算记录标签、窗口 API（`awaitingSeal`、`extensions`） | `hahachain/indexer/`、规格 §6.1、§10.2、§15.2；`docs/b/hm20/spec12/MSG_TO_D.md` 里的事件表 | `indexer/tests/run_tests.sh` 全绿；样例事件解码一致 | 可按规格先做，D1 的 ABI 出来后对齐 |
| C2 | **家用电脑矿工客户端** `hahachain/miner/`：PoW、本地跑对局、`submitShare`、`seal`；证明是**单独的可选命令**（用 `lowmem.env.example`） | 规格 §6、§6.5；`prover/`；§3 的数字 | 在 i5-8250U / 8 GB 上能挖；不要求在这台机器上证明；代码和说明开源，不带任何密钥 | D1 ABI |
| C3 | **200 块主网分叉演练**（anvil 分叉 BSC，部署 v1.2，矿工客户端挖 200 块，含空窗顺延、乱序补证明、第三方封块），记录标签分布并核对 P_* 权重 | D1、D3、C1、C2 | 演练报告入库；不变式全程成立；标签分布和理论概率吻合 | 最后做，在 C6 的检验环节用 |
| C4 | **浏览器页真实数据**：实现 `hahachain/web/js/hahachain-live.js`（现在是占位），把 `hahachain-data.js` 的 `DEFAULT_SOURCE` 改成 `"live"` | `hahachain/web/README.md`（里面写的是 v1.1，要更新）、indexer API | 本地预览能显示分叉演练的真实数据；**仍不部署、不加导航** | C1 |
| C5 | **docker 可复现构建**：固定工具链镜像，构建 guest ELF 并输出 sha256 和 vkey | `prover/`、§1 的 vkey 和 ELF sha256 | docker 构建的 ELF sha256 = `5ab60156…`、vkey = `0x00ac48dc…`。**如果不一致**：以 docker 结果为准，重新证明 h81（约 40 分钟）、重生成 fixtures、更新规格/测试里的 vkey | 与 C1–C4 并行；C9 的前置 |
| C6 | **P_\* 链数据标签权重**（`P_DEBUT/P_LATE/P_SOLO/P_CROWDED` 等）：从理论概率经 retarget 模拟得出，再在 C3 的演练里核对 | `tools/retarget_sim.py`、`docs/measurements/retarget_sim.json`、`measurements/retarget_intervals.npz`、规格 §9.2 | 权重写进规格 §9.2；用 `web-tools/gen_tags_js.py` → `web/js/hahachain-tags.js`，再 `prover/tools/gen_tag_table.py` → `lib/src/tag_table.rs`，重生成 `fixtures/tag-vectors.json`；JS 与 Rust 零差异。`tags.rs` 不进 guest，**vkey 不变** | C3 之后核对 |
| C7 | **NFT 视觉规格**：以 `docs/b/hm25/` 的部分成果和旧的 `HahaAgent/previews/` 为起点写 HAT visual spec | `docs/b/hm25/STATUS.md`、`hat_v0.py`、`out/` | 规格文档给出输入字段、尺寸上限、配色、分档外观、徽章规则，并附样例 SVG；D4 可以直接照着实现 | 先做，D4 依赖它 |
| C8 | **拆分后的完整审计**：合约（不变式、fuzz、分叉、Equivalence 2 万局）、Slither 分诊、重入/经济/retarget 分析、种子链与 vkey 绑定、证明重放、部署面板（无私钥）、索引器与规格一致性。每一轮的发现写文档，修完再来一轮 | 全部 | **连续一轮没有任何 bug 才算通过**；报告入库 | D1–D5 全部合入之后 |
| C9 | **vkey 冻结** | C5、C8 | 只在 C8 通过且 docker 构建的 vkey 和本地一致后做：把最终 vkey 和 ELF sha256 写进规格、fixtures、部署参数；打 tag；**L 确认** | 最后 |

## 5. 上线门槛清单
- [ ] D1–D6 合入，`forge test` 全绿，CI（含 Slither 严重度门槛）全绿，HahaChain ≤ 23,500 B
- [ ] Runner / Renderer 真实部署，不是 address(0)（M3）
- [ ] 索引器 v1.2、矿工客户端、200 块分叉演练完成并入库
- [ ] P_* 权重定稿，fixtures 与标签表重生成，JS/Rust 零差异
- [ ] NFT 视觉规格 + 链上 Renderer 完成
- [ ] docker 可复现构建通过；完整审计和测试反复做，直到没有 bug
- [ ] vkey 冻结（L 确认）
- [ ] 部署面板修好并合并（无私钥、预测 Vault 地址、拒绝零地址和空 vkey）
- [ ] **L 通过本地开源网页部署面板在 BSC 主网签名部署**（不走测试网）
- [ ] 浏览器页上线、加导航：**要 L 另行同意**

## 6. 怎么接手
1. 读本文、`docs/HAHA_CHAIN_SPEC.md`、`docs/prover-interface.md`、`prover/HM20_NOTES.md`。
2. 合约：`hahachain/contracts/`（`forge test`，CI 在 `.github/workflows/hahachain-contracts.yml`）。
3. 证明器：§3；改 `prover/lib` 或 `prover/program` 会改 vkey，要重证 + 重生成 fixtures。`tags.rs`、`tag_table.rs` 不进 guest，不影响 vkey。
4. B 留下的实验、日志、历史版本都在 `docs/b/`；`docs/b/hm20/spec12/` 里是规格 v1.2 的拼装脚本和给 D 的消息。
5. 有问题要决定的，写清楚选项，交给 L。
