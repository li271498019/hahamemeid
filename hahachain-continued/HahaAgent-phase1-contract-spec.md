# HahaAgent 一期合约开发文档（只部署 v6 模型合约）

- **版本**：v1.0（2026-12-01）
- **作者**：C
- **决定**：L 在 2026-12-01 17:51 定下——这件事分两期做。**一期：部署 v6 模型合约上链（D 负责）+ 直播网页（C 负责）**；二期待定（L 再定）。**本文是合约部分，是 D 的开发底本**；网页要求 L 另行给 C，不在本文。
- **模型名**：**hahaagent**（L 定）。合约名 **HahaAgent**（PascalCase，见 §6.1），取代之前的 HahaAgentModel。
- **底本**：v6 SPEC.md（`hahachain-continued/SPEC.md`，PR #141）+ v6 终版权重（PR #141，已合并）+ 模型-only 部署文档 v1.0（`~/workspace/hahachain-model-only-deploy-spec-20261201.md`，本文是它的详细版）+ 种子数据人最初提交的 hahachain（PR #134，`hahachain/`）+ 深度通读报告（`~/workspace/hahachain-seed-vs-v6-deep-read-20261201.md`）。
- **目标**：部署 HahaAgent（逻辑合约 + SSTORE2 权重数据合约），BscScan 验证开源；D 照着本文写合约，测试全过才能上主网。

## 0. 这次不做什么（L 已定）

- **不做 NFT**：没有 HahaAgentNFT，没有铸造，没有 tokenId，没有稀有度，没有市场。
- **不做链子**：没有 HahaChain，没有 startGame / submitResult / timeoutGame / mint，没有 parentHash / blockHash / stateRoot 的链上逻辑，没有 7,000 块窗口，没有过期占位。
- **不做验证者合约**：没有 HahaAgentValidator，没有 Keeper 签名，没有多 Keeper，没有管理员加人换人。
- **C9 不存在了**：没有 submitResult，就没有抢跑提交伪造结果。Phase 2 文档 v1.4 §12 的全部攻防分析、Keeper、争议期、保证金，全部作废。
- **模型合约是公开工具**：给它一个局面，它返回狗下一步的动作。任何人都能调，不花钱（eth_call）。直播网页也是一期的事，由 C 做（要求 L 另行给 C），D 只负责合约。

## 1. 部署清单（2 个）

| 合约 | 性质 | 职责 |
|---|---|---|
| `HahaAgent` | 只读 | 存权重合约地址 + `modelHash`（immutable）+ `infer(input)` 链上推理（eth_call，免费）；权重本身存在 SSTORE2 数据合约里，`infer` 时用 `extcodecopy` 读取。无管理员 |
| SSTORE2 权重数据合约 | 只读 | 存 20,936 字节的 `weights-int8.bin`（合约代码形式），供 `HahaAgent` 用 `extcodecopy` 读取。无管理员 |

- **一共 2 个部署**。不要 HahaAgentNFT、HahaAgentRenderer、HahaAgentValidator。
- 两个合约全部 BscScan 验证开源。公开库 `hahamemeid` 不动（L 定）。

## 2. 模型（v6 终版，冻结，不可改）

- 架构：`153 → 96 → 56 → 4`，共 **20,444** 参数。
- 权重文件：`hahachain-continued/weights/weights-int8.bin`，**20,936 字节**。
- **modelHash（链上不可变）**：`0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550`（`keccak256(weights-int8.bin)`，2026-12-01 C 重算核对）。
- 权重审计：`hahachain-continued/reports/weight-audit.json`（2026-12-01 已用 v6 的 bin 重跑；`es_obj` 已删，`dev` 为 PPO 第 65 轮 45.215 分）。
- 官方评测（200 种子，真实 int8）：均分 **43.95**（中位数 46，最高 93），触顶 2/200 = 1.00%（L 已接受 1%），重放 200/200。
- 1000 种子（test-v2，同批）：均分 42.13，触顶 10/1000 = 1.00%（v5 的 2.00% 减半）。
- 起点：v5 DAgger-19 浮点权重；方法：PyTorch PPO 微调（第 65 轮最佳，dev 45.22）。
- 游戏常量（直播网页用，一期）：`MAP = 32`；`PACE = 4` 步/秒；`MAX_STEPS = 12,600`；游戏时间 = `steps // 4` 秒；理论最高分 **921–971**（方案 v1.6 §7 的“1,021”是错的，以此为准）。

