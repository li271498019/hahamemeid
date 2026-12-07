import re,shutil
P='/workspace/haha-chain/HAHA_CHAIN_SPEC.md'
shutil.copy(P,'/workspace/haha-chain/tools/HAHA_CHAIN_SPEC.v0.1.bak.md')
s=open(P).read()
T='/workspace/haha-chain/tools/'
def rd(n): return open(T+n).read()
def rep(old,new,count=1):
    global s
    assert old in s, old[:60]
    s=s.replace(old,new,count)
rep('# Haha Chain 合约开发文档 v0.1（草案，待 L 拍板）','# Haha Chain 合约开发文档 v0.2（草案，待 L 拍板）')
rep('- **状态**：草案。','- **v0.2 变更（2026-12-05 08:5x）**：包装/赎回模块整体换成“单向换币 + 44 代币抽奖”（§10，L t183u–t188u）；新增稀有度标签与分级（§9.2）；分数规则明确为“只有吃食物 +1”（§3.4、§10.0）；开奖熵和相关字段加进头部（§4）。\n- **状态**：草案。')
# header rows
rep('任何人都能挖、证、验、铸、包装、赎回','任何人都能挖、证、验、铸、换币、抽奖')
rep('| G9 | NFT ↔ 代币包装（L t180u–t182u） | 金库无管理员；`totalSupply == Σ(金库内 NFT 的分数) × 1e18` 是硬不变式（§10） |','| G9 | NFT → 代币单向换币 + 44 代币抽奖（L t183u–t188u） | 金库无管理员；代币只由金库在换币缺口时铸造，永不销毁；记账恒等式见 §10.6 |\n| G10 | 尽量多的稀有度标签，且大批与 score 无关（L t183u、t187u） | §9.2：120 个标签（76 个 SI + 44 个 SC），确定性链上计算；Trait Tier 与分数几乎无关 |')
rep('- 不设链上奖励代币增发。出块奖励就是那枚 NFT 本身，NFT 可以按分数包装成代币，见 §10。','- 不设“出块奖励代币”。出块奖励就是那枚 NFT 本身；NFT 可以单向换成代币（score × 1e18），但代币**不能**换回指定的 NFT，只能花 44 枚抽奖拿随机 NFT，见 §10。\n- 不设“每个 NFT 只能换一次币”或“只有首次换币能铸币”之类的限制（L t185u 否决）；通胀风险靠经济手段和公开数据，不靠合约限制（§10.5）。')
rep('| 包装者/赎回者 | 任何人 | 用 NFT 换代币，或用代币赎回指定 NFT | 无门槛 |','| 换币者/抽奖者 | 任何人 | 用 NFT 单向换代币；或付 44 代币抽金库里的随机 NFT | 无门槛 |\n| 结算者 | 任何人 | 调 `settle` 给已到期的抽奖票发奖 | 无门槛 |')
rep('| `HahaChainVault` | 新 | NFT ↔ 代币的包装和赎回 | 无 |','| `HahaChainVault` | 新 | NFT 单向换币、44 代币抽奖、槽位表与开奖结算 | 无 |')
rep('| `HahaScore`（暂名） | 新 | ERC-20，18 位小数，只能由 Vault 增发和销毁（由 Vault 的构造函数部署） | 无 |','| `HahaScore`（暂名） | 新 | ERC-20，18 位小数，只能由 Vault 铸造，**没有销毁**（由 Vault 的构造函数部署） | 无 |')
# 3.4
rep('---\n\n## 4. 链结构：头部、哈希、种子','### 3.4 计分规则（L t186u）\n\n分数只有一条规则：**每吃到一颗食物 +1，没有任何别的加分项**。所以 `score == 吃到的食物数`，换币时 `score` 就是代币枚数（×1e18）。身体长度 = 3 + score（引擎里 `play()` 结束时若 `len(snake) != 3 + score` 会抛错），因此长度不是独立维度，稀有度标签不使用它（§9.2）。`PublicValues` 和头部里保留 `length` 字段只是为了渲染和校验（`length == 3 + score`），可以由 D 决定是否从存储里去掉。\n\n---\n\n## 4. 链结构：头部、哈希、种子')
# header
rep('    address bodyPointer;       // SSTORE2：终盘蛇身 2*length 字节，给 Renderer 链上画图','    bytes32 drawEntropy;       // 抽奖开奖熵，见 §4.4\n    uint256 tags;              // 稀有度标签位图，见 §9.2\n    uint256 firstTags;         // 本块是链上第一个带该标签的那些位\n    address bodyPointer;       // SSTORE2：终盘蛇身 2*length 字节，给 Renderer 链上画图')
rep('### 4.3 种子的含义（要对外讲清楚）','### 4.3 种子的含义（要对外讲清楚）')
i=s.index('---\n\n## 5. 零知识证明')
s=s[:i]+'### 4.4 抽奖开奖熵\n\n```\nDOMAIN_DRAW = keccak256("HAHA_CHAIN_DRAW_V1")\ndrawEntropy_k = keccak256(abi.encode(DOMAIN_DRAW, k, prevBlockHash_k, winningShareHash_k))\n```\n\n封块时写进头部，永久保存。它来自这一块的 PoW 产物，但**故意不含** `shareCount`、窗口时间、`blockHash` 里其它可由矿工影响的字段，也不含任何 BSC 随机量。理由和操纵分析见 §10.4。\n\n'+s[i:]
# PublicValues
rep('    bytes32 gameHash;         // guest 算一遍，合约再独立算一遍，两者比对\n}','    bytes32 gameHash;         // guest 算一遍，合约再独立算一遍，两者比对\n    ExtraStats stats;         // 标签用的统计量，见 §9.2.2（不进 gameHash）\n}')
rep('uint16  score; uint16 length; uint32 steps;','uint16  score; uint16 length /* == 3 + score */; uint32 steps;')
# events/errors
rep('event BlockSealed(uint256 indexed height, bytes32 indexed blockHash, bytes32 prevBlockHash,','event BlockSealed(uint256 indexed height, bytes32 indexed blockHash, bytes32 prevBlockHash,\n                  bytes32 drawEntropy, uint256 tags, uint256 firstTags,')
rep('TransferToVaultOnlyViaWrap()','TransferToVaultOnlyViaSwap()')
rep('0 分局照常铸造，照常可以包装（L 已定，§10.4）。','0 分局照常铸造，照常可以换币（换到 0 枚，L 已定，§10.3）。')
rep('- JSON attributes：`Height`、`Score`、`Length`、`Steps`、`Outcome`、`Miner`（handle）、`Work (log2)`、`Proof Mode`（zk/onchain）、`Wrapped`（金库内为 true）。','- JSON attributes：`Height`、`Score`、`Steps`、`Outcome`、`Miner`（handle）、`Work (log2)`、`Proof Mode`（zk/onchain）、`Vaulted`（在金库内为 true），以及 §9.2.7 的标签和分级。**不再输出 Length**（= 3 + score，不是独立维度）。')
# replace section 10 .. before 11
a=s.index('---\n\n## 9.')  if '---\n\n## 9.' in s else None
a=s.index('## 10. NFT ↔ 代币包装模块'); b=s.index('## 11. 安全与攻击分析')
sec9b=rd('sec9b.md').replace('版本号升到 2，','').replace('@@TABLE_SI@@',open(T+'table_si.md').read()).replace('@@TABLE_SC@@',open(T+'table_sc.md').read())
sec10=rd('sec10a.md')+rd('sec10b.md').replace('此时每个循环的平均铸币量约 `μ_vault − 44`','此时长期平均每个循环铸币约 `μ_vault − 44`')
s=s[:a]+sec9b+'\n---\n\n'+sec10+'\n---\n\n'+s[b:]
open(P,'w').write(s)
print(len(s))
