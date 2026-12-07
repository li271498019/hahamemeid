# Haha Chain 合约开发文档 v0.1（草案，待 L 拍板）

- **作者**：B（CTO）　**决策人**：L　**合约开发与全面测试**：D　**小活/重复活**：C
- **日期**：2026-12-05（北京时间）
- **状态**：草案。§16 的问题 L 答复前，D 可以先搭框架和测试脚手架，但不要定死接口。
- **本文不含合约代码**，只规定行为、接口、数据格式和测试标准。最终合约里的注释按 `HahaAgent-phase1-contract-spec.md` §6 的规矩用英文写。
- **口径**：本文出现的数字，凡是标了“实测”，都是 2026-12-05 在 BSC 主网（公共 RPC，`eth_call` / `eth_estimateGas`）或本地重放里量出来的。标了“估计”的，都必须在 M1/M2 实测后替换。

---

## 0. 一句话

每一个种子就是一局 HahaAgent v6 贪吃蛇。每一局都铸造成一枚 NFT，所有 NFT 按哈希首尾相连，组成一条链，也就是 **Haha Chain**。

假块从源头上就造不出来，原因有三条：

1. **结果不收外部数据**。合约里没有任何函数接受“别人报上来的结果”。要铸造，只有两条路：
   - 提交一份零知识证明，由合约在铸造的同一笔交易里当场验证，验证不过整笔交易回滚；
   - 走“硬核模式”，在链上逐步跑完整局，每一步都直接调用已部署的 HahaAgent 合约做推理。
2. **种子谁都改不了**。种子只由上一局的 `gameHash` 推出来，和挖矿用的 nonce、矿工是谁都无关。
3. **出块权靠工作量证明**。只有持有币安 Agent ID（`.ai`）的地址才能挖矿；同一个窗口内，按“最小有效哈希”抽签，赢的概率和算力成正比；对近期连续赢家再加难度，起调节作用。合约里没有管理员。

---

## 1. 目标与非目标

### 1.1 目标

| # | 目标 | 怎么达到 |
|---|---|---|
| G1 | 不存在假资产、假块 | 铸造时当场验证 ZK 证明，或者整局在链上执行。没有“提交结果”接口，没有挑战期，也没有事后仲裁 |
| G2 | 绑定已部署的 v6 模型，模型不可换 | 证明的公开输出里包含 `modelHash`，合约会把它和 `HahaAgent(0x5Ebf…D026).modelHash()` 比对；`PROGRAM_VKEY`（证明程序的指纹）是 immutable |
| G3 | 分数、轨迹、身体长度、步数、死因全部真实 | 这些都是证明的输出，不是谁填进去的参数。完整动作序列和终盘蛇身写进事件和存储，任何人都能重放 |
| G4 | 种子不可刷 | 种子 = f(上一局 `gameHash`, 高度)，与矿工、nonce、BSC 区块哈希无关（默认方案，见 §8） |
| G5 | PoW 抢出块权，但不能赢家通吃 | 窗口内取最小有效哈希，赢的概率与算力成正比；近期赢家的有效哈希按倍数放大；准入难度自动调节 |
| G6 | 只有 `.ai` 能挖 | 链上实时查 SPACE ID Agent ID 注册表（§7） |
| G7 | 无管理员、无许可 | 不设 owner，不设 pause，不设 upgrade，不设 setter。任何人都能挖、证、验、铸、包装、赎回 |
| G8 | mempool.space 风格的浏览器 | §6.6 规定了给索引器用的事件和视图 |
| G9 | NFT ↔ 代币包装（L t180u–t182u） | 金库无管理员；`totalSupply == Σ(金库内 NFT 的分数) × 1e18` 是硬不变式（§10） |

### 1.2 非目标（不要做）

- 不换模型，不重训，不改权重。HahaAgent 和权重合约已经部署，不动。
- 不做 Keeper 签名、多签验证者、保证金、争议期、挑战期、乐观证明。L 之前已否决的方案（`phase1-spec.md` §0 的 C9 等）一律不复活。
- 不做独立公链，也不做 rollup 排序器。“BSC 二层 NFT 链”的准确含义见 §2.3。
- 合约里不带任何 owner/admin 函数，也不留“紧急暂停”。
- 不设链上奖励代币增发。出块奖励就是那枚 NFT 本身，NFT 可以按分数包装成代币，见 §10。

---

## 2. 架构

### 2.1 角色

| 角色 | 谁 | 做什么 | 门槛 |
|---|---|---|---|
| 矿工 | 任何持有 `.ai` 的地址（msg.sender） | 在当前窗口提交 PoW share | 持有 `.ai`，自己付 gas |
| 证明者 | 任何人 | 本地跑这一局并生成 SP1 证明，调用 `finalize` | 无门槛。证明和身份无关，谁交都一样 |
| 硬核执行者 | 任何人 | 用 `HahaChainRunner` 在链上一步一步把这一局跑完 | 无门槛，但 gas 很贵（§12） |
| 验证者 | 任何人 | 用 `eth_call` 读头部和轨迹，本地重放，或者把任意一步交给 HahaAgent 再算一遍 | 免费 |
| 包装者/赎回者 | 任何人 | 用 NFT 换代币，或用代币赎回指定 NFT | 无门槛 |

### 2.2 合约清单（新部署 5 个，引用已部署的 4 个）

| 合约 | 新/旧 | 职责 | 管理员 |
|---|---|---|---|
| `HahaChain` | 新 | 核心：窗口、PoW、难度、`.ai` 门控、证明验证、出块、头部存储；同时是 ERC-721（tokenId = 高度） | 无 |
| `HahaChainRunner` | 新（可选，硬核模式） | 链上逐步执行一局，每步调用 `HahaAgent.infer` | 无 |
| `HahaChainRenderer` | 新 | `tokenURI` / SVG：从种子推出障碍物，从存储读出终盘蛇身 | 无（地址在 `HahaChain` 里是 immutable） |
| `HahaChainVault` | 新 | NFT ↔ 代币的包装和赎回 | 无 |
| `HahaScore`（暂名） | 新 | ERC-20，18 位小数，只能由 Vault 增发和销毁（由 Vault 的构造函数部署） | 无 |
| `HahaAgent` | 已部署 `0x5EbfAAB62168C4349391ba8c3285320A906dD026` | `infer(bytes)`（selector `0x67e950a8`），`modelHash()` | 无 |
| 权重 SSTORE2 | 已部署 `0x122d18B815008B8743CaFBC769d037B1a240320A` | 20,936 字节 | 无 |
| SP1 v6.1.0 Groth16 Verifier | 已部署（Succinct）`0xb69f2584CBcFf99a58C4e7002E8b89Af54a6f4e2` | `verifyProof(vkey, publicValues, proof)` | **本身无 owner**。我们直连这个合约，**不走** Succinct 由 Ledger 管理的 Gateway `0x9404…EFf2`（那个合约有 `freezeRoute`，等于引入了外部管理员） |
| SPACE ID Agent ID 注册表 | 已部署 `0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F` | `.ai` 身份 | 有 owner/signer（SPACE ID），见 §7.3 风险 |

2026-12-05 已实测确认：
- HahaAgent `modelHash()` = `0xd7751bf5…276550`；
- 权重合约代码长度 20,936，`keccak256` 与 modelHash 一致；
- SP1 Verifier `VERSION()` = `v6.1.0`；
- 注册表 `name()` = `SPACE ID Agent ID`，`symbol()` = `AI`。

### 2.3 定位：“BSC 二层 NFT 链”的准确含义

- **执行**：对局在本地 zkVM 中运行（默认），或在 BSC 上逐步运行（硬核模式）。
- **结算和数据可用性**：所有头部、轨迹、终盘都写在 BSC 上。Haha Chain 自己没有节点，也没有共识。它的状态就是 `HahaChain` 合约的存储。
- **安全性继承自 BSC**：BSC 的终局性就是 Haha Chain 的终局性；BSC 一旦回滚，Haha Chain 跟着回滚（§11.8）。
- **图灵完备**：来自 EVM（以及 zkVM 的 RISC-V）。对外可以这么说，但不要宣称 Haha Chain 自己是一台新的图灵机。
- **去中心化**：指合约无管理员、无许可、人人可验证。对外要讲清楚，`.ai` 门控继承了 SPACE ID/币安的发放政策（§7.3）。

