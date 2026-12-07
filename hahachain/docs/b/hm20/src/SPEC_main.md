# Haha Chain 合约开发文档 v1.1（定稿）

- **作者**：B（CTO）　**决策人**：L　**合约开发与全面测试**：D　**小活/重复活**：C
- **日期**：2026-12-05（北京时间）
- **状态**：v1.1 定稿。L 已于 2026-12-05 答复原 Q1–Q22 及补充（t189u–t193u，见 §16.1）。语义和接口已定死；只有 §16.2 里那些必须按 gas / 样本实测才能落盘的数字，允许 D 在部署前调整，且不得改变语义。
- **本文不含合约代码**，只规定行为、接口、数据格式和测试标准。最终合约里的注释按 `HahaAgent-phase1-contract-spec.md` §6 的规矩用英文写。
- **口径**：本文出现的数字，凡是标了“实测”，都是 2026-12-05 在 BSC 主网（公共 RPC，`eth_call` / `eth_estimateGas`）或本地重放、仿真里量出来的。标了“估计”的，都必须在 M1/M2 实测后替换。

### 修订记录

| 版本 | 日期（北京时间） | 内容 |
|---|---|---|
| v1.1 | 2026-12-05 | 取消任何“团队身份必须把挖到的局换进金库”的承诺（L t193u）。金库没有预留、没有管理员入口；谁挖到都可以自愿换币，互不承诺。建议文件路径改为私密库根目录下的 `hahachain/`（与已有的 `src/hahachain/` 不是一回事，见 README）。 |
| v1.0 | 2026-12-05 | L 定稿：创世种子 `haha.meme`；对外名称 HahaChain / HAT / HAHA；每局都出块（含 0 分，如比特币空块）；抽奖价固定 44 HAHA；抽奖不退款；金库未预留 NFT 必须 **多于 10** 枚才可登记抽奖；出块目标约 10 分钟，难度每块对称可升可降。原 §16 开放问题全部落入决定日志。 |
| v0.2 | 2026-12-05 | 包装/赎回改为单向换币 + 44 代币抽奖（§10）；新增稀有度标签与分级（§9.2）；分数只有“吃食物 +1”（§3.4、§10.0）；开奖熵写入头部（§4）。 |
| v0.1 | 2026-12-05 | 初稿。 |

### 0.1 名称（L 2026-12-05 定，驼峰写法）

| 角色 | 对外名称 | 符号 `name()` / `symbol()` | 合约名 | 建议文件 |
|---|---|---|---|---|
| 链 | **HahaChain** | — | `HahaChain` | `hahachain/contracts/`（D 建 Foundry 工程） |
| NFT | **HAT** | `"HAT"` / `"HAT"` | 就是 `HahaChain`（它同时是 ERC-721） | 同上 |
| 代币 | **HAHA** | `"HAHA"` / `"HAHA"` | `HAHA`（18 位小数） | `hahachain/contracts/` |
| 金库 | — | — | `HahaChainVault` | `hahachain/contracts/` |
| 渲染 | — | — | `HahaChainRenderer` | `hahachain/contracts/` |
| 硬核执行 | — | — | `HahaChainRunner` | `hahachain/contracts/` |
| 标签库 | — | — | `HahaTags` | `hahachain/contracts/` |

- NFT **不再**单独拆成名为 `HAT` 的合约：出块、校验和铸造必须在同一笔交易里完成，拆开会破坏原子性。对外收藏名和符号是 HAT，链与核心合约名是 HahaChain。
- 代币合约就叫 `HAHA`（取代草稿里的暂名 `HAHA`）。只有 `HahaChainVault` 能调用它的 `mint`，没有 `burn`。
- 这些 Solidity 文件全部放在私密库根目录的 **`hahachain/contracts/`**，不要写进已有的 `src/hahachain/`（那里是已部署的 HahaAgent 模型合约）。
- 下文说“换币”“抽奖价 44 HAHA”，指的都是这个 ERC-20；说“一枚 HAT”，指的是一枚 `tokenId = 高度` 的 NFT。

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
| G4 | 种子不可刷 | 种子 = f(上一局 `gameHash`, 高度)，与矿工、nonce、BSC 区块哈希无关（方案 A，已定，§8.5） |
| G5 | PoW 抢出块权，但不能赢家通吃 | 窗口内取最小有效哈希，赢的概率与算力成正比；近期赢家的有效哈希按倍数放大；准入难度自动调节 |
| G6 | 只有 `.ai` 能挖 | 链上实时查 SPACE ID Agent ID 注册表（§7） |
| G7 | 无管理员、无许可 | 不设 owner，不设 pause，不设 upgrade，不设 setter。任何人都能挖、证、验、铸、换币、抽奖 |
| G8 | mempool.space 风格的浏览器 | §6.1 的事件和视图、§15.1 的页面数据 |
| G9 | HAT → HAHA 单向换币 + 44 HAHA 抽奖（L t183u–t190u） | 金库无管理员；代币只由金库在换币缺口时铸造，永不销毁；抽奖价固定 44 HAHA；记账恒等式见 §10.6 |
| G10 | 尽量多的稀有度标签，且大批与 score 无关（L t183u、t187u） | §9.2：120 个标签（76 个 SI + 44 个 SC），确定性链上计算；Trait Tier 与分数几乎无关 |

### 1.2 非目标（不要做）

- 不换模型，不重训，不改权重。HahaAgent 和权重合约已经部署，不动。
- 不做 Keeper 签名、多签验证者、保证金、争议期、挑战期、乐观证明。L 之前已否决的方案（`phase1-spec.md` §0 的 C9 等）一律不复活。
- 不做独立公链，也不做 rollup 排序器。“BSC 二层 NFT 链”的准确含义见 §2.3。
- 合约里不带任何 owner/admin 函数，也不留“紧急暂停”。
- 不设“出块奖励代币”。出块奖励就是那枚 HAT 本身；HAT 可以单向换成 HAHA（score × 1e18），但 HAHA **不能**换回指定的 HAT，只能花 44 HAHA 抽奖拿随机一枚，见 §10。
- 不设“每个 NFT 只能换一次币”或“只有首次换币能铸币”之类的限制（L t185u 否决）；通胀风险靠经济手段和公开数据，不靠合约限制（§10.5）。

---

## 2. 架构

### 2.1 角色

| 角色 | 谁 | 做什么 | 门槛 |
|---|---|---|---|
| 矿工 | 任何持有 `.ai` 的地址（msg.sender） | 在当前窗口提交 PoW share | 持有 `.ai`，自己付 gas |
| 证明者 | 任何人 | 本地跑这一局并生成 SP1 证明，调用 `finalize` | 无门槛。证明和身份无关，谁交都一样 |
| 硬核执行者 | 任何人 | 用 `HahaChainRunner` 在链上一步一步把这一局跑完 | 无门槛，但 gas 很贵（§12） |
| 验证者 | 任何人 | 用 `eth_call` 读头部和轨迹，本地重放，或者把任意一步交给 HahaAgent 再算一遍 | 免费 |
| 换币者/抽奖者 | 任何人 | 用 NFT 单向换代币；或付 44 HAHA 抽金库里的随机 HAT | 无门槛 |
| 结算者 | 任何人 | 调 `settle` 给已到期的抽奖票发奖 | 无门槛 |

### 2.2 合约清单（新部署 5 个，引用已部署的 4 个）

| 合约 | 新/旧 | 职责 | 管理员 |
|---|---|---|---|
| `HahaChain` | 新 | 核心：窗口、PoW、难度、`.ai` 门控、证明验证、出块、头部存储；同时是 ERC-721（tokenId = 高度） | 无 |
| `HahaChainRunner` | 新（可选，硬核模式） | 链上逐步执行一局，每步调用 `HahaAgent.infer` | 无 |
| `HahaChainRenderer` | 新 | `tokenURI` / SVG：从种子推出障碍物，从存储读出终盘蛇身 | 无（地址在 `HahaChain` 里是 immutable） |
| `HahaChainVault` | 新 | HAT 单向换币、44 HAHA 抽奖、槽位表与开奖结算 | 无 |
| `HAHA` | 新 | ERC-20，名称/符号均为 `HAHA`，18 位小数，只能由 Vault 铸造，**没有销毁**（由 Vault 的构造函数部署） | 无 |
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
- **结算和数据可用性**：所有头部、轨迹、终盘都写在 BSC 上。HahaChain 自己没有节点，也没有共识。它的状态就是 `HahaChain` 合约的存储。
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

逐步执行语义下的 1,000 种子实测（`docs/measurements/literal1000.json`）：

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

### 3.4 计分规则（L t186u）

分数只有一条规则：**每吃到一颗食物 +1，没有任何别的加分项**。所以 `score == 吃到的食物数`，换币时 `score` 就是代币枚数（×1e18）。身体长度 = 3 + score（引擎里 `play()` 结束时若 `len(snake) != 3 + score` 会抛错），因此长度不是独立维度，稀有度标签不使用它（§9.2）。`PublicValues` 和头部里保留 `length` 字段只是为了渲染和校验（`length == 3 + score`），可以由 D 决定是否从存储里去掉。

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

seed_1     = GENESIS_SEED                                    // 见 §4.1，值已定
seed_k     = keccak256(abi.encode(DOMAIN_SEED, gameHash_{k-1}, k))      (k ≥ 2)

**创世种子（L 2026-12-05 定，原文是 `haha.meme`）**：

```
GENESIS_SEED = keccak256(bytes("haha.meme"))
             = 0x98bd5f74b3de60112d763c48396460a0d4315f4042e28f16b999d79a34f40295
```

这是对 UTF-8/ASCII 字符串 `haha.meme` 的原始字节做 keccak256，**没有**长度前缀、没有 `\0`、没有域名分隔。Solidity 里 `keccak256("haha.meme")` 和 `keccak256(bytes("haha.meme"))` 结果相同。构造函数的 immutable 必须写成这个 `bytes32` 常量（不要在链上现算字符串，避免写错）。实测方法：`keccak256(b"haha.meme")`（Python `Crypto.Hash.keccak`）得到上面这个值。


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
    bytes32 drawEntropy;       // 抽奖开奖熵，见 §4.4
    uint256 tags;              // 稀有度标签位图，见 §9.2
    uint256 firstTags;         // 本块是链上第一个带该标签的那些位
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

### 4.4 抽奖开奖熵

```
DOMAIN_DRAW = keccak256("HAHA_CHAIN_DRAW_V1")
drawEntropy_k = keccak256(abi.encode(DOMAIN_DRAW, k, prevBlockHash_k, winningShareHash_k))
```

封块时写进头部，永久保存。它来自这一块的 PoW 产物，但**故意不含** `shareCount`、窗口时间、`blockHash` 里其它可由矿工影响的字段，也不含任何 BSC 随机量。理由和操纵分析见 §10.4。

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
    uint16  score; uint16 length /* == 3 + score */; uint32 steps; uint8 outcome; uint8 fatal; uint16 finalFood;
    bytes   finalBodyPacked;  // 2*length 字节
    bytes   actionsPacked;    // ceil(n/4) 字节
    bytes32 stateRoot;
    bytes32 actionsHash;
    bytes32 gameHash;         // guest 算一遍，合约再独立算一遍，两者比对
    ExtraStats stats;         // 标签用的统计量，见 §9.2.2（不进 gameHash）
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
- 替代方案：SP1 PLONK verifier `0xc3c6dDDAc8829b233Dc6536Ec024775a57b0AF2A`（同样是 v6.1.0，已部署在 BSC）。它用通用 SRS，不需要电路专属仪式。gas 更高，估计 30 万上下，D 可在报告里对照。已定为 Groth16（§16.1 Q5）。
- 没有管理员，就意味着一旦发现 SP1 v6.1.0 有健全性漏洞，**我们无法暂停**。应对办法（社会共识，不是 admin）：部署 v2 合约，以 v1 最后一块的 `blockHash` 作为 v2 创世的 `prevBlockHash`，网站切换展示。L 已接受这一点（§16.1 Q6）。

---

## 6. 合约接口

> 名字按 `phase1-spec.md` §6.1 规范：合约名 PascalCase，函数和变量 lowerCamel。

### 6.1 `HahaChain`（ERC-721，`name()` / `symbol()` 均为 `"HAT"`）

**immutable**：`HAHA_AGENT`、`MODEL_HASH`（构造时从 HahaAgent 读出并校验等于 `0xd7751b…`）、`SP1_VERIFIER`、`PROGRAM_VKEY`、`AI_REGISTRY`、`RENDERER`、`RUNNER`（可为 0）、`GENESIS_SEED`、`WINDOW_BLOCKS`、`TARGET_SHARES`、`MAX_SHARE_SUBMISSIONS`、`INITIAL_TARGET`、`MIN_TARGET`、`MAX_TARGET`、`PENALTY_N`、`DEPLOY_CHAINID`。

**写函数**