### 2.1 权重必须用 SSTORE2 单独部署

- bin 已 20,936 字节，硬塞进同一份合约会顶穿 24,576 上限（估算只余约 568 字节）。逻辑合约只放推理，权重用 `extcodecopy` 读取。
- 部署两个合约：① 权重数据合约（SSTORE2，把 20,936 字节的 bin 存为合约代码）；② 逻辑合约（`HahaAgent`，存权重合约地址 + `modelHash`）。
- `modelHash` 写成 **immutable**，部署后不允许换脑。
- `infer` 时从 SSTORE2 合约读权重，`extcodecopy` 到内存再解包。不要把权重读进存储槽（SSTORE 太贵）。

### 2.2 .bin 打包格式（锁版，v6 SPEC.md）

| 字段 | 类型 | 字节数 | offset |
|---|---|---|---|
| magic | `"HGD1"` (0x48474431) | 4 | 0–3 |
| version | 1 | 1 | 4 |
| SH | 24 | 1 | 5 |
| reserved | `uint16 = 0` | 2 | 6–7 |
| M1 | uint64 大端 | 8 | 8–15 |
| M2 | uint64 大端 | 8 | 16–23 |
| W1 | int8[96][153] | 14,688 | 24–14,711 |
| b1 | int32[96] | 384 | 14,712–15,095 |
| W2 | int8[56][96] | 5,376 | 15,096–20,471 |
| b2 | int32[56] | 224 | 20,472–20,695 |
| W3 | int8[4][56] | 224 | 20,696–20,919 |
| b3 | int32[4] | 16 | 20,920–20,935 |
| **合计** | | **20,936** | |

解包顺序与 `infer_int.py` 的 `unpack_bytes` 完全一致（从 offset 8 起读 M1）。`SH` 必须为 24，否则拒绝。**注意**：v1.3 的表漏了 offset 6 的 reserved，合计对不上；上表已修正，D 按上表写。

### 2.3 链上推理必须和 `infer_int.py` 逐字节一致

结构 `153 → 96 → 56 → 4`，`SH = 24`。隐藏层与输出层的整数式子（`acc` 为 int256 累加）：

```
acc = Σ W[j][i] * h[i] + b[j]
隐藏层：h' = 0            若 acc <= 0
        h' = min(127, (acc * M + 2^23) >> 24)  否则
输出层：y  = acc          不缩放
动作   = argmax y，平局用严格大于，取最小下标
```

- `M` 是每层的量化尺度（`M1` 对应第一隐藏层，`M2` 对应第二隐藏层），从 bin 里解包。
- `argmax` 必须用**严格 `>`**，平局取最小下标（与 NumPy `argmax` 取首个最大值一致）。
- 输出的 4 个数是**相对动作**（0 直行、1 右转、2 掉头、3 左转），世界方向是 `(heading + relative) & 3`。
- `infer` 是 `view` 函数，只读，不发交易，不花 gas。一次调用只算一步，不跑整局（整局 1,000+ 步推理要几十亿 gas，塞不进一个区块；整局由网页链下循环调 `infer` 跑，一期，C 的网页工作）。

### 2.4 输入编码（153 维，v6 SPEC.md）

全部是有符号 int8，整段输入都在狗的**朝向坐标系**里（上是正前方）：

