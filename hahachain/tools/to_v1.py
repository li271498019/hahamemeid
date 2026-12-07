# -*- coding: utf-8 -*-
from pathlib import Path
P = Path('/workspace/haha-chain/HAHA_CHAIN_SPEC.md')
s = P.read_text()
assert s.startswith('# Haha Chain 合约开发文档 v0.2')

# ---------- helpers ----------
def rep(old, new, n=1):
    global s
    c = s.count(old)
    if c == 0:
        raise SystemExit('MISSING:\n' + old[:180])
    if n is not None and c != n:
        # allow replacing all if n=='all'
        if n != 'all':
            raise SystemExit(f'COUNT {c} expected {n}:\n{old[:140]}')
    s = s.replace(old, new, c if n=='all' else n)

# ---------- front matter ----------
NEW_HEAD = r'''# Haha Chain 合约开发文档 v1.0（定稿）

- **作者**：B（CTO）　**决策人**：L　**合约开发与全面测试**：D　**小活/重复活**：C
- **日期**：2026-12-05（北京时间）
- **状态**：v1.0 定稿。L 已于 2026-12-05 答复原 Q1–Q22 及补充（t189u–t192u，见 §16.1）。语义和接口已定死；只有 §16.2 里那些必须按 gas / 样本实测才能落盘的数字，允许 D 在部署前调整，且不得改变语义。
- **本文不含合约代码**，只规定行为、接口、数据格式和测试标准。最终合约里的注释按 `HahaAgent-phase1-contract-spec.md` §6 的规矩用英文写。
- **口径**：本文出现的数字，凡是标了“实测”，都是 2026-12-05 在 BSC 主网（公共 RPC，`eth_call` / `eth_estimateGas`）或本地重放、仿真里量出来的。标了“估计”的，都必须在 M1/M2 实测后替换。

### 修订记录

| 版本 | 日期（北京时间） | 内容 |
|---|---|---|
| v1.0 | 2026-12-05 | L 定稿：创世种子 `haha.meme`；对外名称 HahaChain / HAT / HAHA；每局都出块（含 0 分，如比特币空块）；抽奖价固定 44 HAHA；团队矿工身份 `hahameme.ai`，挖到的每一局都换进金库；抽奖不退款；金库未预留 NFT 必须 **多于 10** 枚才可登记抽奖；出块目标约 10 分钟，难度每块对称可升可降。原 §16 开放问题全部落入决定日志。 |
| v0.2 | 2026-12-05 | 包装/赎回改为单向换币 + 44 代币抽奖（§10）；新增稀有度标签与分级（§9.2）；分数只有“吃食物 +1”（§3.4、§10.0）；开奖熵写入头部（§4）。备份：`tools/HAHA_CHAIN_SPEC.v0.2.bak.md`。 |
| v0.1 | 2026-12-05 | 初稿。备份：`tools/HAHA_CHAIN_SPEC.v0.1.bak.md`。 |

### 0.1 名称（L 2026-12-05 定，驼峰写法）

| 角色 | 对外名称 | 符号 `name()` / `symbol()` | 合约名 | 建议文件 |
|---|---|---|---|---|
| 链 | **HahaChain** | — | `HahaChain` | `src/hahachain/HahaChain.sol` |
| NFT | **HAT** | `"HAT"` / `"HAT"` | 就是 `HahaChain`（它同时是 ERC-721） | 同上 |
| 代币 | **HAHA** | `"HAHA"` / `"HAHA"` | `HAHA`（18 位小数） | `src/hahachain/HAHA.sol` |
| 金库 | — | — | `HahaChainVault` | `src/hahachain/HahaChainVault.sol` |
| 渲染 | — | — | `HahaChainRenderer` | `src/hahachain/HahaChainRenderer.sol` |
| 硬核执行 | — | — | `HahaChainRunner` | `src/hahachain/HahaChainRunner.sol` |
| 标签库 | — | — | `HahaTags` | `src/hahachain/HahaTags.sol` |

- NFT **不再**单独拆成名为 `HAT` 的合约：出块、校验和铸造必须在同一笔交易里完成，拆开会破坏原子性。对外收藏名和符号是 HAT，链与核心合约名是 HahaChain。
- 代币合约就叫 `HAHA`（取代草稿里的暂名 `HahaScore`）。只有 `HahaChainVault` 能调用它的 `mint`，没有 `burn`。
- 下文说“换币”“抽奖价 44 HAHA”，指的都是这个 ERC-20；说“一枚 HAT”，指的是一枚 `tokenId = 高度` 的 NFT。

'''
s = s.replace(
'''# Haha Chain 合约开发文档 v0.2（草案，待 L 拍板）

- **作者**：B（CTO）　**决策人**：L　**合约开发与全面测试**：D　**小活/重复活**：C
- **日期**：2026-12-05（北京时间）
- **v0.2 变更（2026-12-05 北京时间）**：包装/赎回模块整体换成“单向换币 + 44 代币抽奖”（§10，L t183u–t188u）；新增稀有度标签与分级（§9.2）；分数规则明确为“只有吃食物 +1”（§3.4、§10.0）；开奖熵和相关字段加进头部（§4）。
- **状态**：草案。§16 的问题 L 答复前，D 可以先搭框架和测试脚手架，但不要定死接口。
- **本文不含合约代码**，只规定行为、接口、数据格式和测试标准。最终合约里的注释按 `HahaAgent-phase1-contract-spec.md` §6 的规矩用英文写。
- **口径**：本文出现的数字，凡是标了“实测”，都是 2026-12-05 在 BSC 主网（公共 RPC，`eth_call` / `eth_estimateGas`）或本地重放里量出来的。标了“估计”的，都必须在 M1/M2 实测后替换。

---
''', NEW_HEAD + '---\n', 1)

