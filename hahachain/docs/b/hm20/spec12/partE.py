import json, re, sys
sys.path.insert(0, '/workspace/haha-chain/hm20/spec12')
from splice import Doc
A = json.load(open('/workspace/haha-chain/measurements/tag_analysis_20000.json'))
N = A['N']
TG = {t['name']: t for t in A['tags']}

def pct(p): return '%.3g%%' % (100 * p)
def w_of(t): return 13 if (t['src'] == 'game' and t['k'] == 0) else t['w']

ROW = re.compile(r'^\| (\d+) \| `(\w+)` \| (\S+) \| (.*) \| (.*?) \| (实测) \| (\S+) \| (\d+) \|$')

def apply(d):
    out = []; changed = []
    for l in d.t:
        m = ROW.match(l)
        if m and m.group(2) in TG and TG[m.group(2)]['src'] == 'game':
            bit, name, cls, desc, freq, kind, corr, w = m.groups()
            t = TG[name]
            if t['k'] == 0:
                nf = '0/%d（未观察到，<0.015%%，95%%上界）' % N
            else:
                nf = '%d/%d = %s' % (t['k'], N, pct(t['p']))
            ncorr = '%+.3f' % t['corr'] if name == 'W_FEW_OBS' else ('—' if t['k'] == 0 else '%+.2f' % t['corr'])
            nl = '| %s | `%s` | %s | %s | %s | %s | %s | %d |' % (bit, name, cls, desc, nf, kind, ncorr, w_of(t))
            if nl != l: changed.append(name)
            l = nl
        out.append(l)
    d.t = out
    # move W_FEW_OBS to the SC table (before W_MANY_OBS)
    i = [k for k, l in enumerate(d.t) if '`W_FEW_OBS`' in l and l.startswith('| 54 ')][0]
    row = d.t.pop(i)
    j = [k for k, l in enumerate(d.t) if '`W_MANY_OBS`' in l and l.startswith('| 55 ')][0]
    d.t.insert(j, row)
    d.sub('#### 9.2.4 SI 组：与 score 无关（76 个）', '#### 9.2.4 SI 组：与 score 无关（75 个）')
    d.sub('#### 9.2.5 SC 组：与 score 相关（44 个）', '#### 9.2.5 SC 组：与 score 相关（45 个）\n\n> v1.2（20,000 局冻结，L t210u）：`W_FEW_OBS`（障碍数 ≤ 55）从 SI 改入 SC。7,000 局时它与 score 的相关系数是 +0.097（< 0.10，归 SI），20,000 局是 +0.105（≥ 0.10，归 SC），权重仍为 3。分组以 20,000 局为准并冻结，不再随样本摆动；因为它进了 SC，不再计入 `traitPoints`。')
    d.sub('§9.2：120 个标签（76 个 SI + 44 个 SC）', '§9.2：120 个标签（75 个 SI + 45 个 SC，20,000 局冻结）')
    d.sub('- **对局类标签（`实测`）**：test-v2 的种子 0–6,999（共 **7,000 局**），按 §3.1 的逐步执行语义用真实 int8 推理重放（脚本 `tools/tagfreq.py`，结果可复现，本目录只保留 `docs/measurements/tag_analysis.json` 等汇总）。频率为触发局数/7,000；',
          '- **对局类标签（`实测`，v1.2 起以 20,000 局为准）**：test-v2 的种子 0–19,999（共 **20,000 局**），按 §3.1 的逐步执行语义用真实 int8 推理重放（脚本 `tools/tagfreq.py`；汇总与逐局原始事实在 `hahachain/measurements/`：`tag_analysis_20000.json`、`tagfacts_20000.json`、`tier_analysis_20000.json`、报告 `tagstats-20k-report.md`，C 的 PR #187）。7,000 局的旧汇总保留在 `docs/measurements/` 仅供对照。频率为触发局数/20,000；')
    d.sub('- **7,000 局里一次也没触发的标签**（例如 `T_STILLBORN`、`D_PERFECT`、`D_FOOD_ADJ`、`G_FOUR_WALLS`）：频率只能给 95% 上界（3/7000 ≈ 0.043%），权重按这个上界取 11。',
          '- **20,000 局里一次也没触发的标签**（`T_STILLBORN`、`D_PERFECT`、`D_FOOD_ADJ`、`G_FOUR_WALLS`，与 7,000 局时相同）：频率只能给 95% 上界（3/20000 = 0.015%），权重**冻结为 13**（`round(log2(20000/3)) = 13`；7,000 局时是 11，C 的工具公式 `floor(log2(N/3))` 给 12，以本条为准，L t210u）。')
    d.sub('Bronze `<30`（28.2%）、Silver `30–49`（32.8%）、Gold `50–69`（29.1%）、Platinum `70–89`（8.8%）、Diamond `≥90`（1.07%）。百分比为 7,000 局实测。',
          'Bronze `<30`（27.6%）、Silver `30–49`（33.2%）、Gold `50–69`（29.0%）、Platinum `70–89`（9.04%）、Diamond `≥90`（1.08%）。百分比为 20,000 局实测（7,000 局：28.2/32.8/29.1/8.8/1.07，边界不变）。')
    d.sub('`p` 取上表的频率；7,000 局未触发的取 11；**权重表在部署时冻结**', '`p` 取上表的频率；20,000 局未触发的取 13；**权重表在部署时冻结**')
    d.sub('（对 200 万个“实测对局 × 随机高度 × 随机哈希 × 随机 PoW 运气”的合成样本取分位数，再取整）：', '（对 200 万个“实测对局（20,000 局）× 随机高度 × 随机哈希 × 随机 PoW 运气”的合成样本取分位数，再取整；20,000 局重测后阈值不变，**冻结**，C 的 PR #187，`tier_analysis_20000.json`）：')
    rep = [('| Common | ≤ 7 | 72.8% | 71.6% | 73.9% |', '| Common | ≤ 7 | 75.45% | 74.55% | 76.47% |'),
           ('| Uncommon | 8–14 | 20.0% | 20.5% | 19.7% |', '| Uncommon | 8–14 | 18.75% | 18.90% | 18.52% |'),
           ('| Rare | 15–23 | 6.2% | 6.9% | 5.6% |', '| Rare | 15–23 | 4.95% | 5.55% | 4.31% |'),
           ('| Epic | 24–33 | 0.85% | 0.95% | 0.74% |', '| Epic | 24–33 | 0.76% | 0.89% | 0.64% |'),
           ('| Legendary | 34–49 | 0.089% | 0.084% | 0.095% |', '| Legendary | 34–49 | 0.083% | 0.101% | 0.061% |'),
           ('| Mythic | ≥ 50 | 0.0093% | 0.0093% | 0.0096% |', '| Mythic | ≥ 50 | 0.0096% | 0.0097% | 0.0085% |')]
    for a, b in rep: d.sub(a, b)
    d.sub('对局类 SI 标签的点数与 score 的相关系数只有 −0.03；金库里只剩 score ≤ 44 的 NFT 时，抽到 Epic 及以上的概率（约 1.0%）并不比整体（约 0.95%）低',
          '对局类 SI 标签的点数与 score 的相关系数只有 −0.05（20,000 局；7,000 局为 −0.03）；金库里只剩 score ≤ 44 的 NFT 时，抽到 Epic 及以上的概率（约 1.0%）并不比整体（约 0.85%）低')
    d.sub('这些标签的权重在 M2 测试网定下来，再整体重算阈值，并且在 M1 用更大样本（≥ 2 万局）重新测一次。', '这些标签的权重按模拟值临时设定，冻结前再整体重算阈值；对局类标签已用 20,000 局重测一次（v1.2，阈值不变）。')
    # 10.5 economics: add 20k column
    d.sub('| 指标 | 1,000 局 | 7,000 局 |\n|---|---|---|', '| 指标 | 1,000 局 | 7,000 局 | 20,000 局（冻结口径） |\n|---|---|---|---|')
    for a, b in [('| 平均分 μ | **42.133** | **42.577** |', '| 平均分 μ | **42.133** | **42.577** | **42.835** |'),
                 ('| 中位数 | 42 | 44 |', '| 中位数 | 42 | 44 | 44 |'),
                 ('| 标准差 | 21.43 | 21.01 |', '| 标准差 | 21.43 | 21.01 | 20.99 |'),
                 ('| P(score > 44) | 46.7% | 48.0% |', '| P(score > 44) | 46.7% | 48.0% | 48.27% |'),
                 ('| E[score − 44 \\| score > 44] | 16.96 | 16.46 |', '| E[score − 44 \\| score > 44] | 16.96 | 16.46 | 16.57 |'),
                 ('| 44 − μ（每次抽奖的“庄家优势”） | 1.867 枚，约 4.2% | 1.423 枚，约 3.2% |', '| 44 − μ（每次抽奖的“庄家优势”） | 1.867 枚，约 4.2% | 1.423 枚，约 3.2% | 1.165 枚，约 2.6% |'),
                 ('| 0 分局占比 | 0.4% | 0.21% |', '| 0 分局占比 | 0.4% | 0.21% | 0.17% |')]:
        d.sub(a, b)
    d.sub('7,000 局的样本里有近一半的局高于 44。）', '7,000 局和 20,000 局的样本里都有近一半的局高于 44；20,000 局口径下庄家优势缩到约 2.6%，样本越大越接近 44 的位置，经济结论不变，但这条边际在审计时要用 20,000 局的数字复核。）')
    d.sub('- 与 Python 参考实现（`tools/tagdefs.py`）在 7,000 个固定种子上逐位比对 `tags` 位图', '- 与 Python 参考实现（`tools/tagdefs.py`）在 20,000 个固定种子（`tagfacts_20000.json`）上逐位比对 `tags` 位图；权重表和分组用 `tag_analysis_20000.json` 的 120 项逐项核对（75 SI / 45 SC）')
    d.sub('- 7,000 局（种子 0–6,999）逐步执行重放的汇总：', '- v1.2（L t210u）：20,000 局（种子 0–19,999）：均分 42.835，中位数 44，标准差 20.99，P(score>44) = 48.27%，E[score−44 | score>44] = 16.57；文件见 §9.2.3。\n- 7,000 局（种子 0–6,999）逐步执行重放的汇总（旧口径，保留对照）：')
    d.sub('- `tag_analysis.json`、`tier_analysis.json`：每个标签的频率', '- `tag_analysis_20000.json`、`tier_analysis_20000.json`（v1.2 冻结口径）和旧的 `tag_analysis.json`、`tier_analysis.json`：每个标签的频率')
    # 16.1 decision
    i = d.find('| Q29 |')
    d.t.insert(i + 1, '| Q30 | 标签参数冻结（20,000 局，L t210u） | ① §9.2 的统计从 7,000 局改为 20,000 局（C 的 PR #187）：`S_70_89` 权重 4→3，`S_REPDIGIT` 3→4，其余已触发标签权重不变（`w = round(log2(1/p))`，0–16）；② 20,000 局仍未触发的 4 个标签（`T_STILLBORN`、`D_PERFECT`、`D_FOOD_ADJ`、`G_FOUR_WALLS`）权重统一为 **13**（不是 11 或 12）；③ `W_FEW_OBS` 从 SI 改入 SC（相关 +0.105 ≥ 0.10），权重 3 不变，故 SI 75 个、SC 45 个；Trait Tier 阈值 8/15/24/34/50 不变。`traitPoints` 因此全部改变（含 `W_FEW_OBS` 的块少 3 点），D 的 `HahaTags` 常量与 C 的 indexer `tags.py` 同步更新；tag 向量已重生成 | L t210u（2026-12-05）；B 落实 |')
    return changed
if __name__ == '__main__':
    d = Doc('/workspace/haha-chain/HAHA_CHAIN_SPEC.md')
    ch = apply(d)
    print('rows changed:', ch)
    d.save('/workspace/haha-chain/HAHA_CHAIN_SPEC.md')
