P='/workspace/haha-chain/HAHA_CHAIN_SPEC.md'
L=open(P).read().split('\n')
def setline(prefix,new):
    idx=[i for i,l in enumerate(L) if l.startswith(prefix)]
    assert len(idx)==1,(prefix,idx); L[idx[0]]=new
def after(prefix,new_lines):
    idx=[i for i,l in enumerate(L) if l.startswith(prefix)]
    assert len(idx)==1,(prefix,idx); L[idx[0]+1:idx[0]+1]=new_lines
setline('| Q10 |','| Q10 | 代币要不要支持 EIP-2612 permit？ | 要（换币和抽奖前免授权） |')
setline('| Q11 |','| Q11 | 抽奖登记用 `tip + 2` 开奖，而不是你说的“下一块”（`tip + 1`）。同意吗？原因：`tip+1` 的窗口已经开着，里面的 share 能提前泄露开奖熵；代价是多等约 1 个窗口 | 同意 `tip + 2` |')
after('| Q14 |',[
'| Q15 | 抽奖限额：`MAX_DRAW_BATCH`（单笔最多抽几次）和 `MAX_DRAWS_PER_HEIGHT`（单个开奖高度最多登记多少次，用来限制一个熵暴露的总价值）。会被占满骚扰，但不会亏钱 | 单笔 ≤ 20，单高度 ≤ 100；D 按 gas 实测再调 |',
'| Q16 | 开奖一直没有新块时，是否给“超时退款”？我默认**不给**：熵永久存在头部，晚结算没有损失；退款会产生期权式的信息优势并破坏确定性 | 不给 |',
'| Q17 | 开奖熵只用 `winningShareHash + prevBlockHash`，而不是整个 `blockHash`（因为后者含 `shareCount`、窗口时间，赢家能多出许多可选值）。同意吗？ | 同意 |',
'| Q18 | 抽奖价格固定 44（你的决定）。要不要把“价格随金库平均分浮动 `max(44, ⌈μ_vault⌉)`”作为备选保留？ | 保持固定 44，页面实时显示期望；浮动价格仅作备选 |',
'| Q19 | 稀有度标签：确认 120 个标签的集合、SC/SI 分组规则（|r| ≥ 0.10）、权重 `round(log2(1/p))`、Trait Tier 阈值 8/15/24/34/50；确认证明程序增加 `ExtraStats`（§9.2.2） | 确认；阈值和权重在 M0 用 ≥ 2 万局重算，部署时冻结 |',
'| Q20 | 金库初始化：团队把正常挖到的**所有**局都放进金库（高分低分都放，不挑，不设预留、不设管理员入口），并公开团队的 `.ai` 地址 | 采用 |',
'| Q21 | 换币只接受 NFT 的 owner 本人调用（不接受授权操作者代换）。会让挂单合约的卖家用不了，但攻击面最小 | 同意 |',
'| Q22 | 已被否决的备选（记录用）：A 每个 NFT 一生只换一次币；B 只有首次换币能铸币。若 L 将来想要总量硬上限，只需加一个 `swappedBefore[id]` 标志（§10.7） | 保持现状 |',
])
setline('- `literal1000.json` 和','- `literal1000.json` 和 `literal1000-summary.json`：1,000 局逐步执行语义的分数、步数和结局（均分 42.133，中位数 42，标准差 21.43，P(score>44) = 46.7%）。\n- `tagfacts1000.json`、`tagfacts_1000_7000.json`：7,000 局（种子 0–6,999）逐步执行重放的标签事实（分数、步数、死因、终盘蛇头/蛇尾/包围盒、障碍数、初始朝向、第一颗食物距离、前 8 步动作、最长未进食、最长直线、转向数、第一颗食物步数、前 100 步食物数）。7,000 局均分 42.577，中位数 44，标准差 21.01，P(score>44) = 48.0%，E[score−44 | score>44] = 16.46。\n- `tag_analysis.json`、`tier_analysis.json`：每个标签的频率、与 score 的相关系数、分组、权重，以及 Trait Tier 阈值和分布。\n- 脚本：`/workspace/haha-chain/tools/`（`tagfreq.py` 重放，`tagdefs.py` 标签定义，`tiers.py` 相关性与分级模拟，`gentable2.py` 生成文中的表格）。')
open(P,'w').write('\n'.join(L))