# ---------- scattered name / decision refs ----------
rep('| G4 | 种子不可刷 | 种子 = f(上一局 `gameHash`, 高度)，与矿工、nonce、BSC 区块哈希无关（默认方案，见 §8） |',
    '| G4 | 种子不可刷 | 种子 = f(上一局 `gameHash`, 高度)，与矿工、nonce、BSC 区块哈希无关（方案 A，已定，§8.5） |')
rep('| G8 | mempool.space 风格的浏览器 | §6.6 规定了给索引器用的事件和视图 |',
    '| G8 | mempool.space 风格的浏览器 | §6.1 的事件和视图、§15.1 的页面数据 |')
rep('| G9 | NFT → 代币单向换币 + 44 代币抽奖（L t183u–t188u） | 金库无管理员；代币只由金库在换币缺口时铸造，永不销毁；记账恒等式见 §10.6 |',
    '| G9 | HAT → HAHA 单向换币 + 44 HAHA 抽奖（L t183u–t190u） | 金库无管理员；代币只由金库在换币缺口时铸造，永不销毁；抽奖价固定 44 HAHA；记账恒等式见 §10.6 |')
rep('- 不设“出块奖励代币”。出块奖励就是那枚 NFT 本身；NFT 可以单向换成代币（score × 1e18），但代币**不能**换回指定的 NFT，只能花 44 枚抽奖拿随机 NFT，见 §10。',
    '- 不设“出块奖励代币”。出块奖励就是那枚 HAT 本身；HAT 可以单向换成 HAHA（score × 1e18），但 HAHA **不能**换回指定的 HAT，只能花 44 HAHA 抽奖拿随机一枚，见 §10。')
rep('| `HahaScore`（暂名） | 新 | ERC-20，18 位小数，只能由 Vault 铸造，**没有销毁**（由 Vault 的构造函数部署） | 无 |',
    '| `HAHA` | 新 | ERC-20，名称/符号均为 `HAHA`，18 位小数，只能由 Vault 铸造，**没有销毁**（由 Vault 的构造函数部署） | 无 |')
rep('所有头部、轨迹、终盘都写在 BSC 上。Haha Chain 自己没有节点，也没有共识。它的状态就是 `HahaChain` 合约的存储。',
    '所有头部、轨迹、终盘都写在 BSC 上。HahaChain 自己没有节点，也没有共识。它的状态就是 `HahaChain` 合约的存储。')
rep('seed_1     = GENESIS_SEED                                    // constructor immutable，见 §16 Q3',
    'seed_1     = GENESIS_SEED                                    // 见 §4.1，值已定')

GENESIS_BLOCK = '''
**创世种子（L 2026-12-05 定，原文是 `haha.meme`）**：

```
GENESIS_SEED = keccak256(bytes("haha.meme"))
             = 0x98bd5f74b3de60112d763c48396460a0d4315f4042e28f16b999d79a34f40295
```

这是对 UTF-8/ASCII 字符串 `haha.meme` 的原始字节做 keccak256，**没有**长度前缀、没有 `\\0`、没有域名分隔。Solidity 里 `keccak256("haha.meme")` 和 `keccak256(bytes("haha.meme"))` 结果相同。构造函数的 immutable 必须写成这个 `bytes32` 常量（不要在链上现算字符串，避免写错）。实测方法：`keccak256(b"haha.meme")`（Python `Crypto.Hash.keccak`）得到上面这个值。
'''
# insert after seed_k formula paragraph — find seed_1 block end
needle = 'seed_k     = keccak256(abi.encode(DOMAIN_SEED, gameHash_{k-1}, k))      (k ≥ 2)'
if needle not in s:
    raise SystemExit('no seed_k')