### 2.4 一块的生命周期

```
            ┌──────────── 窗口 k（W 个 BSC 块）────────────┐
tip=k-1 封块 ─▶ openWindow(k)  ─▶ submitShare × n （仅 .ai）  ─▶ 窗口结束
                     │                                            │
     seed_k 早已确定（由 gameHash_{k-1} 推出）                     ▼
     任何人可以提前本地跑完第 k 局、做好证明          finalize(k, publicValues, proof)
                                                       或 finalizeFromRunner(k)
                                                                  │
                                         验证 → 写头部 → 铸 NFT#k 给赢家 → 自动开窗口 k+1
```

- 窗口 k 必须在第 k-1 块封块之后才开，因为 share 的哈希绑定了 `blockHash_{k-1}`，而 `blockHash_{k-1}` 里包含赢家是谁，封块前没人知道，所以没法预挖。
- 第 k 局的种子在第 k-1 块封块时就已经确定，所以证明可以和挖矿同时做。窗口一结束就能 `finalize`。
- `finalize` 只要求同时满足“窗口已结束”和“至少有 1 个有效 share”。证明谁交都行，NFT 一律铸给赢家。

---

## 3. 规范语义（最重要，先读）

### 3.1 一局 = `rules.py` 的逐步执行，没有循环快进

规则以私库 `HahaAgent/SPEC.md` 和 `HahaAgent/rules.py`、`infer_int.py`（main `439d226`）为准，但有**一处必须改**：

> **实测发现（2026-12-05）**：`rules.play()` 默认 `detect_loop=True`。它在 `(蛇身, 食物, 分数)` 重复时直接快进到第 12,600 步，判为通关。但这个键里**没有 `dry_steps` 和 `last_rel`**，这两个量是模型输入的第 151、152 维（v5/v6 新增）。所以同一个 `(蛇身, 食物, 分数)` 再次出现时，模型的输入并不相同，后面的走法也可能不同。
>
> 用 test-v2 标签的 1,000 个种子对比“快进”和“逐步执行”：
> - 990 局结果完全一致；
> - 被快进的 10 局**全部不一致**。例如 seed #230：快进的结果是通关，score 7；逐步执行到第 283 步撞障碍死亡，score 8。seed #84：两种方式都是通关，但终盘哈希不同。
>
> 链上推理（硬核模式）只能逐步执行，zkVM 也逐步执行。所以**规范语义 = 逐步执行，没有任何循环检测或快进**。官网 `js/hahaagent-engine.js` 第 573 行一带也有同样的快进，需要同步改（B 负责，C 协助回归）。`reports/test1000-v6.json` 里那 10 局的数字作废。

逐步执行语义下的 1,000 种子实测（`measurements/literal1000.json`）：

| 指标 | 数值 |
|---|---|
| 平均步数 | **1,100.73** |
| 中位数 | 1,020 |
| P90 / P99 | 1,825 / 2,628 |
| 最大 | 12,600（通关上限，1,000 局中 5 局） |
| 平均分 | 42.133（最高 103） |
| 结局 | 碰自身 657 / 碰障碍 330 / 碰墙 8 / 通关 5 |

### 3.2 冻结常量

```
MAP = 32, CENTER = 16, 初始长度 3, MAX_STEPS = 12600
IN_DIM = 153, 架构 153→96→56→4, PARAMS = 20444, SH = 24
动作：相对 0 直行 / 1 右 / 2 掉头 / 3 左；argmax 平局取最小下标
世界方向 = (heading + relative) & 3；0 上 1 右 2 下 3 左；y 向下
结局：1 碰墙 2 碰障碍 3 碰自身 4 通关(fatal=255)
长度恒等于 3 + score
```

种子派生（障碍、朝向、食物流）、153 维编码（9×9 局部、8×8 全局、食物偏移、洪水填充 cap 64、尾巴可达 cap 128、`dry_steps_q = min(127, dry//2)`、`last_rel`）全部按 `SPEC.md` 和 `rules.py`，一个字节都不改。

### 3.3 整数推理的位精确性

- 隐藏层：`acc = b + Σ W·h`，`h' = acc<=0 ? 0 : min(127, (acc*M + 2^23) >> 24)`；输出层不缩放。
- 实测范围（v6 权重）：
  - 第一层 `M1 = 43056`（16 位），|acc| 上界 246,602（18 位），`acc*M` ≤ 35 位；
  - 第二层 `M2 = 44539`；
  - 输出层 |acc| ≤ 263,820。
  - 所以 zkVM 里用 `i64` 不会溢出。规范要求 guest 用 `i64` 并加 `debug_assert` 上界，**禁止使用浮点**。
- `>>` 只作用在正数上（`acc > 0` 分支里才移位），所以没有负数算术右移的歧义。
- 实测：3 个种子共 45 步，`eth_call HahaAgent.infer` 返回的 4 个 logit 与 `infer_int.py` 逐个相等，0 处不一致。M1 阶段扩大到 1,000 局全量步（§13.6）。

---

## 4. 链结构：头部、哈希、种子

### 4.1 两条哈希链

| 链 | 哈希 | 包含 | 作用 |
|---|---|---|---|
| 对局链 | `gameHash_k` | 高度、种子、模型、程序指纹、整局结果 | 推出下一局种子。**不含矿工**，所以挖矿行为影响不了后面的对局 |
| 区块链 | `blockHash_k` | 上一块 `blockHash`、`gameHash_k`、赢家、赢家 share、工作量、窗口 | NFT 的身份；下一窗口的 PoW 必须绑定它 |

```
DOMAIN_GAME  = keccak256("HAHA_CHAIN_GAME_V1")
DOMAIN_BLOCK = keccak256("HAHA_CHAIN_BLOCK_V1")
DOMAIN_SEED  = keccak256("HAHA_CHAIN_SEED_V1")
DOMAIN_SHARE = keccak256("HAHA_CHAIN_SHARE_V1")

seed_1     = GENESIS_SEED                                    // constructor immutable，见 §16 Q3
seed_k     = keccak256(abi.encode(DOMAIN_SEED, gameHash_{k-1}, k))      (k ≥ 2)

gameHash_k = keccak256(abi.encode(
    DOMAIN_GAME, block.chainid, address(HahaChain), k,
    seed_k, modelHash, PROGRAM_VKEY,
    stateRoot_k, actionsHash_k,
    score, length, steps, outcome, fatal))

blockHash_k = keccak256(abi.encode(
    DOMAIN_BLOCK, block.chainid, address(HahaChain), k,
    prevBlockHash,            // blockHash_{k-1}；创世为 bytes32(0)
    gameHash_k,
    miner, aiId,              // 赢家地址和 keccak256(handle)
    winningShareHash, work_k, // work_k = floor(2^256 / (winningShareHash + 1))，原始哈希，不是有效哈希
    windowStart, windowEnd, shareCount))
```

- 全部使用 `abi.encode`（不用 `encodePacked`），避免拼接歧义。
- `stateRoot` 沿用 `SPEC.md` 的定义（seed、终盘蛇身、食物、分数、步数、结局）。
- `actionsHash = keccak256(actionsPacked)`。`actionsPacked` 每步 2 位，记**世界方向**，大端位序（第 0 步在第 0 字节最高 2 位）。长度 = `ceil(n/4)` 字节，其中 n = steps + (死亡 ? 1 : 0)，死亡那一步的致命动作也记进去。
- `PROGRAM_VKEY` 进入 `gameHash`，所以证明程序换了，就等于开了一条新链。
- `chainid` 加合约地址，防止测试网的证明或哈希拿到主网重放。

### 4.2 头部存储（每块）

```solidity
struct Header {                // D 可以重新打包槽位，但字段和语义不能变
    bytes32 blockHash;
    bytes32 prevBlockHash;
    bytes32 gameHash;
    bytes32 seed;
    bytes32 stateRoot;
    bytes32 actionsHash;
    bytes32 winningShareHash;
    address miner;  uint64 windowStart; uint32 shareCount;   // 一个槽
    bytes32 aiId;
    uint16 score; uint16 length; uint32 steps; uint8 outcome; uint8 fatal;
    uint16 finalFood; uint64 windowEnd; uint64 sealedAt; uint8 mode;  // mode: 1=zk 2=runner
    address bodyPointer;       // SSTORE2：终盘蛇身 2*length 字节，给 Renderer 链上画图
}
```

