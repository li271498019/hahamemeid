from splice import *
def apply(d):
    # ---------- §10 ----------
    d.sub('- 分数来源只有 `HahaChain.headerOf(id).score`，Vault 不接受外部传入的分数。','- 分数来源只有 `HahaChain.headerOf(id).score`，Vault 不接受外部传入的分数。HAT 在证明之前不存在（§6.5.4），所以金库里的每一枚 HAT 都已证明、`score` 已确定；未证明的块进不了金库，也进不了抽奖池。')
    d.sub('**没有新块时（L t191u 确认：不退款）**','**与证明流水线的关系（v1.2）**：`resolveHeight = tip + 2` 里的 `tip` 是**封块高度**，`drawEntropy` 在 `seal` 时写入（§4.4），所以开奖时间只取决于出块（约 20 分钟），**不会被证明拖慢**。奖池只含已证明的 HAT。一个未证明的块只要被封了，它的熵就能用于开奖，即使它的 HAT 还不存在。\n\n**没有新块时（L t191u 确认：不退款）**')
    d.sub('- **I5（NFT 账）**：','- **I5（NFT 账，v1.2：只计已证明的 HAT）**：\n  - `HahaChain.totalSupply == provenCount ≤ tip`；金库里的 id 全部已证明；')
    # ---------- §11 ----------
    d.sub('| 11.3 | 种子刷局（grinding） | 种子不依赖矿工、nonce 或 BSC 区块（A 案），没有可挑的东西 |','| 11.3 | 种子刷局（grinding） | 种子链 `seed_k = keccak(seed_{k-1}, k)` 不依赖矿工、nonce、对局结果、证明或 BSC 区块（A′ 案），没有可挑的东西。把赢家 share 混进种子会让大户挑种子，已否决（§8.5） |')
    d.sub('| 11.6 | 抢跑证明 / finalize | 证明与提交者无关，NFT 一律给赢家。谁先提交结果都一样，没有 MEV。提交者自己付 gas，也没有奖励 |','| 11.6 | 抢跑证明 / `prove` | 证明与提交者无关，HAT 一律铸给封块时定下的赢家。谁先提交结果都一样，没有 MEV。提交者自己付 gas，也没有奖励。同一高度只能证明一次，后到的回滚 `AlreadyProven`（Runner 与 zk 竞争也一样） |')
    d.sub('| 11.12 | 活性：没人交证明 | 任何人都能证明（种子公开、过程确定）；B 运行公开的证明服务作为兜底（不被信任，只提供便利）；最后还有硬核 Runner，不依赖 SP1 |','| 11.12 | 活性：没人交证明 | **链不受影响**：封块、调难、开窗口、抽奖开奖都不依赖证明。没人证明的块一直“待证明”，HAT 不存在。任何人都能证明（种子公开、过程确定，可以提前做）；B 运行公开的证明服务作为兜底（不被信任，只提供便利）；最后还有硬核 Runner，不依赖 SP1。没有证明截止时间，也不会因晚到孤立任何块 |')
    d.sub('| 11.14 | 证明重放到别的高度或别的链 | publicValues 里有 `chainId`、`chain`、`height`、`prevGameHash`；同一高度封块后会报 `AlreadySealed` |','| 11.14 | 证明重放到别的高度或别的链 | publicValues 里有 `chainId`、`chain`、`height`、`seed`；`seed_k` 对每个高度唯一；同一高度证明后会报 `AlreadyProven` |')
    d.sub('所以 `finalize` 要先写完全部状态再 mint，并加 `nonReentrant`','所以 `prove` / `proveFromRunner` 要先写完全部状态再 mint，并加 `nonReentrant`')
    d.sub('| 11.23 | 靠额外算力“买”稀有标签','''| 11.24 | 没人调用 `seal`（志愿者困境） | 任何人都能调，成本很小（估计 15–25 万 gas，约 $0.005–0.01）；窗口 k+1 的矿工有直接动力调用；晚封块只会让窗口 k+1 晚开始（`start` 取 seal 交易所在块），不会改赢家，也不会吞掉窗口 |
| 11.25 | 证明大量积压 / 没人愿意证明 0 分块 | 链不受影响；积压只是 HAT 晚出现。赢家本人是天然证明者；公开证明服务兜底；见 §5.6 的吞吐估计 |
| 11.26 | 证明顺序操纵记录类标签 | 记录类标签按证明顺序（§6.5.5）。持有多个待证明块的人可以挑顺序让其中一块拿到“记录”，别人也可以抢先证明；只影响标签，不影响资金；等 L 确认（Q28） |
| 11.27 | 预证明未来高度 | 种子链公开，可以提前生成证明。提交时要求 `k ≤ tip`，所以证明不能抢在封块前上链；提前准备只是缩短滞后，不改变归属（HAT 归封块时定下的赢家） |
| 11.23 | 靠额外算力“买”稀有标签''')
    # ---------- §12.2 ----------
    d.sub('| `finalize`（Groth16 验证 22 万–28 万 + 头部约 8 个槽 + SSTORE2 蛇身 + mint + 事件和 calldata） | 45 万–65 万 | 0.0000225–0.0000325 | 约 $0.011–0.015 |','| `seal`（封块头部约 10 个槽 + 调难 + 开窗口 + `recentWins` 更新 + 事件） | 15 万–25 万 | 0.0000075–0.0000125 | 约 $0.004–0.006 |\n| `prove`（Groth16 验证 22 万–28 万；**实测验证合约 estimateGas 265,277** + 对局记录槽 + SSTORE2 蛇身 + 标签 + mint + 事件和 calldata） | 45 万–65 万 | 0.0000225–0.0000325 | 约 $0.011–0.015 |')
    d.sub('- 链下证明成本：GPU 电费或云 GPU 时间，按 §5.4 估计，M1 实测后补充。','- 链下证明成本：家用电脑电费（8 核机器平均局约 25 分钟，§5.6）；不租 GPU、不用证明网络（L t198u）。')
    # ---------- §13 ----------
    d.sub('  - 窗口结束后提交 revert；带惩罚的 `hEff` 计算正确，饱和也正确。','  - 窗口结束后提交 revert（有 share 的窗口：`WindowClosed`，先 `seal`）；带惩罚的 `hEff` 计算正确，饱和也正确。')
    d.sub('- `finalize`：§5.3 的每一项检查都要有一个负面用例','''- `seal`：窗口未结束（`WindowNotEnded`）、0 share（`NoShares`）、高度不对（`WrongHeight`）、已封（`AlreadySealed`）；任何地址都能调；成功后窗口 k+1 的 `start == block.number`、`prevBlockHash == blockHash_k`、`seed == seed_{k+1}`；`tip` 加 1；**不 mint**。封块字段（`shareTarget`、`extensions`、`totalWinsAtSeal`、`handleBits`、`drawEntropy`）与重算一致。
- `prove`：§5.3 的每一项检查都要有一个负面用例''')
    d.sub('还有错误 vkey、错误证明字节、用别的高度的证明、已封块、窗口未结束、0 share。','还有错误 vkey、错误证明字节、用别的高度的证明、未封块（`NotSealed`）、已证明（`AlreadyProven`）、`seed` 不等于封块记录。**不再**有“窗口未结束”“0 share”这两项（那是 `seal` 的检查）。成功后：HAT 的持有人是 `sealedHeader[k].miner`，与调用者无关（调用者为第三方、为合约、为赢家本人各一例）；`prove` 不改变 `tip`、窗口、`recentWins`。')
    d.sub('- 窗口顺延和 target 每次放宽 4 倍的懒计算（跨 1、2、10 个窗口），**不用时间戳**，只用 `block.number`。','''- 窗口顺延和 target 每次放宽 4 倍的懒计算（跨 1、2、10、12、20 个窗口），**不用时间戳**，只用 `block.number`：
  - **只有 0 share 的窗口才顺延**；有 share 的窗口到期后 `submitShare` 回滚、`seal` 成功；
  - 到期后第一笔提交的窗口保持打开（`ext = floor((bn−end)/W)+1`），而不是立刻关闭；
  - 第一笔成功提交把 `end`、`shareTarget`、`extended`、`extensions` 写进存储并发 `WindowExtended`；封块后 `P_LATE` 置位，调难用放宽后的 target；
  - **饱和边界**：`target` 在 `MAX_TARGET/4` 附近、`2^254`、`2^254+1`、`MAX_TARGET` 时顺延 1、2、12 次都不能因乘法溢出回滚；
  - 窗口到期后连续 N 个窗口没人提交，再有人提交也能封块（算力降到 0 再回来）。''')
    d.sub('- 每个高度最多封块一次；`tip` 单调递增，每次只加 1。\n- NFT 总量 == tip。','- 每个高度最多封块一次；`tip` 单调递增，每次只加 1。\n- 每个高度最多证明一次；`provenCount ≤ tip`；**NFT 总量 == `provenCount`**（不再等于 `tip`）；`ownerOf(h)` 存在 ⇔ 已证明。\n- §6.5.6 的 P1–P7 全部作为 invariant。')
    d.sub('- 链连续：每一个 h ≤ tip，都满足 `headerOf(h).prevBlockHash == blockHashOf(h-1)`、`seedOf(h)` 符合 §4.1、`blockHashOf(h)` 能被重新计算出来。','- 链连续：每一个 h ≤ tip，都满足 `sealedHeaderOf(h).prevBlockHash == blockHashOf(h-1)`、`seedOf(h)` 符合 §4.1 的种子链、`blockHashOf(h)` 能被重新计算出来。handler 要包含“只封块不证明”“乱序证明”“第三方证明”“证明晚到”几类调用。')
    d.sub('- 赢家是会在 `onERC721Received` 里回调 `finalize`、`submitShare`、`swapBatch`、`draw`、`settle` 的合约。','- 赢家是会在 `onERC721Received` 里回调 `prove`、`seal`、`submitShare`、`swapBatch`、`draw`、`settle` 的合约（`prove` 里 mint 是最后一步）。')
    d.sub('走通 `finalize`，并记录实际 gas。','走通 `prove`，并记录实际 gas（`seal` 的 gas 也记录）。fixture 要用 v1.2 的 guest（新 vkey、种子链）重新生成。')
    d.sub('`forge snapshot` 固定基线，`submitShare`、`finalize`、','`forge snapshot` 固定基线，`submitShare`、`seal`、`prove`、')
    d.sub('- **比对范围**：test-v2 的 1,000 个种子','- **v1.2 新增**：种子链（`seed_1 = GENESIS_SEED`，`seed_k = keccak(DOMAIN_SEED, seed_{k-1}, k)`）的前 100 个种子，Solidity 与 Rust/Python 逐一比对；`PublicValues`（无 `prevGameHash`）的 abi 往返。\n- **比对范围**：test-v2 的 1,000 个种子')
    d.sub('### 13.9 测试网','''### 13.12 出块/证明流水线专项（v1.2，强制）
1. **封块不等证明**：连续封 100 个块（含空窗顺延、0 分局对应的块）不提交任何证明；窗口、难度、`recentWins`、`drawEntropy`、`seed` 全部正常；`draw`/`settle` 的 `tip+2` 开奖照常工作。
2. **积压后补证明**：积压 10 个块后，由第三方按任意顺序提交 10 份证明（含乱序、其中一份用 Runner）；每枚 HAT 都归各自封块时的赢家；`totalSupply == 10`；`firstTags`/记录类标签按证明顺序，封块顺序类标签（`P_DEBUT`、`P_LATE`）不随证明顺序变化。
3. **晚到任意久**：证明晚到 1,000 个 BSC 块或 100 个 Haha 块仍可成功，不改变任何已封块的 `blockHash`、不改变后续窗口。
4. **重复与越界**：重复证明回滚 `AlreadyProven`；对未封高度 `prove` 回滚 `NotSealed`；Runner 与 zk 竞争同一高度，后到的回滚。
5. **未证明块的可见性**：`ownerOf`/`tokenURI`/`bodyOf` 回滚；`swap` 不可能入库未证明的 id；金库 I1–I9（I5 的 v1.2 形式）全程成立。
6. **种子独立性**：同一高度换不同赢家、不同 nonce、不同证明者，`seed_{k+1}` 不变（P6）。
7. **志愿者**：第三方调用 `seal`，调用者不得获得任何额外权利；`seal` 在窗口 k+1 的 `start` 是 seal 交易所在块。

### 13.9 测试网''')
    d.sub('  - 包含 0 share 顺延、0 分局、通关局','  - 一半的块故意晚证明（至少 20 个块积压后补证）；包含 0 share 顺延、0 分局、通关局')
    # ---------- §14 ----------
    d.sub('1. 冻结 guest 程序，发布 `PROGRAM_VKEY`，代码和构建方法在 GitHub 上开源，可复现构建。','1. 冻结 guest 程序，发布 `PROGRAM_VKEY`，代码和构建方法在 GitHub 上开源，可复现构建。**v1.2 的 guest 改动（删 `prevGameHash`、给 `seed`）完成并通过审计之前不要冻结**；冻结后任何 guest 源码、依赖或工具链改动都会改变 vkey，等于新链。')
    # ---------- §15.2 ----------
    d.sub('  - 已封块用 `BlockSealed` 和 `GameProven`，显示高度、分数、赢家 handle、share 数、工作量、时间；','  - 已封块用 `BlockSealed` 显示高度、赢家 handle、share 数、工作量、时间，状态“**待证明**”；收到 `GameProven` 后补充分数、标签和渲染，状态变为“已证明”。区块条要同时给出 `tip`（封块高度）、`provenCount` 和“待证明队列”（`tip − provenCount` 附近的未证明高度列表）；')
    d.sub('- **NFT 区**：`tokenURI` SVG','- **NFT 区**：只展示已证明的 HAT；待证明的块在区块条里显示种子和赢家，并提示“由赢家或任何人提交证明后铸造”。`tokenURI` SVG')
    # ---------- §16.1 ----------
    d.sub('| Q12 | 种子方案 A 还是 B | **A**（不可刷，可预知） | 同上 |','| Q12 | 种子方案 A 还是 B | **A**（不可刷，可预知）。v1.2：改为 A′（种子链不再经过 `gameHash`，见 Q26） | 同上 |')
    d.sub('### 16.2 部署前由 D 按实测落盘的数字','''| Q24 | 出块与证明拆开 | **采纳**。`seal(k)` 只靠 PoW，窗口一结束任何人可封块并立刻开窗口 k+1；证明 `prove(k)` 与出块解耦（§6.5） | L t208u（2026-12-05） |
| Q25 | 证明截止时间 | **没有**。证明可以任意晚、任意顺序、由任何人提交；晚到不改判、不孤立任何块（L：“证明的区块时间留多一点，慢慢交证明也别影响区块”） | L t208u |
| Q26 | 种子怎么推 | `seed_k = keccak(DOMAIN_SEED, seed_{k-1}, k)`，`seed_1 = GENESIS_SEED`；**不含**赢家 share 和 `gameHash`。B 第一版草稿用 `winningShareHash`，评审发现赢家可挑种子（`log2(1/(1−p))` 位，§8.5）、与 v1.0 否决的方案 C 相同，故撤回 | B 决定（沿用 Q12 的 A 案精神）；**请 L 确认** |
| Q27 | HAT 归谁、何时存在 | HAT#k 在 `prove(k)` 成功时铸给 `seal` 时定下的赢家，与提交者无关；证明前 HAT 不存在；金库与抽奖只见已证明的 HAT；开奖熵仍用 `winningShareHash + prevBlockHash`，封块时即可用 | L t208u；B 细化 |
| Q28 | 记录类标签的顺序 | `S_RECORD`、`S_RECORD_TIE`、`T_RECORD_STEPS`、`firstTags` 按**证明顺序**；`P_DEBUT`、`P_LATE` 等按封块快照（§6.5.5） | B 提议，**请 L 确认** |
| Q29 | `PublicValues` 与 guest | 删除 `prevGameHash`，guest 输入改为 `seed`；**vkey 会变**；guest 尚未冻结（§5.2、§14） | B 决定 |

### 16.2 部署前由 D 按实测落盘的数字''')
    d.sub('| 证明周期数、证明时间 | 第 5.4 节为估计 | M1 实测替换 |','| 证明周期数、证明时间 | §5.6 已用实测替换（平均局 Groth16 约 24.5 分钟，8 核 16 GB） | 32 GB 机器与消费级 GPU 的数字仍是估计，不阻塞部署 |\n| `seal` 与 `prove` 的 gas | 第 12 章估计 | D 实测；`prove` 的 mint 之前的状态写入顺序固定 |')
    d.sub('- 7,000 局（种子 0–6,999）','- v1.2 家用电脑实测（§5.6）：`prover/HM20_NOTES.md`、`prover/measurements/hm20_execute_*.json`、`hm20_onchain_verify_h3.json`。\n- 7,000 局（种子 0–6,999）')