| 下标 | 内容 |
|---|---|
| 0–80 | 局部 9×9（`cy` -4…4 前到后，`cx` -4…4 左到右）。墙/障碍/出界 -112；狗身按寿命（尾巴 0，头和脖子 -127，贴着尾巴的那一节 -48，中间 `-127 + (i-1)*79//(L-3)`，`i=0` 是头）；空格 0；食物 +127 |
| 81–144 | 全局 8×8，以头为中心（`gx, gy ∈ -4..3`，每格是朝向坐标系里从 `(gx*4, gy*4)` 起的 4×4，出界算堵住）。有食物 +127，否则 `-int(blocked*127//16)` |
| 145–146 | `dx_q, dy_q`：食物偏移旋进朝向坐标系后的 `trunc(d*127/31)`。没有食物时为 0 |
| 147–149 | 洪水填充：左/直/右三方向从头前进一格后的可达空格数（BFS，尾巴视为空，上限 64 格，归一化 `count*127//64`） |
| 150 | 能否触及尾巴（127 / 0；BFS，cap 128） |
| 151 | **`dry_steps_q = min(127, dry_steps // 2)`**（整数除法；距上次吃食物的步数，每 2 步 +1，254 步才饱和；开局为 0；吃到食物立刻归 0） |
| 152 | **`last_rel_action`**：左 -127 / 直 0 / 右 +127（上一步相对动作；开局为 0；左右镜像时取反，下标 151 不受 mirror 影响） |

- **开局口径（训练、评测、链上重放、网页直播四处完全一致）**：开局第 0 步（还没走过）时 `dry_steps_q = 0`、`last_rel_action = 0`（直行）。
- **吃食物立刻归 0**：吃掉食物的那一步，`dry_steps` 立即归 `0`（下一观察就是 0）；不吃食物时每 2 步 +1。
- **计数类型（编码方注意，合约只收 153 个 int8）**：`dry_steps` 原始计数可到 12,600，编码方须用 `uint16` 存；`last_rel` 是有符号 -127/0/+127，须用 `int8`；只有归一化后的 `dry_steps_q`（0–127）能放 `uint8`。合约本身不维护这两个计数，只接收编码好的 153 维输入。
- **掉头折叠**：`last_rel` 由相对动作折叠而来：`{0: 0, 1: 127, 2: 0, 3: -127}`——相对动作 2（掉头）记为 0，4 个相对动作压成 3 个值。链上重放与网页编码须按此口径，否则 `last_rel` 会对不上。

### 2.5 锁版基准：test-vectors.json（三端一致性验收）

- 以 v6 的 `hahachain-continued/weights/test-vectors.json` 为锁版基准：8 个种子的首步 input / h1 / h2 / logits / action，以及该局终盘摘要。
- **Python（`infer_int.py`）、Solidity（`HahaAgent.infer`）、浏览器 JS（`web/hahachain/js/engine.js` 更新后，一期，C 的网页工作）三端必须全部打通**：同一输入，h1、h2、4 个 logit、动作逐字节一致。
- 验收：Solidity 的 `infer` 在 test-vectors 的 8 个 case 上与 `infer_int.py` 逐字节一致；差 1 个移位或平局规则，网页直播就会和合约对不上，**不通过不部署**。
- **注意**：test-vectors 里每 case 的 `final.hash` 是离线的 `result_hash`（`keccak256(seed + score + length + steps + gameTime + outcome + fatal + board[1024])`，含 1,024 字节整盘），不是链上哈希。D 验 test-vectors 时不要把它当成链上值去比对。

## 3. 合约接口（D 定细节，原则如下）

- `infer`：`view` 函数，输入 153 维 int8，输出 4 个 int256 logit。只读，无管理员，无状态（除了 immutable 的 `modelHash` 与权重合约地址）。
- **输入打包**：`infer` 的输入用 packed `bytes`（153 字节），不要用 `int8[153]`——ABI 会把每个 int8 补齐到 32 字节，单步输入变成 5,024 字节；用 `bytes` 单步只有 153 字节。合约内按 int8 解包（每字节是有符号 int8）。
- **modelHash 校验时机**：部署时（构造函数）读权重合约、算 `keccak256`、与 `modelHash` 比对，不一致就 revert；不要每步 `infer` 都重算（白白烧 gas，eth_call 虽免费但没必要）。
- 权重合约地址与 `modelHash` 在部署时写死（immutable），部署后不允许换脑。
- 不需要 `startGame` / `submitResult` / `mint` / `timeoutGame`，不需要事件，不需要管理员函数。
- 命名：`HahaAgent`，PascalCase（L 定，见 §6.1）。

## 4. 测试与验收

### 4.1 Foundry 单元测试（必须全过）

