# 实测与仿真数据（2026-12-05，北京时间）

本目录只放小文件。7,000 局逐局原始事实可用仓库里的 `hahachain/tools/tagfreq.py` 复现（需已有的 `HahaAgent/`），不进版本库。

| 文件 | 内容 |
|---|---|
| `onchain.out` | BSC 主网 `eth_gasPrice` 0.05 gwei；HahaAgent `modelHash` 与权重合约 keccak 一致；3 个种子共 45 步，链上 logit 与本地 0 处不一致；`infer` estimateGas 约 12.09M |
| `loopcheck.out` | `rules.play(detect_loop=True)` 与逐步执行的对比。被快进的 10 局全部不一致（规格 §3.1） |
| `literal1000.json` / `literal1000-summary.json` | test-v2 种子 0–999，逐步执行，均分 42.133，中位数 42，平均 1,100.73 步 |
| `tag_analysis.json` / `tier_analysis.json` | 7,000 局标签频率、与 score 的相关系数、SI/SC 分组、权重，以及 Trait Tier 阈值 |
| `bsc_blocktime.json` | BSC 出块间隔：最近 2,000 块平均恰好 0.450 秒，用于 `WINDOW_BLOCKS = 1333` |
| `retarget_sim.json` | 难度可升可降、约 10 分钟一块的仿真结果（规格 §6.4.1） |

这些文件里没有私钥、RPC 密钥、服务器 IP 或其它机密。