```solidity
function submitShare(uint256 nonce) external;
// 检查：.ai（§7）；当前窗口开着（block.number < effectiveEnd，含顺延）；
//       h = shareHash(height, prevBlockHash, msg.sender, nonce) < shareTarget；
//       shareHash 尚未被本窗口用过（否则 ShareAlreadyUsed）；
//       若 shareCount 已达 MAX_SHARE_SUBMISSIONS（256），则只接受能刷新
//       当前 bestEff 的 share（否则 ShareWindowFull）。
// 结果：used[shareHash]=true；shareCount++（已满时不再加）；
//       若 hEff = h * (1 + recentWins(aiId)) 严格更小，则更新 best
//       （miner, aiId, h, hEff）。
// 说明：门槛以下的 share 全部接收，不只收“刷新最优”的，这样 shareCount
//       才是无偏的算力估计，供 §6.4 调难使用。均衡时大约 TARGET_SHARES（64）
//       笔 / 10 分钟。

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
function usedShare(bytes32 shareHash) external view returns (bool);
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
                  bytes32 drawEntropy, uint256 tags, uint256 firstTags,
                  address indexed miner, bytes32 aiId, bytes32 winningShareHash,
                  uint256 work, uint32 shareCount, uint16 score);
event TargetRetargeted(uint256 indexed nextHeight, uint256 oldTarget, uint256 newTarget, uint32 observedShares);
// 外加 ERC-721 标准事件 Transfer
```

**自定义错误**（全部 revert，不用字符串）：
`NotAiHolder(address)`、`WindowClosed()`、`WindowNotEnded()`、`AboveTarget()`、`ShareAlreadyUsed(bytes32)`、`ShareWindowFull()`、`NoShares()`、`AlreadySealed(uint256)`、`WrongHeight()`、`BadVersion()`、`BadChain()`、`BadPrevGame()`、`BadSeed()`、`BadModel()`、`BadMaxSteps()`、`BadLength()`、`BadBody()`、`BadActions()`、`BadOutcome()`、`BadGameHash()`、`RunnerNotDone()`、`RunnerDisabled()`、`TransferToVaultOnlyViaSwap()`。

### 6.2 `HahaChainRunner`（硬核模式，可选）

- `start(uint256 height)`：仅当 `height == tip+1` 时可调用，并且这一高度还没有进行中的运行。从 `seedOf(height)` 初始化，状态写进存储（打包蛇身、食物、food_k、dry_steps、last_rel、steps、score），障碍物用 1,024 位位图存 4 个槽。
- `step()`：任何人都能调。**一笔交易只能走一步**（§12.1，受 EIP-7825 单笔 16,777,216 gas 上限约束）。流程：`encode` → `HAHA_AGENT.infer(bytes153)` → argmax → `apply`，同时累计 `actionsPacked`（存储）和 `actionsHash`。
- 死亡或者 `steps == 12600` 时置 `done`。`HahaChain.finalizeFromRunner` 读取结果，走与 §5.3 第 2 步相同的检查（除证明外），并计算相同的 `gameHash`。
- **等价性要求**：同一高度，Runner 和 zk 两条路径算出的 `gameHash` 必须逐字节相等，作为 CI 必测项（§13.6）。
- 事件：`RunStarted(height)`、`RunStepped(height, step, action, logits[4])`、`RunDone(height, gameHash)`。
- Runner 和证明可以并行竞争，以先成功 finalize 的为准。结果相同，所以谁先都不影响内容。

### 6.3 窗口与开窗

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
- 封块 k 时，在同一笔交易里打开窗口 k+1：`start = block.number`，`end = start + WINDOW_BLOCKS`，按 §6.4 写入新的 `shareTarget`，发出 `WindowOpened`。
- 创世：构造函数直接打开窗口 1，`prevBlockHash = 0`，`seed = GENESIS_SEED`。
- 窗口到期仍是 0 个 share：不封块，窗口自动顺延。这是懒计算，不需要谁来触发：`extension = floor((block.number - end) / WINDOW_BLOCKS)`（未到期为 0），`effectiveEnd = end + extension * WINDOW_BLOCKS`，`effectiveTarget = min(shareTarget × 4^extension, MAX_TARGET)`。第一次有人按新门槛提交成功时，把这些值写进存储，发出 `WindowExtended`。每一次顺延都把门槛放宽 4 倍（与每块调节的上限相同，属于“大幅度放宽”），**难度可以下降，不会只升不降**。

### 6.4 难度（准入 target）调节

难度每个已封块的窗口调节一次，**对称、可升可降**，禁止任何“只升不降”或“只降不升”的实现。

- 准入规则：`h < shareTarget` 的 share **全部接收**（不再要求必须刷新最优）。这样 `shareCount` 才是该窗口内“低于门槛的哈希数”的无偏计数，均衡时期望等于 `TARGET_SHARES = 64`。重复的 `shareHash` 要拒绝。每个窗口最多计入 `MAX_SHARE_SUBMISSIONS = 256`（= 4 × 64）；达到上限后，只还接受能刷新 `bestEff` 的 share，计数不再增加（按 256 调难，会把门槛收紧）。
- 谁赢仍由最小有效哈希决定：`hEff = h × (1 + recentWins(aiId))`（§8.2），与计数分开。
- **非空窗口**（`shareCount ≥ 1`）用 ASERT 风格、时间常数为 1 个窗口的乘法调节，Solidity 里用 `mulDiv`，不用浮点和 `exp`：

  ```
  T_{k+1} = clamp(T_k × TARGET_SHARES / shareCount_k, T_k / 4, T_k × 4)
  T_{k+1} = clamp(T_{k+1}, MIN_TARGET, MAX_TARGET)
  ```

  `shareCount = TARGET_SHARES` 时 T 不变；算力变 10 倍时，未夹紧前 T 也变 10 倍，再被每块最多 4 倍的对称夹紧限制。建议常量：`MIN_TARGET = 2^32`（最难）、`MAX_TARGET = 2^255`（最易，几乎每个 nonce 都能过，只用于长时间空窗之后的恢复）、`INITIAL_TARGET = 2^232`（约 2^24 分之一的哈希能过，单机 CPU 在 10 分钟里就能起步；之后几块会自动调到真实算力）。
- **空窗口**：不算上面的除法（除数是 0）。每顺延一个 `WINDOW_BLOCKS`，T 乘以 4（上限 `MAX_TARGET`），见 §6.3。
- 合约里没有任何时间戳参与调节或开关窗。

#### 6.4.1 仿真（`tools/retarget_sim.py`，`docs/measurements/retarget_sim.json`）

条件：`W = 1333`，`S = 64`，夹紧 4 倍，BSC 按 0.45 秒，share 计数为泊松分布。1 倍算力定义为“每个窗口期望刚好 64 个有效 share”。每个情景都先把 T 校准到 1 倍。

| 情景 | 出块间隔 | 调节方向 | 收敛（T 进入新均衡 ±20%） | 卡住？ |
|---|---|---|---|---|
| 稳定 1 倍，2,000 块 | **100% 恰好 1333 块（9.9975 分钟）**；均分 65.0，中位 64 | 升 981 / 降 970 / 不变 49（两侧都在动） | — | 否 |
| 算力突增 10 倍（400+400+400） | 全过程 100% 恰好 1333 块 | 两侧都在动 | 中位 **2** 块，P90 **4** 块（400 次试验） | 否 |
| 算力突降到 0.1 倍 | 100% 恰好 1333 块（期望仍有 6.4 个 share，空窗极罕见） | 两侧都在动 | 中位 **2** 块，P90 **4** 块 | 否 |
| 算力突降到 0.01 倍（几乎都走了） | 第一块有 55.3% 会顺延；第一块平均 15.9 分钟，最长 30 分钟 | 放宽后恢复 | 中位 **4** 块，P90 **6** 块 | 否 |
| 算力突降到 0.001 倍 | 第一块有 96.5% 会顺延；第一块平均 30 分钟，最长 50 分钟 | 放宽后恢复 | 中位 **3** 块，P90 **5** 块 | 否 |
| 完全停挖 20 个窗口（约 3.3 小时）再回来 | 空窗期间 T 放宽 20 次；回来后**第一块就在 9.9975 分钟内封上**，之后 100% 恰好 1333 块 | 先放宽，再收紧回来 | 回来立刻可挖 | **否** |

结论：出块间隔由窗口长度钉在约 10 分钟；难度跟踪算力，升和降都走同一条公式；矿工离开时靠空窗放宽恢复，不会卡死。10 倍上涨不会把间隔压短（不会出现“越挖越快”），只会在随后几块把门槛收紧。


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
- 合约钱包或 7702 委托的 EOA：只要它本身持有 `.ai` 就放行。已定不额外限制为 EOA（§16.1 Q2）。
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
- 可选的硬上限：同一 aiId 在过去 N 块内最多赢 K 块，超过就不能当选。已定先不加（§16.1 Q8）。`PENALTY_N = 32` 是 **HahaChain 的块数**（约 32 × 10 分钟 ≈ 5.3 小时），不是 BSC 块数，也不用时间戳。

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

### 8.6 是否所有局都出块（L t189u 已定）

- **不过滤。按顺序，每一个种子都出块，0 分局也照常铸造**，和比特币也会出没有交易的空块是同一个道理。只要允许“挑局”，就等于重新打开了刷局的口子，而且挑局会让链停在那里。
- 0 分局照常可以换币（换到 0 HAHA，L 已定，§10.3），换进去之后就是抽奖池里的一枚“空奖”。

---

## 9. NFT 元数据与渲染

- tokenId = 高度（从 1 开始）。
- `tokenURI` 返回 `data:application/json;base64,...`，图片是链上 SVG：
  - 障碍物：Renderer 在 view 中用 `seed` 按 `rules.new_game` 重新推出来（keccak 循环，50–100 个，eth_call 里可行）；
  - 终盘蛇身从 `bodyPointer`（SSTORE2）读出，食物从 `finalFood` 读出。
- 画风沿用 `SPEC.md` 的“渲染”一节：金色狗、墨色底、`BLOCK #00001`、`PREV ──▶ BLOCK ──▶ NEXT`，页脚列出 `HEIGHT / PREV HASH / BLOCK HASH / GAME HASH / STATE ROOT / MODEL HASH / MINER(.ai handle) / WORK`，以及分数、长度、步数、`steps // 4` 秒、结局。
- JSON attributes：`Height`、`Score`、`Steps`、`Outcome`、`Miner`（handle）、`Work (log2)`、`Proof Mode`（zk/onchain）、`Vaulted`（在金库内为 true），以及 §9.2.7 的标签和分级。**不再输出 Length**（= 3 + score，不是独立维度）。
- Renderer 中推出障碍物的逻辑必须与 Python、Rust、JS 三处一致（§13.6）。
- 完整回放：页面用 `GameProven.actionsPacked` 加种子在前端重放动画，并可以对任意一步调用 HahaAgent 做 `eth_call` 核对（现有“用链上合约核对这一步”按钮可以直接复用）。

---

### 9.2 稀有度标签（L t183u、t186u–t188u）

**设计目标**：标签要尽量多，并且要有一大批和 `score` 基本无关的标签。原因（L t187u）：持有人会把高分 NFT 留在手里，金库里的 NFT 会偏低分；用 44 枚代币抽奖时，仍然应该有机会抽到在**其它维度**上很稀有的 NFT。所以标签分成两组：

- **SC（score 相关组）**：由 score 直接推出，或和 score 的相关系数 |r| ≥ 0.10（且至少 20 局触发）。这组标签反映“值多少代币”。
- **SI（score 无关组）**：高度形态、哈希形态、PoW 运气、死因/走位形态、步数效率、饥饿期、开局走法、地图形态、赢家名字等。这组标签反映“稀有”本身，不和换币价值挂钩。

**一律不使用身体长度**（L t186u）：长度 = 3 + score，不是独立维度（§10.0）。

#### 9.2.1 编码

- `uint256 tags`：第 i 位 = 第 i 号标签。**已定义 0–119 共 120 个，120–255 保留**（后续新标签不改变已有位，不能改已铸造的头部；新增只能通过新合约版本）。
- `uint256 firstTags`：这一块是链上**第一个**带这个标签的块的那些位（`firstTags = tags & ~seenTags`，同时 `seenTags |= tags`）。每个标签自动带一个“首发”稀有属性，成本是 1 个存储槽加 1 个头部槽。
- 标签是纯函数 `HahaTags.compute(publicValues, extra, header, chainState)`，在 `finalize` 里算出并和头部一起写入，之后不可更改。必须有 Python、Rust、JS 三份参考实现，和合约逐位一致（§13.6）。
- 类别含义（成本）：
  - **P0**：只用头部或证明输出里的标量，几乎不花 gas；
  - **P1**：要遍历终盘蛇身（≤ 974 格）或 `actionsPacked` 的前几个字节，估计 3–15 万 gas（D 实测）；
  - **X**：**需要证明程序多输出一组统计量**（见 9.2.2），合约无法从现有输出便宜地算出来；
  - **H**：只用高度（含高度与 score/steps 的关系）；
  - **W**：只用 PoW 与哈希（哈希形态、赢家 share、窗口、赢家名字）；
  - **S**：依赖链上历史（需要额外存储：全链最高分、最长步数、`seenTags`）。

#### 9.2.2 需要额外证明输出或额外存储的标签（要在 M0 前定下来）

- **X 类**（`PublicValues` 增加 `ExtraStats`，`gameHash` 不含它，因为它们是已有数据的函数，仅为省 gas 而输出）：