s = s.replace(needle, needle + '\n' + GENESIS_BLOCK, 1)

rep('gas 更高，估计 30 万上下，D 实测。见 §16 Q5。',
    'gas 更高，估计 30 万上下，D 可在报告里对照。已定为 Groth16（§16.1 Q5）。')
rep('L 需要接受这一点（§16 Q6）。',
    'L 已接受这一点（§16.1 Q6）。')
rep('### 6.1 `HahaChain`（ERC-721，name/symbol 见 §16 Q9）',
    '### 6.1 `HahaChain`（ERC-721，`name()` / `symbol()` 均为 `"HAT"`）')

# submitShare rewrite
rep('''function submitShare(uint256 nonce) external;
// 检查：.ai（§7）；当前窗口开着（block.number < windowEnd）；
//       h = shareHash(height, prevBlockHash, msg.sender, nonce) < shareTarget；
//       hEff = h * (1 + recentWins(aiId))，必须严格小于当前 bestEff（防垃圾）。
// 结果：更新 best（miner, aiId, h, hEff）、shareCount++、该 aiId 本窗口 share 数++。
''',
'''function submitShare(uint256 nonce) external;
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
''')

rep('function shareHash(uint256 height, bytes32 prev, address miner, uint256 nonce) external pure returns (bytes32);\nfunction recentWins(bytes32 aiId) external view returns (uint8);',
    'function shareHash(uint256 height, bytes32 prev, address miner, uint256 nonce) external pure returns (bytes32);\nfunction usedShare(bytes32 shareHash) external view returns (bool);\nfunction recentWins(bytes32 aiId) external view returns (uint8);')

rep('`NotAiHolder(address)`、`WindowClosed()`、`WindowNotEnded()`、`AboveTarget()`、`NotBetter()`、`NoShares()`、`AlreadySealed(uint256)`、`WrongHeight()`、`BadVersion()`、`BadChain()`、`BadPrevGame()`、`BadSeed()`、`BadModel()`、`BadMaxSteps()`、`BadLength()`、`BadBody()`、`BadActions()`、`BadOutcome()`、`BadGameHash()`、`RunnerNotDone()`、`RunnerDisabled()`、`TransferToVaultOnlyViaSwap()`。',
    '`NotAiHolder(address)`、`WindowClosed()`、`WindowNotEnded()`、`AboveTarget()`、`ShareAlreadyUsed(bytes32)`、`ShareWindowFull()`、`NoShares()`、`AlreadySealed(uint256)`、`WrongHeight()`、`BadVersion()`、`BadChain()`、`BadPrevGame()`、`BadSeed()`、`BadModel()`、`BadMaxSteps()`、`BadLength()`、`BadBody()`、`BadActions()`、`BadOutcome()`、`BadGameHash()`、`RunnerNotDone()`、`RunnerDisabled()`、`TransferToVaultOnlyViaSwap()`。')

# §6.3–6.4
OLD_63_64 = '''### 6.3 窗口与开窗

- 封块 k 时，在同一笔交易里打开窗口 k+1：`start = block.number`，`end = start + WINDOW_BLOCKS`，计算新 target（§6.4），并发出 `WindowOpened`。
- 创世：构造函数直接打开窗口 1，`prevBlockHash = 0`，`seed = GENESIS_SEED`。
- 窗口到期仍是 0 个 share：不封块，窗口自动顺延。这是懒计算，不需要谁来触发：`effectiveEnd` 和 `effectiveTarget` 按 `floor((block.number - end) / WINDOW_BLOCKS)` 次数，把窗口延后、把 target 放大 2 倍（上限 `MAX_TARGET`）。第一次有人提交成功时，把这些值写进存储并发出 `WindowExtended`。

### 6.4 难度（准入 target）调节

- share 只有在 `h < shareTarget` 时才会被接受。target 的作用是控制每个窗口的上链 share 数量，从而控制 gas 和页面密度。**出块间隔由窗口长度决定**，本来就是稳定的。
- 合约只接受“更好”的 share（`NotBetter` 会 revert），所以上链 share 数不能直接拿来估算全网算力。估算用最优哈希：`estWork_k = 2^256 / (bestRawHash_k + 1)`，它是全网窗口内总哈希次数的无偏量级估计。
- 新 target：`T_{k+1} = clamp(TARGET_SHARES × 2^256 / estWork_k, T_k / 4, T_k × 4)`，再夹到 `[MIN_TARGET, MAX_TARGET]` 之间。含义是：下一窗口里，只有“好到前 `TARGET_SHARES` 名左右”的哈希才值得上链。初值 `TARGET_SHARES = 64`，见 §16 Q7。
- 用 `mulDiv` 防溢出。边界测试见 §13。
'''