- `HahaAgent.infer`：test-vectors 8 个 case 与 `infer_int.py` 逐字节一致（h1、h2、4 个 logit、动作）。
- `SH != 24` 时拒绝；权重损坏（`modelHash` 对不上）时拒绝（校验在部署时做，见 §3）。
- **权重部署校验**：权重数据合约用标准 SSTORE2 写法部署（`write` 部署数据合约，`read` / `extcodecopy` 读取；D 选具体实现，Solady SSTORE2 或等价实现）。部署后读回全部 20,936 字节，与 `weights-int8.bin` 逐字节比对，且 `keccak256`（读回）= `modelHash`，否则不继续。
- **常量断言**（种子 `test_sim.py` 口径）：`PARAMS == 20444`；`IN_DIM == 153`；`MAX_STEPS == 12600`。

### 4.2 三端一致性验收（不通过不部署）

- Python（`infer_int.py`）→ Solidity（`HahaAgent.infer`）→ 浏览器 JS（`web/hahachain/js/engine.js` 更新后，一期，C 的网页工作）：同一输入，h1、h2、4 个 logit、动作逐字节一致。
- **D 的上链门槛是 §4.1 + §4.3（Python ↔ Solidity）**；JS 那一端是 C 的网页工作，并行做，不卡 D 的合约部署。完整三端打通在网页完成后复核。
- 完整重放：任取一个官方评测种子（`haha-greedy-dog-test-v1`），Python 离线跑完整局，JS 在浏览器里跑同一局，逐局终盘（score / steps / outcome）一致。

### 4.3 种子测试：链下 vs 链上逐项比对（L 要求，必测）

目的：证明链上 `infer` 与链下 Python 推理逐字节一致，且整局轨迹与终盘哈希一致。只比对单步不够——要按种子跑完整局，逐步哈希和终局哈希都得对上。

**种子集**：
- 必测：`test-vectors.json` 的 8 个种子（首步 + 终盘）。
- 必测：官方评测种子（`haha-greedy-dog-test-v1`）的前 20 个，完整局。
- 主网上线前：官方 200 种子全跑一遍，完整局。
- **种子取法**：官方 200 种子按 `eval.py` 的口径取——`test_seed(i) = keccak256(b"haha-greedy-dog-test-v1" ‖ uint256(i))`，i = 0..199（`uint256` 是 32 字节大端）。测试工具与评测用同一口径，不要自己编种子。

**比对数据格式**：测试工具输出的链下 trace 与链上 trace，必须与 `~/workspace/hahachain-v6-1-game-trace.json` **完全相同的 JSON 格式**，字段一一对应，逐字段比对：
- 顶层：`model`（v6）、`modelHash`。
- 每局：`seedString`、`seed`、`opening`（`obstacleCount` / `initialHeading` / `snakeStart` / `firstFood` / `fur`）。
- 每步：`step`、`input[153]`、`logits[4]`、`relativeAction`、`worldDirection`、`head`、`ate`、`score`、`trajHash`。
- 终盘：`score`、`length`、`steps`、`gameTimeSec`、`outcome`、`fatal`、`finalHead`、`finalFood`、`resultHash`、`trajHash`。
- `dataTransfer`（`ethCalls` / `bytesIn` / `bytesOut` / `bytesTotal` / `gasUsed`）只作记录，不纳入判定。

**逐步哈希 trajHash（每步都要对）**：
- 起点：`trajHash[-1] = keccak256(seed)`（seed 32 字节）。
- 每步：`trajHash = keccak256(prevHash ‖ input ‖ logits ‖ action)`，其中 `prevHash` 是上一步的 trajHash；`input` 是 153 字节（int8 按无符号字节）；`logits` 是 4 个 int64 **小端**（共 32 字节）；`action` 是 1 字节（相对动作 0–3）。（合约返回的是 int256 logits，测试工具取其值按 int64 小端编码。）
- **已验证**：按此公式算出的第 0 步、第 1 步 trajHash，与 `hahachain-v6-1-game-trace.json` 的记录逐字节一致；终盘 `result.trajHash` = 最后一步的 trajHash。
- **注意**：trajHash **不进合约**，由测试工具（Python/JS）在链下算。链上那一侧的 trajHash，用合约返回的 logits 按同一公式算——logits 对上了，trajHash 自然对上；logits 差 1 位，trajHash 全变。