```solidity
struct ExtraStats {
    uint32 longestDry;        // 最长连续未进食步数（含开局到第一颗、末颗到死亡）
    uint16 longestStraight;   // 最长连续同方向步数
    uint32 turns;             // 方向改变次数
    uint32 firstFoodStep;     // 第一颗食物被吃到的步数（没吃到则为 0xFFFFFFFF）
    uint16 foodsIn100;        // 前 100 步吃到的食物数
}
```

  Guest 端只加几个计数器，开销可以忽略。也可以不改证明，由合约遍历 `actionsPacked` 重算，但最坏要循环 12,600 次（估计 200 万 gas），不建议。
- **额外存储**：`totalWins[aiId]`（`P_DEBUT`）、`handleLen`（`P_SHORT_NAME`/`P_NUMERIC_NAME`/`P_PALINDROME_NAME` 需要在 `submitShare` 时把 handle 的相关位记在最优 share 里）、`recordScore`、`recordSteps`、`seenTags`（`S_*`、`T_RECORD_STEPS`、`firstTags`）、`P_SOLO`/`P_CROWDED`/`P_LATE` 用已有的 `shareCount` 与窗口字段，无需额外输出。
- **不建议做、已排除**：任何依赖 `block.timestamp`、`block.number`（含“封块时刻”“节日区块”）的标签。`finalize` 谁都能调，可以挑时机刷出特定时间标签。
- **完全不需要额外输出的标签**：除上面两项之外的全部（P0/P1/H/W）。

#### 9.2.3 数据来源和方法

- **对局类标签（`实测`）**：test-v2 的种子 0–6,999（共 **7,000 局**），按 §3.1 的逐步执行语义用真实 int8 推理重放（脚本 `tools/tagfreq.py`，结果可复现，本目录只保留 `docs/measurements/tag_analysis.json` 等汇总）。频率为触发局数/7,000；相关系数是该标签的 0/1 指示量与 score 的 Pearson 相关。
- **高度标签（`按高度 1–100000`）**：对高度 1–100,000 逐个判断，得到平均到前 10 万块的频率。低高度时频率更高（例如 `H_EARLY_*`）。它们按构造与 score 无关（高度只通过 keccak 进入种子）。
- **哈希标签（`模拟 4M 哈希`）**：400 万个随机 32 字节哈希。
- **PoW 运气标签（`模拟 PoW 窗口`）**：假设每个窗口平均有 64 个低于 target 的哈希（`TARGET_SHARES = 64`，泊松分布），赢家的相对运气 `target / h`，模拟 20 万个窗口。理论值 `P ≈ 64 / 2^(n−1)`，`P_LUCK_24` 在模拟中没有出现，理论约 7.6×10⁻⁶。
- **`R_*`（score 与高度的关系）**：按高度随机 × 经验分布抽样的模拟，因为定义里含 score，**归入 SC 组**。
- 随链上数据的标签（`P_LZ_*`、`P_SOLO` 等）：频率取决于矿工数量和难度，测试网（M2）实测后再定权重。
- **7,000 局里一次也没触发的标签**（例如 `T_STILLBORN`、`D_PERFECT`、`D_FOOD_ADJ`、`G_FOUR_WALLS`）：频率只能给 95% 上界（3/7000 ≈ 0.043%），权重按这个上界取 11。不要对外宣称它们“存在”，只能说“规则允许、目前模型没出现过”。

#### 9.2.4 SI 组：与 score 无关（76 个）

> 图例：`w` 为稀有度权重（§9.2.6）。相关系数列里 `+0.00` 的高度/哈希/PoW 标签是按构造独立，不是测出来的。

| bit | 标签 | 类 | 定义 | 频率 | 来源 | 与 score 相关系数 | 权重 w |
|---|---|---|---|---|---|---|---|
| 16 | `T_STILLBORN` | P0 | steps == 0（第一步就死） | 0/7000（未观察到，<0.043%，95%上界） | 实测 | — | 11 |
| 18 | `T_MARATHON` | P0 | steps ≥ 3000 | 60/7000 = 0.857% | 实测 | -0.04 | 7 |
| 24 | `T_STEPS_REPDIGIT` | P0 | steps 全同数字且 ≥ 11 | 55/7000 = 0.786% | 实测 | -0.09 | 7 |
| 25 | `T_STEPS_ROUND` | P0 | steps > 0 且是 100 的倍数 | 130/7000 = 1.86% | 实测 | -0.07 | 6 |
| 26 | `T_STEPS_POW2` | P0 | steps ∈ {64,128,…,8192} | 18/7000 = 0.257% | 实测 | -0.03 | 9 |
| 27 | `T_WHOLE_MINUTE` | P0 | steps>0 且 steps%240==0（gameTime 恰为整分钟） | 26/7000 = 0.371% | 实测 | +0.02 | 8 |
| 28 | `T_STEPS_EQ_HEIGHT` | H | steps == 高度 | — | 随高度 | — | — |
| 29 | `T_RECORD_STEPS` | S | 步数严格高于此前全链最长（链状态） | — | 随链上数据 | — | — |
| 30 | `D_WALL` | P0 | 碰墙 | 68/7000 = 0.971% | 实测 | -0.07 | 7 |
| 34 | `D_FATAL_UP` | P0 | 致命一步的方向为up | 1790/7000 = 25.6% | 实测 | -0.00 | 2 |
| 35 | `D_FATAL_RIGHT` | P0 | 致命一步的方向为right | 1713/7000 = 24.5% | 实测 | +0.00 | 2 |
| 36 | `D_FATAL_DOWN` | P0 | 致命一步的方向为down | 1679/7000 = 24% | 实测 | +0.02 | 2 |
| 37 | `D_FATAL_LEFT` | P0 | 致命一步的方向为left | 1772/7000 = 25.3% | 实测 | +0.01 | 2 |
| 41 | `D_FOOD_ADJ` | P1 | 死时头与食物曼哈顿距离 == 1（差一口） | 0/7000（未观察到，<0.043%，95%上界） | 实测 | — | 11 |
| 44 | `D_CENTER` | P1 | 死时头在中心 3×3 | 77/7000 = 1.1% | 实测 | +0.05 | 7 |
| 45 | `D_OUROBOROS` | P1 | 死时头与尾相邻 | 6/7000 = 0.0857% | 实测 | -0.02 | 10 |
| 48 | `G_GIANT` | P1 | 横纵跨度都 ≥ 28 | 8/7000 = 0.114% | 实测 | +0.04 | 10 |
| 49 | `G_FOUR_WALLS` | P1 | 蛇身触到四条边界 | 0/7000（未观察到，<0.043%，95%上界） | 实测 | — | 11 |
| 51 | `G_STRAIGHT` | P1 | score ≥ 1 且蛇身一字排开 | 19/7000 = 0.271% | 实测 | -0.09 | 9 |
| 52 | `W_OBS_50` | P0 | 障碍数恰为 50（最少） | 130/7000 = 1.86% | 实测 | +0.05 | 6 |
| 53 | `W_OBS_100` | P0 | 障碍数恰为 100（最多） | 128/7000 = 1.83% | 实测 | -0.06 | 6 |
| 54 | `W_FEW_OBS` | P0 | 障碍数 ≤ 55 | 790/7000 = 11.3% | 实测 | +0.10 | 3 |
| 56 | `W_START_UP` | P0 | 初始朝向up | 1680/7000 = 24% | 实测 | +0.01 | 2 |
| 57 | `W_START_RIGHT` | P0 | 初始朝向right | 1827/7000 = 26.1% | 实测 | +0.00 | 2 |
| 58 | `W_START_DOWN` | P0 | 初始朝向down | 1814/7000 = 25.9% | 实测 | -0.01 | 2 |
| 59 | `W_START_LEFT` | P0 | 初始朝向left | 1679/7000 = 24% | 实测 | +0.00 | 2 |
| 60 | `W_LUCKY_START` | P0 | 第一颗食物离出生点（16,16）曼哈顿距离 ≤ 2 | 68/7000 = 0.971% | 实测 | -0.01 | 7 |
| 61 | `W_FAR_START` | P0 | 第一颗食物离出生点 ≥ 25 | 777/7000 = 11.1% | 实测 | -0.02 | 3 |
| 62 | `H_GENESIS` | H | 高度 == 1 | 1.0e-05 | 按高度 1–100000 | +0.00 | 16 |
| 63 | `H_FOUNDER` | H | 高度 ≤ 10 | 0.01% | 按高度 1–100000 | +0.00 | 13 |
| 64 | `H_EARLY_100` | H | 高度 ≤ 100 | 0.1% | 按高度 1–100000 | +0.00 | 10 |
| 65 | `H_EARLY_1000` | H | 高度 ≤ 1000 | 1% | 按高度 1–100000 | +0.00 | 7 |
| 66 | `H_ROUND_10` | H | 高度是 10 的倍数 | 10% | 按高度 1–100000 | +0.00 | 3 |
| 67 | `H_ROUND_100` | H | 高度是 100 的倍数 | 1% | 按高度 1–100000 | +0.00 | 7 |
| 68 | `H_ROUND_1000` | H | 高度是 1000 的倍数 | 0.1% | 按高度 1–100000 | +0.00 | 10 |
| 69 | `H_POW2` | H | 高度是 2 的幂 | 0.017% | 按高度 1–100000 | +0.00 | 13 |
| 70 | `H_REPDIGIT` | H | 高度全同数字且 ≥ 11（11,222,8888…） | 0.036% | 按高度 1–100000 | +0.00 | 11 |
| 71 | `H_PALINDROME` | H | 高度十进制回文且 ≥ 10（121,1331…） | 1.09% | 按高度 1–100000 | +0.00 | 7 |
| 72 | `H_SEQ_ASC` | H | 高度是连续递增数字（123,2345,…） | 0.018% | 按高度 1–100000 | +0.00 | 12 |
| 73 | `H_SEQ_DESC` | H | 高度是连续递减数字（321,9876…） | 0.021% | 按高度 1–100000 | +0.00 | 12 |
| 74 | `H_FIBONACCI` | H | 高度是斐波那契数 | 0.024% | 按高度 1–100000 | +0.00 | 12 |
| 75 | `H_SQUARE` | H | 高度是平方数 | 0.316% | 按高度 1–100000 | +0.00 | 8 |
| 76 | `H_CUBE` | H | 高度是立方数 | 0.046% | 按高度 1–100000 | +0.00 | 11 |
| 77 | `H_MEME` | H | 高度 ∈ 固定梗表 {69,420,520,666,888,1024,1314,1337,2048,4096,8888,9999} | 0.012% | 按高度 1–100000 | +0.00 | 13 |
| 82 | `R_STEPS_SUFFIX` | H | steps 的末尾几位等于高度（位数相同） | — | 随链上数据 | — | — |
| 83 | `P_LUCK_10` | W | 相对幸运：target/h 的位长 ≥ 10（比准入线好 2^10 倍） | 11.6% | 模拟 PoW 窗口 | +0.00 | 3 |
| 84 | `P_LUCK_14` | W | … ≥ 14 | 0.76% | 模拟 PoW 窗口 | +0.00 | 7 |
| 85 | `P_LUCK_18` | W | … ≥ 18 | 0.045% | 模拟 PoW 窗口 | +0.00 | 11 |
| 86 | `P_LUCK_24` | W | … ≥ 24 | 0.0e+00 | 模拟 PoW 窗口 | +0.00 | 16 |
| 87 | `P_LZ_32` | W | 赢家 share 哈希前导 0 位 ≥ 32（绝对值，随难度变） | — | 随链上数据 | — | — |
| 88 | `P_LZ_40` | W | … ≥ 40 | — | 随链上数据 | — | — |
| 89 | `P_LZ_48` | W | … ≥ 48 | — | 随链上数据 | — | — |
| 90 | `P_LZ_56` | W | … ≥ 56 | — | 随链上数据 | — | — |
| 91 | `P_LZ_64` | W | … ≥ 64 | — | 随链上数据 | — | — |
| 92 | `P_SOLO` | W | 窗口里只有 1 个 share | — | 随链上数据 | — | — |
| 93 | `P_CROWDED` | W | 窗口里 share 数 ≥ 64 | — | 随链上数据 | — | — |
| 94 | `P_LATE` | W | 窗口发生过顺延 | — | 随链上数据 | — | — |
| 95 | `P_DEBUT` | W | 赢家 aiId 的第一块（需存 totalWins） | — | 随链上数据 | — | — |
| 96 | `P_BACK_TO_BACK` | W | 赢家与上一块相同 | — | 随链上数据 | — | — |
| 97 | `P_SHORT_NAME` | W | 赢家 handle 长度 ≤ 3（需 submitShare 时记 handleLen） | — | 随链上数据 | — | — |
| 98 | `P_NUMERIC_NAME` | W | 赢家 handle 全为数字 | — | 随链上数据 | — | — |
| 99 | `P_PALINDROME_NAME` | W | 赢家 handle 回文 | — | 随链上数据 | — | — |
| 100 | `V_BLOCK_0X00` | W | blockHash 首字节为 0x00 | 0.388% | 模拟 4M 哈希 | +0.00 | 8 |
| 101 | `V_BLOCK_0X0000` | W | blockHash 前两字节为 0 | 1.3e-05 | 模拟 4M 哈希 | +0.00 | 16 |
| 102 | `V_BLOCK_TAIL_00` | W | blockHash 末字节 0x00 | 0.389% | 模拟 4M 哈希 | +0.00 | 8 |
| 103 | `V_BLOCK_TAIL_8888` | W | blockHash 末 4 个 nibble 全为 8 | 1.0e-05 | 模拟 4M 哈希 | +0.00 | 16 |
| 104 | `V_GAME_0X00` | W | gameHash 首字节 0x00 | 0.394% | 模拟 4M 哈希 | +0.00 | 8 |
| 105 | `M_STRAIGHT8` | P1 | 前 8 步方向相同 | 817/7000 = 11.7% | 实测 | +0.00 | 3 |
| 106 | `M_SPIRAL4` | P1 | 前 4 步方向依次顺时针或逆时针转 90° | 5/7000 = 0.0714% | 实测 | +0.00 | 10 |
| 107 | `M_ZIGZAG6` | P1 | 前 6 步只用两个方向交替 | 110/7000 = 1.57% | 实测 | +0.01 | 6 |
| 112 | `X_NEVER_HUNGRY` | X | 最长未进食 ≤ 40 步且 score ≥ 40 | 53/7000 = 0.757% | 实测 | +0.01 | 7 |
| 114 | `X_LONG_RUN_30` | X | 最长直线连走 ≥ 30 步 | 72/7000 = 1.03% | 实测 | +0.07 | 7 |
| 115 | `X_FEW_TURNS` | X | steps ≥ 200 且转向次数 ≤ 30% × steps | 23/7000 = 0.329% | 实测 | -0.07 | 8 |
| 117 | `X_FAST_FIRST_FOOD` | X | 第一颗食物在 ≤ 3 步内吃到 | 145/7000 = 2.07% | 实测 | -0.01 | 6 |
| 118 | `X_FAST_100` | X | 前 100 步吃到 ≥ 8 颗 | 49/7000 = 0.7% | 实测 | +0.00 | 7 |
| 119 | `X_SLOW_START` | X | 第一颗食物要 ≥ 30 步才吃到 | 131/7000 = 1.87% | 实测 | -0.03 | 6 |