NEW_63_64 = '''### 6.3 窗口与开窗

- **窗口长度（L t192u：目标约 10 分钟一块）**：`WINDOW_BLOCKS = 1333`（immutable）。合约**只用 BSC 块号计时，不用 `block.timestamp`**。
- **1333 怎么来的**（2026-12-05 实测，数据在 `measurements/bsc_blocktime.json`，当时 BSC 高度 137,480,961）：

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

#### 6.4.1 仿真（`tools/retarget_sim.py`，`measurements/retarget_sim.json`）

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

'''
if OLD_63_64 not in s:
    raise SystemExit('6.3-6.4 block not found')
s = s.replace(OLD_63_64, NEW_63_64, 1)

rep('合约钱包或 7702 委托的 EOA：只要它本身持有 `.ai` 就放行。是否进一步只允许 EOA（像 flap 那样）见 §16 Q2。',
    '合约钱包或 7702 委托的 EOA：只要它本身持有 `.ai` 就放行。已定不额外限制为 EOA（§16.1 Q2）。')
rep('可选的硬上限：同一 aiId 在过去 N 块内最多赢 K 块，超过就不能当选。默认不开，见 §16 Q8。',
    '可选的硬上限：同一 aiId 在过去 N 块内最多赢 K 块，超过就不能当选。已定先不加（§16.1 Q8）。`PENALTY_N = 32` 是 **HahaChain 的块数**（约 32 × 10 分钟 ≈ 5.3 小时），不是 BSC 块数，也不用时间戳。')

# §8.1 maybe mention all shares below target
rep('### 8.6 是否所有局都出块（L t181u，B 建议，待 L 确认）\n\n- **建议：不过滤**。按顺序，每一个种子都出块，0 分局也出块。只要允许“挑局”，就等于重新打开了刷局的口子，而且挑局会让链停在那里。\n- 0 分局照常铸造，照常可以换币（换到 0 枚，L 已定，§10.3）。\n',
    '### 8.6 是否所有局都出块（L t189u 已定）\n\n- **不过滤。按顺序，每一个种子都出块，0 分局也照常铸造**，和比特币也会出没有交易的空块是同一个道理。只要允许“挑局”，就等于重新打开了刷局的口子，而且挑局会让链停在那里。\n- 0 分局照常可以换币（换到 0 HAHA，L 已定，§10.3），换进去之后就是抽奖池里的一枚“空奖”。\n')

# §10 header already talks about 44 tokens - sharpen
rep('- `HahaChainVault`：无管理员。构造函数里部署 `HahaScore`（ERC-20，18 位小数）并记为唯一铸币者；金库持有被换进来的 NFT 和抽奖收来的代币。\n- `HahaScore`：标准 ERC-20，**只有 `mint`，没有 `burn`**，只允许 Vault 调用 `mint`；无手续费、无黑名单、无钩子、不可暂停；可选 EIP-2612 permit（Q10）。**代币永远不会被销毁**（金库不烧代币），总量只增不减。',
    '- `HahaChainVault`：无管理员。构造函数里部署 `HAHA`（ERC-20，18 位小数，`name()`/`symbol()` 均为 `"HAHA"`）并记为唯一铸币者；金库持有被换进来的 HAT 和抽奖收来的 HAHA。\n- `HAHA`：标准 ERC-20，**只有 `mint`，没有 `burn`**，只允许 Vault 调用 `mint`；无手续费、无黑名单、无钩子、不可暂停；支持 EIP-2612 permit（§16.1 Q10，已定）。**代币永远不会被销毁**（金库不烧代币），总量只增不减。')

rep('- 常量全部 immutable：`DRAW_PRICE = 44e18`、`MAX_SWAP_BATCH`、`MAX_DRAW_BATCH`、`MAX_DRAWS_PER_HEIGHT`（见 §10.5）。',
    '- 常量全部 immutable：`DRAW_PRICE = 44e18`（44 HAHA，L t190u 确认固定，不随金库均分浮动）、`MIN_VAULT_FOR_DRAW = 10`（严格大于，见 §10.4）、`MAX_DRAW_BATCH = 20`、`MAX_DRAWS_PER_HEIGHT = 100`、`MAX_SWAP_BATCH`（由 D 按 gas 实测定，§16.2）。')

# draw() signature comment and errors
rep('function draw(uint256 n, address to) external returns (uint256 ticketId); // 付 n*44e18，登记 n 次抽奖',
    'function draw(uint256 n, address to) external returns (uint256 ticketId); // 付 n*44e18 HAHA，登记 n 次抽奖')