- 终盘蛇身存进 SSTORE2：平均长度 45，即 90 字节。成本估计 4–6 万 gas，D 实测。
- 完整动作序列不进存储，只放进 `GameProven` 事件。存储里只留 `actionsHash`。

### 4.3 种子的含义（要对外讲清楚）

默认方案（§8 A 案）下，种子只依赖上一局的 `gameHash`。也就是说，**从创世起，整条对局序列就已经确定了**，任何人都能提前算出未来每一局。

- 这样做的好处是：谁都改不了下一局，矿工、证明者、BSC 验证者都不行。
- 代价是：未来对局可以被预知，矿工可能只在高分局投入算力。这不影响公平，因为在同一局里，赢面始终和算力成正比。
- “随机性用 PoW 来做”的代价见 §8：PoW 的输出一旦进入种子，赢家就能挑选种子。

---

## 5. 零知识证明

### 5.1 技术栈选型

| 候选 | 结论 | 理由 |
|---|---|---|
| **SP1 v6.1.0（Hypercube）zkVM + Groth16 包装** | **选用** | 直接用 Rust 写 guest，移植 `rules.py` 和 `infer_int.py` 即可。分支很多的游戏逻辑（BFS 洪水填充、可变局长、keccak 食物流）在 zkVM 里很自然，keccak 有预编译。BSC 上已有 v6.1.0 Groth16 verifier `0xb69f…f4e2`，且无 owner |
| RISC Zero + Groth16 | 备选 | 能力相当。BSC 上也有 verifier，但官方推荐的 Router 由 RISC Zero 管理（会下架版本）。直连 base verifier 也行 |
| gnark / circom 手写电路 | 不选 | 12,600 步 × (2 万次乘加 + 4 次 BFS + 1,000+ 次单元格判断) 的可变长电路，手写规模巨大，最容易出现“电路和合约语义不一致” |
| ezkl | 不选 | 面向 ONNX 模型推理，不覆盖游戏规则，也不保证和我们的整数配方位精确一致 |

### 5.2 Guest 程序规范（B 写，D 审）

输入（私有）：`height`、`prevGameHash`（创世时为 0，直接用 `GENESIS_SEED`）、`GENESIS_SEED`。

权重：`include_bytes!("weights-int8.bin")`（20,936 字节）编译进 guest。guest 启动时计算 `keccak256(weights)` 作为 `modelHash` 提交，同时由 `PROGRAM_VKEY` 间接锁定。

过程：
1. `seed = height==1 ? GENESIS_SEED : keccak256(abi.encode(DOMAIN_SEED, prevGameHash, height))`。
2. `new_game(seed)`，然后逐步执行（§3.1），每步：`encode` → 整数推理 → argmax → 还原世界方向 → `apply`。
3. 输出 `PublicValues`（`abi.encode`，Solidity 端可以直接 `abi.decode`）：

```solidity
struct PublicValues {
    uint32  version;          // = 1
    uint256 chainId;          // 绑定链
    address chain;            // 绑定 HahaChain 地址
    uint64  height;
    bytes32 prevGameHash;     // 绑定上一块（L 的要求）
    bytes32 seed;
    bytes32 modelHash;        // 必须等于 HahaAgent.modelHash()
    uint32  maxSteps;         // = 12600
    uint16  score; uint16 length; uint32 steps; uint8 outcome; uint8 fatal; uint16 finalFood;
    bytes   finalBodyPacked;  // 2*length 字节
    bytes   actionsPacked;    // ceil(n/4) 字节
    bytes32 stateRoot;
    bytes32 actionsHash;
    bytes32 gameHash;         // guest 算一遍，合约再独立算一遍，两者比对
}
```

`chainId` 和 `chain` 是 guest 的私有输入，原样提交。合约检查它们等于 `block.chainid` 和 `address(this)`。

### 5.3 合约侧校验（`finalize` 内，顺序固定）

1. 窗口 k 已结束，`shareCount_k ≥ 1`，k 还没封块。
2. `abi.decode(publicValues)`，逐项检查：
   - `version == 1`、`chainId`、`chain`、`height == k`；
   - `prevGameHash == gameHashOf(k-1)`，创世为 0；`seed == seedOf(k)`；
   - `modelHash == HAHA_AGENT.modelHash()`；`maxSteps == 12600`；
   - `length == 3 + score`、`finalBodyPacked.length == 2*length`；
   - `actionsPacked.length == ceil((steps + (outcome!=4 ? 1 : 0)) / 4)`；
   - `outcome ∈ {1,2,3,4}`，并且 `outcome==4 ⇔ steps==12600 ∧ fatal==255`；
   - `keccak256(actionsPacked) == actionsHash`；
   - 合约**自己**按 §4.1 算出的 `gameHash` 等于 `pv.gameHash`。
3. `SP1_VERIFIER.verifyProof(PROGRAM_VKEY, publicValues, proof)`，不通过就 revert。
4. 写头部，写 SSTORE2 蛇身，`_mint(winner, k)`，发事件，开窗口 k+1（§6.3）。

第 1、2 步放在验证前面，便宜的检查先失败。所有检查必须是 revert，不能静默跳过。

### 5.4 证明成本（估计，M1 实测替换）

| 项 | 数 | 性质 |
|---|---|---|
| 每步 RISC-V 指令周期 | 约 15 万–30 万 | **估计**：2.03 万次乘加 + 约 1,100 次单元格判断 + 4 次有上限的 BFS |
| 平均一局（1,101 步） | 约 1.7 亿–3.3 亿周期 | 估计 |
| 通关局（12,600 步） | 约 19 亿–38 亿周期 | 估计 |
| 单张消费级 GPU 证明时间 | 平均局几十秒到几分钟，另加 Groth16 包装 | **估计**，必须实测；CPU 证明慢 1–2 个数量级 |
| 链上验证 | 约 22 万–28 万 gas | 公开基准：SP1 Groth16 约 22 万（Automata 实测 220,333），理论下限约 20.8 万 + 每个公开输入 7,160。我们的 publicValues 会先哈希成一个输入 |

### 5.5 可信设置

- Groth16 包装需要一次**电路相关的可信设置**。SP1 的 Groth16 参数由 Succinct 生成并公开，安全性取决于“仪式中至少有一位参与者诚实”。这是本方案唯一的“信任外部”的地方，必须对 L 和用户如实说明。
- 替代方案：SP1 PLONK verifier `0xc3c6dDDAc8829b233Dc6536Ec024775a57b0AF2A`（同样是 v6.1.0，已部署在 BSC）。它用通用 SRS，不需要电路专属仪式。gas 更高，估计 30 万上下，D 实测。见 §16 Q5。
- 没有管理员，就意味着一旦发现 SP1 v6.1.0 有健全性漏洞，**我们无法暂停**。应对办法（社会共识，不是 admin）：部署 v2 合约，以 v1 最后一块的 `blockHash` 作为 v2 创世的 `prevBlockHash`，网站切换展示。L 需要接受这一点（§16 Q6）。

---

## 6. 合约接口

> 名字按 `phase1-spec.md` §6.1 规范：合约名 PascalCase，函数和变量 lowerCamel。

### 6.1 `HahaChain`（ERC-721，name/symbol 见 §16 Q9）

**immutable**：`HAHA_AGENT`、`MODEL_HASH`（构造时从 HahaAgent 读出并校验等于 `0xd7751b…`）、`SP1_VERIFIER`、`PROGRAM_VKEY`、`AI_REGISTRY`、`RENDERER`、`RUNNER`（可为 0）、`GENESIS_SEED`、`WINDOW_BLOCKS`、`TARGET_SHARES`、`INITIAL_TARGET`、`MIN_TARGET`、`MAX_TARGET`、`PENALTY_N`、`DEPLOY_CHAINID`。

**写函数**

```solidity
function submitShare(uint256 nonce) external;
// 检查：.ai（§7）；当前窗口开着（block.number < windowEnd）；
//       h = shareHash(height, prevBlockHash, msg.sender, nonce) < shareTarget；
//       hEff = h * (1 + recentWins(aiId))，必须严格小于当前 bestEff（防垃圾）。
// 结果：更新 best（miner, aiId, h, hEff）、shareCount++、该 aiId 本窗口 share 数++。

function finalize(uint256 height, bytes calldata publicValues, bytes calldata proof) external;
function finalizeFromRunner(uint256 height) external;   // 硬核模式：读取 Runner 已跑完的结果

// 不存在：setX / pause / upgrade / withdraw / ownerMint / submitResult(score...) 之类的函数
```