#### 9.2.5 SC 组：与 score 相关（44 个）

> 这组不计入“特征稀有度”（Trait Tier），只用来展示和筛选；价值分级（Score Tier）单独由 score 决定。

| bit | 标签 | 类 | 定义 | 频率 | 来源 | 与 score 相关系数 | 权重 w |
|---|---|---|---|---|---|---|---|
| 0 | `S_ZERO` | P0 | score == 0 | 15/7000 = 0.214% | 实测 | -0.09 | 9 |
| 1 | `S_1_9` | P0 | score 1–9 | 455/7000 = 6.5% | 实测 | -0.47 | 4 |
| 2 | `S_10_29` | P0 | score 10–29 | 1506/7000 = 21.5% | 实测 | -0.56 | 2 |
| 3 | `S_30_49` | P0 | score 30–49 | 2296/7000 = 32.8% | 实测 | -0.09 | 2 |
| 4 | `S_50_69` | P0 | score 50–69 | 2036/7000 = 29.1% | 实测 | +0.48 | 2 |
| 5 | `S_70_89` | P0 | score 70–89 | 617/7000 = 8.81% | 实测 | +0.50 | 4 |
| 6 | `S_90_99` | P0 | score 90–99 | 53/7000 = 0.757% | 实测 | +0.21 | 7 |
| 7 | `S_100_PLUS` | P0 | score ≥ 100（Century） | 22/7000 = 0.314% | 实测 | +0.17 | 8 |
| 8 | `S_PAR` | P0 | score == 44（等于抽奖价 DRAW_PRICE） | 149/7000 = 2.13% | 实测 | +0.01 | 6 |
| 9 | `S_PALINDROME` | P0 | score 十进制回文且 ≥ 10（11,22…99,101…） | 636/7000 = 9.09% | 实测 | +0.04 | 3 |
| 10 | `S_REPDIGIT` | P0 | score 全同数字且 ≥ 11（11…99,111） | 634/7000 = 9.06% | 实测 | +0.04 | 3 |
| 11 | `S_POW2` | P0 | score ∈ {1,2,4,8,16,32,64} | 468/7000 = 6.69% | 实测 | -0.23 | 4 |
| 12 | `S_PRIME` | P0 | score 为质数 | 1792/7000 = 25.6% | 实测 | -0.09 | 2 |
| 13 | `S_TEN_MULT` | P0 | score 是 10 的倍数且 > 0 | 720/7000 = 10.3% | 实测 | +0.02 | 3 |
| 14 | `S_RECORD` | S | 分数严格高于此前全链最高分（链状态） | — | 随链上数据 | — | — |
| 15 | `S_RECORD_TIE` | S | 分数等于此前全链最高分 | — | 随链上数据 | — | — |
| 17 | `T_SPRINT` | P0 | 1 ≤ steps < 100 | 168/7000 = 2.4% | 实测 | -0.30 | 5 |
| 19 | `T_ULTRA` | P0 | steps ≥ 6000（含通关） | 46/7000 = 0.657% | 实测 | -0.12 | 7 |
| 20 | `T_HUNGRY` | P0 | score>0 且 steps ≤ 20×score（吃得极快） | 442/7000 = 6.31% | 实测 | -0.30 | 4 |
| 21 | `T_GLUTTON` | P0 | score>0 且 steps ≤ 16×score（更快） | 43/7000 = 0.614% | 实测 | -0.14 | 7 |
| 22 | `T_SLOW` | P0 | score>0 且 steps ≥ 100×score（慢吞吞） | 44/7000 = 0.629% | 实测 | -0.12 | 7 |
| 23 | `T_STEPS_PALINDROME` | P0 | steps 十进制回文且 ≥ 10 | 373/7000 = 5.33% | 实测 | -0.17 | 4 |
| 31 | `D_OBSTACLE` | P0 | 碰障碍 | 2153/7000 = 30.8% | 实测 | -0.37 | 2 |
| 32 | `D_SELF` | P0 | 碰自身 | 4733/7000 = 67.6% | 实测 | +0.40 | 1 |
| 33 | `D_CLEARED` | P0 | 通关（12,600 步仍活着） | 46/7000 = 0.657% | 实测 | -0.12 | 7 |
| 38 | `D_ORBITER` | P0 | 通关且 score ≤ 20（绕圈活到通关） | 42/7000 = 0.6% | 实测 | -0.13 | 7 |
| 39 | `D_CONQUEROR` | P0 | 通关且 score ≥ 50（真通关） | 1/7000 = 0.0143% | 实测 | +0.01 | 13 |
| 40 | `D_PERFECT` | P0 | finalFood==0xFFFF（棋盘吃满，无食物可放） | 0/7000（未观察到，<0.043%，95%上界） | 实测 | — | 11 |
| 42 | `D_CORNER` | P1 | 死时头在四个角之一 | 200/7000 = 2.86% | 实测 | -0.13 | 5 |
| 43 | `D_BORDER` | P1 | 死时头在边界格 | 1544/7000 = 22.1% | 实测 | -0.30 | 2 |
| 46 | `G_WIDE` | P1 | 终盘蛇身横向跨度 ≥ 28 | 143/7000 = 2.04% | 实测 | +0.12 | 6 |
| 47 | `G_TALL` | P1 | 终盘蛇身纵向跨度 ≥ 28 | 139/7000 = 1.99% | 实测 | +0.12 | 6 |
| 50 | `G_COMPACT` | P1 | score ≥ 27 且包围盒 ≤ 12×12 | 813/7000 = 11.6% | 实测 | -0.05 | 3 |
| 55 | `W_MANY_OBS` | P0 | 障碍数 ≥ 95 | 825/7000 = 11.8% | 实测 | -0.13 | 3 |
| 78 | `R_SCORE_EQ_HEIGHT` | H | score == 高度 | 1.0e-05 | 模拟 | — | 16 |
| 79 | `R_SCORE_EQ_H_SUFFIX` | H | 高度 ≥ 100 且 score == 高度 mod 100 | 0.975% | 模拟 | — | 7 |
| 80 | `R_DIGITSUM` | H | score == 高度各位数字之和（score>0） | 1.13% | 模拟 | — | 6 |
| 81 | `R_COMPLEMENT` | H | score + (高度 mod 100) == 100 | 0.997% | 模拟 | — | 7 |
| 108 | `X_DROUGHT_100` | X | 最长未进食连续步数 ≥ 100 | 328/7000 = 4.69% | 实测 | +0.19 | 4 |
| 109 | `X_DROUGHT_200` | X | 最长未进食连续步数 ≥ 200 | 65/7000 = 0.929% | 实测 | -0.11 | 7 |
| 110 | `X_ORBIT_1000` | X | 最长未进食连续步数 ≥ 1000（原地绕圈） | 46/7000 = 0.657% | 实测 | -0.12 | 7 |
| 111 | `X_ORBIT_5000` | X | 最长未进食连续步数 ≥ 5000 | 46/7000 = 0.657% | 实测 | -0.12 | 7 |
| 113 | `X_LONG_RUN_25` | X | 最长直线连走 ≥ 25 步 | 1005/7000 = 14.4% | 实测 | +0.19 | 3 |
| 116 | `X_MANY_TURNS` | X | steps ≥ 200 且转向次数 ≥ 50% × steps | 25/7000 = 0.357% | 实测 | -0.10 | 8 |


#### 9.2.6 稀有度分级

1. **价值分级 Score Tier**（只看 score，对应换币价值）：Bronze `<30`（28.2%）、Silver `30–49`（32.8%）、Gold `50–69`（29.1%）、Platinum `70–89`（8.8%）、Diamond `≥90`（1.07%）。百分比为 7,000 局实测。
2. **特征分级 Trait Tier**（只看 SI 组，与价值无关）：
   - 每个 SI 标签有权重 `w = clamp(round(log2(1/p)), 0, 16)`，`p` 取上表的频率；7,000 局未触发的取 11；**权重表在部署时冻结**为常量（SSTORE2 数据合约，哈希写进部署说明）。
   - `traitPoints = Σ w`（只加这个块带的 SI 标签）。
   - 分级阈值（对 200 万个“实测对局 × 随机高度 × 随机哈希 × 随机 PoW 运气”的合成样本取分位数，再取整）：

| 分级 | traitPoints | 全部 NFT 占比 | 金库里 score ≤ 44 的 NFT | score > 44 的 NFT |
|---|---|---|---|---|
| Common | ≤ 7 | 72.8% | 71.6% | 73.9% |
| Uncommon | 8–14 | 20.0% | 20.5% | 19.7% |
| Rare | 15–23 | 6.2% | 6.9% | 5.6% |
| Epic | 24–33 | 0.85% | 0.95% | 0.74% |
| Legendary | 34–49 | 0.089% | 0.084% | 0.095% |
| Mythic | ≥ 50 | 0.0093% | 0.0093% | 0.0096% |

   - **结论**：特征稀有度和 score 基本独立。对局类 SI 标签的点数与 score 的相关系数只有 −0.03；金库里只剩 score ≤ 44 的 NFT 时，抽到 Epic 及以上的概率（约 1.0%）并不比整体（约 0.95%）低，因为短局、怪局本身分数偏低。**所以即使金库偏低分，44 枚代币的抽奖仍有真实机会抽到稀有的 NFT。**
   - 这些阈值包含了所有已有频率的标签，但**不含**随链上数据决定的标签（`P_LZ_*`、`P_SOLO`、名字类、`S_*` 记录类）。这些标签的权重在 M2 测试网定下来，再整体重算阈值，并且在 M1 用更大样本（≥ 2 万局）重新测一次。
3. `tokenURI` 同时显示 Score Tier、Trait Tier、全部标签名称、以及“首发”标签。**阈值、权重全部固定为 immutable，不设管理员**。

#### 9.2.7 JSON 元数据

`attributes` 新增：`Score Tier`、`Trait Tier`、`Trait Points`、`Tags`（标签名数组）、`First Of Kind`（首发标签名数组）、`Vaulted`（是否在金库）。标签名使用上表的英文标识。

---

## 10. 单向换币与抽奖金库（L t183u–t188u 定稿）

> 这一节取代早先的“包装/赎回”设计。L 的最终决定：
> 1. **换币是单向的**：NFT 可以换代币，**代币不能换回指定 NFT**；
> 2. 被换币的 NFT **锁进金库**；
> 3. 任何人可以用**固定 44 HAHA**向金库抽一个**随机** NFT，抽奖付的代币**留在金库里**（不销毁）；
> 4. 金库先用自己的代币余额付换币款，**不够的部分从 0 地址铸出来**；
> 5. **没有“每个 NFT 只能换一次”的限制，也没有“只有首次换币才能铸币”的限制**。抽出来的 NFT 可以再次换币，再次换币同样先花金库余额、不足再铸（t184u 曾提出过限制，t185u 取消）。
>
> 已被 L 否决、仅作记录的备选：①“每个 NFT 一生只能换一次币”；②“只有首次换币可以铸币，再次换币只付金库余额”。这两条能让总量有硬上限（见 §10.7），但 L 认为“抽中再换成币的套利”是玩法，不是漏洞。

### 10.0 计分规则（L t186u）