rep('error VaultEmpty();            // draw：可抽数量 liveCount - reservedCount < n',
    'error VaultTooSmall(uint256 available, uint256 n); // available < n + MIN_VAULT_FOR_DRAW')

rep('''**登记 `draw(n, to)`**

1. `1 ≤ n ≤ MAX_DRAW_BATCH`，`to != 0`。要求 `liveCount − reservedCount ≥ n`，否则 `VaultEmpty` 回滚（不排队）。
2. `resolveHeight = tip + 2`（见下，**不是**下一块）。该高度已登记的抽奖数 + n 不得超过 `MAX_DRAWS_PER_HEIGHT`，否则 `HeightCapReached`。
3. 把 `n × 44e18` 代币从调用者拉进金库（**留在金库，不销毁**，也不是转给谁）。
4. 记一张票：`Ticket{ owner, to, n, resolveHeight, availableAtCommit = liveCount − reservedCount, settledDraws = 0 }`，`reservedCount += n`。**预留保证“登记过的抽奖一定有 NFT 可发”**：只有抽奖能把 NFT 取出金库，而 `liveCount ≥ reservedCount` 始终成立。
''',
'''**登记 `draw(n, to)`**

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
''')

rep('**为什么是 `tip + 2`**：登记时 `tip + 1` 的窗口正开着，链上已经能看到该窗口里的最优 share，也就能大致推出这一块的开奖熵。窗口 `tip + 2` 要等 `tip + 1` 封块后才能开始挖，所以登记时它的熵没人知道。代价：开奖延迟 1–2 个窗口（约 90–180 秒，取决于 `WINDOW_BLOCKS`）。',
    '**为什么是 `tip + 2`**：登记时 `tip + 1` 的窗口正开着，链上已经能看到该窗口里的最优 share，也就能大致推出这一块的开奖熵。窗口 `tip + 2` 要等 `tip + 1` 封块后才能开始挖，所以登记时它的熵没人知道。代价：开奖延迟 2 个窗口，大约 **20 分钟**（2 × 1333 个 BSC 块 × 0.45 秒）。')

# no refund paragraph — strengthen with L confirmation
rep('''**没有新块时**：`settle` 返回 `NotYetResolved`，票一直保留，**没有超时作废、没有退款**（因为熵是封块时永久写进头部的，晚多久结算都一样；也就没有 256 块 `blockhash` 过期问题）。如果 Haha Chain 永远不再出块，这些票就一直等——但那时整条链也已经停了。窗口顺延机制（§6.3）保证只要还有人挖就会出块。我没有加退款：退款会让“超时后撤销”变成对结果有信息优势的期权，并且破坏上面的确定性。是否需要退款见 Q16。
''',
'''**没有新块时（L t191u 确认：不退款）**：`settle` 返回 `NotYetResolved`，票一直保留，**没有超时作废、没有退款**。熵在封块时永久写进头部，晚多久结算都一样，也就没有 256 块 `blockhash` 过期问题。如果 HahaChain 永远不再出块，这些票就一直等——但那时整条链也已经停了。窗口顺延和难度放宽（§6.3、§6.4）保证只要还有人挖就会出块。

不退款的理由：一旦 `resolveHeight` 封块，开奖熵就公开了。若允许“超时退款”，抽奖人可以先看结果，再决定要不要撤销，等于在熵泄露之后拥有一次放弃期权，破坏公平。确定性结算也不允许把已经占用的预留随意见撤。
''')

rep('因此加了 **`MAX_DRAWS_PER_HEIGHT`**（每个开奖高度最多登记多少次抽奖，建议 100 次，D 和 L 再定）来限制**一个熵暴露的总价值**。这是无法根除的风险，只能压低；要如实告诉 L 和用户。',
    '因此加了 **`MAX_DRAWS_PER_HEIGHT = 100`**（已定）来限制**一个熵暴露的总价值**。这是无法根除的风险，只能压低；要如实告诉用户。')

rep('可选的参数化备选（不是默认，见 Q18）：抽奖价格不固定 44，而是 `max(44, ⌈μ_vault⌉)`，让期望永远不为正。这会让价格随金库变化，L 目前定的是固定 44。',
    '已被否决的参数化备选（§16.1 Q18）：抽奖价格写成 `max(44, ⌈μ_vault⌉)`，让期望永远不为正。L 已定价格**固定 44 HAHA**，只用页面展示实时期望，不在合约里浮动。')