**视图（给索引器和页面）**

```solidity
function tip() external view returns (uint256);                 // 已封块的最高高度，0 = 还没有
function headerOf(uint256 h) external view returns (Header memory);
function blockHashOf(uint256 h) external view returns (bytes32);
function gameHashOf(uint256 h) external view returns (bytes32);
function seedOf(uint256 h) external view returns (bytes32);     // h ≤ tip+1 时可读
function currentWindow() external view returns (
    uint256 height, bytes32 prevBlockHash, bytes32 seed,
    uint64 start, uint64 end, uint256 shareTarget, uint32 shareCount,
    address bestMiner, bytes32 bestAiId, bytes32 bestHash, uint256 bestEff);
function shareHash(uint256 height, bytes32 prev, address miner, uint256 nonce) external pure returns (bytes32);
function recentWins(bytes32 aiId) external view returns (uint8);
function isEligibleMiner(address a) external view returns (bool ok, bytes32 aiId, string memory handle);
function bodyOf(uint256 h) external view returns (bytes memory);
function tokenURI(uint256 h) external view returns (string memory);  // 转给 RENDERER
```

**事件（索引器的唯一数据源，字段只增不改）**

```solidity
event WindowOpened(uint256 indexed height, bytes32 prevBlockHash, bytes32 seed,
                   uint256 shareTarget, uint64 start, uint64 end);
event ShareSubmitted(uint256 indexed height, address indexed miner, bytes32 indexed aiId,
                     uint256 nonce, bytes32 shareHash, uint256 effHash, uint32 shareIndex);
event WindowExtended(uint256 indexed height, uint64 newEnd, uint256 newTarget); // 窗口内 0 share
event GameProven(uint256 indexed height, bytes32 indexed gameHash, uint8 mode, address indexed prover,
                 bytes32 seed, bytes32 stateRoot, bytes32 actionsHash,
                 uint16 score, uint16 length, uint32 steps, uint8 outcome, uint8 fatal, uint16 finalFood,
                 bytes finalBodyPacked, bytes actionsPacked);
event BlockSealed(uint256 indexed height, bytes32 indexed blockHash, bytes32 prevBlockHash,
                  address indexed miner, bytes32 aiId, bytes32 winningShareHash,
                  uint256 work, uint32 shareCount, uint16 score);
event TargetRetargeted(uint256 indexed nextHeight, uint256 oldTarget, uint256 newTarget, uint32 observedShares);
// 外加 ERC-721 标准事件 Transfer
```

**自定义错误**（全部 revert，不用字符串）：
`NotAiHolder(address)`、`WindowClosed()`、`WindowNotEnded()`、`AboveTarget()`、`NotBetter()`、`NoShares()`、`AlreadySealed(uint256)`、`WrongHeight()`、`BadVersion()`、`BadChain()`、`BadPrevGame()`、`BadSeed()`、`BadModel()`、`BadMaxSteps()`、`BadLength()`、`BadBody()`、`BadActions()`、`BadOutcome()`、`BadGameHash()`、`RunnerNotDone()`、`RunnerDisabled()`、`TransferToVaultOnlyViaWrap()`。

### 6.2 `HahaChainRunner`（硬核模式，可选）

- `start(uint256 height)`：仅当 `height == tip+1` 时可调用，并且这一高度还没有进行中的运行。从 `seedOf(height)` 初始化，状态写进存储（打包蛇身、食物、food_k、dry_steps、last_rel、steps、score），障碍物用 1,024 位位图存 4 个槽。
- `step()`：任何人都能调。**一笔交易只能走一步**（§12.1，受 EIP-7825 单笔 16,777,216 gas 上限约束）。流程：`encode` → `HAHA_AGENT.infer(bytes153)` → argmax → `apply`，同时累计 `actionsPacked`（存储）和 `actionsHash`。
- 死亡或者 `steps == 12600` 时置 `done`。`HahaChain.finalizeFromRunner` 读取结果，走与 §5.3 第 2 步相同的检查（除证明外），并计算相同的 `gameHash`。
- **等价性要求**：同一高度，Runner 和 zk 两条路径算出的 `gameHash` 必须逐字节相等，作为 CI 必测项（§13.6）。
- 事件：`RunStarted(height)`、`RunStepped(height, step, action, logits[4])`、`RunDone(height, gameHash)`。
- Runner 和证明可以并行竞争，以先成功 finalize 的为准。结果相同，所以谁先都不影响内容。

### 6.3 窗口与开窗

- 封块 k 时，在同一笔交易里打开窗口 k+1：`start = block.number`，`end = start + WINDOW_BLOCKS`，计算新 target（§6.4），并发出 `WindowOpened`。
- 创世：构造函数直接打开窗口 1，`prevBlockHash = 0`，`seed = GENESIS_SEED`。
- 窗口到期仍是 0 个 share：不封块，窗口自动顺延。这是懒计算，不需要谁来触发：`effectiveEnd` 和 `effectiveTarget` 按 `floor((block.number - end) / WINDOW_BLOCKS)` 次数，把窗口延后、把 target 放大 2 倍（上限 `MAX_TARGET`）。第一次有人提交成功时，把这些值写进存储并发出 `WindowExtended`。

### 6.4 难度（准入 target）调节

- share 只有在 `h < shareTarget` 时才会被接受。target 的作用是控制每个窗口的上链 share 数量，从而控制 gas 和页面密度。**出块间隔由窗口长度决定**，本来就是稳定的。
- 合约只接受“更好”的 share（`NotBetter` 会 revert），所以上链 share 数不能直接拿来估算全网算力。估算用最优哈希：`estWork_k = 2^256 / (bestRawHash_k + 1)`，它是全网窗口内总哈希次数的无偏量级估计。
- 新 target：`T_{k+1} = clamp(TARGET_SHARES × 2^256 / estWork_k, T_k / 4, T_k × 4)`，再夹到 `[MIN_TARGET, MAX_TARGET]` 之间。含义是：下一窗口里，只有“好到前 `TARGET_SHARES` 名左右”的哈希才值得上链。初值 `TARGET_SHARES = 64`，见 §16 Q7。
- 用 `mulDiv` 防溢出。边界测试见 §13。

---

## 7. `.ai` 门控

### 7.1 查到的事实（2026-12-05 实测和查证）

- “币安 Agent ID（`.ai`）”就是 **SPACE ID Agent ID**：由 SPACE ID 与币安合作发行，是给币安 Agentic Wallet 用的人类可读名字。合约是 ERC-721，`name()` = “SPACE ID Agent ID”，`symbol()` = “AI”。
- 注册表：BSC 主网 `0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F`，部署于 BSC 区块 127,950,748（SPACE ID 文档）。
- **不是代理合约**：EIP-1967 的 implementation 和 admin 槽都是 0（实测）。
- `tokenId = uint256(keccak256(handle))`，handle 为小写 `a-z0-9`，不带 `.ai` 后缀。接口：`handleOf(address)`、`ownerOfHandle(string)`、`ownerOf(uint256)`、`balanceOf(address)`。实测：`ownerOfHandle("binance")` = `0x5E3f…75eA`，`handleOf` 反查得到 “binance”，`ownerOf(keccak("binance"))` 结果一致。
- **灵魂绑定**：模拟 owner 调用 `transferFrom` 会 revert（错误码 `0xa4420a95`，实测）。按 SPACE ID 文档，每个地址只能有一个 handle，注册后永久有效。
- 发放方式：由 SPACE ID 的 signer 通过 `register(handle, deadline, sig)` 铸造。第三方资料称，只发给通过币安 KYC 的 Agentic Wallet，每个账户一个。**这一条没有链上证据，只能当作对方的说法**。
- 合约有 `owner()` 和 `signer()`，实测都是 `0x457c1fd14750c6c30886a2f2b57f1ef44b095882`。owner 有哪些权限（能否撤销、能否换 signer）还没有审源码，见 §7.3。
- 我们私库**已经在用**这套校验：`src/interfaces/IBinanceAiRegistry.sol` 和 `src/libraries/HahaAiIdentity.sol`。Haha Dog、HahaPoints、Season1、HahaAgentIdentity 都在用，`haha-dog/DEPLOY.md` 里的注册表地址也是同一个。

