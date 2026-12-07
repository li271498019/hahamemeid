# HM-22r2：HahaChain 运行时大小实验（B，本地实验，未改 main）

在 #184 之前的快照（v1.1 合约，`p184r3`）上量 `HahaChain` 运行时字节码（forge build --sizes，optimizer_runs=200 除非另注）。
这是拆分 v1.2 之前的数据，v1.2 的 seal/prove 拆分会加代码，D 必须用真实代码重测。

| 变体 | 说明 | HahaChain 运行时 (B) |
|---|---|---|
| base | v1.1 原样 | 20,406 |
| base, runs=1 / 20 / 50 / 1000 | optimizer_runs 扫描 | 20,355 / 20,303 / 20,346 / 21,860 |
| proto1 | finalize / finalizeFromRunner 共用 `_decodeAndCheck` | 20,126 |
| p2 | Runner 返回 bytes，共用 `_finalize` | 22,072 |
| p1_norunner / p2_norunner / p4 | 去掉 Runner 路径的对照 | 16,043 / 16,011 / 16,322 |
| s1 / s3 / s12 | 把函数打桩，用来量各块占多少 | 15,793 / 18,999 / 8,515 |

结论（B 的 CTO 决定）：单一 `prove` 入口，空证明走 Runner 路径；CI 大小门槛 23,500 B（EIP-170 是 24,576 B）；Runner / Renderer 不得部署在 address(0)。
目录：`exp-diffs/*.diff` 是各变体 `src/` 相对 `p184r3` 的补丁；`B_patch_HahaChain.diff`、`B_patch_Invariants.diff` 是给 D 的修复（溢出先比较后乘、顺延写入存储；invariant 目标选择器）；`runs.py` 复现 optimizer_runs 扫描；`proto*.py`、`stub.py` 生成变体；`slither_184.json` 是当时 #184 草稿上的 Slither 输出。
注意：脚本里的 `/workspace/...` 路径是本地路径，复用时要改。