# vault init + team identity
rep('''**金库的初始化（L 提出“团队给金库放初始 NFT”）**：

- 只能通过正常的 `.ai` PoW 挖矿得到 NFT，再用 `swapBatch` 放进金库。**没有预留、没有管理员铸造函数、没有任何特殊入口**；团队地址和其他矿工一样要持有 `.ai`，同样受 `recentWins` 惩罚，所以团队能放的数量取决于它能挖到多少块。
- 放进金库的人也会拿到代币（和任何人换币一样，是铸出来的或来自金库余额），**不是免费的**。
- **B 的建议：把团队正常挖到的所有局都放进去（高分、低分都放，不挑）**。理由：挑低分会拉低 `μ_vault` 并显得被操控；挑高分会把 `μ_vault` 推过 44，造成正期望；全放能让 `μ_vault` 贴近自然分布（约 42.6），保持略微为负的期望，并且可以被所有人验证（`Swapped` 事件里有谁放了什么）。
- 金库里一个 NFT 都没有时，`draw` 会回滚（`VaultEmpty`），所以上线初期需要有人先换币入库，抽奖才能开张。
''',
'''**金库的初始化与团队矿工（L t189u、t190u、t191u）**：

- 只能通过正常的 `.ai` PoW 挖矿得到 HAT，再用 `swapBatch` 放进金库。**没有预留、没有管理员铸造函数、没有任何特殊入口**。团队和其他矿工一样要持有 `.ai`，同样受 `recentWins` 惩罚。
- **团队矿工身份是 `hahameme.ai`**（L 本人的 Agent ID）。公开承诺：这个身份挖到的**每一局**都换进金库（高分、低分都放，不挑）。这是社会承诺，**不是**合约里的强制（合约没有管理员，也不能给某个 `.ai` 开后门）；任何人都可以用下面的链上记录和 `Swapped` 事件来核对。
- 2026-12-05 在 BSC 主网、高度 **137,480,570**，对 SPACE ID Agent ID 注册表 `0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F` 的实测：

  | 项 | 值 |
  |---|---|
  | 登记用的 handle（不含 `.ai` 后缀） | `hahameme` |
  | `ownerOfHandle("hahameme")` | `0xe40A0c726FD2f990713AdE7380C89800F4E8AC49` |
  | `handleOf` 反查 | `hahameme` |
  | `tokenId = uint256(keccak256("hahameme"))` | `0x17367f0410c1e90ee380b4a47be765a910dbf2be0db717b1da19e1d6f03670ed` |
  | `ownerOf(tokenId)` | 同上，一致 |
  | `balanceOf` | 1 |

  用 `"hahameme.ai"` 或 `"haha.meme"` 去查 `ownerOfHandle` 会得到 0，这是对的：注册表只存不带后缀的小写 handle。
- 放进金库的人也会拿到 HAHA（和任何人换币一样，来自金库余额或缺口铸造），**不是免费的**。
- 把挖到的所有局都放进去的理由：挑低分会拉低 `μ_vault` 并显得被操控；挑高分会把 `μ_vault` 推过 44，造成正期望；全放能让 `μ_vault` 贴近自然分布（约 42.6），保持略微为负的期望。
- 未预留库存 ≤ 10 时，`draw` 会回滚（`VaultTooSmall`）。上线初期至少要先换进 11 枚未预留的 HAT，抽奖才能开张。
''')

# sweep / drain table
rep('但**扫货**是可行的：付 `44 × liveCount` 能把金库抽空。只要 NFT 在金库外的价值比 44 大，持有人就不该把它换进来；`MAX_DRAW_BATCH` 和 `MAX_DRAWS_PER_HEIGHT` 限制单次/单高度的规模',
    '但**扫货**会受到 `MIN_VAULT_FOR_DRAW` 限制：未预留库存不能抽到只剩 10 枚或更少，所以不能把金库抽空。`MAX_DRAW_BATCH` 和 `MAX_DRAWS_PER_HEIGHT` 另外限制单次/单高度的规模')

# 11.10 11.13 11.7
rep('| 11.10 | DoS：share 垃圾交易 | 有准入 target，非更优 share 直接 revert，存储 O(1) |',
    '| 11.10 | DoS：share 垃圾交易 | 有准入 target（均衡约 64 笔 / 10 分钟），重复 shareHash 拒绝，每窗最多计入 256；存储仍是 O(1) 加一个 `usedShare` 映射 |')
rep('| 11.13 | 活性：没人挖 | 窗口自动顺延，target 自动加倍（§6.3） |',
    '| 11.13 | 活性：没人挖 | 窗口自动顺延，每顺延一次门槛放宽 4 倍（§6.3、§6.4）；仿真表明算力降到 0 再回来，第一块就能封上，不会卡死 |')