- 一局的分数只有一条规则：**每吃到一颗食物 +1 分，没有任何别的加分项**。所以 `score == 吃到的食物数 == 换币时得到的代币枚数（×1e18）`。
- 身体长度 = 初始长度 3 + score。已对照引擎核实：`rules.py` 里只有 `apply()` 吃到食物时 `score += 1` 并且不缩短尾巴；`play()` 结束时若 `len(snake) != 3 + score` 会直接抛 `RuntimeError`；spec 里也写着“长度恒等于 3 + 分数”。所以长度不是独立维度，**不作为稀有度来源**（§9.2 的标签不使用长度）。

### 10.1 合约

- `HahaChainVault`：无管理员。构造函数里部署 `HAHA`（ERC-20，18 位小数，`name()`/`symbol()` 均为 `"HAHA"`）并记为唯一铸币者；金库持有被换进来的 HAT 和抽奖收来的 HAHA。
- `HAHA`：标准 ERC-20，**只有 `mint`，没有 `burn`**，只允许 Vault 调用 `mint`；无手续费、无黑名单、无钩子、不可暂停；支持 EIP-2612 permit（§16.1 Q10，已定）。**代币永远不会被销毁**（金库不烧代币），总量只增不减。
- 分数来源只有 `HahaChain.headerOf(id).score`，Vault 不接受外部传入的分数。
- 常量全部 immutable：`DRAW_PRICE = 44e18`（44 HAHA，L t190u 确认固定，不随金库均分浮动）、`MIN_VAULT_FOR_DRAW = 10`（严格大于，见 §10.4）、`MAX_DRAW_BATCH = 20`、`MAX_DRAWS_PER_HEIGHT = 100`、`MAX_SWAP_BATCH`（由 D 按 gas 实测定，§16.2）。

### 10.2 接口

```solidity
function swap(uint256 id, address to) external;                         // = swapBatch([id], to)
function swapBatch(uint256[] calldata ids, address to) external;        // NFT -> 代币，单向
function draw(uint256 n, address to) external returns (uint256 ticketId); // 付 n*44e18 HAHA，登记 n 次抽奖
function settle(uint256 maxDraws) external;                             // 任何人可调，按先后顺序结算，NFT 转给抽奖人

// 视图（给页面）
function liveCount() external view returns (uint256);       // 金库内 NFT 数
function reservedCount() external view returns (uint256);   // 已被未结算抽奖预留的数量
function liveScoreSum() external view returns (uint256);    // 金库内 NFT 的分数之和（页面算均分和期望）
function tokenBalance() external view returns (uint256);    // 金库代币余额
function isVaulted(uint256 id) external view returns (bool);
function vaultedIds(uint256 offset, uint256 limit) external view returns (uint256[] memory);
function quoteSwap(uint256[] calldata ids) external view returns (uint256 payout, uint256 fromBalance, uint256 minted);
function ticketOf(uint256 ticketId) external view returns (Ticket memory);
function nextTicketToSettle() external view returns (uint256);

event Swapped(address indexed owner, address indexed to, uint256 indexed id, uint16 score);
event BatchSwapped(address indexed owner, address indexed to, uint256 count, uint256 payout,
                   uint256 fromBalance, uint256 minted,
                   uint256 liveCountAfter, uint256 liveScoreSumAfter, uint256 tokenBalanceAfter);
event DrawCommitted(uint256 indexed ticketId, address indexed owner, address indexed to, uint256 n,
                    uint256 resolveHeight, uint256 availableAtCommit, uint256 paid);
event PrizeAwarded(uint256 indexed ticketId, uint256 drawIndex, uint256 indexed id, address indexed to);
event DrawSettled(uint256 indexed ticketId, bytes32 entropy, uint256 liveCountAfter, uint256 liveScoreSumAfter);

error EmptyBatch(); error BatchTooLarge(); error DuplicateId(uint256 id);   // ids 必须严格递增
error NotOwner(uint256 id); error ZeroTo();
error VaultTooSmall(uint256 available, uint256 n); // available < n + MIN_VAULT_FOR_DRAW
error HeightCapReached();      // draw：该 resolveHeight 的抽奖数已满
error NothingToSettle(); error NotYetResolved();
```

### 10.3 `swapBatch`（NFT → 代币）

1. `1 ≤ len ≤ MAX_SWAP_BATCH`；`ids` **严格递增**（`DuplicateId`，O(n) 查重，不用 mapping）；`to != 0`。
2. 每个 id 必须满足 `ownerOf(id) == msg.sender`（**不接受授权操作者代换**，攻击面最小）。
3. 把这些 NFT 用 `transferFrom` 拉进金库（HahaChain 是我们自己的合约，没有接收方回调）。每个 NFT 在金库的“槽位表”里追加一个新槽（见 §10.4），`liveCount++`，`liveScoreSum += score`。
4. `payout = Σ score × 1e18`。`fromBalance = min(tokenBalance, payout)`，`minted = payout − fromBalance`。**先从金库自己的余额付**，不够的部分才 `mint(to, minted)`。付款发生在 NFT 入库、计数更新之后。
5. 整批原子：任意一项失败整批回滚。整个合约 `nonReentrant`。
6. **0 分 NFT 可以换**（L t181u）：得到 0 枚代币，NFT 进金库，成为抽奖奖品池里的一个“空奖”。页面必须醒目提示：换币要把这枚 NFT **送进抽奖池**。
7. **任何一次 `swapBatch` 只要铸了币，执行完之后金库代币余额一定是 0**（因为先花光余额才铸），这是一条不变式（§13.3）。

### 10.4 抽奖：先登记，用下一批 Haha Chain 的 PoW 产物开奖

**为什么不能“抽的那一刻就开奖”**：任何同块可见的随机数（`blockhash`、`prevrandao`、`block.timestamp`）都能被合约调用方先模拟再决定要不要发交易；开奖必须用抽奖人**登记时无法知道**的数据。L 的方案是用 Haha Chain 自己的区块产物，本文照此设计，并补了几处必须的细节。

**登记 `draw(n, to)`**

1. `1 ≤ n ≤ MAX_DRAW_BATCH`（已定为 20，D 若因 gas 需要只能调低不能调高），`to != 0`。
2. **库存下限（L t191u）**：设 `available = liveCount − reservedCount`（尚未被未结算票预留的 HAT 数量），常量 `MIN_VAULT_FOR_DRAW = 10`。规则是：**每预留 1 次抽奖之前，都必须满足 `available > 10`**。一批 `n` 次连续预留时，最紧的一步是预留第 n 次之前，即

   ```
   available − (n − 1) > 10
   ⇔  available ≥ n + MIN_VAULT_FOR_DRAW
   ⇔  登记成功之后，至少还剩 10 枚未预留的 HAT
   ```

   例子：`available = 11` 时，`draw(1)` 通过（剩 10），`draw(2)` 回滚；`available = 10` 时，任何 `draw` 都回滚；`available = 15` 时，最多 `draw(5)`。不满足则 `VaultTooSmall(available, n)` 回滚，**不排队**。
3. `resolveHeight = tip + 2`（见下，**不是**下一块；两窗大约 20 分钟）。该高度已登记的抽奖数 + n 不得超过 `MAX_DRAWS_PER_HEIGHT`（已定为 100），否则 `HeightCapReached`。
4. 把 `n × 44e18` HAHA 从调用者拉进金库（**留在金库，不销毁**，也不是转给谁）。
5. 记一张票：`Ticket{ owner, to, n, resolveHeight, availableAtCommit = liveCount − reservedCount, settledDraws = 0 }`，`reservedCount += n`。**预留保证“登记过的抽奖一定有 HAT 可发”**：只有结算能把 HAT 取出金库，且 `liveCount ≥ reservedCount` 始终成立；再加上第 2 步，未预留库存在登记后仍 ≥ 10。

**为什么是 `tip + 2`**：登记时 `tip + 1` 的窗口正开着，链上已经能看到该窗口里的最优 share，也就能大致推出这一块的开奖熵。窗口 `tip + 2` 要等 `tip + 1` 封块后才能开始挖，所以登记时它的熵没人知道。代价：开奖延迟 2 个窗口，大约 **20 分钟**（2 × 1333 个 BSC 块 × 0.45 秒）。

**开奖熵 `drawEntropy_k`**（封块时写进头部，永久保存）

```
drawEntropy_k = keccak256(abi.encode(DOMAIN_DRAW, k, prevBlockHash_k, winningShareHash_k))
```

- 它来自这一块的 **PoW 产物**（赢家那份 share 的哈希，以及上一块哈希），所以属于“用 Haha Chain 的 blockHash 开奖”。
- **故意不用整个 `blockHash`**：`blockHash` 里有 `shareCount`、`windowStart/End`，赢家可以靠多交几个无关紧要的“依次变好”的 share、或者拖到不同的窗口再交，白白多出许多可选值。`winningShareHash` 是整个窗口的**最小值**，赢家没法凭空挑，只能整体隐瞒。（头部里单独存 `drawEntropy`，见 §4.2、§4.4；`blockHash` 公式不变。）
- **不用 BSC 的 `blockhash`**：谁提交 `finalize` 谁能选时机，每个 BSC 块都是一次免费重抽；也不依赖 256 块回看限制。

**结算 `settle(maxDraws)`**：任何人可以调，**严格按 `ticketId` 先后顺序**，每票每次抽奖：

```
require tip >= resolveHeight                    // 否则 NotYetResolved（链没出块就一直等，见下）
e = headerOf(resolveHeight).drawEntropy
for d in 0..n-1:                                // d 为本票内已抽的数量
    remaining = availableAtCommit - d
    j  = uint256(keccak256(abi.encode(DOMAIN_DRAW_PICK, e, ticketId, d))) % remaining
    id = 金库里“第 j 个仍在库的槽位”的 tokenId  // 按槽位下标升序数；见下
    从金库移除该槽位；reservedCount--; liveCount--; liveScoreSum -= score
    vault.transferFrom(vault, to, id)           // 非 safe，不触发接收方回调
```

**槽位表（让结果与“谁在什么时候结算”无关）**

- 金库内部维护一个**只追加**的槽位表：每个入库 NFT 占一个新槽，出库时槽位变成“空”，**槽位下标永不复用**。用树状数组（Fenwick）记录每个槽是否仍在库，这样“第 j 个仍在库的槽”是 O(log n) 查询。D 可以换别的结构，**只要满足下面的确定性性质并通过 §13.4 的测试**。
- **确定性性质**：一张票的结果只取决于 ①它登记时的槽位前缀，②开奖熵，③排在它前面的票。**不取决于**结算人是谁、什么时候结算、后来有谁换币入库。原因：之后入库的 NFT 占的是更靠后的槽，而“第 j 个仍在库的槽，j < availableAtCommit − d”只会落在登记时的前缀里；排在前面的票只会从更小的前缀里取走 NFT，并且按固定顺序处理。
- 否则就会出现这种攻击：抽奖人在开奖熵出来之后，用自己的 NFT 换币入库来改变 `liveCount`，从而改变结果，几乎零成本地“重抽”。上面的设计把这条路堵死了。
- `j` 是对 `remaining` 取模，`remaining ≤ 2^20` 而哈希是 256 位，取模偏差小于 2^-230，可以忽略。每次抽奖等价于**不放回的均匀抽样**。

**没有新块时（L t191u 确认：不退款）**：`settle` 返回 `NotYetResolved`，票一直保留，**没有超时作废、没有退款**。熵在封块时永久写进头部，晚多久结算都一样，也就没有 256 块 `blockhash` 过期问题。如果 HahaChain 永远不再出块，这些票就一直等——但那时整条链也已经停了。窗口顺延和难度放宽（§6.3、§6.4）保证只要还有人挖就会出块。

不退款的理由：一旦 `resolveHeight` 封块，开奖熵就公开了。若允许“超时退款”，抽奖人可以先看结果，再决定要不要撤销，等于在熵泄露之后拥有一次放弃期权，破坏公平。确定性结算也不允许把已经占用的预留随意见撤。

**矿工/赢家操纵分析（开奖熵 = 第 `resolveHeight` 块赢家的 share 哈希）**

| 手段 | 能做到什么 | 代价与上限 |
|---|---|---|
| 赢家在多个能赢的 share 里挑一个 | 得到第二个可选熵 | 需要同时拥有窗口里最好的两个 share，概率约 p²（p 为其算力占比）。只有两个选项，不是任意重抽 |
| 赢家整体隐瞒（不交） | 换成第二名当赢家，熵改变 | 损失这一块的 NFT 奖励，并且需要第二名恰好赢；窗口里没有别的 share 时会顺延，进入新窗口，熵彻底重算，但赢家也失去这块 |
| 靠 `shareCount`、窗口时间制造不同熵 | —— | **熵里不含这些字段，无效** |
| 拖延 `finalize` | —— | 熵在窗口结束时已定，拖延不改变它 |
| 其它矿工抢先 | —— | share 绑定了发送者地址，抢跑无效 |
| BSC 出块方 | —— | 熵不含 BSC 的任何随机量 |

**上限**：攻击者最多多出 1 个可选结果（概率 p²）或者放弃一块奖励换取改变结果（概率 p）。所以只要“同一高度上被抽奖影响的总奖品价值”小于“放弃一块的奖励 + 少量成本”，攻击就不划算。因此加了 **`MAX_DRAWS_PER_HEIGHT = 100`**（已定）来限制**一个熵暴露的总价值**。这是无法根除的风险，只能压低；要如实告诉用户。

