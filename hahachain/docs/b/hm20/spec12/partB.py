from splice import *
def apply(d):
    d.replace_section('### 6.1 ','''### 6.1 `HahaChain`（ERC-721，`name()` / `symbol()` 均为 `"HAT"`）

**immutable**：`HAHA_AGENT`、`MODEL_HASH`（构造时从 HahaAgent 读出并校验等于 `0xd7751b…`）、`SP1_VERIFIER`、`PROGRAM_VKEY`、`AI_REGISTRY`、`RENDERER`、`RUNNER`（可为 0）、`GENESIS_SEED`、`WINDOW_BLOCKS`、`TARGET_SHARES`、`MAX_SHARE_SUBMISSIONS`、`INITIAL_TARGET`、`MIN_TARGET`、`MAX_TARGET`、`PENALTY_N`、`DEPLOY_CHAINID`。

**写函数**

```solidity
function submitShare(uint256 nonce) external;
// 检查：.ai（§7）；当前窗口开着（见 §6.3：block.number < 有效 end）；
//       h = shareHash(height, prevBlockHash, msg.sender, nonce) < 有效 shareTarget；
//       shareHash 尚未被本窗口用过（否则 ShareAlreadyUsed）；
//       若 shareCount 已达 MAX_SHARE_SUBMISSIONS（256），则只接受能刷新
//       当前 bestEff 的 share（否则 ShareWindowFull）。
// 结果：used[shareHash]=true；shareCount++（已满时不再加）；
//       若 hEff = h * (1 + recentWins(aiId)) 严格更小，则更新 best
//       （miner, aiId, h, hEff, handleBits）。
//       若这是空窗顺延后的第一笔成功提交：把 (end, shareTarget, extended, extensions) 写进存储并发 WindowExtended（§6.3）。
// 有 share 且 block.number >= end 的窗口是“已关闭、等待封块”：submitShare 回滚 WindowClosed，先调用 seal。

function seal(uint256 height) external;                                   // 任何人，不需要证明（§6.5.2）
function prove(uint256 height, bytes calldata publicValues, bytes calldata proof) external;  // 任何人、任何顺序、任何时候（§6.5.3）
function proveFromRunner(uint256 height) external;                        // 硬核模式：读取 Runner 已跑完的结果

// 不存在：setX / pause / upgrade / withdraw / ownerMint / submitResult(score...) 之类的函数
// v1.1 的 finalize / finalizeFromRunner 改名为 prove / proveFromRunner，语义见 §6.5。
```

**视图（给索引器和页面）**

```solidity
function tip() external view returns (uint256);                 // 已封块（sealed）的最高高度，0 = 还没有。注意：不是已证明高度
function provenCount() external view returns (uint256);         // 已证明的块数 == HAT 总量
function isProven(uint256 h) external view returns (bool);
function sealedHeaderOf(uint256 h) external view returns (SealedHeader memory);   // h ≤ tip
function headerOf(uint256 h) external view returns (Header memory);               // 封块部分 + 证明部分 + proven；证明部分未证明时为 0
function blockHashOf(uint256 h) external view returns (bytes32);                  // h ≤ tip
function gameHashOf(uint256 h) external view returns (bytes32);                   // 未证明为 0
function seedOf(uint256 h) external view returns (bytes32);     // h ≤ tip+1 时可读
function currentWindow() external view returns (
    uint256 height, bytes32 prevBlockHash, bytes32 seed,
    uint64 start, uint64 end, uint256 shareTarget, uint32 shareCount,
    address bestMiner, bytes32 bestAiId, bytes32 bestHash, uint256 bestEff,
    bool extended, uint16 extensions, bool awaitingSeal);        // awaitingSeal：有 share 且 block.number >= end
function shareHash(uint256 height, bytes32 prev, address miner, uint256 nonce) external view returns (bytes32);
function usedShare(bytes32 shareHash) external view returns (bool);
function recentWins(bytes32 aiId) external view returns (uint8);
function isEligibleMiner(address a) external view returns (bool ok, bytes32 aiId, string memory handle);
function bodyOf(uint256 h) external view returns (bytes memory); // 未证明回滚
function tokenURI(uint256 h) external view returns (string memory);  // 转给 RENDERER；未证明回滚（HAT 不存在）
```

**事件（索引器的唯一数据源，字段只增不改）**

```solidity
event WindowOpened(uint256 indexed height, bytes32 prevBlockHash, bytes32 seed,
                   uint256 shareTarget, uint64 start, uint64 end);      // 构造函数和每次 seal 时
event ShareSubmitted(uint256 indexed height, address indexed miner, bytes32 indexed aiId,
                     uint256 nonce, bytes32 shareHash, uint256 effHash, uint32 shareIndex);
event WindowExtended(uint256 indexed height, uint64 newEnd, uint256 newTarget, uint16 extensions); // 空窗顺延后第一笔成功提交
event BlockSealed(uint256 indexed height, bytes32 indexed blockHash, bytes32 prevBlockHash, bytes32 seed,
                  bytes32 drawEntropy, address indexed miner, bytes32 aiId, bytes32 winningShareHash,
                  uint256 work, uint32 shareCount, uint64 windowStart, uint64 windowEnd,
                  uint256 shareTarget, uint16 extensions);                // seal(k)：不含任何对局数据
event TargetRetargeted(uint256 indexed nextHeight, uint256 oldTarget, uint256 newTarget, uint32 observedShares);
event GameProven(uint256 indexed height, bytes32 indexed gameHash, uint8 mode, address indexed prover,
                 bytes32 seed, bytes32 stateRoot, bytes32 actionsHash,
                 uint16 score, uint16 length, uint32 steps, uint8 outcome, uint8 fatal, uint16 finalFood,
                 uint256 tags, uint256 firstTags,
                 bytes finalBodyPacked, bytes actionsPacked);              // prove(k)：HAT 此时才存在
// 外加 ERC-721 标准事件 Transfer(0, miner, height)，只在 prove 时发出
```

v1.1 的 `BlockSealed` 里的 `tags`、`firstTags`、`score` 移到 `GameProven`。

**自定义错误**（全部 revert，不用字符串）：
`NotAiHolder(address)`、`WindowClosed()`、`WindowNotEnded()`、`AboveTarget()`、`ShareAlreadyUsed(bytes32)`、`ShareWindowFull()`、`NoShares()`、`WrongHeight()`、`NotSealed(uint256)`、`AlreadySealed(uint256)`、`AlreadyProven(uint256)`、`BadVersion()`、`BadChain()`、`BadSeed()`、`BadModel()`、`BadMaxSteps()`、`BadLength()`、`BadBody()`、`BadActions()`、`BadOutcome()`、`BadGameHash()`、`RunnerNotDone()`、`RunnerDisabled()`、`TransferToVaultOnlyViaSwap()`。（`BadPrevGame()` 删除。）''')
    d.replace_section('### 6.2 ','''### 6.2 `HahaChainRunner`（硬核模式，可选）

- `start(uint256 height)`：**任何已封块且未证明的高度**都可以启动（`height ≤ tip` 且 `!isProven(height)`，v1.1 只允许 `tip+1`），并且这一高度还没有进行中的运行；不同高度的运行互相独立（状态按高度分开存）。从 `seedOf(height)` 初始化，状态写进存储（打包蛇身、食物、food_k、dry_steps、last_rel、steps、score），障碍物用 1,024 位位图存 4 个槽。
- `step()`：任何人都能调。**一笔交易只能走一步**（§12.1，受 EIP-7825 单笔 16,777,216 gas 上限约束）。流程：`encode` → `HAHA_AGENT.infer(bytes153)` → argmax → `apply`，同时累计 `actionsPacked`（存储）和 `actionsHash`。
- 死亡或者 `steps == 12600` 时置 `done`。`HahaChain.proveFromRunner(height)` 读取结果，走与 §5.3 第 2 步相同的检查（除证明外），并计算相同的 `gameHash`，其余与 `prove` 完全一致（同样只铸给封块时定下的赢家）。
- **等价性要求**：同一高度，Runner 和 zk 两条路径算出的 `gameHash` 必须逐字节相等，作为 CI 必测项（§13.6）。
- 事件：`RunStarted(height)`、`RunStepped(height, step, action, logits[4])`、`RunDone(height, gameHash)`。
- Runner 和证明可以并行竞争，以先成功 `prove` / `proveFromRunner` 的为准（后到的回滚 `AlreadyProven`）。结果相同，所以谁先都不影响内容。''')
    d.replace_section('### 6.3 ','''### 6.3 窗口、封块与空窗顺延

- **窗口长度（L t192u：目标约 10 分钟一块）**：`WINDOW_BLOCKS = 1333`（immutable）。合约**只用 BSC 块号计时，不用 `block.timestamp`**。
- **1333 怎么来的**（2026-12-05 实测，数据在 `docs/measurements/bsc_blocktime.json`，当时 BSC 高度 137,480,961）：

  | 取样 | 跨度 | 平均出块间隔 | 600 秒对应的块数 |
  |---|---|---|---|
  | 最近 200 块 | 90 秒 | **0.450000 s** | 1333.33 |
  | 最近 2,000 块 | 900 秒 | **0.450000 s** | 1333.33 |
  | 最近 20,000 块 | 9,005 秒 | 0.450250 s | 1332.59 |
  | 最近 192,000 块（约 24 小时） | 87,317 秒 | 0.454776 s | 1319.33 |
  | 最近 384,000 块（约 48 小时） | 174,125 秒 | 0.453451 s | 1323.19 |

  最近数千块非常稳定，就是 0.45 秒。取 `1333 × 0.45 s = 599.85 s ≈ 9 分 59.85 秒`，作为 10 分钟目标的整数块数。更长窗口里平均值略高（约 0.453–0.455 秒），那是更早一段时间里偶发变慢，不以它为准。
- **风险（要写明）**：如果将来 BSC 改了出块间隔，HahaChain 的墙钟间隔会按比例漂（合约没有管理员，改不了 `WINDOW_BLOCKS`）。若漂移不可接受，只能迁到 v2 链。BSC 主网 Jenner 硬分叉在 2026-12-08 10:30（北京时间），changelog 里看不到出块间隔变更，部署前再核对一次。
- **窗口与封块（v1.2）**：
  - 创世：构造函数直接打开窗口 1，`prevBlockHash = 0`，`seed = GENESIS_SEED`，`start = block.number`。
  - 窗口 k 有 share 且 `block.number ≥ end` 时，处于“**已关闭、等待封块**”：`submitShare` 回滚 `WindowClosed`，任何人可调用 `seal(k)`。窗口 k+1 在 `seal(k)` 的同一笔交易里打开：`start = block.number`（即 seal 交易所在的 BSC 块），`end = start + WINDOW_BLOCKS`，`seed = seed_{k+1}`（§4.1），`prevBlockHash = blockHash_k`，按 §6.4 写入新的 `shareTarget`，发 `WindowOpened`。
  - **封块不等证明**：`seal` 不读任何对局或证明数据。`seal` 的延迟只取决于有没有人发那一笔交易，而窗口 k+1 的矿工有直接动力发它。因为 `start_{k+1}` 取 seal 交易所在块，晚封块只会让下一窗口晚开始，不会让任何窗口提前结束或被吞掉。
- **空窗顺延（修正 v1.1 的缺陷）**：窗口到期（`block.number ≥ end`）且 `shareCount == 0` 才顺延；有 share 的窗口到期后就是“已关闭、等待封块”，**绝不顺延**。
  - v1.1 的公式 `extension = floor((block.number − end) / W)` 会让 `effectiveEnd ≤ block.number` 恒成立：到期后窗口永远是关闭的，0 share 的窗口永远没人能提交，链会永久停住。更正为 `+1`。
  - 懒计算，不需要谁来触发：`ext = floor((block.number − end) / WINDOW_BLOCKS) + 1`，`end' = end + ext × WINDOW_BLOCKS`（窗口因此在 `end'` 之前保持打开）。
  - `target'`：从 `shareTarget` 起，每一次顺延放宽 4 倍，**饱和**到 `MAX_TARGET`。实现时必须先比较再乘：`target = (target > MAX_TARGET / 4) ? MAX_TARGET : target × 4`，到 `MAX_TARGET` 就停止循环。**不能先乘后比**：`target > 2^254` 时 `target × 4` 会在 Solidity 0.8 里溢出回滚，导致空窗恢复路径被卡死。
  - **写入存储**：第一笔按新门槛成功的 `submitShare` 把 `end'`、`target'`、`extended = true`、`extensions = ext` 写进窗口存储，并发 `WindowExtended(height, end', target', ext)`。之后窗口有 share，不会再顺延。`seal` 读的就是存储里的值：`P_LATE` 标签来自 `extended`，调难（§6.4）用的是**窗口实际使用的 `shareTarget`**（含放宽）。
  - `submitShare` 判断窗口是否打开、`seal` 判断窗口是否结束，都用同一个函数算“有效 end 与有效 target”（`shareCount == 0` 且到期 → 放宽后的值；否则存储值），不用时间戳。
  - 每一次顺延都把门槛放宽 4 倍（与每块调节的上限相同），**难度可以下降，不会只升不降**。''')
    d.sub('难度每个已封块的窗口调节一次，**对称、可升可降**','难度在每次 `seal` 时按该窗口调节一次，**对称、可升可降**')
    d.sub('  T_{k+1} = clamp(T_k × TARGET_SHARES / shareCount_k, T_k / 4, T_k × 4)','  T_{k+1} = clamp(T_k × TARGET_SHARES / shareCount_k, T_k / 4, T_k × 4)    // T_k 是窗口 k 实际使用的 shareTarget（空窗顺延放宽后取放宽后的值）')
    d.insert_before('## 7. `.ai` 门控','''### 6.5 出块与证明流水线（v1.2，L t208u）

> 目的：家用电脑（无 GPU、16–32 GB 内存）证明一个平均局要 25 分钟以上（§5.6），超过 10 分钟的出块间隔。所以证明**必须不挡住出块**。本节是 §2.4 的精确规则。

#### 6.5.1 两个阶段

| 阶段 | 何时 | 谁 | 需要证明？ | 产出 |
|---|---|---|---|---|
| **封块 `seal(k)`** | 窗口 k 的有效 `end` 到达，且 `shareCount ≥ 1` | 任何人（无许可） | **不需要** | 赢家（miner、aiId、winningShareHash）定死；`blockHash_k`、`drawEntropy_k` 写入；`recentWins`、`totalWins` 更新；按 §6.4 调难；窗口 k+1 立刻打开（含 `seed_{k+1}`）；`tip = k` |
| **证明 `prove(k)`** | `k ≤ tip` 且 k 尚未证明 | 任何人（无许可，无截止） | 需要（或 Runner） | 校验 §5.3；写对局数据与标签；**HAT#k 铸给 `sealedHeader[k].miner`**，与提交者无关；`provenCount++` |

#### 6.5.2 `seal(k)` 逐项

1. `k == 当前窗口高度`（否则 `WrongHeight`；已封过的高度回滚 `AlreadySealed`）。
2. `shareCount ≥ 1` 且 `bestMiner != 0`（否则 `NoShares`）。
3. `block.number ≥ 有效 end`（否则 `WindowNotEnded`）。
4. 算 `blockHash_k`（§4.1）、`work_k`、`drawEntropy_k`（§4.4）；写 `SealedHeader[k]`（含 `shareTarget`、`extensions`、`totalWinsAtSeal`、`handleBits` 快照，因为下一个窗口会覆盖单例窗口存储）。
5. `recentWins[aiId]++`，按 `PENALTY_N` 环形缓冲淘汰旧块的计数；`totalWins[aiId]++`（这两项都是**封块顺序**状态，所以惩罚在封块时立即生效，不等证明）。
6. 按 §6.4 算新 target，发 `TargetRetargeted`；打开窗口 k+1（`seed_{k+1}` 按 §4.1 由 `seed_k` 算出）；发 `BlockSealed`、`WindowOpened`。
7. **不 mint、不写对局数据、不验证任何东西。**

#### 6.5.3 `prove(k)` 逐项

见 §5.3。要点：只要求 `k ≤ tip` 且未证明；不看窗口、不看 share 数、不看调用者；全部状态写完之后最后一步才 `_mint`（11.16）；不碰窗口、难度、`recentWins`、`tip`。

#### 6.5.4 未证明的块

- 链继续：未证明的块和已证明的块在 PoW、调难、`recentWins`、`blockHash` 链、抽奖熵上完全一样。
- **HAT 不存在**：`ownerOf(k)`、`tokenURI(k)`、`bodyOf(k)` 对未证明的 k 回滚；`totalSupply == provenCount`。赢家的收益在证明时才兑现。
- **金库与抽奖只看到已证明的 HAT**：`swap` 要求 `ownerOf(id) == msg.sender`，未证明的 id 不存在，所以进不了金库；金库里的每一枚 HAT 都已证明。`draw` 的 `resolveHeight = tip + 2` 里的 `tip` 是**封块高度**，开奖熵在 `seal` 时就写好（§4.4），与证明无关，所以抽奖时间线不被证明拖慢。
- **页面和浏览器**：未证明的块显示“待证明（pending proof）”，只展示封块部分（赢家、share 数、工作量、窗口、种子）；稀有度标签、分数、渲染都等证明之后才有（§15.2）。
- **激励（说明，不是合约规则）**：赢家是天然的证明者（他的 HAT 要证明后才存在），也可以雇人或用公开证明服务。任何人也可以替别人证明，没有奖励，也没有损失（NFT 仍然归赢家）。0 分块没有价值，可能没人愿意花 25 分钟去证明，它就一直保持“待证明”，**这不影响链**。
- **没有截止时间**：合约不设“多少块内必须证明”，不会因为证明晚到而改判、孤立或惩罚任何块。

#### 6.5.5 标签与记录类状态（证明顺序）

证明可以任意顺序，所以依赖“此前全链”的状态要说清楚按什么顺序：

| 状态 | 顺序 | 说明 |
|---|---|---|
| `recentWins`、`totalWins`、`P_DEBUT`（`totalWinsAtSeal`） | **封块顺序**（高度顺序） | 封块时快照，确定，不受证明顺序影响 |
| `P_LATE`（`extended`/`extensions`）、`P_SOLO`/`P_CROWDED`（`shareCount`）、`W` 类标签 | 封块数据 | 来自封块头部，确定 |
| `recordScore`、`recordSteps`、`seenTags`（`S_RECORD`、`S_RECORD_TIE`、`T_RECORD_STEPS`、`firstTags`） | **证明顺序** | “此前”指**已经证明**的块里的最高分、最长步数、已出现标签。`prove` 交易的先后决定谁是“第一个”。 |

- 证明顺序的后果：先证明的块有机会拿到记录类标签；一个低高度的块如果很晚才证明，不会因为高度小而抢到“此前全链最高”。标签在 `prove` 时写入头部之后**永久不变**。
- 能被利用吗：持有多个待证明块的人可以挑顺序，让其中某一块拿到记录类标签；别人也可以抢先证明。这类标签的价值受 §9.2.6 的权重和 Trait Tier 限制，不涉及资金安全。**这是 B 提出、等 L 确认的取舍**（§16.1 Q28）。
- 备选（不采纳）：要求按高度顺序证明。缺点是一个没人想证明的 0 分块会永久挡住后面所有块的证明，违背“任何顺序”。

#### 6.5.6 流水线不变式（D 必须做成测试，§13.3 / §13.12）

- **P1**：已封高度 1..tip 连续；`sealedHeader[h].prevBlockHash == blockHash[h-1]`；每个 `blockHash` 能由封块字段重新算出；每个高度最多封一次。
- **P2**：`seal` 的结果与证明状态无关：同一组 share，无论有没有证明，封块结果与窗口 k+1 的全部参数相同；连续封 100 个块不提交任何证明也成立。
- **P3**：`provenCount ≤ tip`；`proven[h] ⇒ h ≤ tip`；每个高度最多证明一次。
- **P4**：HAT 存在 ⇔ 已证明；`totalSupply == provenCount`；HAT#h 的初始持有人 == `sealedHeader[h].miner`，与 `prove` 的调用者无关。
- **P5**（并入金库 I5）：金库账只计已证明的 HAT；`liveCount` 里不可能有未证明的 id。
- **P6**：`seed_k` 严格等于 §4.1 的种子链；`seed_{k+1}` 不随赢家、share、证明、BSC 状态变化。
- **P7**：除 `tags`/`firstTags`/`provenAt`/`prover` 外，`GameRecord` 与证明顺序无关；封块顺序类标签（上表前两行）与证明顺序无关。''')
    d.sub('- 校验在 `submitShare` 时做。`finalize` 时不再复查','- 校验在 `submitShare` 时做。`seal` 和 `prove` 时不再复查')
    d.replace_section('### 8.5 ','''### 8.5 种子方案：为什么 PoW 结果不进种子（回应 L 的“随机性靠 PoW”；v1.2 重新评审）

| 方案 | 种子 | 可刷性 | 可预知性 | 结论 |
|---|---|---|---|---|
| **A′（v1.2 默认）** | `seed_k = keccak(DOMAIN_SEED, seed_{k-1}, k)` | **不可刷**：与矿工、nonce、对局结果全部无关 | 从创世起整条序列都可以提前算出 | **采用**。封块不需要证明数据，证明可以跑在挖矿前面 |
| A（v1.1） | `keccak(DOMAIN_SEED, gameHash_{k-1}, k)` | 不可刷 | 同上 | **取消**：窗口 k+1 的种子要等第 k 局的 `gameHash`（即证明）才有，与“封块不等证明”冲突 |
| B | A′ 再混入窗口结束那个 BSC 块的 `blockhash` | BSC 验证者可以通过“出不出这个块”获得 1 位左右影响；`seal` 的时机也能刷；受 256 块回看限制 | 不可预知 | 否决 |
| C | 混入赢家 share 哈希（v1.2 第一版草稿曾提议） | **可刷**：见下 | 不可预知 | **否决**（L v1.0 否决过，B 评审后撤回草稿） |
| D | A′ 加 VDF | 不可刷 | 短时间不可预知 | 理论最好，证明成本高很多，二期 |

**方案 C 为什么可刷（量化）**：赢家是窗口内最小哈希。但一个算力占比 p 的矿工，手里可能有不止一个比所有对手最小值更小的 share，他可以挑其中一个提交，赢家身份不变、`winningShareHash` 却不同，下一局种子也就不同。按泊松近似（窗口平均 64 个 share），他能挑的候选数约 `1/(1−p)`，等价于 `log2(1/(1−p))` 位：p=50% 约 1 位，p=90% 约 3.3 位。每多一个候选，他就多一次“预先跑出下一局并挑最好的”的机会，而算力占比越大机会越多。同类的 p² 分析见 §10.4 对抽奖熵的操纵分析；抽奖熵可以接受这点，是因为有 `MAX_DRAWS_PER_HEIGHT` 限额，种子却会影响每一枚 HAT 的分数和稀有度，且 G4 要求“不可刷”。

**PoW 在本设计中的作用是决定这一块归谁**，不是决定下一局长什么样。这正是种子和 nonce 解耦的意义，v1.2 没有改变这一点。如果 L 以后想要“不可预知”，可以在二期用 D（VDF）或在 L 明确接受 `log2(1/(1−p))` 位可刷的前提下改用 C，需要新合约。''')
    # tags
    d.sub('- 标签是纯函数 `HahaTags.compute(publicValues, extra, header, chainState)`，在 `finalize` 里算出并和头部一起写入，之后不可更改。','- 标签是纯函数 `HahaTags.compute(publicValues, extra, sealedHeader, chainState)`，在 `prove` 里算出并和对局记录一起写入，之后不可更改。输入分两类：来自封块头部的（`P_LATE`、`P_DEBUT` 的 `totalWinsAtSeal`、`P_SOLO`/`P_CROWDED`、名字类、`W` 类）和来自证明输出的；`S` 类记录状态按**证明顺序**（§6.5.5）。')
    d.sub('- **额外存储**：`totalWins[aiId]`（`P_DEBUT`）','- **额外存储**：`totalWins[aiId]`（`P_DEBUT`，封块时快照为 `totalWinsAtSeal`）')
