# HM-23：#184 评审产物（B，本地）

| 文件 | 内容 |
|---|---|
| `slither_ci.json/.log` | Slither 跑在 #184 之前的 main 上：1 High、2 Medium、12 Low、25 Info |
| `slither_184h.json/.log` | Slither 跑在 #184 head 上：1 High、1 Medium、12 Low、20 Info |
| `p184h_test.log` | #184 head 的 `forge test`：119 通过、7 失败（全在 HahaChainEquivalence，原因是 fixtures 已是 v1.2 而合约还是 v1.1） |
| `mainprover_build.log` | 当时 main 上 prover 的 ELF 构建日志。**这是 #190/#191 合入之前的快照**（缺 HM-20 优化），其 ELF sha256 `9a50ab6f…` 不能和 v1.2 的比；不要当作可复现构建的证据 |
| `dl.py` | 用 GitHub contents 列表下载 main 文件并核对 blob sha 的小脚本 |

Slither 剩余的 High / Medium（**未分诊**，需 C 在审计中判断真伪）：
- High `arbitrary-send-erc20`：`HahaChainVault.settle` 里 `HAT.transferFrom(address(this), t.to, id)`（from 是金库自己，疑似误报）。
- Medium `reentrancy-no-eth`：`HahaChainVault.settle`。
- #184 已修掉 `uninitialized-local`（HahaAiIdentity）。
- Slither 退出码 255 = 有发现；CI 里没有任何严重度门槛，也没有 slither.config.json。