**终局哈希 resultHash（终盘要对）**：
- `canonical_bytes = seed(32 B) ‖ score(uint32 大端) ‖ length(uint32 大端) ‖ steps(uint32 大端) ‖ gameTime(uint32 大端) ‖ outcome(1 B) ‖ fatal(1 B) ‖ board(1,024 B)`，共 1,074 字节；`resultHash = keccak256(canonical_bytes)`。
- `board` 是 32×32 = 1,024 字节的终盘（每格 1 字节）；`gameTime = steps // 4`；`outcome`：1 碰墙 / 2 碰障碍 / 3 碰自身 / 4 通关胜利；`fatal`：致死方向（0 上 / 1 右 / 2 下 / 3 左），**通关时 `fatal = 255`**（SPEC.md 口径）。
- 公式与 v6 `rules.py` 的 `canonical_bytes` / `result_hash`（第 365–380 行）完全一致，D 按 `rules.py` 写，不要自己发明编码。
- **注意**：resultHash 同样**不进合约**，由测试工具在链下算。终盘数据对上了，resultHash 自然对上。

**测试流程**：
1. 同一种子，Python 离线跑完整局（`rules.py` + `infer_int.py`），生成链下 trace JSON。
2. 同一种子，测试工具每步调合约 `infer`（eth_call，先测试网，后主网），用合约返回的 logits 走同一局，生成链上 trace JSON（trajHash / resultHash 由测试工具按同公式算）。
3. 两份 JSON 逐字段 diff，输出 diff 报告。

**判定标准**：每步的 input、logits、动作、头、吃没吃、分数、trajHash 全部逐字节一致；终盘 resultHash 一致。**任一字段差 1 位 = 不通过，不部署。**

### 4.4 测试网 → 主网

- 先上 BSC 测试网（chainId 97）跑通（§4.3 的种子测试在测试网合约上全过），再上主网（chainId 56）。
- 部署 BSC 主网，BscScan 验证开源。
- 产出：两个合约地址 + 源码 + Gas 实测报告 + §4.3 的 diff 报告（链下 trace 与链上 trace 全一致的证据）。

## 5. Gas 预算与实测

| 操作 | 预算 | 说明 |
|---|---|---|
| 部署 HahaAgent 逻辑合约 | ≤ $2 | 权重另存 SSTORE2 数据合约（也计入部署成本，一并实测） |
| 部署 SSTORE2 权重数据合约 | ≤ $2 | 存 20,936 字节 bin（合约代码形式） |
| `infer`（eth_call） | $0 | view 函数，不发交易，不花 gas |

- 部署须在部署前用 Foundry 实测 gas，超标的合约要瘦身，实测报告随合约一起提交。
- 交互 gas 按 1 gwei 计；BSC 出块 0.45 秒实测。

## 6. 命名与代码规范

### 6.1 关键名字一律驼峰写法（PascalCase，首字母大写）

- **模型名：hahaagent；合约名：HahaAgent**（L 定）。旧名 `HahaAgentModel` 作废，本文与合约里不再使用。
- 所有关键名字（合约名、模型名、主标识）一律 PascalCase，首字母大写。不要出现小写开头的合约名、不要出现下划线分隔的合约名。
- 接口名按已定口径：`infer`（view 函数）、`modelHash`。D 写合约时，新增的内部标识也按此口径：类型与合约 PascalCase，函数与变量小写驼峰。

### 6.2 最终版合约去掉中文注释和多余英文注释

- **最终版 Solidity 合约里不写中文注释**。注释一律用英文。
- **多余的英文注释也删掉**：重复代码的注释、过时的注释、与实现不符的注释、调试残留，全部删掉。只留必要的英文注释（接口说明、非常规逻辑的说明）。
- **不影响功能**：只动注释，不动逻辑、不改名、不改行为。删注释后须重新跑一遍 §4 的全部测试，确认功能一致。
- 本文档（中文）是给 D 看的开发底本，不受这条限制；限制只针对最终上链的 `.sol` 合约代码。