rep('缓解：窗口按 BSC 块号算，窗口够长（§16 Q4），矿工可以早提交。',
    '缓解：窗口按 BSC 块号算，窗口约 10 分钟（1333 块，§16.1 Q4 / t192u），矿工可以早提交。')

# §12 tiny note about 10 min if any 90s remains - grep later

# tests
rep('  - share 在 target 以上 revert；share 不比当前最优好 revert；',
    '  - share 在 target 以上 revert；重复 shareHash revert（`ShareAlreadyUsed`）；窗口已满且未刷新最优 revert（`ShareWindowFull`）；低于门槛但不是最优的 share **应当接收**并增加 `shareCount`；')
rep('- 窗口顺延和 target 加倍的懒计算（跨 1、2、10 个窗口）。\n- 重新调整 target 的上下限和 clamp。',
    '- 窗口顺延和 target 每次放宽 4 倍的懒计算（跨 1、2、10 个窗口），**不用时间戳**，只用 `block.number`。\n- 重新调整 target：升、降、夹紧 4 倍的两侧、`shareCount = 64` 时不变、`shareCount = 0` 走空窗分支而不是除零；从高门槛空窗放宽后，低算力也能提交。')
rep('- Vault/Token（§10）：`swapBatch` 的每条语义（`EmptyBatch`、`BatchTooLarge`、`DuplicateId`（非严格递增）、`NotOwner`、`ZeroTo`、0 分 NFT 换币得 0 枚、批量付款顺序：先花金库余额再铸缺口、余额为 0 时全部铸造、余额足够时不铸造）；`draw`（`VaultEmpty`、`HeightCapReached`、预留计数、价格 44e18 精确、代币留在金库而不是被销毁）；',
    '- Vault/Token（§10）：`swapBatch` 的每条语义（`EmptyBatch`、`BatchTooLarge`、`DuplicateId`（非严格递增）、`NotOwner`、`ZeroTo`、0 分 NFT 换币得 0 HAHA、批量付款顺序：先花金库余额再铸缺口、余额为 0 时全部铸造、余额足够时不铸造）；`draw`（`VaultTooSmall` 在 `available` 为 0、10、11、15 且 `n` 为 1、2、5、6 时的边界，成功后未预留库存 ≥ 10，`HeightCapReached`，预留计数，价格精确为 44e18，代币留在金库而不是被销毁）；')

rep('- 抽签与惩罚：设算力分布，例如一家 50% 加 10 家各 5%，模拟 10,000 块，输出每家的实际胜率，和不加惩罚时对比。结果写进测试报告。',
    '''- 抽签与惩罚：设算力分布，例如一家 50% 加 10 家各 5%，模拟 10,000 块，输出每家的实际胜率，和不加惩罚时对比。结果写进测试报告。
- 难度与间隔（对应 §6.4.1）：Foundry 或 Python 都要覆盖算力突增 10 倍、突降 10 倍、算力降到 1%、完全离开再回来；断言难度两侧都能动、每块夹紧 4 倍、空窗放宽、不会卡死、有算力时间隔等于 `WINDOW_BLOCKS`（1333）、任何调节和开关窗都没有读 `block.timestamp`。
''')

# 13.10 add min vault tests — insert after 预留与不空池
rep('- **预留与不空池**：随机序列下 `liveCount ≥ reservedCount` 始终成立；`draw` 成功后，对应票结算时一定能发出 NFT（不会出现“登记了但没有 NFT”）。',
    '- **预留与不空池**：随机序列下 `liveCount ≥ reservedCount` 始终成立；`draw` 成功后，对应票结算时一定能发出 NFT（不会出现“登记了但没有 NFT”）。成功的 `draw(n)` 之后 `available ≥ 10`；`available ≤ 10` 时任何 `n` 都回滚；`available = 11` 只允许 `n = 1`。')

rep('- `MAX_SWAP_BATCH`、`MAX_DRAW_BATCH`、`settle.maxDraws` 由实测确定：最坏情况（每个 NFT 冷存储、树的每一层都新写）≤ 16,777,216 × 70%。树结构要在槽位数达到 10 万、100 万、2^32 稀疏下各测一次 gas。',
    '- `MAX_SWAP_BATCH` 和 `settle` 的单笔 `maxDraws` 由实测确定：最坏情况（每个 NFT 冷存储、树的每一层都新写）≤ 16,777,216 × 70%。`MAX_DRAW_BATCH` 已定为上限 20，若实测超气只能调低。树结构要在槽位数达到 10 万、100 万、2^32 稀疏下各测一次 gas。')

# milestones M0 mention 10 min? skip

