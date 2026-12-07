from splice import *
def apply(d):
    # ---------- header ----------
    d.sub('# Haha Chain 合约开发文档 v1.1（定稿）','# Haha Chain 合约开发文档 v1.2（出块与证明拆开）')
    d.sub('- **状态**：v1.1 定稿。L 已于 2026-12-05 答复原 Q1–Q22 及补充（t189u–t193u，见 §16.1）。','- **状态**：v1.2。在 v1.1 定稿的基础上，L 于 2026-12-05 决定**把出块（PoW 封块）和证明彻底拆开**（t208u，见 §6.5、§16.1 Q24–Q29）。v1.1 的其余决定不变。v1.1 全文备份在 `tools/HAHA_CHAIN_SPEC.v1.1.md`。L 已于 2026-12-05 答复原 Q1–Q22 及补充（t189u–t193u，见 §16.1）。')
    d.sub('| v1.1 | 2026-12-05 | 取消任何','| v1.2 | 2026-12-05 | **出块与证明拆开（L t208u）**：`seal(k)` 只靠 PoW，不需要证明，窗口一结束任何人都能封块、立刻开窗口 k+1；证明 `prove(k)` 任何人、任何顺序、任何时候都能交，**没有截止时间**，成功时才铸 HAT#k 给封块时定下的赢家。种子链改成与对局结果无关的 `seed_k = keccak(DOMAIN_SEED, seed_{k-1}, k)`（B 评审：不用赢家 share，避免赢家挑种子）；`PublicValues` 删去 `prevGameHash`（guest 输入改为直接给 `seed`，**vkey 会变**）；头部拆成“封块部分 / 证明部分”；空窗顺延公式更正并要求写入存储（修 v1.1 §6.3 的活性缺陷：到期后窗口永远关闭）；新增 §5.6 家用电脑证明实测与 §6.5 流水线；事件、不变式、测试、页面数据同步修改。 |\n| v1.1 | 2026-12-05 | 取消任何')
    # ---------- §0 ----------
    d.sub('''1. **结果不收外部数据**。合约里没有任何函数接受“别人报上来的结果”。要铸造，只有两条路：
   - 提交一份零知识证明，由合约在铸造的同一笔交易里当场验证，验证不过整笔交易回滚；
   - 走“硬核模式”，在链上逐步跑完整局，每一步都直接调用已部署的 HahaAgent 合约做推理。
2. **种子谁都改不了**。种子只由上一局的 `gameHash` 推出来，和挖矿用的 nonce、矿工是谁都无关。
3. **出块权靠工作量证明**。''','''1. **结果不收外部数据**。合约里没有任何函数接受“别人报上来的结果”。要拿到 HAT，只有两条路：
   - 提交一份零知识证明，由合约在铸造的同一笔交易里当场验证，验证不过整笔交易回滚。**证明和出块解耦**：任何人、任何顺序、任何时候都能交，没有截止时间；
   - 走“硬核模式”，在链上逐步跑完整局，每一步都直接调用已部署的 HahaAgent 合约做推理。
2. **种子谁都改不了**。种子链只由创世种子和高度推出（`seed_k = keccak(DOMAIN_SEED, seed_{k-1}, k)`），和挖矿用的 nonce、矿工是谁、对局结果、证明交没交都无关。
3. **出块权靠工作量证明，出块不等证明**。窗口一结束，任何人都能 `seal` 封块：赢家定死、窗口 k+1 立刻开始，约 10 分钟一块；HAT 在证明提交成功时才存在。''')
    # ---------- G table ----------
    d.sub('| G1 | 不存在假资产、假块 | 铸造时当场验证 ZK 证明，或者整局在链上执行。没有“提交结果”接口，没有挑战期，也没有事后仲裁 |','| G1 | 不存在假资产、假块 | 铸造 HAT 时当场验证 ZK 证明，或者整局在链上执行。没有“提交结果”接口，没有挑战期，也没有事后仲裁。封块只确定“谁拿这一局”，不产生任何结果数据 |')
    d.sub('| G4 | 种子不可刷 | 种子 = f(上一局 `gameHash`, 高度)，与矿工、nonce、BSC 区块哈希无关（方案 A，已定，§8.5） |','| G4 | 种子不可刷 | 种子 = f(上一个种子, 高度)，与矿工、nonce、对局结果、BSC 区块哈希无关（方案 A′，§8.5） |')
    d.sub('| G10 | 尽量多的稀有度标签','| G11 | **出块不等证明**（L t208u） | 封块只需 PoW；证明可以任意晚、任意顺序、由任何人提交，没有截止时间；晚到不改变任何已封的块（§6.5） |\n| G10 | 尽量多的稀有度标签')
    # ---------- 2.1 ----------
    d.sub('| 证明者 | 任何人 | 本地跑这一局并生成 SP1 证明，调用 `finalize` | 无门槛。证明和身份无关，谁交都一样 |','| 封块者 | 任何人 | 窗口结束后调用 `seal`（不需要证明） | 无门槛。赢家和下一窗口的矿工自然有动力调用 |\n| 证明者 | 任何人 | 本地跑这一局并生成 SP1 证明，调用 `prove`（任何时候、任何顺序） | 无门槛，无截止。证明和身份无关，谁交 HAT 都归封块时定下的赢家；赢家本人是天然证明者 |')
    d.sub('| 硬核执行者 | 任何人 | 用 `HahaChainRunner` 在链上一步一步把这一局跑完 |','| 硬核执行者 | 任何人 | 用 `HahaChainRunner` 在链上一步一步把某个已封块的局跑完，再调 `proveFromRunner` |')
    d.sub('| `HahaChain` | 新 | 核心：窗口、PoW、难度、`.ai` 门控、证明验证、出块、头部存储；同时是 ERC-721（tokenId = 高度） | 无 |','| `HahaChain` | 新 | 核心：窗口、PoW、难度、`.ai` 门控、封块、证明验证、头部存储；同时是 ERC-721（tokenId = 高度，**证明后才存在**） | 无 |')
    # ---------- 2.4 ----------
    d.replace_section('### 2.4 ','''### 2.4 一块的生命周期（v1.2：封块与证明是两个独立阶段）

```
            ┌──────── 窗口 k（W 个 BSC 块；空窗则顺延） ────────┐
 start_k ──▶ submitShare × n（仅 .ai）──────────────────────▶ end_k
 （上一块 seal 交易所在的 BSC 块）                              │
                                                              ▼
                       seal(k)：任何人，不需要证明（要求 shareCount ≥ 1）
                       定赢家、算 blockHash_k、写封块记录、调难、开窗口 k+1
                                    │                          │
                                    ▼                          ▼
                    窗口 k+1 立刻开始挖           prove(k, publicValues, proof) 或 proveFromRunner(k)
                    （不等第 k 块的证明）          任何人、任何顺序、任何时候；没有截止时间
                                                  验证 → 写对局数据 → 算标签 → 铸 HAT#k 给封块时定下的赢家
```

- **窗口 k+1 在 `seal(k)` 的同一笔交易里打开**，`seal` 只用 PoW 数据，不碰证明。所以出块间隔由窗口长度钉在约 10 分钟，**证明再慢也不会拖慢任何一块**。
- 窗口 k+1 的 share 绑定 `blockHash_k`，而 `blockHash_k` 包含赢家，封块前没人知道，所以不能预挖。`blockHash` **不含任何证明数据**（§4.1）。
- 第 k 局的种子是种子链上的固定值（§4.1），封块之前就已经公开，所以证明可以**提前做、并行做、晚点做**；`prove(k)` 只要求 `k ≤ tip`（已封块）且 k 还没被证明。
- **谁证明都一样**：HAT#k 永远铸给封块时记下的赢家（`miner`），与提交证明的人无关。赢家本人是最自然的证明者，但任何人都可以帮他交。
- **没有截止时间，也不会孤立任何块**：证明晚到只是 HAT 晚出现。一个块在被证明之前仍然是链上正式的块（有 `blockHash`、占用难度调节、计入 `recentWins`），只是 HAT#k 还不存在（`ownerOf(k)` 回滚），页面标“待证明”。
- 只有两种事会让一个窗口不封块：窗口里 0 个 share（顺延，§6.3），或者没人调用 `seal`（有 share 的窗口到期后处于“已关闭、等待封块”状态）。''')
    # ---------- 4.1–4.4 ----------
    d.replace_section('### 4.1 ','''### 4.1 链结构：一条区块链加一个对局承诺

v1.1 的“对局链”（`seed_k` 来自 `gameHash_{k-1}`）取消。原因：封块不能等证明，窗口 k+1 的种子在 `seal(k)` 时就必须已知，而 `gameHash_k` 要等证明才有。

| 对象 | 哈希 | 包含 | 作用 |
|---|---|---|---|
| 区块链 | `blockHash_k` | 上一块 `blockHash`、高度、种子、赢家、赢家 share、工作量、窗口 | `seal(k)` 时算出。HAT 的身份；下一窗口的 PoW 必须绑定它。**不含任何证明数据** |
| 对局承诺 | `gameHash_k` | 高度、种子、模型、程序指纹、整局结果 | `prove(k)` 时算出并写入。只是这一局结果的承诺，**不再推出下一局种子** |
| 种子链 | `seed_k` | 创世种子与高度 | `seed_k = keccak256(abi.encode(DOMAIN_SEED, seed_{k-1}, k))`。与矿工、nonce、对局结果、证明、BSC 区块全部无关 |

```
DOMAIN_GAME  = keccak256("HAHA_CHAIN_GAME_V1")
DOMAIN_BLOCK = keccak256("HAHA_CHAIN_BLOCK_V1")
DOMAIN_SEED  = keccak256("HAHA_CHAIN_SEED_V1")
DOMAIN_SHARE = keccak256("HAHA_CHAIN_SHARE_V1")

seed_1 = GENESIS_SEED                                            // 值已定，见下
seed_k = keccak256(abi.encode(DOMAIN_SEED, seed_{k-1}, k))       // k ≥ 2；封块 k-1 时写入窗口 k

blockHash_k = keccak256(abi.encode(
    DOMAIN_BLOCK, block.chainid, address(HahaChain), k,
    prevBlockHash,            // blockHash_{k-1}；创世为 bytes32(0)
    seed_k,                   // 这一块要玩的种子（v1.2 新增，替代 gameHash_k）
    miner, aiId,              // 赢家地址和 keccak256(handle)
    winningShareHash, work_k, // work_k = floor(2^256 / (winningShareHash + 1))，原始哈希，不是有效哈希
    windowStart, windowEnd, shareCount))

gameHash_k = keccak256(abi.encode(                                // prove(k) 时才算；公式与 v1.1 相同
    DOMAIN_GAME, block.chainid, address(HahaChain), k,
    seed_k, modelHash, PROGRAM_VKEY,
    stateRoot_k, actionsHash_k,
    score, length, steps, outcome, fatal))
```

**创世种子（L 2026-12-05 定，原文是 `haha.meme`）**：

```
GENESIS_SEED = keccak256(bytes("haha.meme"))
             = 0x98bd5f74b3de60112d763c48396460a0d4315f4042e28f16b999d79a34f40295
```

这是对 UTF-8/ASCII 字符串 `haha.meme` 的原始字节做 keccak256，**没有**长度前缀、没有 `\\0`、没有域名分隔。Solidity 里 `keccak256("haha.meme")` 和 `keccak256(bytes("haha.meme"))` 结果相同。构造函数的 immutable 必须写成这个 `bytes32` 常量（不要在链上现算字符串，避免写错）。实测方法：`keccak256(b"haha.meme")`（Python `Crypto.Hash.keccak`）得到上面这个值。

- 全部使用 `abi.encode`（不用 `encodePacked`），避免拼接歧义。
- `stateRoot` 沿用 `SPEC.md` 的定义（seed、终盘蛇身、食物、分数、步数、结局）。
- `actionsHash = keccak256(actionsPacked)`。`actionsPacked` 每步 2 位，记**世界方向**，大端位序（第 0 步在第 0 字节最高 2 位）。长度 = `ceil(n/4)` 字节，其中 n = steps + (死亡 ? 1 : 0)，死亡那一步的致命动作也记进去。
- `PROGRAM_VKEY` 进入 `gameHash`，所以证明程序换了，`gameHash` 就变了；因为 vkey 是 immutable，换程序等于部署新合约（新链）。
- `chainid` 加合约地址，防止测试网的证明或哈希拿到主网重放。
- 对比 v1.1：`seed_k` 的值（k ≥ 2）、`blockHash_k` 的值、`gameHash` 链全部不同；v1.1 的对局向量（`fixtures/game-vectors`）要按新种子链重新生成（§13.6）。''')
    d.replace_section('### 4.2 ','''### 4.2 头部存储（每块）：封块部分与证明部分

头部分成两段。封块部分在 `seal(k)` 时一次写完；证明部分在 `prove(k)` 时写，在此之前全部为 0，`headerOf(k).proven == false`。D 可以重新打包槽位，也可以用一个 struct，但字段和语义不能变。

```solidity
struct SealedHeader {            // seal(k) 写入，之后只读
    bytes32 blockHash;
    bytes32 prevBlockHash;
    bytes32 seed;
    bytes32 winningShareHash;
    address miner;  uint64 windowStart; uint32 shareCount;    // 一个槽
    bytes32 aiId;
    uint64 windowEnd;  uint64 sealedAt;                       // sealedAt = seal 交易所在 BSC 块号
    uint256 shareTarget;       // 这个窗口实际使用的 target（含空窗放宽后的值）
    uint16 extensions;         // 空窗顺延次数；> 0 即 P_LATE
    uint32 totalWinsAtSeal;    // 含本块的赢家累计块数（P_DEBUT 用），封块顺序下的快照
    uint8  handleBits;         // bit0 短名 bit1 纯数字 bit2 回文（赢家 handle，封块时快照）
    bytes32 drawEntropy;       // 抽奖开奖熵，见 §4.4，封块时写入
}
struct GameRecord {              // prove(k) 写入，之后只读
    bytes32 gameHash;
    bytes32 stateRoot;
    bytes32 actionsHash;
    uint16 score; uint16 length; uint32 steps; uint8 outcome; uint8 fatal;
    uint16 finalFood; uint8 mode;                             // mode: 1=zk 2=runner
    uint64 provenAt;                                          // prove 交易所在 BSC 块号（仅展示用）
    address prover;                                           // 提交者（仅展示用，不影响归属）
    uint256 tags;              // 稀有度标签位图，见 §9.2
    uint256 firstTags;         // 本块是（证明顺序下）第一个带该标签的那些位
    address bodyPointer;       // SSTORE2：终盘蛇身 2*length 字节，给 Renderer 链上画图
}
```

- 终盘蛇身存进 SSTORE2：平均长度 45，即 90 字节。成本估计 4–6 万 gas，D 实测。
- 完整动作序列不进存储，只放进 `GameProven` 事件。存储里只留 `actionsHash`。
- `headerOf(h)` 返回两段拼起来的结构加一个 `bool proven`；`sealedHeaderOf(h)` 只返回封块部分。`tokenURI(h)` 在未证明时回滚（HAT 不存在）。''')
    d.replace_section('### 4.3 ','''### 4.3 种子的含义（要对外讲清楚）

方案 A′（§8.5）：种子链只依赖创世种子和高度，**从创世起整条种子序列就已经确定**，任何人都能提前算出未来每一局的种子，也就能提前跑出每一局的结果和证明。

- 好处：谁都改不了下一局，矿工、证明者、BSC 验证者都不行（没有可挑的东西）。
- 好处（v1.2 新增）：**证明可以跑在挖矿前面**。证明大户可以对未来高度预先生成证明，窗口一封块就提交，滞后接近 0；封块也永远不需要等任何人。
- 代价（v1.1 已接受，没变）：未来对局可以被预知，矿工可能只在高分局投入算力。这不影响公平，因为在同一局里，赢面始终和算力成正比；低分局没人挖时窗口会顺延放宽，不会卡住（§6.3）。
- 为什么**不**把赢家 share 或封块数据混进种子：赢家手里可能有不止一个能赢的 share，可以挑一个交，等于用算力换好局；见 §8.5 的量化。这正是 L 在 v1.0 否决的方案 C。B 在 v1.2 的第一版草稿里曾提议混入 `winningShareHash`，评审后撤回。

### 4.4 抽奖开奖熵

```
DOMAIN_DRAW = keccak256("HAHA_CHAIN_DRAW_V1")
drawEntropy_k = keccak256(abi.encode(DOMAIN_DRAW, k, prevBlockHash_k, winningShareHash_k))
```

**`seal(k)` 时**写进封块头部，永久保存，**与证明无关**。它来自这一块的 PoW 产物，但**故意不含** `shareCount`、窗口时间、`blockHash` 里其它可由矿工影响的字段，也不含任何 BSC 随机量，也不含 `seed`（种子公开，没有随机性）。理由和操纵分析见 §10.4。''')
    # ---------- 5.2 ----------
    d.sub('输入（私有）：`height`、`prevGameHash`（创世时为 0，直接用 `GENESIS_SEED`）、`GENESIS_SEED`。','输入（私有）：`chainId`、`chain`、`height`、`seed`、`programVkey`。**v1.2 起不再有 `prevGameHash`**：种子由合约按种子链（§4.1）给出，guest 只负责按给定的 `seed` 玩这一局并把 `seed` 原样写进输出，合约检查它等于封块记录里的 `seed_k`。')
    d.sub('1. `seed = height==1 ? GENESIS_SEED : keccak256(abi.encode(DOMAIN_SEED, prevGameHash, height))`。\n2. `new_game(seed)`','1. （v1.2 删除“由 `prevGameHash` 推种子”这一步。）\n2. `new_game(seed)`')
    d.sub('    bytes32 prevGameHash;     // 绑定上一块（L 的要求）\n','')
    d.sub('`chainId` 和 `chain` 是 guest 的私有输入，原样提交。合约检查它们等于 `block.chainid` 和 `address(this)`。','`chainId`、`chain`、`seed` 是 guest 的私有输入，原样提交。合约检查它们等于 `block.chainid`、`address(this)` 和封块记录里的 `seed_k`。\n\n> **v1.2 对 guest 与 D 的影响**：`PublicValues` 删去 `prevGameHash`（其余字段与顺序不变）；`GuestInput` 的第 4 个字段从 `prevGameHash` 改为 `seed`；`HahaDecode.sol` 的静态头少一个字，所有解码偏移前移；**`PROGRAM_VKEY` 会变**，所有证明 fixture（`h3_groth16.json` 等）要重生成（一次 Groth16 约 25–32 分钟，§5.6）。如果 D 想把改动压到最小，可以保留该字段并要求它等于 `bytes32(0)`，代价是死字段占 32 字节 calldata 并增加审计困惑；B 建议直接删除。')
    # ---------- 5.3 ----------
    d.replace_section('### 5.3 ','''### 5.3 合约侧校验（`prove` 内，顺序固定）

1. `k ≤ tip`（k 已封块，否则 `NotSealed`），`k` 还没被证明（否则 `AlreadyProven`）。**不检查窗口、不检查 share 数、不检查谁在调用。**
2. `abi.decode(publicValues)`，逐项检查：
   - `version == 1`、`chainId`、`chain`、`height == k`；
   - `seed == sealedHeader[k].seed`；
   - `modelHash == HAHA_AGENT.modelHash()`；`maxSteps == 12600`；
   - `length == 3 + score`、`finalBodyPacked.length == 2*length`；
   - `actionsPacked.length == ceil((steps + (outcome!=4 ? 1 : 0)) / 4)`；
   - `outcome ∈ {1,2,3,4}`，并且 `outcome==4 ⇔ steps==12600 ∧ fatal==255`；
   - `keccak256(actionsPacked) == actionsHash`；
   - 合约**自己**按 §4.1 算出的 `gameHash` 等于 `pv.gameHash`。
3. `SP1_VERIFIER.verifyProof(PROGRAM_VKEY, publicValues, proof)`，不通过就 revert。
4. 写 `GameRecord`、SSTORE2 蛇身，按 §9.2 算标签（输入来自封块头部和本次证明输出，记录类标签用证明顺序状态），更新 `recordScore/recordSteps/seenTags`，标记 `proven[k]`，**最后** `_mint(sealedHeader[k].miner, k)`，发 `GameProven` 事件。

第 1、2 步放在验证前面，便宜的检查先失败。所有检查必须是 revert，不能静默跳过。`prove` 不改变窗口、难度、`recentWins`、`tip`，所以证明晚到不会影响任何已封的块。''')
    d.sub('### 5.4 证明成本（估计，M1 实测替换）','### 5.4 证明成本（估计；实测值见 §5.6，以 §5.6 为准）')
    d.insert_before('## 6. 合约接口','''### 5.6 证明成本实测与家用电脑配置（B，2026-12-05；替换 §5.4 的估计）

**guest 优化（实测）**：SP1 v6.1.0 的 execute 周期数，每步从约 150,172 降到约 40,333–40,671（−73%）。优化不改任何语义：3 通道 SWAR 推理（权重上界由 `from_blob` 断言）、增量位图加 popcount 的 `encode`、带代数戳的 BFS、同一步内 flood 结果复用；原生 1,000 局与 Python 参考 0 不一致，2 万局逐步断言快路径等于参考路径 0 不一致，SP1 execute 的 public values 与原生输出在高度 1–100 全部一致。

| 项 | 数值 | 性质 |
|---|---|---|
| 每步周期 | 约 40.7k（旧 150.2k） | 实测（100 个高度） |
| 平均一局 | 43.1M 周期，约 1,100 步；样本最大 122M | 实测 |
| 通关局（12,600 步） | 474.7M 周期 | 实测（execute，高度 76） |
| **平均大小一局的 Groth16**（1,054 步，42.76M 周期） | **prove 1,467 秒（24.5 分钟）**；含进程启动/退出的墙钟 1,899 秒（31.7 分钟）；**峰值 RSS 14.9 GB，峰值 swap 约 24.9 GB**；本地验证 0.33 秒；链上 `eth_call` 通过，估计 gas 265,277，篡改后 revert | 实测，8 vCPU（AVX-512）、15 GB 内存、无 GPU，所有 `SP1_WORKER_*=1` 加 48 GB swap |
| P99 一局（约 107M 周期） | 约 37 分钟 | 外推（`T ≈ 949 s + 12.1 s × 百万周期`，两点拟合，粗略） |
| 通关局 | 约 1.9 小时 | 外推，内存是否够未测 |

**家用电脑配置建议**

| 机器 | 能不能证明平均局 | 设置 | 性质 |
|---|---|---|---|
| 16 GB 内存、无 GPU | **勉强**：必须 ≥ 32 GB swap（SSD），最慢；内存不足会被 OOM kill | 所有 `SP1_WORKER_*=1`（`prover/lowmem.env.example`） | 实测同上（本测试机就是 15 GB 内存） |
| 32 GB 内存、8–16 核、无 GPU | 可以；不需要 swap 或很少 | 可以把 `SP1_WORKER_NUM_CORE_WORKERS` 提到 2–4 | **估计**：约 12–20 分钟/平均局，未实测 |
| 消费级 NVIDIA GPU | 必须 **≥ 24 GB 显存且算力 ≥ 8.0**（RTX 3090/4090/5090）；SP1 v6.1.0 的 `cuda` 证明器代码在显存 < 24 GB 时直接 panic，16 GB 及以下显卡**不支持** | `sp1-sdk` 打开 `cuda` 特性，SDK 自动下载 `sp1-gpu-server`；Groth16 包装仍在 CPU 上，需约 14–16 GB 内存 | **估计**：约 3–8 分钟/平均局，**未实测**（本机没有 GPU，也不租） |

**滞后与吞吐（估计）**：出块约 10 分钟一块，一台 8 核机器证明一个平均局约 25 分钟，滞后约 2.5 个块的时间；算上排队，只证明自己赢的块的矿工，平均滞后约 3–4 个块。整条链每 10 分钟需要 2.5 台这样的机器连续工作才能零积压，但这个工作量**按赢块概率分摊给所有矿工**：占算力 p 的矿工平均每 10 分钟需要 p × 2.45 台机器，p ≤ 40% 一台就够。证明总能力不足时，未证明块的积压会增长，**链本身不受影响**（§6.5）。种子链公开（§4.3），有证明能力的人可以提前证明未来高度，把滞后压到接近 0。''')
