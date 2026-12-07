# HahaChain 标签统计 20,000 局重跑报告 (M0)

- 日期: 2026-12-05 (UTC)
- 状态: 20,000 局全部完成, 分析已跑, 验证通过
- 分支 (PR 用): `hahachain/c-tagstats`
- 目标目录 (L 2026-12-05 定): 仓库 `hahachain/measurements/` (不是规格里的 `docs/measurements/`, 以 L 说的为准)

## 1. 跑了什么

- 种子范围: 0–19999 (test-v2, 共 20,000 局)
- 规则版本: 修正后的逐步执行 `rules.py` (fast-forward PR 分支 `hahachain/c-fastforward` 的 staged 文件 `~/workspace/hahachain-work/fastforward/HahaAgent/rules.py`, md5 `3d9171a9a507b295cf3b8c821d44b90d`, 跑完后复核 md5 未变)
- 权重: 已验证与部署的 modelHash 一致 (`0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550`)
- 推理: 真实 int8 模型, venv `~/workspace/hahachain-train/venv/bin/python`, 4 workers (VM 4 核)
- 脚本: `tools/tagfreq.py` (每 5,000 局一个 chunk, 4 个 chunk), 分析 `tools/analyze20k.py` (仓库 `hahachain/tools/tiers.py` 的逐字复制, 只改了输入输出路径; 同一 RNG seed 20261205; diff 已核对, 除路径/输出文件名外逻辑完全一致)

精确命令:

```
# chunk 0-5000 (首跑, tracked exec, 后被 SIGTERM 中断过一次, 见第 6 节)
python tools/tagfreq.py 0 5000 out/tagfacts_0_5000.json
# 其余 chunk 均为 detached (setsid + nohup):
python tools/tagfreq.py 5000 10000 out/tagfacts_5000_10000.json
python tools/tagfreq.py 10000 15000 out/tagfacts_10000_15000.json
python tools/tagfreq.py 15000 20000 out/tagfacts_15000_20000.json
# 合并 (4 个 chunk 排序拼接, 断言 20000 行且 i 0-19999 唯一)
# 分析:
cd run && ~/workspace/hahachain-train/venv/bin/python tools/analyze20k.py
```

各 chunk 耗时 (wall):

| chunk | 耗时 | 均分 | 中位数 |
|---|---|---|---|
| 0–5000 | 3665 s (61 min) | 42.646 | 44 |
| 5000–10000 | 5159 s (86 min) | 42.717 | 44 |
| 10000–15000 | 4736 s (79 min) | 42.499 | 43 |
| 15000–20000 | 4667 s (78 min) | 43.476 | 44 |
| 合计 chunk wall | 18227 s (约 5 h 04 min) | — | — |

首跑启动约 2026-12-05 01:5x UTC, 全部完成 (`ALL DONE`) 2026-12-05T08:57:56Z. 中间两次 VM 重启丢了约 64 分钟 + 44 分钟的部分 chunk 进度 (见第 6 节), 已重跑补齐, 不影响结果.

## 2. 分数分布: 20k vs 7,000 局附录

| 指标 | 7,000 局 (附录/规格) | 20,000 局 | 变化 |
|---|---|---|---|
| 均分 | 42.577 | 42.835 | +0.258 (+0.6%) |
| 中位数 | 44 | 44 | 0 |
| 标准差 | 21.01 | 20.989 | -0.02 |
| P(score > 44) | 48.0% | 48.27% | +0.27 pp |
| E[score-44 \| score>44] | 16.46 | 16.57 | +0.11 |
| 最高分 | (附录未给) | 125 (种子 10951) | — |
| 最低分 | (附录未给) | 0 (34 局) | — |
| P(score == 44) | 2.13% | 1.94% | -0.19 pp |
| 通关 (12,600 步) | 46 局 (0.657%) | 133 局 (0.665%) | +0.008 pp |
| 平均步数 / 中位步数 | (附录未给全量) | 1137.08 / 1044 | — |

死因分布 (20k): 碰墙 192 局 (0.96%), 碰障碍 6071 局 (30.36%), 碰自身 13604 局 (68.02%), 通关 133 局 (0.67%).

Score Tier 占比 (只看分数值, 边界不变):

| Tier | 边界 | 7,000 局 (规格 §9.2.6) | 20,000 局 |
|---|---|---|---|
| Bronze | <30 | 28.2% | 27.61% |
| Silver | 30–49 | 32.8% | 33.23% |
| Gold | 50–69 | 29.1% | 29.04% |
| Platinum | 70–89 | 8.8% | 9.04% |
| Diamond | >=90 | 1.07% | 1.08% |