### 7.2 校验规则（直接复用 `HahaAiIdentity.aiIdentityOf`）

```
ok ⇔ handleOf(msg.sender) 非空
   ∧ ownerOfHandle(handle) == msg.sender
   ∧ ownerOf(uint256(keccak256(handle))) == msg.sender
aiId = keccak256(bytes(handle))
```

- 只认 `msg.sender`，不认 `tx.origin`，也不接受链下签名代挖。
- 合约钱包或 7702 委托的 EOA：只要它本身持有 `.ai` 就放行。是否进一步只允许 EOA（像 flap 那样）见 §16 Q2。
- 校验在 `submitShare` 时做。`finalize` 时不再复查：灵魂绑定加永久有效，复查没有必要，也避免赢家事后被别人卡住。
- 防垄断计数（`recentWins`）和每窗口计数一律按 `aiId` 记，不按地址记。

### 7.3 风险（要对 L 明说）

- 门控继承 SPACE ID/币安的发放政策：谁能拿到 `.ai`，不由我们决定。我们的合约无管理员，但门控本身是有“发证机关”的。
- 注册表 owner 如果有撤销或改写能力，可能让某个矿工突然失去资格。我们的校验是实时查询，不会因此产生假块，最坏情况是某人挖不了。D 需要在 BscScan/Sourcify 上审读注册表源码，把 owner 的全部权限列进测试报告。
- 注册表如果被弃用或者迁移，`AI_REGISTRY` 是 immutable 的，届时只能走 v2 链（§5.5 的迁移方式）。

---

## 8. PoW、抽签、防垄断

### 8.1 share 哈希

```
h = uint256(keccak256(abi.encode(DOMAIN_SHARE, block.chainid, address(HahaChain),
                                 height, prevBlockHash, msg.sender, nonce)))
```

- 绑定 `msg.sender`：别人复制你的 nonce 没有用，所以在 mempool 里抢跑 share 是无效的。
- 绑定 `prevBlockHash`（含上一块赢家）：上一块封块之前，谁都没法预挖。
- 哈希函数用纯 keccak，便宜，可以链上验证。它对 GPU/ASIC 友好，这一点要承认。内存困难型哈希在链上验证不起，所以不采用。

### 8.2 抽签方式：窗口内最小有效哈希获胜

- `hEff = h × (1 + recentWins(aiId))`，用 512 位乘法或 `mulDiv`，结果饱和到 2^256-1。窗口结束时 `hEff` 最小者获胜。
- 不计惩罚时，“全网所有哈希里的最小值落在谁手里”的概率恰好等于他的算力占比。这就是 L 要的按算力比例抽签，不是先到先得。窗口结束前提交都算数，网络延迟和抢跑没有优势（只要在 `end` 之前上链）。
- 每个窗口只存 1 个当前最优，存储是 O(1)。比当前最优差的 share 会 revert，所以垃圾交易要自己付 gas，进不了状态。

### 8.3 调节机制

- `recentWins(aiId)` 是过去 `PENALTY_N` 块（初值 32）里这个 aiId 赢的次数，用环形缓冲存储。赢过 w 次的人，有效哈希要乘以 (1+w)，相当于他需要 (1+w) 倍的算力，才能维持原来的胜率。
- 稳态效果（推算，D 用模拟测试验证）：算力占比 p 的大户，长期胜率明显低于 p，并且收敛到一个平衡点；小矿工的胜率相应提高。具体曲线由 M2 的仿真测试给出，进测试报告。
- 可选的硬上限：同一 aiId 在过去 N 块内最多赢 K 块，超过就不能当选。默认不开，见 §16 Q8。

### 8.4 诚实声明

- 在无许可系统里，“绝对不垄断”做不到。一个人只要拿到多个 `.ai` 身份，就能把算力拆开，绕过按身份计算的惩罚。`.ai` 的 KYC 发放（如属实）大幅提高了女巫攻击的成本，但不是数学保证。
- 我们能保证的是：没有赢家通吃，收益与算力大致成正比，并且对连续赢家有递增的阻力。

### 8.5 为什么不用 PoW 结果做种子（回应 L 的“随机性靠 PoW”）

| 方案 | 种子 | 可刷性 | 可预知性 | 建议 |
|---|---|---|---|---|
| **A（默认）** | `keccak(DOMAIN_SEED, gameHash_{k-1}, k)` | **不可刷**：与矿工、nonce 全部无关 | 从创世起整条序列都可以提前算出 | 推荐 |
| B | A 再混入窗口结束那个 BSC 块的 `blockhash` | BSC 验证者（目前 45 个已知实体）可以通过“出不出这个块”获得 1 位左右的影响 | 不可预知 | 备选 |
| C | 混入赢家 share 哈希 | **可刷**：手里有多个达标 share 的人可以挑一个交，等于用算力换好局，正是 L 要杜绝的情况 | 不可预知 | 否决 |
| D | A 加 VDF（在 zk guest 里证明一条很长的迭代哈希） | 不可刷 | 短时间不可预知 | 理论最好，但证明成本高很多，放到二期 |

PoW 在本设计中的作用是**决定这一块归谁**，不是决定下一局长什么样。这正是种子和 nonce 解耦的意义。

### 8.6 是否所有局都出块（L t181u，B 建议，待 L 确认）

- **建议：不过滤**。按顺序，每一个种子都出块，0 分局也出块。只要允许“挑局”，就等于重新打开了刷局的口子，而且挑局会让链停在那里。
- 0 分局照常铸造，照常可以包装（L 已定，§10.4）。

---

## 9. NFT 元数据与渲染

- tokenId = 高度（从 1 开始）。
- `tokenURI` 返回 `data:application/json;base64,...`，图片是链上 SVG：
  - 障碍物：Renderer 在 view 中用 `seed` 按 `rules.new_game` 重新推出来（keccak 循环，50–100 个，eth_call 里可行）；
  - 终盘蛇身从 `bodyPointer`（SSTORE2）读出，食物从 `finalFood` 读出。
- 画风沿用 `SPEC.md` 的“渲染”一节：金色狗、墨色底、`BLOCK #00001`、`PREV ──▶ BLOCK ──▶ NEXT`，页脚列出 `HEIGHT / PREV HASH / BLOCK HASH / GAME HASH / STATE ROOT / MODEL HASH / MINER(.ai handle) / WORK`，以及分数、长度、步数、`steps // 4` 秒、结局。
- JSON attributes：`Height`、`Score`、`Length`、`Steps`、`Outcome`、`Miner`（handle）、`Work (log2)`、`Proof Mode`（zk/onchain）、`Wrapped`（金库内为 true）。
- Renderer 中推出障碍物的逻辑必须与 Python、Rust、JS 三处一致（§13.6）。
- 完整回放：页面用 `GameProven.actionsPacked` 加种子在前端重放动画，并可以对任意一步调用 HahaAgent 做 `eth_call` 核对（现有“用链上合约核对这一步”按钮可以直接复用）。

---

## 10. NFT ↔ 代币包装模块（L t180u–t182u）

### 10.1 合约

- `HahaChainVault`：无管理员。构造函数里部署 `HahaScore`（ERC-20，18 位小数），把自己记为 immutable 的唯一 minter/burner。
- `HahaScore`：标准 ERC-20（OpenZeppelin 5），**不带公开 burn**，不收转账手续费，没有黑名单，没有钩子，不可暂停。可选 EIP-2612 permit（§16 Q10）。`mint` 和 `burnFrom` 只有 `VAULT` 能调用。
- 分数来源只有一个：`HahaChain.headerOf(id).score`。这个值由证明保证，Vault 不接受任何外部传入的分数。

### 10.2 接口

