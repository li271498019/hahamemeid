# HahaChain

> **UNDEPLOYED / 未部署 / SIMULATION。** 本目录是 HahaChain 协议 v1.2 的源码，**没有部署到 BSC 主网**。`hahachain/web/js/hahachain-data.js` 的 `DEFAULT_SOURCE` 仍是 `"sim"`。浏览器页不在 https://haha.meme 的导航或 sitemap 里。vkey 没有冻结。不要把这里的铸币、出块、矿工或浏览器写成已经上线的链。
>
> 已经部署的是另一份合约：HahaAgent v6 模型（逻辑 `0x5EbfAAB62168C4349391ba8c3285320A906dD026`，权重 `0x122d18B815008B8743CaFBC769d037B1a240320A`），源码在 `src/hahachain/HahaAgent.sol`，训练在 `HahaAgent/`。那个模型不是本协议。

HahaChain 是建在已部署 HahaAgent v6 上的一条 BSC 哈希链（协议本身尚未部署）：每一局贪吃蛇就是一个块，也是一枚 HAT（ERC-721）；持有 Binance / SPACE ID `.ai` 身份的人通过工作量证明竞争出块。HAT 只能单向换成 HAHA（ERC-20），换进金库的 NFT 可以用固定 44 HAHA 抽奖随机取出。没有管理员、没有暂停、没有升级，也没有预留铸造或入库义务。

本目录是私密库 **根目录** 下的 `hahachain/`，**全部 HahaChain 开发都在这里进行**。不要和已有的 `src/hahachain/` 搞混——那边是已经部署的 HahaAgent 模型合约（`HahaAgent.sol`、SSTORE2 权重），不是本协议。

规范正文：[`docs/HAHA_CHAIN_SPEC.md`](docs/HAHA_CHAIN_SPEC.md)（当前 **v1.1**）。决策人是 L，B 是 CTO，负责分配和评审。

## 目录

| 路径 | 内容 | 负责人 |
|---|---|---|
| `README.md` | 本文件：是什么、谁负责、怎么开工 | B 维护 |
| `docs/HAHA_CHAIN_SPEC.md` | 合约与协议规格 v1.1 | B 维护，L 定稿 |
| `docs/measurements/` | 出块间隔、分数分布、标签汇总、难度仿真等小文件 | C 补充大样本；B 初稿 |
| `tools/` | 可独立运行的分析脚本（标签重放、难度仿真） | 参考用，不部署 |
| `contracts/` | Foundry 工程：全部 HahaChain 合约与测试 | **D** |
| `prover/` | SP1 guest、host、证明 CLI | **B** |
| `indexer/` | 事件索引与数据管道 | **C** |
| `web/` | HahaChain 浏览器页面 | **B** |

空目录先用 `.gitkeep` 占位。未写完的代码不要进别的目录。

## 分工与里程碑

任何人有问题先问 B 或 L，不要直接改别人负责的目录里的接口。

| 人 | 职责 | 主要目录 | 第一批交付 |
|---|---|---|---|
| **D** | 全部合约和全面测试：单元、模糊、不变式、重入、分叉、等价性、抽奖专项、标签、gas（规格 §6、§10、§13） | `hahachain/contracts/` | Foundry 骨架、接口和错误与规格一致、§13 测试脚手架；随后 5 个合约 + 测试网约 200 块（M2） |
| **C** | 小活和重复性工作：索引器事件与数据管道；按规格 Q14 / §3.1 修正 `HahaAgent/rules.py` 和官网 `js/hahaagent-engine.js` 的循环快进（改为逐步执行），并做回归；用 ≥ 2 万局重跑标签频率、权重和 Trait Tier 阈值；i18n、截图、`sitemap.xml`、`skill.md`、文档中英文同步、fixture 整理 | `hahachain/indexer/`，以及上面两处已有文件的修正 PR | 快进修正 PR；索引器按 §6.1 / §10.2 / §15.2 落事件；2 万局标签统计 |
| **B** | 证明程序与工具（SP1 guest、`haha-prove`、四端等价、标签参考实现）、HahaChain 浏览器页面、方案评审与分工 | `hahachain/prover/`、`hahachain/web/` | M1 证明工具与实测；M3 页面 |
| **L** | 拍板、主网部署许可 | — | — |

| 里程碑 | 负责人 | 内容 | 交付 |
|---|---|---|---|
| M0 | C（B 评审） | 修正快进语义；逐步执行基准；≥ 2 万局重测标签 | 修正 PR + 统计报告 |
| M1 | B | SP1 guest + 证明 CLI、周期/耗时实测、fixture、四端等价 | 工具库 + 实测报告 |
| M2 | D | 5 个合约 + §13 全部测试 + 测试网约 200 块 | 合约 PR + 测试报告 + gas 报告 |
| M3 | B（C 做索引器） | 索引器 + HahaChain 页面 + NFT 页；公开证明服务 | 页面上线（测试网数据） |
| M4 | D + B（L 同意后） | 主网部署、创世 | 地址公布 |

更细的接口、常量和测试清单以规格 §15 及全文为准。

## 怎么开工

1. 从私密库拉最新 `main`。
2. 读本 README 和 `docs/HAHA_CHAIN_SPEC.md`（v1.1）。D 以规格为主文档；C 至少读 §3.1、§6.1、§9.2、§10.2、§15。
3. **只在 `hahachain/` 下提交新代码**。唯一例外：C 按规格修正 `HahaAgent/rules.py` 和官网 `js/hahaagent-engine.js` 的快进语义，不要顺手改模型或其它文件。
4. 分支命名：`hahachain/d-<主题>`、`hahachain/c-<主题>`、`hahachain/b-<主题>`。一个主题一个 PR，PR 描述写清对照规格的哪一节。
5. 分析脚本在 `hahachain/` 下运行，例如：

   ```
   python3 tools/retarget_sim.py
   PYTHONPATH=../HahaAgent python3 tools/tagfreq.py 0 1000 docs/measurements/tagfacts.json
   ```

   `tagfreq.py` 依赖仓库里已有的 `HahaAgent/`（`rules.py`、`infer_int.py`、权重），不要把那份代码复制进本目录。

## 不要放进本目录的东西

私钥、助记词、RPC / API 密钥、`.env`、服务器 IP、部署账户、任何能登录或转账的材料，一律不要提交。合约里用的公开地址（已部署的 HahaAgent、SPACE ID 注册表、SP1 验证器）写在规格里即可。