# §15.1 explorer
rep('  - 正在进行的窗口用 `WindowOpened` 和 `currentWindow()`，显示剩余 BSC 块数和当前领先者。',
    '  - 正在进行的窗口用 `WindowOpened` 和 `currentWindow()`，显示剩余 **BSC 块数**以及按 0.45 秒换算的大约分钟数（目标约 10 分钟一块，不用链上时间戳做倒计时）、当前 `shareCount` / `TARGET_SHARES`（64）、当前 `shareTarget`、上一块难度是升还是降、当前领先者。空窗顺延时明确标出“已放宽门槛、窗口延长”。')
rep('  - “进下一块” = 当前窗口里已上链的 share，最优的高亮；',
    '  - “进下一块” = 当前约 10 分钟窗口里已上链的 share，最优的高亮；')
rep('  - 抽奖票状态：待开奖票数、预留数、每张票的开奖高度（`resolveHeight`）和倒计时；',
    '  - 抽奖票状态：待开奖票数、预留数、未预留库存 `available`（≤ 10 时标明暂停抽奖）、每张票的开奖高度（`resolveHeight = tip+2`，大约再等 20 分钟）和按 BSC 块数换算的倒计时；')

# ---------- §16 replace ----------
idx = s.find('## 16. 需要 L 拍板的问题')
assert idx != -1
idx2 = s.find('## 附录 A：', idx)
assert idx2 != -1
SEC16 = r'''## 16. 决定日志与待实测项

### 16.1 决定日志（2026-12-05，北京时间）

L 于 t189u 答复：创世种子用 `haha.meme`；名称为 HahaChain / HAT / HAHA；每局都出块、0 分照常出块；其余原开放问题均按 B 的建议采纳。随后补充：抽奖价固定 44 HAHA、团队矿工为 `hahameme.ai` 且挖到的每一局都换进金库（t190u）；抽奖不退款，金库未预留 NFT 必须多于 10 枚才可抽（t191u）；出块目标约 10 分钟，难度必须可升可降（t192u）。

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
| Q20 | 金库初始化 | 团队把正常挖到的**所有**局都换进金库，不挑、不设预留、不设管理员入口 | L t189u、t190u |
| Q20b | 团队矿工身份 | **`hahameme.ai`**（L 本人）。链上记录见 §10.5。公开承诺：这个身份挖到的每一局都换进金库。这是社会承诺，不是合约强制 | L t190u |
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

'''
s = s[:idx] + SEC16 + s[idx2:]

# appendix A additions
rep('- 脚本：`/workspace/haha-chain/tools/`（`tagfreq.py` 重放，`tagdefs.py` 标签定义，`tiers.py` 相关性与分级模拟，`gentable2.py` 生成文中的表格）。',
    '''- 脚本：`/workspace/haha-chain/tools/`（`tagfreq.py` 重放，`tagdefs.py` 标签定义，`tiers.py` 相关性与分级模拟，`gentable2.py` 生成文中的表格，`retarget_sim.py` 难度与间隔仿真）。
- `bsc_blocktime.json`：2026-12-05 BSC 出块间隔实测（最近 200 / 2,000 块均为 0.450000 秒），用于确定 `WINDOW_BLOCKS = 1333`。
- `retarget_sim.json`：§6.4.1 的难度与间隔仿真结果。
- 创世种子：`keccak256(bytes("haha.meme")) = 0x98bd5f74b3de60112d763c48396460a0d4315f4042e28f16b999d79a34f40295`。
- 团队 `.ai`：见 §10.5，BSC 高度 137,480,570 的读链记录。''')

# leftover HahaScore
s = s.replace('`HahaScore` 只有 Vault 能铸造', '`HAHA` 只有 Vault 能铸造')
s = s.replace('HahaScore', 'HAHA')  # if any remain

# leftover Q refs
for a,b in [
    ('见 Q10','见 §16.1 Q10'),
    ('见 Q16','见 §16.1 Q16'),
    ('见 Q18','见 §16.1 Q18'),
    ('见 §16 Q','见 §16.1 Q'),
    ('L 回答 §16 后定稿 v1.0','L 已定稿 v1.0；'),
]:
    s = s.replace(a,b)

# a few "Haha Chain 页面"
s = s.replace('Haha Chain 页面', 'HahaChain 页面')
s = s.replace('如果 Haha Chain 永远', '如果 HahaChain 永远')

# "44 枚" in economic section can stay or become 44 HAHA — replace common phrases
s = s.replace('固定 44 枚代币', '固定 44 HAHA')
s = s.replace('付 44 代币', '付 44 HAHA')
s = s.replace('花 44 枚抽奖', '花 44 HAHA 抽奖')

P.write_text(s)
print('wrote', P, 'chars', len(s), 'lines', s.count('\n')+1)