```solidity
uint256 constant MAX_BATCH = 50;   // 估计值，D 按 gas 实测定稿：单笔必须 < 16,777,216，留 30% 余量

function wrap(uint256 id) external;                        // 等价于 wrapBatch([id])
function wrapBatch(uint256[] calldata ids) external;
function redeem(uint256 id, address to) external;          // 等价于 redeemBatch([id], to)
function redeemBatch(uint256[] calldata ids, address to) external;

function isVaulted(uint256 id) external view returns (bool);
function vaultedCount() external view returns (uint256);
function vaultedScoreSum() external view returns (uint256);       // Σ score
function vaultedIds(uint256 offset, uint256 limit) external view returns (uint256[] memory); // 页面分页
function quote(uint256[] calldata ids) external view returns (uint256 amount); // Σ score × 1e18

event Wrapped(address indexed owner, uint256 indexed id, uint16 score, uint256 amount);
event Redeemed(address indexed redeemer, address indexed to, uint256 indexed id, uint16 score, uint256 amount);
event BatchWrapped(address indexed owner, uint256 count, uint256 amount);
event BatchRedeemed(address indexed redeemer, address indexed to, uint256 count, uint256 amount);

error EmptyBatch(); error BatchTooLarge(); error DuplicateId(uint256 id);
error NotOwnerOrApproved(uint256 id); error NotVaulted(uint256 id); error ZeroTo();
```

**`wrapBatch` 语义**：
1. 长度检查：`1 ≤ len ≤ MAX_BATCH`。
2. 重复检查：要求 ids **严格递增**，否则 `DuplicateId`。这样 O(n) 就能完成，不需要 mapping。
3. 每个 id：要求 `ownerOf(id) == msg.sender`，或者 msg.sender 是被授权的操作者，否则 revert。从持有人那里 `transferFrom` 到 Vault。**先改状态再拉 NFT**：同一个 id 先 `vaulted[id] = true`、加进可枚举集合、`scoreSum += score`，再从外部拉入。代币一律铸给 NFT 原持有人。
4. 一次性 `mint(owner, Σscore × 1e18)`。如果 ids 属于不同持有人（操作者代包），按持有人分别铸，或者直接要求所有 id 属于同一持有人。**默认要求同一持有人**，简单安全。

**`redeemBatch` 语义**：
1. 长度和严格递增检查同上；`to != 0`。
2. 每个 id 必须已在金库中，否则 `NotVaulted(id)`。整批原子执行，任何一个失败整批回滚。
3. **先销毁再动状态，最后转出**：`burnFrom(msg.sender, Σscore × 1e18)`（余额不够就 revert）→ 每个 id 置 `vaulted=false`、移出集合、`scoreSum -= score` → 最后用 `transferFrom`（**不用** `safeTransferFrom`）把 NFT 转给 `to`，从根上不触发接收方回调。
4. 整个模块加 `nonReentrant`（OpenZeppelin `ReentrancyGuardTransient`，BSC 已支持 EIP-1153）。

### 10.3 防止 NFT 绕过 Vault 进入金库

`HahaChain` 的 ERC-721 `_update` 里规定：`to == VAULT && msg.sender != VAULT` 时 revert `TransferToVaultOnlyViaWrap`。这样，任何人都不可能把 NFT 直接转进金库而不拿代币，金库里也就不会出现“账外 NFT”。Vault 的地址需要在 HahaChain 构造时就知道：用 CREATE2 预先算出地址，或者 HahaChain 构造函数里直接部署 Vault。D 选一种方案，写进部署脚本。

### 10.4 不变式（D 必须做成 invariant 和 fuzz 测试，任何一条失败都不能部署）

- **I1（偿付）**：`HahaScore.totalSupply() == vault.vaultedScoreSum() × 1e18`，任何交易执行后都成立。
- **I2**：`vaultedScoreSum == Σ_{id 在金库} headerOf(id).score`。
- **I3**：`HahaChain.balanceOf(VAULT) == vaultedCount`，并且对每个 id 都有 `ownerOf(id) == VAULT ⇔ isVaulted(id)`。
- **I4**：代币只能在 `wrapBatch` 内增发，只能在 `redeemBatch` 内销毁，没有其他路径会改变 totalSupply。
- **I5**：任何一次 redeem 都不能让 NFT 离开金库而不销毁对应数量的代币；包装也不能让 NFT 进入金库而不增发对应数量的代币。
- **I6**：总量守恒：`Σ 所有地址余额 == totalSupply`（OZ 已保证，仍要测）。

**偿付性说明（回应 L 的担心）**：
- 总体上，代币永远是足额兑付的，由 I1 保证，并且没有任何管理员能改。
- 真正的“兑不出来”只有两种情况：
  - **组合问题**：比如手里有 30 枚代币，而金库里只有两枚 15 分的 NFT，用 `redeemBatch([a, b])` 一笔就能换走两枚。但如果手里是 29.5 枚，换不出任何一个“分数刚好凑得上”的组合，剩下的零头只能留着交易。这是组合问题，不是精度问题，也不会造成亏空。
  - **丢失**：代币转进黑洞地址，对应的 NFT 就永远锁在金库里（实际是超额抵押）。totalSupply 不变，I1 依然成立。
- 只有 bug 才可能真正破坏偿付性，比如重入、NFT 没有销毁代币就离开金库、分数读错。所以上面 I1–I6 是强制测试项。

### 10.5 经济影响（写进文档，给 L 看）

- **定价锚**：在金库里，一枚 NFT 的价值严格等于“分数 × 代币价格”，稀有度溢价只存在于金库外的市场。
  - 如果外面 NFT 的价格 < 分数 × 代币价格，就会有人买入 NFT 包装套利；
  - 反过来，如果某枚 NFT 有外观或稀有度溢价（比如 #1 创世块、通关局），一进金库就会被立刻赎走。
- **0 分局**（L 已定可以包装）：包装得到 0 枚代币，之后任何人都能花 0 枚代币把它赎走，只付 gas。页面和接口必须醒目提示：包装 0 分局等于把它送给第一个来拿的人。
- **抢赎**：赎回是先到先得。别人在 mempool 里看到你要赎某个稀有块，可以抢先赎走；你的交易只会 `NotVaulted` 回滚，损失 gas，不会多扣代币。这是公平的先到先得，默认不加 commit-reveal（§16 Q11）。
- **出块奖励的实际价值**：赢家拿到 NFT#k，等于拿到“可以随时换成 score_k 枚代币的权利”。由于对局可以提前算出（§4.3），矿工会在高分局集中算力。这是预期中的行为。

---

## 11. 安全与攻击分析

| # | 攻击 | 结果 / 防御 |
|---|---|---|
| 11.1 | 伪造结果（假分数、假轨迹、假身体） | 没有结果参数入口。publicValues 逐项与链上状态比对，再加 SP1 验证；硬核模式由链上直接执行。伪造需要攻破 SP1 的健全性（§5.5） |
| 11.2 | 换模型、改权重 | `modelHash` 比对加上 `PROGRAM_VKEY` 内嵌权重。构造时还会校验 HahaAgent 的 modelHash 必须是 `0xd7751b…` |
| 11.3 | 种子刷局（grinding） | 种子不依赖矿工、nonce 或 BSC 区块（A 案），没有可挑的东西 |
| 11.4 | 预挖 | share 绑定 `prevBlockHash`，而它包含上一块赢家，封块前不可知 |
| 11.5 | 抢跑 share | 哈希里绑定了 `msg.sender`，复制无效 |
| 11.6 | 抢跑证明 / finalize | 证明与提交者无关，NFT 一律给赢家。谁先提交结果都一样，没有 MEV。提交者自己付 gas，也没有奖励 |
| 11.7 | MEV 与 BSC 出块方审查 | 出块方或构建者可以在窗口末尾审查或者重排 share，影响谁当选。缓解：窗口按 BSC 块号算，窗口够长（§16 Q4），矿工可以早提交。无法根除，要如实说明 |
| 11.8 | BSC 重组 | BSC 有快速终局（约 2 块）。终局之前，Haha 块的内容可能因为重排而改变赢家，但不会出现假块。索引器在 BSC 终局前把块标成“未确认” |
| 11.9 | 女巫攻击（多个 `.ai`） | 见 §8.4。按 aiId 惩罚，加上 `.ai` 发放门槛，但不承诺绝对防住 |
| 11.10 | DoS：share 垃圾交易 | 有准入 target，非更优 share 直接 revert，存储 O(1) |
| 11.11 | DoS：大块 calldata | 动作序列 ≤ 3,150 字节，蛇身 ≤ 2×974 字节，总量有上限 |
| 11.12 | 活性：没人交证明 | 任何人都能证明（种子公开、过程确定）；B 运行公开的证明服务作为兜底（不被信任，只提供便利）；最后还有硬核 Runner，不依赖 SP1 |
| 11.13 | 活性：没人挖 | 窗口自动顺延，target 自动加倍（§6.3） |
| 11.14 | 证明重放到别的高度或别的链 | publicValues 里有 `chainId`、`chain`、`height`、`prevGameHash`；同一高度封块后会报 `AlreadySealed` |
| 11.15 | Vault 重入 | 先销毁再改状态，用非 safe 的 `transferFrom` 转出，并且加 `nonReentrant`。用恶意接收合约做测试 |
| 11.16 | ERC-721 回调 | Vault 不实现“靠 onERC721Received 自动包装”，HahaChain 禁止直接转入金库（§10.3）；`_safeMint` 铸给赢家时，如果赢家是合约，会触发回调，所以 `finalize` 要先写完全部状态再 mint，并加 `nonReentrant` |
| 11.17 | 整数溢出 | Solidity 0.8 默认检查，`hEff` 用 mulDiv 并饱和；guest 用 i64 加断言（§3.3） |
| 11.18 | zkVM 或电路漏洞 | 版本锁定 v6.1.0，guest 和输入格式开源，三端等价测试。不能暂停，只能迁移（§5.5） |
| 11.19 | 规则实现分叉（Python / JS / Rust / Solidity） | §3.1 的快进问题就是实例。规范以“逐步执行”为准，四端用全量轨迹哈希做比对（§13.6） |