### 10.5 经济模型：抽奖期望、套利、通胀风险

**实测分数分布**（逐步执行语义，真实 int8 推理；L 给的 1,000 局口径，加上 B 为稳妥又补跑到 7,000 局，同一批 test-v2 种子 0–6,999）：

| 指标 | 1,000 局 | 7,000 局 |
|---|---|---|
| 平均分 μ | **42.133** | **42.577** |
| 中位数 | 42 | 44 |
| 标准差 | 21.43 | 21.01 |
| P(score > 44) | 46.7% | 48.0% |
| E[score − 44 \| score > 44] | 16.96 | 16.46 |
| 44 − μ（每次抽奖的“庄家优势”） | 1.867 枚，约 4.2% | 1.423 枚，约 3.2% |
| 0 分局占比 | 0.4% | 0.21% |

（官方的 43.95 是 200 个种子的评测值，偏易；1,000 和 7,000 局都低于它。所以 44 这个价格**略高于自然产出的平均分**，但相差不到 1 个标准差的 10%，7,000 局的样本里有近一半的局高于 44。）

**一次“抽一个再换回代币”的循环**（L 认为这是玩法）：付 44，拿到金库里随机一个 NFT，分数为 s；再换币得到 s 枚。净收益 `s − 44`。这个 NFT 又回到金库，金库的 NFT 集合不变。

- **每个循环的期望 = μ_vault − 44**，其中 `μ_vault = liveScoreSum / liveCount`（视图直接可读）。批量抽奖不改变期望，只降低方差。
- 如果 `μ_vault < 44`：循环平均亏钱，金库的代币余额在增加。
- 如果 `μ_vault > 44`：循环平均赚钱，赚的钱先从金库余额里出（先花光余额，见 §10.3），**余额花光后由铸币补足**。此时长期平均每个循环铸币约 `μ_vault − 44`。因为没有“只能换一次”的限制，也没有“只有首次换币能铸币”的限制，**总量没有上限**。这是 L 明确接受的设计，靠经济手段而不是合约限制来控制。
- **买入的真实价值**：抽到的 NFT 在金库外的底价约等于它的 score（随时可以换成 score 枚代币），所以抽奖的“真实期望”仍是 `μ_vault − 44`，再加上稀有标签带来的溢价。

**L 的判断（t187u）：持有人会把高分 NFT 留在手里，金库会偏低分。** 用实测数字看，如果金库里只有 score ≤ 44 的 NFT，平均分约 26.1，每抽一次平均“亏”约 17.9 枚代币的底价，不会触发通胀；抽奖的价值主要来自**特征稀有度**（§9.2.6 已证明它与分数几乎无关）。

**风险（要对 L 和用户说明）**：如果换币的人**有选择地**只换高分 NFT（比如急需流动性的人），`μ_vault` 会涨过 44，抽奖变成正期望，套利者会连续抽、连续换，金库余额被抽干之后开始铸币通胀。合约里没有任何手段阻止这件事（也不设管理员）。应对只能靠信息和市场：

- **页面必须实时显示**：金库平均分 `μ_vault`、每次抽奖的期望 `μ_vault − 44`（超过 0 用红色警告）、金库里的 score 分布直方图、金库里分数最高的 NFT 列表、金库代币余额、总量与流通量（§15.1）。
- 已被否决的参数化备选（§16.1 Q18）：抽奖价格写成 `max(44, ⌈μ_vault⌉)`，让期望永远不为正。L 已定价格**固定 44 HAHA**，只用页面展示实时期望，不在合约里浮动。

**金库怎么冷启动（无预留、无承诺）**：

- 只能通过正常的 `.ai` PoW 挖矿得到 HAT，再由持有人自愿调用 `swapBatch` 放进金库。**没有预留、没有管理员铸造函数、没有任何特殊入口，也没有任何地址负有入库义务。** 谁持有 `.ai`，谁都可以挖、都可以换，规则完全相同。
- 换进金库的人会拿到 HAHA（来自金库余额或缺口铸造），**不是免费的**。
- 未预留库存 ≤ 10 时，`draw` 会回滚（`VaultTooSmall`）。上线初期需要有人自愿先换进至少 11 枚未预留的 HAT，抽奖才能开张。这不是谁的任务，只是机制上的前提。

### 10.6 代币总量会计与不变式（D 必须做成 invariant 与 fuzz 测试，任何一条失败都不能部署）

**记号**：`T` = `totalSupply`，`V` = 金库代币余额，`D` = 已付款的抽奖次数（累计，每次抽奖 44e18），`Don` = 直接转进金库的代币（捐赠），`S_all` = 所有换币事件的分数之和（同一个 NFT 每次换币都算一次），`B` = 金库从自己余额里付出的代币累计，`Mn` = 累计铸币量。

**推导**（没有任何销毁）：
- 每次换币：`payout = fromBalance + minted`，所以 `1e18 × S_all = B + Mn`；
- 金库余额：`V = 44e18 × D + Don − B`（只有抽奖和捐赠收进来，只有换币付出去）；
- 总量：`T = Mn = 1e18 × S_all − B`。

联立得到：

- **I1（记账恒等式）**：`T + 44e18 × D + Don == 1e18 × S_all + V`。
- **I2（流通量）**：`T − V == 1e18 × S_all − 44e18 × D − Don`。这里 `T − V` 是金库之外的代币，包括丢进黑洞地址的。
- **I3（总量单调）**：`T` 只增不减；`T == Σ 所有 Mint 事件`；`T ≥ V ≥ 0`；没有任何函数能销毁代币。
- **I4（只有缺口才铸币）**：任何一次 `swapBatch` 只要铸了币，执行后 `V == 0`；没有铸币时 `V_after = V_before − payout`。
- **I5（NFT 账）**：
  - `HahaChain.balanceOf(VAULT) == liveCount`；
  - `liveCount == 槽位表里“仍在库”的槽数`；
  - `liveScoreSum == Σ_{仍在库} headerOf(id).score`；
  - 对每个 id：`ownerOf(id) == VAULT ⇔ isVaulted(id)`；
  - NFT 只通过 `swapBatch` 进库，只通过 `settle` 出库。
- **I6（预留）**：`liveCount ≥ reservedCount`；`reservedCount == Σ_{未结算的票} (n − 已结算次数)`。
- **I7（抽奖守恒）**：每次抽奖恰好发出 1 个 NFT；每张票最终发出恰好 n 个，互不重复；票严格按 `ticketId` 顺序结算。
- **I8（余额守恒）**：`Σ 所有地址余额 == T`。
- **I9（硬性上限的缺席）**：这里**没有** `T ≤ 1e18 × Σ 首次换币分数` 之类的上限，测试里不要加（备选方案才有，见 §10.7）。

**偿付性说明（回应 L 的担心）**：这个设计里没有“赎回”，也就没有“赎不回”的偿付问题：代币不对应任何单个 NFT 的所有权。总量由 I1/I2 精确记账；任何一枚代币的来源要么是金库余额、要么是缺口铸币。只有 bug 才会破坏这些恒等式（重入、NFT 没入账就出库、分数读错、槽位表计数错），所以 I1–I8 全部是强制测试项。

### 10.7 被否决的备选（仅记录）

- **备选 A：每个 NFT 一生只能换一次币**（flag 按 tokenId 存）。效果：抽出来的 NFT 不能再换币，抽奖变成纯收藏品抽奖；总量有硬上限 `T ≤ 1e18 × Σ(每个 NFT 的分数)`。L 否决。
- **备选 B：任何 NFT 都可以再次换币，但只有首次换币可以铸币，再次换币只能花金库余额**（余额不够就回滚或排队）。效果：总量 `T ≤ 1e18 × Σ 首次换币分数`；期望为正时套利者只能抽干余额，不会通胀。L 否决（t185u）。
- 若 L 将来改主意，Vault 只需增加一个 `swappedBefore[id]` 位和相应分支；本文的槽位表、抽奖、事件都不用改。

### 10.8 其他攻击面

| 风险 | 说明 / 处理 |
|---|---|
| 指定想要的 NFT | 不可能：抽奖是均匀随机，熵在登记时没人知道。但**扫货**会受到 `MIN_VAULT_FOR_DRAW` 限制：未预留库存不能抽到只剩 10 枚或更少，所以不能把金库抽空。`MAX_DRAW_BATCH` 和 `MAX_DRAWS_PER_HEIGHT` 另外限制单次/单高度的规模 |
| 开奖后换币入库改结果 | 已由槽位表的确定性性质堵住（§10.4），测试见 §13.4 |
| 登记后别人先结算 | 结果只取决于登记时的前缀、熵和排在前面的票，不取决于谁结算、何时结算 |
| 占位刷满 `MAX_DRAWS_PER_HEIGHT` | 攻击者付 44×N 代币会换回 N 个随机 NFT，没有损失，只造成一个高度的抽奖被挤占；下一高度恢复。属于低成本骚扰，接受 |
| 用 0 分 NFT 稀释奖池 | 任何人都可以把 0 分 NFT 换进来，拉低 `μ_vault`，并换到 0 枚代币。因为 0 分局是正常出块产物（L 已定），只能接受；页面显示分布 |
| 重入 | 本模块没有 `safeTransferFrom`、没有 ERC-777 钩子、代币合约是我们自己的无钩子 ERC-20；所有入口 `nonReentrant`；NFT 转出用 `transferFrom` |
| 抽奖接收方是合约且不能持有 NFT | NFT 会卡在那个地址里，属于调用者自己选的 `to`；合约不做回调以保持原子性和确定性 |
| 直接把 NFT 转进金库 | `HahaChain._update` 拒绝 `to == VAULT && msg.sender != VAULT`（`TransferToVaultOnlyViaSwap`），所以金库里不会有账外 NFT；Vault 的地址要在 `HahaChain` 构造时就确定（CREATE2 预计算，或由 `HahaChain` 构造函数部署 Vault，D 选其一） |
| 直接把代币转进金库 | 允许，视为捐赠，进入 `V`；记账用 `Don`（I1/I2） |
| 数据结构 DoS | 槽位表只增不减，树结构必须支持至少 2^32 个槽（稀疏存储，不能预分配）；单笔 `swapBatch` 的 gas 随批量线性增长，`MAX_SWAP_BATCH` 由 D 按实测定（必须 < 16,777,216 × 70%） |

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
| 11.7 | MEV 与 BSC 出块方审查 | 出块方或构建者可以在窗口末尾审查或者重排 share，影响谁当选。缓解：窗口按 BSC 块号算，窗口约 10 分钟（1333 块，§16.1 Q4 / t192u），矿工可以早提交。无法根除，要如实说明 |
| 11.8 | BSC 重组 | BSC 有快速终局（约 2 块）。终局之前，Haha 块的内容可能因为重排而改变赢家，但不会出现假块。索引器在 BSC 终局前把块标成“未确认” |
| 11.9 | 女巫攻击（多个 `.ai`） | 见 §8.4。按 aiId 惩罚，加上 `.ai` 发放门槛，但不承诺绝对防住 |
| 11.10 | DoS：share 垃圾交易 | 有准入 target（均衡约 64 笔 / 10 分钟），重复 shareHash 拒绝，每窗最多计入 256；存储仍是 O(1) 加一个 `usedShare` 映射 |
| 11.11 | DoS：大块 calldata | 动作序列 ≤ 3,150 字节，蛇身 ≤ 2×974 字节，总量有上限 |
| 11.12 | 活性：没人交证明 | 任何人都能证明（种子公开、过程确定）；B 运行公开的证明服务作为兜底（不被信任，只提供便利）；最后还有硬核 Runner，不依赖 SP1 |
| 11.13 | 活性：没人挖 | 窗口自动顺延，每顺延一次门槛放宽 4 倍（§6.3、§6.4）；仿真表明算力降到 0 再回来，第一块就能封上，不会卡死 |
| 11.14 | 证明重放到别的高度或别的链 | publicValues 里有 `chainId`、`chain`、`height`、`prevGameHash`；同一高度封块后会报 `AlreadySealed` |
| 11.15 | 金库重入 | 本模块没有 `safeTransferFrom` 和接收方回调；所有入口 `nonReentrant`；NFT 转出一律用 `transferFrom`；代币是自己的无钩子 ERC-20。用恶意接收合约、恶意代币接收地址做测试（§13.4） |
| 11.16 | ERC-721 回调 | HahaChain 禁止把 NFT 直接转进金库（§10.8，`TransferToVaultOnlyViaSwap`）；`_safeMint` 铸给赢家时，如果赢家是合约，会触发回调，所以 `finalize` 要先写完全部状态再 mint，并加 `nonReentrant` |
| 11.17 | 整数溢出 | Solidity 0.8 默认检查，`hEff` 用 mulDiv 并饱和；guest 用 i64 加断言（§3.3） |
| 11.18 | zkVM 或电路漏洞 | 版本锁定 v6.1.0，guest 和输入格式开源，三端等价测试。不能暂停，只能迁移（§5.5） |
| 11.19 | 规则实现分叉（Python / JS / Rust / Solidity） | §3.1 的快进问题就是实例。规范以“逐步执行”为准，四端用全量轨迹哈希做比对（§13.6） |
| 11.20 | 抽奖开奖熵被操纵 | 熵 = `winningShareHash` 与 `prevBlockHash` 的哈希，登记时用 `tip+2` 保证不可知；赢家最多有 p² 概率多一个可选结果，或放弃一块奖励换一次改变；用 `MAX_DRAWS_PER_HEIGHT` 限制单个熵暴露的价值。详见 §10.4
| 11.21 | 开奖后用换币入库改变结果 | 槽位表只追加，结果由“登记时前缀 + 熵 + 前面的票”决定，与结算人、时间无关（§10.4，§13.4 专项测试） |
| 11.22 | 金库平均分高于 44 时的套利与通胀 | 无合约限制（L t185u 决定）；页面实时显示 `μ_vault` 和每次抽奖期望；风险与应对见 §10.5 |
| 11.23 | 靠额外算力“买”稀有标签 | `V_*`（blockHash 形态）、`P_LUCK_*` 可以通过更多 PoW 换来：成本约等于该标签的 1/p 倍工作量；`gameHash`、高度、对局类标签无法靠算力获得。对 `V_BLOCK_*` 这类仅靠运气/算力的标签，权重按理论频率取，不对外宣称“不可刷” |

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
| `swapBatch`（每个 NFT） | 12 万–20 万（NFT 转移 + 槽位表追加与树更新 + 读分数 + 代币转账/铸造） | 每个 NFT 0.000006–0.00001 | 约 $0.003–0.005 |
| `draw(n)` | 约 15 万 + 每次抽奖 3 万 | 0.0000075 + 每次 0.0000015 | 约 $0.004 + $0.0007/次 |
| `settle`（每次抽奖） | 10 万–25 万（树上查第 j 个、移除、NFT 转出、事件） | 每次 0.000005–0.0000125 | 约 $0.0025–0.006 |

