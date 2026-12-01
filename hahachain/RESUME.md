# v6 断点 / 续跑说明（PPO 微调）

## 状态：已完成（2026-12-01）

- PPO 80 轮全部跑完（中间两次服务重启断点续跑），官方评测已出。
- 最终权重 = **PPO 第 65 轮最优**（dev 45.22，触顶 2.0%）。
- 官方 200 种子：**均分 43.95（中位数 46，最高 93），触顶 2/200 = 1.00%，重放 200/200，ACCEPT=False（只差触顶 <1% 这一项）**。
- 1000 种子（test-v2）：v6 均分 42.13，触顶 10/1000 = 1.00%。

## 最佳权重

- `weights/weights-int8.bin`（20,936 字节）、`weights/weights-int8.json`：第 65 轮最优（dev 45.22）。
- 架构 153→96→56→4，20,444 参数。合约约 24,008 字节（余 568；Phase 2 用 SSTORE2）。
- `checkpoints/ppo-65.bin` / `ppo-65.json`：同一份最优 checkpoint（.bin 是 int8，.json 是 float）。

## 断点位置（本地 `~/workspace/hahachain-train/v6/`）

- `ppo_resume.npz`：最终断点（round 80）。含当前浮点权重 `params`、最优权重 `best_params`、最优 int8 尺度 `best_s`、最优 dev 统计 `best_stats`、绕圈池 `loop_pool`（18 个种子）、PPO 曲线 `curve`（17 轮）。**不含价值头和 Adam 状态**（续跑时价值头重新随机初始化，见 NOTES.md 困难 3）。
- `ppo_resume.r25.bak`：第 25 轮断点的备份。
- `checkpoints/ppo-{10,20,25,30,35,50,55,60,65}.bin/.json`：各轮最优 checkpoint。
- `reports/phase1-report.md` / `phase1-report.json` / `games.json`：官方 200 种子评测。
- `reports/ppo-curve.json`：PPO dev 曲线（17 轮）。`reports/train-curve.json`：同一份曲线（已修正，供 eval.py 嵌表用）。
- `reports/test1000-v6.json`：v6 的 1000 种子测试（test-v2）。
- `train_ppo.log`：PPO 训练日志（第 26 轮起）。

## 续跑 / 复现命令

- 训练环境：`~/workspace/hahachain-train/venv/`（numpy 2.5.5 + pycryptodome + torch 2.15.0+cpu）。
- 继续 PPO（从断点续跑，需先改 `ppo.py` 的 TOTAL_ROUNDS 或传参）：
  `venv/bin/python ppo.py 120 128 --resume`
  注意：`--resume` 从 `ppo_resume.npz` 的 round 数继续；LR 余弦按 `total_rounds`（第一个参数）接着算；价值头会重新随机初始化。
- 官方评测（200 种子，真实 int8）：
  `venv/bin/python eval.py`
  读 `weights/weights-int8.json`，写 `reports/phase1-report.md` / `.json` / `games.json`。
- 1000 种子测试（test-v2）：
  `venv/bin/python test1000.py weights/weights-int8.json reports/test1000-v6.json`
  v5 的同一批测试在 `~/workspace/hahachain-train/v5/` 下跑：
  `venv/bin/python test1000.py weights/weights-int8.json reports/test1000-v5.json`

## 关键数字（dev 集 200 局，真实 int8）

- 第 0 轮（DAgger-18）：34.95，触顶 1.0%
- 第 10 轮：37.91，触顶 0.0%
- 第 30 轮：41.56，触顶 0.0%
- 第 35 轮：42.45，触顶 0.5%
- 第 50 轮：43.55，触顶 1.5%
- 第 60 轮：44.88，触顶 2.0%
- 第 65 轮：**45.22，触顶 2.0%**（最优）
- 第 70 轮：44.03，触顶 3.5%
- 第 80 轮：44.97，触顶 3.0%

## 注意

- 不要提交 GitHub（提交由父 agent 做，等 L 在 V5 和 V6 间择优定稿后再定）。
- 不要动仓库、不要动网站、不要动 v5 的文件。
- v5 的 1000 种子测试结果在 `~/workspace/hahachain-train/v5/reports/test1000-v5.json`。