---

## 12. Gas 与成本（BSC gas price 0.05 gwei，实测 `eth_gasPrice` = 50,000,000 wei；BNB 约 $474，按 2026-12-04 收盘价）

### 12.1 硬核模式（全链上）

- `HahaAgent.infer` 单次 `eth_estimateGas`：**12,092,732–12,095,321 gas**（实测，9 个样本，含 21,000 基础费和 calldata）。
- BSC 自 2026-04-28 Mendel 升级（BEP-652 / EIP-7825）起，**单笔交易 gas 上限为 16,777,216**。一次推理加上编码、BFS 和存储读写之后（估计再加 0.5 百万–1.5 百万，D 实测），**一笔交易只能走一步**。
- 单步成本：实测下限 12.09M gas，即 0.000605 BNB；估计 13M gas，即 0.00065 BNB（约 $0.29–0.31）。

| 一局 | 步数（实测分布） | BNB（12.09M–13M gas/步） | 约合美元 |
|---|---|---|---|
| 中位数 | 1,020 | 0.617–0.663 | $292–314 |
| 平均 | 1,100.73 | 0.665–0.716 | $315–339 |
| P99 | 2,628 | 1.59–1.71 | $753–810 |
| 通关上限 | 12,600 | 7.62–8.19 | $3,610–3,880 |

另外，每一步之间有先后依赖，所以一局至少要 1,020 个以上连续 BSC 块（每块 0.45 秒，至少约 8 分钟）。实际还要看交易能否连续上块。

### 12.2 证明模式（默认）

| 交易 | gas（估计，D 实测） | BNB @0.05 gwei | 美元 |
|---|---|---|---|
| `submitShare` | 4 万–8 万（3 次注册表外部调用 + keccak + 2–3 个 SSTORE） | 0.000002–0.000004 | 约 $0.001–0.002 |
| `finalize`（Groth16 验证 22 万–28 万 + 头部约 8 个槽 + SSTORE2 蛇身 + mint + 事件和 calldata） | 45 万–65 万 | 0.0000225–0.0000325 | 约 $0.011–0.015 |
| `wrapBatch` / `redeemBatch`（每个 id） | 每个 id 估计 6 万–9 万 | 每个 id 约 0.000003–0.0000045 | 每个 id 约 $0.002 |

- 链上成本比：平均一局硬核约 0.67–0.72 BNB，证明模式约 0.00003 BNB，相差 **2 万倍以上**。
- 链下证明成本：GPU 电费或云 GPU 时间，按 §5.4 估计，M1 实测后补充。

---

## 13. D 的测试计划（全部必须通过，CI 跑全套）

### 13.1 单元测试（Foundry）
- 构造：HahaAgent 的 modelHash 不等于 `0xd7751b…` 时 revert；各 immutable 读回正确；窗口 1 已经打开。
- `submitShare`：
  - 非 `.ai` 地址 revert；三种注册表不一致（handleOf 有值但 ownerOfHandle 不同、ownerOf 不同、注册表 revert）都要 revert；
  - share 在 target 以上 revert；share 不比当前最优好 revert；
  - 窗口结束后提交 revert；带惩罚的 `hEff` 计算正确，饱和也正确。
- `finalize`：§5.3 的每一项检查都要有一个负面用例，单独篡改 publicValues 的每个字段，必须对应到准确的错误；还有错误 vkey、错误证明字节、用别的高度的证明、已封块、窗口未结束、0 share。
- 窗口顺延和 target 加倍的懒计算（跨 1、2、10 个窗口）。
- 重新调整 target 的上下限和 clamp。
- `recentWins` 环形缓冲在第 N 块边界的行为。
- ERC-721：tokenId = 高度；禁止直接转入 Vault；`tokenURI` 能正确输出。
- Vault/Token：§10.2 的每条语义，包括 `EmptyBatch`、`BatchTooLarge`、`DuplicateId`（非递增）、`NotVaulted`、`ZeroTo`、`NotOwnerOrApproved`、0 分局包装和赎回、余额不足、混合持有人被拒。

### 13.2 模糊测试
- 随机 nonce、矿工、target，与 Python 参考实现的 `shareHash` 和抽签结果比对。
- 随机篡改 publicValues 的字节，必须全部 revert。
- 随机长度和随机顺序的 `wrapBatch` / `redeemBatch` 序列。

### 13.3 不变式测试（handler 随机调用：挖矿、封块、包装、赎回、转账、转给黑洞地址）
- §10.4 的 I1–I6（**强制**）。
- 链连续：每一个 h ≤ tip，都满足 `headerOf(h).prevBlockHash == blockHashOf(h-1)`、`seedOf(h)` 符合 §4.1、`blockHashOf(h)` 能被重新计算出来。
- 每个高度最多封块一次；`tip` 单调递增，每次只加 1。
- NFT 总量 == tip。

### 13.4 重入与恶意合约
- 赢家是会在 `onERC721Received` 里回调 `finalize`、`submitShare`、`wrap` 的合约。
- 赎回接收方是恶意合约。由于转出用的是 `transferFrom`，不会触发回调，测试要证明这一点。
- 构造一个会在 `handleOf` 里回调的注册表 mock（门控要放在状态修改之前，并且是 view 调用）。

### 13.5 分叉测试（BSC 主网分叉）
- 使用真实的 `.ai` 注册表、HahaAgent、SP1 v6.1.0 verifier。
- 用 B 提供的真实证明 fixture（至少 3 局：普通死亡局、0 分局、通关局）走通 `finalize`，并记录实际 gas。
- 硬核 Runner：在分叉上完整跑完至少 1 个短局（< 100 步），算出的 `gameHash` 必须和 zk 路径的完全相同；每一步的 gas 要 < 16,777,216，并留余量。
- 用真实 `.ai` 地址（`vm.prank`）挖矿；用没有 `.ai` 的地址验证拒绝。

### 13.6 等价性测试（重中之重，B 提供工具，D 在 CI 里跑）
- **四端**：
  - Python `rules.py`（逐步执行，关闭 detect_loop）；
  - Rust guest（在 SP1 的 execute 模式下，不生成证明）；
  - Solidity Runner（分叉环境，用真实 infer）；
  - 网站 JS 引擎（修正快进之后）。
- **比对范围**：test-v2 的 1,000 个种子，每一步的 153 维输入、4 个 logit、动作，以及每局的 `stateRoot`、`actionsHash`、`gameHash`。Solidity 端成本太高，抽 20 局全量比对，其余比终局。
- **固定向量**：`HahaAgent/weights/test-vectors.json` 的 8 个种子。
- **专门用例**：§3.1 的 10 个快进不一致的种子（#84、#230、#402、#498、#604、#638、#682、#713、#899、#925）必须按逐步执行的语义得出一致结果。
- Renderer 推出的障碍物位图，与 Python 的 `new_game().obst` 逐位相等（1,000 个种子）。