以上三行都是**估计**，D 按实测定稿，并据此定 `MAX_SWAP_BATCH`、`MAX_DRAW_BATCH`、`settle` 的 `maxDraws` 上限。

- 链上成本比：平均一局硬核约 0.67–0.72 BNB，证明模式约 0.00003 BNB，相差 **2 万倍以上**。
- 链下证明成本：GPU 电费或云 GPU 时间，按 §5.4 估计，M1 实测后补充。

---

## 13. D 的测试计划（全部必须通过，CI 跑全套）

### 13.1 单元测试（Foundry）
- 构造：HahaAgent 的 modelHash 不等于 `0xd7751b…` 时 revert；各 immutable 读回正确；窗口 1 已经打开。
- `submitShare`：
  - 非 `.ai` 地址 revert；三种注册表不一致（handleOf 有值但 ownerOfHandle 不同、ownerOf 不同、注册表 revert）都要 revert；
  - share 在 target 以上 revert；重复 shareHash revert（`ShareAlreadyUsed`）；窗口已满且未刷新最优 revert（`ShareWindowFull`）；低于门槛但不是最优的 share **应当接收**并增加 `shareCount`；
  - 窗口结束后提交 revert；带惩罚的 `hEff` 计算正确，饱和也正确。
- `finalize`：§5.3 的每一项检查都要有一个负面用例，单独篡改 publicValues 的每个字段，必须对应到准确的错误；还有错误 vkey、错误证明字节、用别的高度的证明、已封块、窗口未结束、0 share。
- 窗口顺延和 target 每次放宽 4 倍的懒计算（跨 1、2、10 个窗口），**不用时间戳**，只用 `block.number`。
- 重新调整 target：升、降、夹紧 4 倍的两侧、`shareCount = 64` 时不变、`shareCount = 0` 走空窗分支而不是除零；从高门槛空窗放宽后，低算力也能提交。
- `recentWins` 环形缓冲在第 N 块边界的行为。
- ERC-721：tokenId = 高度；禁止直接转入 Vault；`tokenURI` 能正确输出。
- Vault/Token（§10）：`swapBatch` 的每条语义（`EmptyBatch`、`BatchTooLarge`、`DuplicateId`（非严格递增）、`NotOwner`、`ZeroTo`、0 分 NFT 换币得 0 HAHA、批量付款顺序：先花金库余额再铸缺口、余额为 0 时全部铸造、余额足够时不铸造）；`draw`（`VaultTooSmall` 在 `available` 为 0、10、11、15 且 `n` 为 1、2、5、6 时的边界，成功后未预留库存 ≥ 10，`HeightCapReached`，预留计数，价格精确为 44e18，代币留在金库而不是被销毁）；`settle`（`NotYetResolved`、严格先后顺序、`NothingToSettle`、一票多抽不重复）；`HAHA` 只有 Vault 能铸造、没有任何销毁入口；直接转 NFT 进金库被拒；捐赠代币进金库的记账。

### 13.2 模糊测试
- 随机 nonce、矿工、target，与 Python 参考实现的 `shareHash` 和抽签结果比对。
- 随机篡改 publicValues 的字节，必须全部 revert。
- 随机长度、随机顺序、随机持有人的 `swapBatch` / `draw` / `settle` 序列；随机 `ids`（含重复、乱序、不属于调用者的 id）必须全部回滚且不改状态。

### 13.3 不变式测试（handler 随机调用：挖矿、封块、换币、抽奖、结算、代币转账/捐赠、转给黑洞地址）
- §10.6 的 I1–I8（**强制**，ghost 变量记录 `D`、`Don`、`S_all`、`B`、`Mn`；I9 说明不要加硬上限）。特别检查 I1/I2 恒等式、I4（铸币后金库余额为 0）、I5/I6（NFT 账与预留计数）。
- 链连续：每一个 h ≤ tip，都满足 `headerOf(h).prevBlockHash == blockHashOf(h-1)`、`seedOf(h)` 符合 §4.1、`blockHashOf(h)` 能被重新计算出来。
- 每个高度最多封块一次；`tip` 单调递增，每次只加 1。
- NFT 总量 == tip。

### 13.4 重入与恶意合约
- 赢家是会在 `onERC721Received` 里回调 `finalize`、`submitShare`、`swapBatch`、`draw`、`settle` 的合约。
- 抽奖的 `to`、换币的 `to` 是恶意合约：由于转出用 `transferFrom` 且代币无钩子，不会触发回调，测试要证明这一点；`to` 是不能接收 NFT 的合约时 NFT 留在那里，金库状态仍然正确。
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
- `forge snapshot` 固定基线，`submitShare`、`finalize`、`swapBatch(1/10/MAX)`、`draw(1/MAX)`、`settle(1/10/MAX)`、`Runner.step` 都要有上限断言。
- `MAX_SWAP_BATCH` 和 `settle` 的单笔 `maxDraws` 由实测确定：最坏情况（每个 NFT 冷存储、树的每一层都新写）≤ 16,777,216 × 70%。`MAX_DRAW_BATCH` 已定为上限 20，若实测超气只能调低。树结构要在槽位数达到 10 万、100 万、2^32 稀疏下各测一次 gas。

### 13.8 仿真（链下，Python 或 Foundry 脚本）
- 抽签与惩罚：设算力分布，例如一家 50% 加 10 家各 5%，模拟 10,000 块，输出每家的实际胜率，和不加惩罚时对比。结果写进测试报告。
- 难度与间隔（对应 §6.4.1）：Foundry 或 Python 都要覆盖算力突增 10 倍、突降 10 倍、算力降到 1%、完全离开再回来；断言难度两侧都能动、每块夹紧 4 倍、空窗放宽、不会卡死、有算力时间隔等于 `WINDOW_BLOCKS`（1333）、任何调节和开关窗都没有读 `block.timestamp`。


### 13.9 测试网
- BSC 测试网先部署全套（测试网上没有 `.ai` 的话，用 mock 注册表，并在报告中注明），至少连续出 200 块：
  - 10% 的块走 Runner（短局）；
  - 包含 0 share 顺延、0 分局、通关局（用测试种子创世，或者直接用通关种子做 fixture）。

### 13.10 抽奖与金库专项测试（强制）
- **预留与不空池**：随机序列下 `liveCount ≥ reservedCount` 始终成立；`draw` 成功后，对应票结算时一定能发出 NFT（不会出现“登记了但没有 NFT”）。成功的 `draw(n)` 之后 `available ≥ 10`；`available ≤ 10` 时任何 `n` 都回滚；`available = 11` 只允许 `n = 1`。
- **确定性（最重要）**：同一状态、同一熵下，对同一批票用不同的结算顺序粒度（一次结算全部、每次结算 1 个）、不同的结算人、在结算前插入任意 `swapBatch` 换币入库，**每张票得到的 NFT 必须完全相同**。同时验证：不同票的结果不依赖谁先调用 `settle`。
- **先后顺序**：票严格按 `ticketId` 结算，不允许跳票；`settle(maxDraws)` 在中途因 gas 上限停下后下次能从断点继续，不重复、不漏发。
- **公平性（统计）**：固定一个有 N 个 NFT 的金库（N = 10、100、1,000），用 10⁵–10⁶ 个不同熵各抽一次，每个 NFT 被抽中的次数做卡方检验（p > 0.001），并检查 n 次不放回抽样没有重复。检验放在 Foundry fuzz 里用 Python 参考实现（B 提供）逐位比对结果。
- **不可预知**：登记高度 `tip + 2` 的票，在登记时无法从链上数据算出结果；测试验证 `tip+1` 窗口里的任何 share 状态都不会改变这张票的熵。
- **操纵上限**：模拟赢家有两个都能赢的 share 时，两个结果都合法、都可被验证；`shareCount`、窗口时间、`finalize` 的时机改变不会改变 `drawEntropy`。
- **熵永久保存**：封块后任意晚结算，结果不变；没有 256 块回看依赖。链停止出块时 `settle` 回滚 `NotYetResolved`，恢复出块后可继续。
- **单向性**：不存在任何路径让代币换回指定 NFT；金库之外的任何地址不能把 NFT 取出金库（除 `settle` 外）。
- **0 分 NFT**：换币得 0，进入奖池；被抽中时正常发出。

### 13.11 标签测试
- 每个标签至少一个正例和一个反例；边界值（score = 29/30、44、89/90、99/100，steps = 99/100、2999/3000，高度 = 1、10、100、1000、2^n、回文/连号边界）逐个测。
- 与 Python 参考实现（`tools/tagdefs.py`）在 7,000 个固定种子上逐位比对 `tags` 位图；高度类标签对高度 1–100,000 全部逐位比对；哈希类标签用固定向量。
- `firstTags` 的首发语义：同一标签第二次出现时对应位为 0；`seenTags` 单调只增。
- 权重表、阈值表是常量，哈希与部署说明一致；`traitPoints` 与 `Trait Tier` 的视图函数对 §9.2.6 的边界（7/8、14/15、23/24、33/34、49/50）正确。
- 修改任何证明输出（`ExtraStats` 各字段）都会导致证明验证失败或 `gameHash` 不符。

---

## 14. 部署

1. 冻结 guest 程序，发布 `PROGRAM_VKEY`，代码和构建方法在 GitHub 上开源，可复现构建。
2. 主网部署顺序：`HahaChainRenderer` → `HahaChainRunner`（可选）→ `HahaChain`（构造时部署 Vault 和 Token，或者用 CREATE2 预先算地址）。所有参数 immutable，部署交易参数全部公开。
3. BscScan 验证全部开源。部署者地址对合约没有任何特权，部署完就和普通地址一样。
4. 部署前检查清单：构造参数逐项核对（verifier 地址、vkey、注册表、HahaAgent、GENESIS_SEED、窗口参数）；分叉测试复跑一遍；L 书面同意。
5. 不涉及服务器 IP、私钥或其他密钥。部署私钥只在 D 本机，不进仓库、不进文档。

---

## 15. 分工与里程碑

决策人是 **L**。B 是 CTO，负责分配和评审。HahaChain 的全部新工作都在私密库根目录的 `hahachain/` 下进行，**不要**改已有的 `src/hahachain/`（那是已部署的 HahaAgent 模型合约）。分支命名：`hahachain/d-<topic>`、`hahachain/c-<topic>`、`hahachain/b-<topic>`，PR 只动 `hahachain/` 以及为修快进语义而明确授权的 `HahaAgent/rules.py` 与官网 `js/hahaagent-engine.js`（仅 C 在 B 说明的范围内改这两处）。

### 15.0 谁负责什么

| 人 | 职责 | 主要目录 | 第一批交付 |
|---|---|---|---|
| **D** | 全部合约和全面测试：单元、模糊、不变式、重入、分叉、等价性、抽奖专项、标签、gas（本文 §6、§10、§13） | `hahachain/contracts/` | Foundry 工程骨架、接口和错误与本文一致、§13 测试脚手架；随后 5 个合约 + 测试网 200 块（M2） |
| **C** | 小活和重复性工作：索引器事件与数据管道；按 Q14 修正 `HahaAgent/rules.py` 和官网 `js/hahaagent-engine.js` 的循环快进（改为逐步执行，与 §3.1 一致），并做回归；用 ≥ 2 万局重跑标签频率、权重和 Trait Tier 阈值；i18n、截图、`sitemap.xml`、`skill.md`、文档中英文同步、fixture 整理 | `hahachain/indexer/`，以及上面两处已有文件的修正 PR | 快进修正 PR；索引器按 §6.1 / §10.2 / §15.1 的事件落库；2 万局标签统计 |
| **B** | 证明程序与工具（SP1 guest、`haha-prove`、四端等价、标签参考实现）、HahaChain 浏览器页面、方案评审与分工 | `hahachain/prover/`、`hahachain/web/` | M1 证明工具与实测；M3 页面 |
| **L** | 拍板、主网部署许可 | — | — |

