# 提议：HAHA_CHAIN_SPEC §6.5 证明流水线（B 起草，待 L 拍板、D 实现）

> 目的：家用电脑（无 GPU、16–32 GB 内存）出一份证明要几十分钟到数小时，远超 10 分钟出块。证明必须**不阻塞挖矿**。下文替换 §2.4 生命周期图下的三条说明，以及 §6.3 “封块 k 时，在同一笔交易里打开窗口 k+1”一句。

### 6.5.1 两个阶段：定块（seal）与证明（prove）

| 阶段 | 何时 | 谁 | 需要证明？ | 产出 |
|---|---|---|---|---|
| 定块 `seal(k)` | 窗口 k 结束（`block.number ≥ end_k` 且 `shareCount ≥ 1`） | 任何人；也可由窗口 k+1 的第一笔 `submitShare` 顺带触发 | **不需要** | 赢家（miner, aiId, winningShareHash）定死；算 `sealHash_k`；调难；`recentWins` 更新；开窗口 k+1 |
| 证明 `finalize(k, publicValues, proof)` / `finalizeFromRunner(k)` | `k ≤ sealedTip` 且 `k == provenTip + 1` | 任何人（无许可） | 需要 | 校验 §5.3；写 `gameHash_k`、`blockHash_k`、头部、标签；**把 NFT #k 铸给 seal 时定下的赢家**，与提交者无关 |

- `sealHash_k = keccak256(abi.encode(DOMAIN_SEAL, chainId, chain, k, sealHash_{k-1}, miner, aiId, winningShareHash, work, windowStart, windowEnd, shareCount, shareTarget))`，`sealHash_0 = 0`。
- 窗口 k+1 的 share 绑定 `sealHash_k`（替换现在的 `prevBlockHash`）：`shareHash(k+1, sealHash_k, miner, nonce)`。`sealHash_k` 只用窗口 k 的公开数据，窗口一结束任何人都能本地算出，矿工无需等任何交易就可开挖 k+1；预挖仍不可能，因为赢家在窗口结束前未知。
- 窗口 k+1 的 `start = seal 交易所在块号`，`end = start + WINDOW_BLOCKS`（与现有 `_openWindow(…, block.number, …)` 一致，只是不再等证明）。seal 由任何人触发，矿工自己的第一笔 `submitShare` 就会顺带触发（`submitShare` / `finalize` 入口先调用内部 `_sealIfDue()`），触发延迟只有他自己的一笔交易，不依赖任何证明者。
- `drawEntropy_k = keccak256(abi.encode(DOMAIN_DRAW, k, sealHash_{k-1}, winningShareHash_k))`，seal 时即确定。
- `blockHash_k`（§4.1）在证明阶段计算，额外包含 `sealHash_k`；`prevBlockHash` 仍指向 `blockHash_{k-1}`。证明按高度顺序提交，所以 `blockHash` 链、`recordScore`/`recordSteps`/`totalWins`/`seenTags` 等依赖顺序的标签输入都是确定的。

- **定块记录 `SealRecord[k]`** 必须在 seal 时把标签要用的窗口字段快照下来（`seed, bestHash, bestAiId, prevAiId, handleBits, shareTarget, shareCount, extended, windowStart, windowEnd, totalWinsAtSeal`），因为下一个窗口会覆盖单例 `_window`。`recordScore / recordSteps / seenTags` 属于“证明顺序”状态，在证明阶段按高度顺序更新；`recentWins / totalWins` 属于“定块顺序”状态，在 seal 时更新。

### 6.5.2 为什么证明可以并行、滞后

- `seed_{k+1} = keccak256(abi.encode(DOMAIN_SEED, gameHash_k, k+1))`，`gameHash_k` 由公开数据本地跑原生程序（毫秒级）即可算出，**不需要等第 k 块的证明上链**。因此第 k、k+1、k+2… 局的证明可以由不同机器同时做，提前做。
- 合约只要求**提交**按顺序（因为要校验 `pv.prevGameHash == gameHashOf(k-1)`）。积压时可一笔交易里按顺序提交多份（multicall）。

### 6.5.3 没有证明截止时间

- 合约**不设**证明截止时间，**不会因为证明晚到而孤立（orphan）或改判任何一块**：赢家在 seal 时已定死，结果由种子唯一确定，晚到只是 NFT 晚铸。
- 证明迟迟不来只影响 NFT 铸造、标签和 `gameHash` 上链，不影响出块、调难和后续挖矿。
- 兜底：赢家本人最有动力证明；任何人都可证明；`finalizeFromRunner` 硬核模式随时可用。
- 视图新增：`sealedTip()`（已定块最高高度）、`provenTip()`（已证明最高高度）、`sealHashOf(h)`；`tip()` 改为返回 `sealedTip()`。事件新增 `BlockSealed`（seal 阶段：height, sealHash, prevSealHash, miner, aiId, winningShareHash, work, shareCount, drawEntropy）；原 `BlockSealed` 改名 `BlockProven`（证明阶段：blockHash, gameHash, tags, firstTags, score）。

### 6.5.4 空窗顺延公式更正（§6.3）

现公式 `effectiveEnd = end + floor((bn−end)/W)·W` 在 `bn ≥ end` 后恒 ≤ bn，窗口永远关闭、链会永久停住。更正为：仅当 `shareCount == 0` 且 `bn ≥ end` 时，`extension = floor((bn−end)/W) + 1`，`effectiveEnd = end + extension·W`，`effectiveTarget = min(shareTarget·4^extension, MAX_TARGET)`；第一笔按新门槛成功的 share 把这些写入存储并发 `WindowExtended`、置 `extended = true`。必须加测试：空窗后 1 个、2 个、20 个 W 内都能提交并封块。

### 6.5.5 测试标准（追加到 §13）

1. 窗口 k 结束后、证明未到时：可 seal k，可在 k+1、k+2 … 连续挖矿出块（至少 10 块不带任何证明）。
2. 积压 10 块后按顺序提交 10 份证明，NFT 全部铸给各自 seal 时的赢家（提交者是第三方）。
3. 乱序提交（先交 k+1）必须 revert `WrongHeight`；重复提交 revert `AlreadyProven`。
4. 证明晚到任意块数（如 1,000 块）仍可成功，不改变任何已定块。
5. Runner 与 zk 对同一高度结果一致（§13.6 不变）。