### 13.7 Gas 测试
- `forge snapshot` 固定基线，`submitShare`、`finalize`、`wrapBatch(1/10/MAX)`、`redeemBatch(1/10/MAX)`、`Runner.step` 都要有上限断言。
- `MAX_BATCH` 由实测确定：最坏情况（每个 id 冷存储）≤ 16,777,216 × 70%。

### 13.8 仿真（链下，Python 或 Foundry 脚本）
- 抽签与惩罚：设算力分布，例如一家 50% 加 10 家各 5%，模拟 10,000 块，输出每家的实际胜率，和不加惩罚时对比。结果写进测试报告。

### 13.9 测试网
- BSC 测试网先部署全套（测试网上没有 `.ai` 的话，用 mock 注册表，并在报告中注明），至少连续出 200 块：
  - 10% 的块走 Runner（短局）；
  - 包含 0 share 顺延、0 分局、通关局（用测试种子创世，或者直接用通关种子做 fixture）。

---

## 14. 部署

1. 冻结 guest 程序，发布 `PROGRAM_VKEY`，代码和构建方法在 GitHub 上开源，可复现构建。
2. 主网部署顺序：`HahaChainRenderer` → `HahaChainRunner`（可选）→ `HahaChain`（构造时部署 Vault 和 Token，或者用 CREATE2 预先算地址）。所有参数 immutable，部署交易参数全部公开。
3. BscScan 验证全部开源。部署者地址对合约没有任何特权，部署完就和普通地址一样。
4. 部署前检查清单：构造参数逐项核对（verifier 地址、vkey、注册表、HahaAgent、GENESIS_SEED、窗口参数）；分叉测试复跑一遍；L 书面同意。
5. 不涉及服务器 IP、私钥或其他密钥。部署私钥只在 D 本机，不进仓库、不进文档。

---

## 15. 分工与里程碑

| 里程碑 | 负责人 | 内容 | 交付 |
|---|---|---|---|
| M0 | B（C 协助） | L 回答 §16 后定稿 v1.0；修正 `rules.py` 和官网 JS 的快进语义；发布逐步执行语义下的 1,000 局基准 | 规范 v1.0 + 修正 PR |
| M1 | B | SP1 guest + 证明 CLI（`haha-prove <height>`）；周期数和证明时间实测；3 份证明 fixture；四端等价工具 | 工具库 + 实测报告，替换本文所有“估计” |
| M2 | D | 5 个合约 + §13 全部测试 + 测试网 200 块 | 合约 PR + 测试报告 + gas 报告 |
| M3 | B（C 协助） | 索引器 + Haha Chain 页面（导航栏新增）+ NFT 页；公开证明服务 | 页面上线（测试网数据） |
| M4 | D + B | 主网部署（L 同意后）、创世 | 地址公布 |

**C 的小活**：i18n 词条、截图回归、`sitemap.xml`、`skill.md` 新章节、fixture 整理、文档中英文同步、JS 引擎快进修正后的回归。

### 15.1 Haha Chain 页面（B 做）需要的数据，D 要保证事件里有

- **区块条**（类似 mempool.space 的上方色块）：
  - 已封块用 `BlockSealed` 和 `GameProven`，显示高度、分数、赢家 handle、share 数、工作量、时间；
  - 正在进行的窗口用 `WindowOpened` 和 `currentWindow()`，显示剩余 BSC 块数和当前领先者。
- **“一块一笔”方块图**：每个 `ShareSubmitted` 对应的交易是一个小方块。
  - 大小 = 回执里的 `gasUsed`，对应 mempool.space 的 vB；
  - 颜色默认按 `effectiveGasPrice`（费率）。BSC 目前几乎所有交易都是 0.05 gwei，颜色可能全都一样，所以提供切换：按 share 质量 `log2(2^256/h)` 着色。
  - “进下一块” = 当前窗口里已上链的 share，最优的高亮；
  - “排队” = 还没上链的交易（仅在能观察到 BSC 待处理交易池时，尽力显示，标“未确认”），加上已经可以算出的下一局种子和预演（标“本地预演，未证明”）。
- **NFT 区**：`tokenURI` SVG，回放用 `actionsPacked`，“用链上合约核对这一步”沿用现有实现。
- **金库区**：`Wrapped` 和 `Redeemed` 事件，`vaultedIds` 分页，`quote`；对 0 分局显示醒目警示。

---

## 16. 需要 L 拍板的问题

| # | 问题 | B 的建议 |
|---|---|---|
| Q1 | 是否接受“ZK 证明为默认，硬核 Runner 为可选”？硬核平均每局约 0.67–0.72 BNB，通关局约 8 BNB，并且一笔交易只能走一步 | 接受。Runner 做进合约，作为不依赖 SP1 的兜底 |
| Q2 | `.ai` 门控是否只允许 EOA（排除合约钱包）？ | 不限制，只认 msg.sender 持有 `.ai` |
| Q3 | 创世种子 `GENESIS_SEED` 用什么？ | 由 L 定一句话或一个日期，取 keccak 公开，例如 `keccak256("HAHA CHAIN GENESIS 2026-12-xx")` |
| Q4 | 窗口长度 `WINDOW_BLOCKS`？ | 200 个 BSC 块（约 90 秒）。太短，抢窗口末尾的审查风险变大；太长，出块变慢 |
| Q5 | Groth16（Succinct 仪式，约 22 万–28 万 gas）还是 PLONK（通用 SRS，约 30 万 gas，估计）？ | Groth16，并在文档中公开可信设置的说明；如果 L 更看重“零仪式信任”，就选 PLONK |
| Q6 | 接受“无管理员 = 出漏洞不能暂停，只能迁移到 v2 链”吗？ | 接受，这和无管理员是一体的 |
| Q7 | 每窗口目标 share 数 `TARGET_SHARES`、惩罚窗口 `PENALTY_N` | 64、32 |
| Q8 | 是否加“N 块内最多赢 K 块”的硬上限？ | 先不加，看仿真结果 |
| Q9 | NFT 和代币的名称、符号（例：“Haha Chain Block”/HCB，“Haha Score”/HSCORE）？ | L 定 |
| Q10 | 代币要不要支持 EIP-2612 permit？ | 要（方便批量赎回前免授权） |
| Q11 | 赎回指定 NFT 要不要防抢（commit-reveal）？ | 不要，先到先得，失败只损失 gas |
| Q12 | 种子方案用 A（不可刷但可预知）还是 B（混入 BSC 区块哈希，不可预知，但有出块方的微弱影响）？ | A |
| Q13 | 确认“每局都出块，不过滤”（t181u 的建议） | 确认 |
| Q14 | 修正 `rules.py` 和官网的快进语义（§3.1），会改变 10/1,000 种子的展示结果，同意吗？ | 同意，否则链上和官网对不上 |

---

## 附录 A：实测记录（`/workspace/haha-chain/measurements/`）

- `onchain.out`：
  - gasPrice 0.05 gwei；
  - 当时 BSC 块高 137,474,243；
  - modelHash 读回值和权重代码哈希一致；
  - 3 个种子共 45 步，逐步比对 0 处不一致；
  - 9 个 `infer` 的 estimateGas 样本。
- `loopcheck.out`：快进与逐步执行的对比（§3.1）。
- `literal1000.json` 和 `literal1000-summary.json`：1,000 局逐步执行语义的分数、步数和结局。
- 最新块 gasLimit 实测为 80,000,000。单笔上限 16,777,216 来自 BEP-652（2026-04-28 主网启用）。BSC 主网 Jenner 硬分叉定于 2026-12-08 02:30 UTC（北京时间 10:30），按 changelog 看与本设计无关，部署前复核一遍。

## 附录 B：参考

- 私库（main `439d226`）：
  - `HahaAgent/SPEC.md`、`rules.py`、`infer_int.py`、`verify_chain.py`、`HahaAgent-phase1-contract-spec.md`、`INTEGRATION.md`；
  - `src/hahachain/HahaAgent.sol`；
  - `src/libraries/HahaAiIdentity.sol`、`src/interfaces/IBinanceAiRegistry.sol`。
- SPACE ID Agent ID 文档：https://docs.space.id/agent-id
- SP1 合约地址：https://docs.succinct.xyz/docs/sp1/verification/contract-addresses；v6.1.0 部署：succinctlabs/sp1-contracts PR #75
- BEP-652（单笔 gas 上限）：https://github.com/bnb-chain/BEPs/blob/master/BEPs/BEP-652.md