任何人有问题先问 B 或 L，不要直接改别人负责的目录里的接口。

### 15.1 里程碑

| 里程碑 | 负责人 | 内容 | 交付 |
|---|---|---|---|
| M0 | C（B 评审） | 修正 `rules.py` 和官网 JS 的快进语义；发布逐步执行语义下的基准；用 ≥ 2 万局重测标签频率、权重和 Trait Tier 阈值 | 修正 PR + 统计报告 |
| M1 | B | SP1 guest（含 `ExtraStats`）+ 证明 CLI（`haha-prove <height>`）；周期数和证明时间实测；3 份证明 fixture；四端等价工具；标签参考实现（Python/Rust/JS） | 工具库 + 实测报告，替换本文所有“估计” |
| M2 | D | 5 个合约 + §13 全部测试 + 测试网 200 块 | 合约 PR + 测试报告 + gas 报告 |
| M3 | B（C 做索引器） | 索引器 + HahaChain 页面（导航栏新增）+ NFT 页；公开证明服务 | 页面上线（测试网数据） |
| M4 | D + B（L 同意后） | 主网部署、创世 | 地址公布 |

### 15.2 HahaChain 页面（B 做）需要的数据，D 要保证事件里有

- **区块条**（类似 mempool.space 的上方色块）：
  - 已封块用 `BlockSealed` 和 `GameProven`，显示高度、分数、赢家 handle、share 数、工作量、时间；
  - 正在进行的窗口用 `WindowOpened` 和 `currentWindow()`，显示剩余 **BSC 块数**以及按 0.45 秒换算的大约分钟数（目标约 10 分钟一块，不用链上时间戳做倒计时）、当前 `shareCount` / `TARGET_SHARES`（64）、当前 `shareTarget`、上一块难度是升还是降、当前领先者。空窗顺延时明确标出“已放宽门槛、窗口延长”。
- **“一块一笔”方块图**：每个 `ShareSubmitted` 对应的交易是一个小方块。
  - 大小 = 回执里的 `gasUsed`，对应 mempool.space 的 vB；
  - 颜色默认按 `effectiveGasPrice`（费率）。BSC 目前几乎所有交易都是 0.05 gwei，颜色可能全都一样，所以提供切换：按 share 质量 `log2(2^256/h)` 着色。
  - “进下一块” = 当前约 10 分钟窗口里已上链的 share，最优的高亮；
  - “排队” = 还没上链的交易（仅在能观察到 BSC 待处理交易池时，尽力显示，标“未确认”），加上已经可以算出的下一局种子和预演（标“本地预演，未证明”）。
- **NFT 区**：`tokenURI` SVG，回放用 `actionsPacked`，“用链上合约核对这一步”沿用现有实现。
- **金库区**（必须做）：
  - 实时指标：金库内 NFT 数、金库平均分 `μ_vault = liveScoreSum / liveCount`、**每次抽奖的期望 `μ_vault − 44`**（大于 0 红色警示）、金库代币余额、代币总量与流通量（`T − V`）；
  - 金库内 NFT 的 score 分布直方图、**分数最高的 NFT 列表**、**Trait Tier 最高的 NFT 列表**、**金库里各标签的数量与稀有度分布**；
  - 记账恒等式 I1/I2 的实时校验（由事件重算，不一致时红色报警）；
  - 抽奖票状态：待开奖票数、预留数、未预留库存 `available`（≤ 10 时标明暂停抽奖）、每张票的开奖高度（`resolveHeight = tip+2`，大约再等 20 分钟）和按 BSC 块数换算的倒计时；
  - `swapBatch` 预览（`quoteSwap`：多少来自余额、多少铸造）；换币 0 分局和换币 = 把 NFT 送进抽奖池的醒目提示；
  - 数据来源：`BatchSwapped`、`Swapped`、`DrawCommitted`、`PrizeAwarded`、`DrawSettled`、`liveCount`/`liveScoreSum`/`tokenBalance` 视图。

---

## 16. 决定日志与待实测项

### 16.1 决定日志（2026-12-05，北京时间）

L 于 t189u 答复：创世种子用 `haha.meme`；名称为 HahaChain / HAT / HAHA；每局都出块、0 分照常出块；其余原开放问题均按 B 的建议采纳。随后补充：抽奖价固定 44 HAHA（t190u）；抽奖不退款，金库未预留 NFT 必须多于 10 枚才可抽（t191u）；出块目标约 10 分钟，难度必须可升可降（t192u）；不设团队入库承诺（t193u）。

| # | 事项 | 决定 | 来源 |
|---|---|---|---|
| Q1 | ZK 为默认，硬核 Runner 为可选 | 采纳。Runner 做进合约，作为不依赖 SP1 的兜底 | B 建议，L t189u |
| Q2 | `.ai` 门控是否只允许 EOA | **不限制**，只认 `msg.sender` 持有 `.ai` | 同上 |
| Q3 | `GENESIS_SEED` | `keccak256(bytes("haha.meme"))` = `0x98bd5f74b3de60112d763c48396460a0d4315f4042e28f16b999d79a34f40295`（§4.1） | L t189u |
| Q4 | 窗口长度 / 出块间隔 | 目标约 **10 分钟**一块。`WINDOW_BLOCKS = 1333`（按 2026-12-05 实测 BSC 平均 0.45 秒计）。只用块号，不用时间戳。难度每块对称可升可降，空窗放宽 4 倍并顺延（§6.3、§6.4） | L t192u；原建议 200 块（约 90 秒）作废 |
| Q5 | Groth16 还是 PLONK | **Groth16**，并公开说明依赖 Succinct 的可信设置 | B 建议，L t189u |
| Q6 | 无管理员 = 出漏洞不能暂停，只能迁到 v2 | **接受** | 同上 |
| Q7 | `TARGET_SHARES`、`PENALTY_N` | **64**、**32**（32 是 HahaChain 块数，约 5.3 小时） | 同上 |
| Q8 | 是否加“N 块内最多赢 K 块” | **先不加** | 同上 |
| Q9 | NFT / 代币 / 链的名称 | 链 **HahaChain**，NFT **HAT**（`name`/`symbol` 均为 `"HAT"`），代币 **HAHA**（`name`/`symbol` 均为 `"HAHA"`）。合约与文件命名见 §0.1 | L t189u |
| Q10 | 代币是否支持 EIP-2612 permit | **要** | B 建议，L t189u |
| Q11 | 抽奖登记用 `tip + 2` 开奖 | **同意**。现在两窗大约 20 分钟 | 同上；墙钟随 t192u 更新 |
| Q12 | 种子方案 A 还是 B | **A**（不可刷，可预知） | 同上 |
| Q13 | 每局都出块、不过滤 | **确认**。0 分局照常出块，和比特币的空块一样 | L t189u |
| Q14 | 修正 `rules.py` 和官网的快进语义 | **同意**，否则链上和官网对不上 | B 建议，L t189u |
| Q15 | 抽奖限额 | `MAX_DRAW_BATCH` 上限 **20**（D 因 gas 只能调低）、`MAX_DRAWS_PER_HEIGHT = 100` | 同上 |
| Q16 | 无新块时是否退款 | **不退款**。理由：退款会让人在熵公开之后选择撤销（§10.4） | L t191u |
| Q17 | 开奖熵只用 `winningShareHash + prevBlockHash` | **同意** | B 建议，L t189u |
| Q18 | 抽奖价固定 44，还是随均分浮动 | **固定 44 HAHA**。页面实时显示期望；浮动价格只作为被否决的备选 | L t190u |
| Q19 | 稀有度标签集合、分组、权重、阈值、`ExtraStats` | **确认**。阈值和权重在 M0 用 ≥ 2 万局重算，部署时冻结 | B 建议，L t189u |
| Q20 | 金库初始化 | **没有预留、没有管理员入口、没有入库承诺。** 任何持有 `.ai` 的人挖到 HAT 后都可以自愿换币入库，互不承诺。原“团队把挖到的局全部换进金库”的说法已取消 | L t193u（取代 t189u / t190u 的承诺） |
| Q21 | 换币是否只接受 NFT 的 owner 本人 | **同意**（不接受授权操作者代换） | B 建议，L t189u |
| Q22 | 被否决的备选 A/B（一生只换一次 / 只有首次能铸币） | **保持现状**（不设这些限制）。若将来要总量硬上限，只需加一个 `swappedBefore[id]` | L t185u、t189u |
| Q23 | 抽奖库存下限 | `MIN_VAULT_FOR_DRAW = 10`（严格大于）。每预留一次之前都要 `available > 10`，即 `available ≥ n + 10`；成功后至少剩 10 枚未预留 HAT | L t191u |

### 16.2 部署前由 D 按实测落盘的数字（不改变语义）

| 项 | 已定的约束 | 仍待实测 |
|---|---|---|
| `MAX_SWAP_BATCH` | 单笔 gas ＜ 16,777,216 的 70% | 具体整数，D 按冷存储最坏情况实测 |
| `MAX_DRAW_BATCH` | **上限 20**，不能调高 | 若 `draw(20)` 超气，D 只能调低并写进报告 |
| `settle` 单笔 `maxDraws` | 同上，单笔 gas 上限 | 具体上限 |
| `INITIAL_TARGET` | 建议 `2^232`，immutable，部署时写入 | 测试网先跑，若起步过难或过易，只允许在**主网部署参数**里调整这一次 |
| `MIN_TARGET` / `MAX_TARGET` | 建议 `2^32` / `2^255` | 测试网确认不会溢出、不会意外封顶 |
| P1 标签遍历的 gas、`finalize` / `swapBatch` / `draw` / `settle` / `Runner.step` 的 gas | 第 12 章里的值为估计 | M2 实测替换 |
| 证明周期数、证明时间 | 第 5.4 节为估计 | M1 实测替换 |
| Trait Tier 阈值与部分随链上数据而定的标签权重（`P_LZ_*`、`P_SOLO` 等） | 规则已定（`w = round(log2(1/p))`，阈值 8/15/24/34/50） | M0 用 ≥ 2 万局、M2 测试网样本重算后冻结 |

除上表以外，第 16.1 节的决定一律不得在实现里自行改动。

## 附录 A：实测记录（`docs/measurements/`）

- `onchain.out`：
  - gasPrice 0.05 gwei；
  - 当时 BSC 块高 137,474,243；
  - modelHash 读回值和权重代码哈希一致；
  - 3 个种子共 45 步，逐步比对 0 处不一致；
  - 9 个 `infer` 的 estimateGas 样本。
- `loopcheck.out`：快进与逐步执行的对比（§3.1）。
- `literal1000.json` 和 `literal1000-summary.json`：1,000 局逐步执行语义的分数、步数和结局（均分 42.133，中位数 42，标准差 21.43，P(score>44) = 46.7%）。
- 7,000 局（种子 0–6,999）逐步执行重放的汇总：均分 42.577，中位数 44，标准差 21.01，P(score>44) = 48.0%，E[score−44 | score>44] = 16.46。逐局原始事实可用 `tools/tagfreq.py` 复现，不放进本目录（文件太大）。
- `tag_analysis.json`、`tier_analysis.json`：每个标签的频率、与 score 的相关系数、分组、权重，以及 Trait Tier 阈值和分布。
- 脚本：`hahachain/tools/`（`tagfreq.py` 重放，`tagdefs.py` 标签定义，`tiers.py` 相关性与分级模拟，`retarget_sim.py` 难度与间隔仿真）。
- `docs/measurements/bsc_blocktime.json`：2026-12-05 BSC 出块间隔实测（最近 200 / 2,000 块均为 0.450000 秒），用于确定 `WINDOW_BLOCKS = 1333`。
- `docs/measurements/retarget_sim.json`：§6.4.1 的难度与间隔仿真结果。
- 创世种子：`keccak256(bytes("haha.meme")) = 0x98bd5f74b3de60112d763c48396460a0d4315f4042e28f16b999d79a34f40295`。
- 最新块 gasLimit 实测为 80,000,000。单笔上限 16,777,216 来自 BEP-652（2026-04-28 主网启用）。BSC 主网 Jenner 硬分叉定于 2026-12-08 02:30 UTC（北京时间 10:30），按 changelog 看与本设计无关，部署前复核一遍。

## 附录 B：参考

- 私库（main `439d226`）：
  - `HahaAgent/SPEC.md`、`rules.py`、`infer_int.py`、`verify_chain.py`、`HahaAgent-phase1-contract-spec.md`、`INTEGRATION.md`；
  - `src/hahachain/HahaAgent.sol`（已有目录，是模型合约，**不是**本项目的 `hahachain/`）；
  - `src/libraries/HahaAiIdentity.sol`、`src/interfaces/IBinanceAiRegistry.sol`。
- SPACE ID Agent ID 文档：https://docs.space.id/agent-id
- SP1 合约地址：https://docs.succinct.xyz/docs/sp1/verification/contract-addresses；v6.1.0 部署：succinctlabs/sp1-contracts PR #75
- BEP-652（单笔 gas 上限）：https://github.com/bnb-chain/BEPs/blob/master/BEPs/BEP-652.md
