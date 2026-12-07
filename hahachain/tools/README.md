# hahachain/tools

给规格里的数字做复核和复现。不是合约，也不是线上服务。

| 脚本 | 作用 | 依赖 |
|---|---|---|
| `retarget_sim.py` | 难度可升可降、约 10 分钟一块的仿真（规格 §6.4.1） | 只需 Python 3 和 numpy |
| `tagfreq.py` | 逐步执行重放，产出每局标签事实（默认种子 0–999） | 私密库已有的 `HahaAgent/`（`rules.py`、`infer_int.py`、`weights/weights-int8.json`）、numpy、pycryptodome |
| `tagdefs.py` | 120 个稀有度标签的定义（规格 §9.2） | 被 `tiers.py` 引用 |
| `tiers.py` | 标签频率、与 score 的相关系数、Trait Tier 阈值 | numpy，以及 `tagfreq.py` 产出的事实文件（可选） |

在 `hahachain/` 下运行：

```
python3 tools/retarget_sim.py
PYTHONPATH=../HahaAgent python3 tools/tagfreq.py 0 1000 docs/measurements/tagfacts.json
```

不要把私钥、RPC 密钥或服务器 IP 写进脚本或输出。本目录不包含 `HahaAgent/` 的副本。