结论: 分数分布与 7,000 局附录基本一致, 各项指标偏差都在 1% 以内 (均分 +0.6% 为最大偏差). 附录数字站得住.

## 3. 标签频率与权重

共 120 个标签. 权重规则 `w = round(log2(1/p))` (0–16 clamp), 与 7,000 局相比:

**权重变化的标签 (只有 2 个实测标签 + 4 个未触发标签):**

| 标签 | 7k k / p / w | 20k k / p / w |
|---|---|---|
| S_70_89 | 617 / 8.81% / 4 | 1809 / 9.05% / 3 |
| S_REPDIGIT | 634 / 9.06% / 3 | 1764 / 8.82% / 4 |
| T_STILLBORN | 0 / 0 / 11 | 0 / 0 / 12 |
| D_PERFECT | 0 / 0 / 11 | 0 / 0 / 12 |
| D_FOOD_ADJ | 0 / 0 / 11 | 0 / 0 / 12 |
| G_FOUR_WALLS | 0 / 0 / 11 | 0 / 0 / 12 |

其余 114 个标签权重全部不变. `D_CONQUEROR` 仍为 13 (20k 里只出现 2 次, k=2).

**没有新触发的标签**: 7,000 局里 k=0 的标签, 20,000 局里仍然全部是 0. 没有任何标签在 20k 里第一次出现.

**仍未触发的 4 个标签 (说清楚: 20,000 局里一次都没出现过):**

- `T_STILLBORN` (第一步就死), `D_PERFECT` (棋盘吃满), `D_FOOD_ADJ` (死时差一口吃到食物), `G_FOUR_WALLS` (蛇身触到四条边界)
- 95% 频率上界: 3/20000 = 0.015% (7,000 局时是 3/7000 = 0.043%)
- 权重: 分析 JSON 里是 12 (工具公式 `floor(log2(N/3))` 的结果). 注意: 规格 §9.2.3/§9.2.6 写的 "11" 是按 7,000 局算的值, 在 20,000 局下已过时; 若严格按 `round(log2(1/(3/N)))` 算则是 13. 工具给 12, 规格文字给 11, 严格取整给 13 —— 三个数不一致, 冻结权重时由 B/D 定一个 (见第 7 节 open question). 本 PR 不改动工具输出的 JSON, 如实上报 12.
- 对外口径按规格: 只能说"规则允许、目前模型没出现过", 不要宣称它们"存在".

**分组变化 (1 个):** `W_FEW_OBS` (障碍数 <= 55) 从 SI 翻到 SC, 因为它与 score 的相关系数从 7k 的 +0.097 升到 20k 的 +0.105, 刚过 §9.2 定的 |r| >= 0.10 的线 (k=2330, 远超 20 局门槛). 权重不变 (仍为 3). 后果: SI 标签数 76 -> 75, SC 44 -> 45, Trait Tier 模拟用的 SI 标签数 60 -> 59. 这是个边界情况 (0.105 离 0.10 很近), 再多数据可能翻回去, 冻结分组时由 B 定 (见第 7 节).

**模拟类频率 (R/V/P)**: 只有小幅抽样波动, 例如 `V_BLOCK_TAIL_8888` 1.03e-05 -> 1.68e-05, `R_SCORE_EQ_H_SUFFIX` 0.975% -> 1.04%; 权重均未变. `P_LUCK_24` 模拟中仍为 0 (理论约 7.6e-06, 权重 16 不变).

相对频率变化最大的实测标签都是小样本标签 (M_SPIRAL4 k=5->20, D_CONQUEROR k=1->2, G_STRAIGHT k=19->43, S_ZERO k=15->34), 属于抽样噪声范围, 没有系统性漂移.

## 4. Trait Tier 阈值: 保持不变

200 万合成样本 (实测对局 x 随机高度 x 随机哈希 x 随机 PoW 运气, RNG seed 20261205):

| 分位数 | 7,000 局 | 20,000 局 |
|---|---|---|
| 60% | 7.0 | 7.0 |
| 90% | 14.0 | 13.0 |
| 99% | 23.0 | 23.0 |
| 99.9% | 33.0 | 33.0 |
| 99.99% | 49.0 | 49.0 |

整数分级边界 (int_edges) **完全不变: 8 / 15 / 24 / 34 / 50**, 与规格 §9.2.6 一致:

| 分级 | traitPoints | 20k 全部 NFT 占比 | 7k 全部 NFT 占比 | 20k 金库 score<=44 | 20k score>44 |
|---|---|---|---|---|---|
| Common | <= 7 | 75.45% | 72.77% | 74.55% | 76.47% |
| Uncommon | 8–14 | 18.75% | 20.05% | 18.90% | 18.52% |
| Rare | 15–23 | 4.95% | 6.23% | 5.55% | 4.31% |
| Epic | 24–33 | 0.76% | 0.85% | 0.89% | 0.64% |
| Legendary | 34–49 | 0.083% | 0.089% | 0.101% | 0.061% |
| Mythic | >= 50 | 0.0096% | 0.0093% | 0.0097% | 0.0085% |

- 特征点数均值 7.012 (7k: 7.386), 最大值 103 (7k: 103, 不变)
- 特征点数与 score 的相关系数 -0.048 (7k: -0.030), 仍接近 0
- 规格 §9.2.6 的结论仍然成立: 金库里只剩 score <= 44 的 NFT 时, 抽到 Epic 及以上的概率约 1.00% (7k: 约 1.04%), 并不比整体 0.85% (7k: 0.95%) 低. 低分金库的抽奖仍有真实机会抽到稀有 NFT.

结论: **Trait Tier 阈值 8/15/24/34/50 保持不变, 可以冻结.** 90% 分位数的原始值从 14 变到 13, 但仍在 Uncommon 区间 (8–14) 内, 没有触及任何分级边界.

## 5. 验证证据

- 合并文件 `tagfacts_20000.json`: 20000 行, i 0–19999, 全部唯一 (脚本内断言通过)
- 种子 0–999 与 `literal1000.json` 逐项比对: score 与 steps **0 处不匹配** (1000/1000)
- 种子 230: score 8, steps 283, 碰障碍 (与此前 sibling stepwise 结果一致, STATUS.md 已记)
- 抽查重跑 (同一 staged stepwise `rules.py`, 同一 venv): 种子 15000–15004 (5 局) 与 19990–19999 (10 局), 与合并文件 **15/15 完全一致** (全部字段)
- `rules.py` md5 跑前跑后均为 `3d9171a9a507b295cf3b8c821d44b90d`
- `analyze20k.py` 与仓库 `hahachain/tools/tiers.py` 的 diff: 除输入输出路径/文件名外逻辑完全一致
- 各 chunk 行数: 5000 / 5000 / 5000 / 5000, 每个 chunk 的 log 均有 `rc=0` 与行数记录

## 6. 过程事故 (如实记录)

1. 首跑 (tracked background exec) 在约 4087 秒后被 runtime SIGTERM, chunk 5000–10000 中途被杀. 之后全部改为 detached (setsid + nohup) 运行.
2. **VM/服务重启约 2026-12-05 05:35 UTC**: 杀死了 detached 的 `run_rest.sh` (chunk 10000–15000 已跑约 64 分钟, 无输出文件, 进度丢失). setsid + nohup 扛不住 VM 重启. 用 `run/resume2.sh` 从最后一个已完成 chunk 续跑.
3. **第二次 VM/服务重启约 2026-12-05 07:39 UTC**: 杀死了 `resume2.sh` (chunk 15000–20000 已跑约 44 分钟, 进度丢失). 用 `run/resume3.sh` 只跑最后一个 chunk + 合并, 08:57:56Z `ALL DONE`.
4. 两次重启都没有丢已落盘的 chunk 文件 (0–5000, 5000–10000, 10000–15000 均已验证无损). 风险提示: 如果以后还有长跑, VM 重启是目前最大的中断来源; 每 5,000 局落盘一次的 chunk 策略把单次损失控制在了一个 chunk 以内.

## 7. Open questions (给 B / L)

1. **未触发 4 标签的冻结权重**: 工具输出 12, 规格文字写 11 (7,000 局的值), 严格按 `round(log2(1/(3/20000)))` 算是 13. 冻结时定哪一个? (建议: 按工具公式 12, 与 `tiers.py` 的实现一致; 但需 B/D 确认, 因为 §9.2.6 的公式字面是 round.)
2. **`W_FEW_OBS` 的分组**: 20k 数据按规则应为 SC (corr +0.105), 规格表里是 SI. 冻结分组时按 20k 的 SC 还是维持规格的 SI? 权重都是 3, 只影响它是否计入 traitPoints.
3. **规格文字更新**: §9.2.3 的 "7,000 局"、§9.2.6 的 "7,000 局未触发的取 11"、以及 §9.2.4/§9.2.5 两张表里的频率/权重, 现在都应以 20,000 局为准. 本 PR 只加测量文件, 不改规格; 是否由 B 另起 PR 更新规格, 请定.
4. **S_70_89 / S_REPDIGIT 权重互换** (4<->3): 只是频率在 9% 附近小幅波动导致的取整翻转, 无需特殊处理, 但冻结权重表时以 20k 为准.
5. **原始数据进库**: 按 L 的要求, 7.3 MB 的 `tagfacts_20000.json` 逐局原始数据也进 PR (7,000 局时原始数据不进库, 见旧 README). 已按 L 的要求放, PR 描述里会注明.