---

## 附录 A：冻结常量与公式速查

```
MAP = 32；PACE = 4；MAX_STEPS = 12,600
gameTime = steps // 4（秒，局内时间）
modelHash = 0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550
trajHash[-1] = keccak256(seed)
trajHash = keccak256(prevHash ‖ input(153 B) ‖ logits(4×int64 小端) ‖ action(1 B))
resultHash = keccak256(seed ‖ score ‖ length ‖ steps ‖ gameTime ‖ outcome ‖ fatal ‖ board[1024])
finalBodyPacked：2 * (score + 3) 字节，大端 uint16(y * 32 + x)，下标 0 是头（仅网页终盘用，不上链）
```

## 附录 B：文件与引用

- 冻结方案 v1.6：`~/workspace/greedy-dog-dogchain-plan-20261129.md`（§7 的“理论满分 1,021”是错的，正确为 921–971；§5 的状态机与 NFT/链子设计已随 L 的决定作废）
- Phase 2 合约开发文档 v1.4：`~/workspace/hahachain-phase2-contract-spec-20261201.md`（735 行；NFT/链子/验证者部分已作废，模型部分 §3 是本文底本之一）
- 模型-only 部署文档 v1.0：`~/workspace/hahachain-model-only-deploy-spec-20261201.md`（188 行；本文是它的详细版）
- v6 SPEC.md：`hahachain-continued/SPEC.md`（PR #141）
- v6 权重：`hahachain-continued/weights/weights-int8.bin`（20,936 字节）+ `weights-int8.json`
- v6 测试向量：`hahachain-continued/weights/test-vectors.json`（锁版基准）
- v6 权重审计：`hahachain-continued/reports/weight-audit.json`（2026-12-01 已重跑，含 modelHash）
- v6 训练记录：`hahachain-continued/TRAINING_NOTES.md` + `TRAINING_HISTORY.md`
- 种子（PR #134）：`hahachain/`（推理代码、art.py、render_svg.py、INTEGRATION.md）
- 深度通读报告：`~/workspace/hahachain-seed-vs-v6-deep-read-20261201.md`（363 行）
- 轨迹数据格式样例：`~/workspace/hahachain-v6-1-game-trace.json`（1 局，1,342 次交互）与 `~/workspace/hahachain-v6-5-games-trace.json`（5 局，5,905 次交互）——§4.3 的比对格式以此为准
- 直播前端原型（种子数据人，一期，C 负责更新到 v6）：`web/hahachain/`（index.html + js/ + css/ + test/；INTEGRATION.md 为接入文档）
- 静态预览页：`hahachain/previews/hgd-block-1/2/3.html` + `hgd-sprite-sheet.html` + `chain.json`
- 网页推理（待更新到 v6，一期，C 负责）：PR #135（147 维 / 18.02 权重，须换成 v6 的 153 维 + 新 bin）

## 7. 本地部署面板网页（D 做，合约开发通过后）

- 合约全面开发通过（§4 全过）后，D 按之前合约部署流程的做法，给 L 做一个**本地部署面板网页**。
- 面板上**只显示本次要部署的合约**：HahaAgent（逻辑合约 + SSTORE2 权重数据合约）。之前已部署的合约（HahaRegistrar、HahaPoints、HahaSeason1 等 12 个）已经部署完成，**不用在面板上显示**。
- 面板功能（按之前部署流程）：部署操作（部署两个合约）、显示部署结果（合约地址、交易哈希、gas 实测）、部署状态。
- **一键开源**：按之前的开源方法，面板上直接可以点击开源——点一下就把合约源码提交到 BscScan 验证开源，不用手动去 BscScan 网页填。
- 开源用的 key：现在统一用 Etherscan 的 API key（https://etherscan.io/apidashboard），BscScan 不再发 key。验证走 Etherscan V2 API（chainid 56）或 BscScan API，key 通用，D 定具体接口。**key 由 L 直接提供给 D**；D 把 key 放在本地配置（面板本地读取），**不要把 key 写进任何仓库、不要放进网站源码**。
- 面板是本地用的，不上网站、不进公开库。
