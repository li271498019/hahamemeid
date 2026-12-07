## 10. 单向换币与抽奖金库（L t183u–t188u 定稿）

> 这一节取代早先的“包装/赎回”设计。L 的最终决定：
> 1. **换币是单向的**：NFT 可以换代币，**代币不能换回指定 NFT**；
> 2. 被换币的 NFT **锁进金库**；
> 3. 任何人可以用**固定 44 枚代币**向金库抽一个**随机** NFT，抽奖付的代币**留在金库里**（不销毁）；
> 4. 金库先用自己的代币余额付换币款，**不够的部分从 0 地址铸出来**；
> 5. **没有“每个 NFT 只能换一次”的限制，也没有“只有首次换币才能铸币”的限制**。抽出来的 NFT 可以再次换币，再次换币同样先花金库余额、不足再铸（t184u 曾提出过限制，t185u 取消）。
>
> 已被 L 否决、仅作记录的备选：①“每个 NFT 一生只能换一次币”；②“只有首次换币可以铸币，再次换币只付金库余额”。这两条能让总量有硬上限（见 §10.7），但 L 认为“抽中再换成币的套利”是玩法，不是漏洞。

### 10.0 计分规则（L t186u）

- 一局的分数只有一条规则：**每吃到一颗食物 +1 分，没有任何别的加分项**。所以 `score == 吃到的食物数 == 换币时得到的代币枚数（×1e18）`。
- 身体长度 = 初始长度 3 + score。已对照引擎核实：`rules.py` 里只有 `apply()` 吃到食物时 `score += 1` 并且不缩短尾巴；`play()` 结束时若 `len(snake) != 3 + score` 会直接抛 `RuntimeError`；spec 里也写着“长度恒等于 3 + 分数”。所以长度不是独立维度，**不作为稀有度来源**（§9.2 的标签不使用长度）。

### 10.1 合约

- `HahaChainVault`：无管理员。构造函数里部署 `HahaScore`（ERC-20，18 位小数）并记为唯一铸币者；金库持有被换进来的 NFT 和抽奖收来的代币。
- `HahaScore`：标准 ERC-20，**只有 `mint`，没有 `burn`**，只允许 Vault 调用 `mint`；无手续费、无黑名单、无钩子、不可暂停；可选 EIP-2612 permit（Q10）。**代币永远不会被销毁**（金库不烧代币），总量只增不减。
- 分数来源只有 `HahaChain.headerOf(id).score`，Vault 不接受外部传入的分数。
- 常量全部 immutable：`DRAW_PRICE = 44e18`、`MAX_SWAP_BATCH`、`MAX_DRAW_BATCH`、`MAX_DRAWS_PER_HEIGHT`（见 §10.5）。

### 10.2 接口

```solidity
function swap(uint256 id, address to) external;                         // = swapBatch([id], to)
function swapBatch(uint256[] calldata ids, address to) external;        // NFT -> 代币，单向
function draw(uint256 n, address to) external returns (uint256 ticketId); // 付 n*44e18，登记 n 次抽奖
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
error VaultEmpty();            // draw：可抽数量 liveCount - reservedCount < n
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

1. `1 ≤ n ≤ MAX_DRAW_BATCH`，`to != 0`。要求 `liveCount − reservedCount ≥ n`，否则 `VaultEmpty` 回滚（不排队）。
2. `resolveHeight = tip + 2`（见下，**不是**下一块）。该高度已登记的抽奖数 + n 不得超过 `MAX_DRAWS_PER_HEIGHT`，否则 `HeightCapReached`。
3. 把 `n × 44e18` 代币从调用者拉进金库（**留在金库，不销毁**，也不是转给谁）。
4. 记一张票：`Ticket{ owner, to, n, resolveHeight, availableAtCommit = liveCount − reservedCount, settledDraws = 0 }`，`reservedCount += n`。**预留保证“登记过的抽奖一定有 NFT 可发”**：只有抽奖能把 NFT 取出金库，而 `liveCount ≥ reservedCount` 始终成立。

**为什么是 `tip + 2`**：登记时 `tip + 1` 的窗口正开着，链上已经能看到该窗口里的最优 share，也就能大致推出这一块的开奖熵。窗口 `tip + 2` 要等 `tip + 1` 封块后才能开始挖，所以登记时它的熵没人知道。代价：开奖延迟 1–2 个窗口（约 90–180 秒，取决于 `WINDOW_BLOCKS`）。

**开奖熵 `drawEntropy_k`**（封块时写进头部，永久保存）

```
drawEntropy_k = keccak256(abi.encode(DOMAIN_DRAW, k, prevBlockHash_k, winningShareHash_k))
```

- 它来自这一块的 **PoW 产物**（赢家那份 share 的哈希，以及上一块哈希），所以属于“用 Haha Chain 的 blockHash 开奖”。
- **故意不用整个 `blockHash`**：`blockHash` 里有 `shareCount`、`windowStart/End`，赢家可以靠多交几个无关紧要的“依次变好”的 share、或者拖到不同的窗口再交，白白多出许多可选值。`winningShareHash` 是整个窗口的**最小值**，赢家没法凭空挑，只能整体隐瞒。（需要同步改 §4.1：头部里单独存 `drawEntropy`；`blockHash` 公式不变。）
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

**没有新块时**：`settle` 返回 `NotYetResolved`，票一直保留，**没有超时作废、没有退款**（因为熵是封块时永久写进头部的，晚多久结算都一样；也就没有 256 块 `blockhash` 过期问题）。如果 Haha Chain 永远不再出块，这些票就一直等——但那时整条链也已经停了。窗口顺延机制（§6.3）保证只要还有人挖就会出块。我没有加退款：退款会让“超时后撤销”变成对结果有信息优势的期权，并且破坏上面的确定性。是否需要退款见 Q16。

**矿工/赢家操纵分析（开奖熵 = 第 `resolveHeight` 块赢家的 share 哈希）**

| 手段 | 能做到什么 | 代价与上限 |
|---|---|---|
| 赢家在多个能赢的 share 里挑一个 | 得到第二个可选熵 | 需要同时拥有窗口里最好的两个 share，概率约 p²（p 为其算力占比）。只有两个选项，不是任意重抽 |
| 赢家整体隐瞒（不交） | 换成第二名当赢家，熵改变 | 损失这一块的 NFT 奖励，并且需要第二名恰好赢；窗口里没有别的 share 时会顺延，进入新窗口，熵彻底重算，但赢家也失去这块 |
| 靠 `shareCount`、窗口时间制造不同熵 | —— | **熵里不含这些字段，无效** |
| 拖延 `finalize` | —— | 熵在窗口结束时已定，拖延不改变它 |
| 其它矿工抢先 | —— | share 绑定了发送者地址，抢跑无效 |
| BSC 出块方 | —— | 熵不含 BSC 的任何随机量 |

**上限**：攻击者最多多出 1 个可选结果（概率 p²）或者放弃一块奖励换取改变结果（概率 p）。所以只要“同一高度上被抽奖影响的总奖品价值”小于“放弃一块的奖励 + 少量成本”，攻击就不划算。因此加了 **`MAX_DRAWS_PER_HEIGHT`**（每个开奖高度最多登记多少次抽奖，建议 100 次，D 和 L 再定）来限制**一个熵暴露的总价值**。这是无法根除的风险，只能压低；要如实告诉 L 和用户。