## 8. 文件与 PR manifest

Staging 目录 (本地): `~/workspace/hahachain-work/tagstats/measurements/`

| Staging 文件 | 仓库目标路径 | 内容 | 大小 |
|---|---|---|---|
| `measurements/tagfacts_20000.json` | `hahachain/measurements/tagfacts_20000.json` | 20,000 局逐局原始事实 (种子 0–19999) | 7,275,299 字节 |
| `measurements/tag_analysis_20000.json` | `hahachain/measurements/tag_analysis_20000.json` | 120 标签频率/相关系数/分组/权重 + R/V/P 模拟频率 | 27,869 字节 |
| `measurements/tier_analysis_20000.json` | `hahachain/measurements/tier_analysis_20000.json` | Trait Tier 阈值、分级占比、合成样本统计 | 768 字节 |
| `measurements/tagstats-20k-report.md` | `hahachain/measurements/tagstats-20k-report.md` | 本报告 | — |

**PR (只提一个, 不合并, 不推送 —— 由 coordinator 操作):**

- 分支: `hahachain/c-tagstats` (提交人 C)
- 标题建议: `M0: 20,000-game tag frequency + Trait Tier re-measurement (tagstats, 提交人C)`
- 文件: 上表 4 个, 全部进 `hahachain/measurements/`
- 不改动: 模型、权重、推理语义、D 的合约接口、B 的 prover/页面接口、规格与 README 文字

**PR 描述草稿 (可直接粘贴, 已按 L 的新令写明两点):**

```
M0: 20,000 局标签频率与 Trait Tier 重测 (提交人C)

- 种子 0–19999, 修正后的逐步执行 rules.py (hahachain/c-fastforward),
  真实 int8 推理, 4 workers.
- 分数分布与 7,000 局附录基本一致: 均分 42.835 (附录 42.577),
  中位数 44, 标准差 20.989 (附录 21.01), P(score>44) 48.27% (附录 48.0%),
  E[score-44|score>44] 16.57 (附录 16.46).
- Trait Tier 阈值保持不变: 8/15/24/34/50, 可以冻结.
  90% 分位数原始值 14 -> 13, 仍在 Uncommon 区间内, 未触及边界.
- 权重变化: S_70_89 4->3, S_REPDIGIT 3->4; 其余 114 个标签不变.
- 4 个标签 20,000 局仍未触发 (T_STILLBORN, D_PERFECT, D_FOOD_ADJ,
  G_FOUR_WALLS), 95% 上界 3/20000 = 0.015%, 工具权重 12
  (规格写的 11 是 7,000 局的值, 冻结时需 B/D 定 12 还是 13, 见报告第 7 节).
- W_FEW_OBS 按规则从 SI 翻到 SC (corr +0.097 -> +0.105, 刚过 0.10 线),
  权重不变 (3), 冻结分组时由 B 定.
- 验证: 种子 0–999 与 literal1000.json 0 处不匹配; 抽查 15 局重跑
  与合并文件完全一致; rules.py md5 3d9171a9a507b295cf3b8c821d44b90d.

注意 (按 L 2026-12-05 新令):
1. 原始数据与分析报告放在 hahachain/measurements/, 不是规格里写的
   docs/measurements/, 以 L 说的为准. 7.3 MB 的 tagfacts_20000.json
   逐局原始数据本次也进库 (7,000 局时原始数据不进库).
2. HahaChain 不上测试网, 审计和测试全部通过后直接部署主网
   (按 L 新计划; 本 PR 不改规格/README 的里程碑文字).

详见 hahachain/measurements/tagstats-20k-report.md.
```

## 9. 未做的事

- 没有推送、没有建 PR、没有合并 (按任务要求, 只 staging + 汇报).
- 没有改仓库、模型、权重、推理语义、合约接口、prover/页面接口、规格文字.
- 没有改 `hahachain/docs/measurements/` 里的 7,000 局文件 (原样保留, 供对照).
