P='/workspace/haha-chain/HAHA_CHAIN_SPEC.md'
L=open(P).read().split('\n')
def setline(prefix,new):
    idx=[i for i,l in enumerate(L) if l.startswith(prefix)]
    assert len(idx)==1,(prefix,idx)
    L[idx[0]]=new
def after(prefix,new_lines):
    idx=[i for i,l in enumerate(L) if l.startswith(prefix)]
    assert len(idx)==1,(prefix,idx)
    L[idx[0]+1:idx[0]+1]=new_lines
# §11
setline('| 11.15 |','| 11.15 | 金库重入 | 本模块没有 `safeTransferFrom` 和接收方回调；所有入口 `nonReentrant`；NFT 转出一律用 `transferFrom`；代币是自己的无钩子 ERC-20。用恶意接收合约、恶意代币接收地址做测试（§13.4） |')
setline('| 11.16 |','| 11.16 | ERC-721 回调 | HahaChain 禁止把 NFT 直接转进金库（§10.8，`TransferToVaultOnlyViaSwap`）；`_safeMint` 铸给赢家时，如果赢家是合约，会触发回调，所以 `finalize` 要先写完全部状态再 mint，并加 `nonReentrant` |')
after('| 11.19 |',[
'| 11.20 | 抽奖开奖熵被操纵 | 熵 = `winningShareHash` 与 `prevBlockHash` 的哈希，登记时用 `tip+2` 保证不可知；赢家最多有 p² 概率多一个可选结果，或放弃一块奖励换一次改变；用 `MAX_DRAWS_PER_HEIGHT` 限制单个熵暴露的价值。详见 §10.4' ,
'| 11.21 | 开奖后用换币入库改变结果 | 槽位表只追加，结果由“登记时前缀 + 熵 + 前面的票”决定，与结算人、时间无关（§10.4，§13.4 专项测试） |',
'| 11.22 | 金库平均分高于 44 时的套利与通胀 | 无合约限制（L t185u 决定）；页面实时显示 `μ_vault` 和每次抽奖期望；风险与应对见 §10.5 |',
'| 11.23 | 靠额外算力“买”稀有标签 | `V_*`（blockHash 形态）、`P_LUCK_*` 可以通过更多 PoW 换来：成本约等于该标签的 1/p 倍工作量；`gameHash`、高度、对局类标签无法靠算力获得。对 `V_BLOCK_*` 这类仅靠运气/算力的标签，权重按理论频率取，不对外宣称“不可刷” |',
])
# §12.2
setline('| `wrapBatch` / `redeemBatch`','| `swapBatch`（每个 NFT） | 12 万–20 万（NFT 转移 + 槽位表追加与树更新 + 读分数 + 代币转账/铸造） | 每个 NFT 0.000006–0.00001 | 约 $0.003–0.005 |\n| `draw(n)` | 约 15 万 + 每次抽奖 3 万 | 0.0000075 + 每次 0.0000015 | 约 $0.004 + $0.0007/次 |\n| `settle`（每次抽奖） | 10 万–25 万（树上查第 j 个、移除、NFT 转出、事件） | 每次 0.000005–0.0000125 | 约 $0.0025–0.006 |\n\n以上三行都是**估计**，D 按实测定稿，并据此定 `MAX_SWAP_BATCH`、`MAX_DRAW_BATCH`、`settle` 的 `maxDraws` 上限。')
# §13.1
setline('- Vault/Token：§10.2','- Vault/Token（§10）：`swapBatch` 的每条语义（`EmptyBatch`、`BatchTooLarge`、`DuplicateId`（非严格递增）、`NotOwner`、`ZeroTo`、0 分 NFT 换币得 0 枚、批量付款顺序：先花金库余额再铸缺口、余额为 0 时全部铸造、余额足够时不铸造）；`draw`（`VaultEmpty`、`HeightCapReached`、预留计数、价格 44e18 精确、代币留在金库而不是被销毁）；`settle`（`NotYetResolved`、严格先后顺序、`NothingToSettle`、一票多抽不重复）；`HahaScore` 只有 Vault 能铸造、没有任何销毁入口；直接转 NFT 进金库被拒；捐赠代币进金库的记账。')
setline('- 随机长度和随机顺序的 `wrapBatch`','- 随机长度、随机顺序、随机持有人的 `swapBatch` / `draw` / `settle` 序列；随机 `ids`（含重复、乱序、不属于调用者的 id）必须全部回滚且不改状态。')
setline('### 13.3 不变式测试','### 13.3 不变式测试（handler 随机调用：挖矿、封块、换币、抽奖、结算、代币转账/捐赠、转给黑洞地址）')
setline('- §10.4 的 I1–I6','- §10.6 的 I1–I8（**强制**，ghost 变量记录 `D`、`Don`、`S_all`、`B`、`Mn`；I9 说明不要加硬上限）。特别检查 I1/I2 恒等式、I4（铸币后金库余额为 0）、I5/I6（NFT 账与预留计数）。')
setline('- 赢家是会在 `onERC721Received`','- 赢家是会在 `onERC721Received` 里回调 `finalize`、`submitShare`、`swapBatch`、`draw`、`settle` 的合约。')
setline('- 赎回接收方是恶意合约','- 抽奖的 `to`、换币的 `to` 是恶意合约：由于转出用 `transferFrom` 且代币无钩子，不会触发回调，测试要证明这一点；`to` 是不能接收 NFT 的合约时 NFT 留在那里，金库状态仍然正确。')
setline('- `forge snapshot` 固定基线','- `forge snapshot` 固定基线，`submitShare`、`finalize`、`swapBatch(1/10/MAX)`、`draw(1/MAX)`、`settle(1/10/MAX)`、`Runner.step` 都要有上限断言。')
setline('- `MAX_BATCH` 由实测确定','- `MAX_SWAP_BATCH`、`MAX_DRAW_BATCH`、`settle.maxDraws` 由实测确定：最坏情况（每个 NFT 冷存储、树的每一层都新写）≤ 16,777,216 × 70%。树结构要在槽位数达到 10 万、100 万、2^32 稀疏下各测一次 gas。')
# add new test sections after 13.9 block: find '## 14. 部署' and insert before preceding '---'
txt='\n'.join(L)
new13='''### 13.10 抽奖与金库专项测试（强制）
- **预留与不空池**：随机序列下 `liveCount ≥ reservedCount` 始终成立；`draw` 成功后，对应票结算时一定能发出 NFT（不会出现“登记了但没有 NFT”）。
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

'''
marker='---\n\n## 14. 部署'
assert marker in txt
txt=txt.replace(marker,new13+marker,1)
L=txt.split('\n')
# §15 M table
setline('| M0 | B（C 协助）','| M0 | B（C 协助） | L 回答 §16 后定稿 v1.0；修正 `rules.py` 和官网 JS 的快进语义；发布逐步执行语义下的基准；用 ≥ 2 万局重测标签频率、权重和 Trait Tier 阈值（C 协助跑批） | 规范 v1.0 + 修正 PR |')
setline('| M1 | B |','| M1 | B | SP1 guest（含 `ExtraStats`）+ 证明 CLI（`haha-prove <height>`）；周期数和证明时间实测；3 份证明 fixture；四端等价工具；标签参考实现（Python/Rust/JS） | 工具库 + 实测报告，替换本文所有“估计” |')
setline('- **金库区**：`Wrapped`','- **金库区**（必须做）：\n  - 实时指标：金库内 NFT 数、金库平均分 `μ_vault = liveScoreSum / liveCount`、**每次抽奖的期望 `μ_vault − 44`**（大于 0 红色警示）、金库代币余额、代币总量与流通量（`T − V`）；\n  - 金库内 NFT 的 score 分布直方图、**分数最高的 NFT 列表**、**Trait Tier 最高的 NFT 列表**、**金库里各标签的数量与稀有度分布**；\n  - 记账恒等式 I1/I2 的实时校验（由事件重算，不一致时红色报警）；\n  - 抽奖票状态：待开奖票数、预留数、每张票的开奖高度（`resolveHeight`）和倒计时；\n  - `swapBatch` 预览（`quoteSwap`：多少来自余额、多少铸造）；换币 0 分局和换币 = 把 NFT 送进抽奖池的醒目提示；\n  - 数据来源：`BatchSwapped`、`Swapped`、`DrawCommitted`、`PrizeAwarded`、`DrawSettled`、`liveCount`/`liveScoreSum`/`tokenBalance` 视图。')
open(P,'w').write('\n'.join(L))
