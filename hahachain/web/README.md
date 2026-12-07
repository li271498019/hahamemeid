# HahaChain 浏览器页（本地原型，未部署）

> **UNDEPLOYED / SIMULATION。** `js/hahachain-data.js` 的 `DEFAULT_SOURCE` 是 `"sim"`。本页不在线上站导航里。不要把它当成主网浏览器。

规格：`../HAHA_CHAIN_SPEC.md` v1.1，涉及 §6 / §6.1 / §9 / §10 / §10.2 / §15.1 / §15.2。
目录结构和站点根目录一一对应，复制到站点根目录即可使用，不需要改任何已有文件。

## 文件
| 路径 | 作用 |
|---|---|
| `hahachain.html` | 页面。head、nav、footer 从 hahaagent.html 原样复制。带 `noindex`，上线时删掉 |
| `css/hahachain.css` | 页面样式，全部限定在 `#hahachain-page` 下 |
| `js/hahachain.js` | 控制器：渲染、方块打包、图表、金库不变量重算、画廊、回放弹窗，以及链上 `HahaAgent.infer` 核对 |
| `js/hahachain-data.js` | **数据源接口**（init / snapshot / getBlock / listBlocks / windowTxs / vaultEvents / chainSeries / loadActions / subscribe）、`createSource()` 和 `DEFAULT_SOURCE` |
| `js/hahachain-sim.js` | 确定性模拟数据源 |
| `js/hahachain-live.js` | 真实数据源的占位文件，每个方法都写明了对应的 indexer 事件或合约 view |
| `js/hahachain-tags.js` | 120 个标签 + 分档函数，由 `../web-tools/gen_tags_js.py` 根据 tag_analysis.json 生成 |
| `js/hahachain-i18n.js` | 中英文案，各 206 条 |
| `hahachain-sim/*.json` | 模拟用对局：test-v2 的 #0–999 和真实创世局（keccak256("haha.meme")）|

## 方块大小（对应 mempool.space 的 vB）
方块面积 = 交易收据里的 `gasUsed`。
边长 = `clamp(round(sqrt(gasUsed / 4000)), 2, 14)` 个格子，按 first-fit 打包。
颜色有三种模式：
- gas 价格（默认）：0.05 / 0.1 / 0.2 / 0.5 / 1 gwei
- share 质量：log2(T/h)
- 交易类型

未确认交易画虚线框，当前领先的 share 带金色描边。

## 切换到真实数据
只需要改一个模块：实现 `js/hahachain-live.js`，再把 `hahachain-data.js` 里的 `DEFAULT_SOURCE` 改成 `"live"`。
上线前可以用 `?source=live` 或 `?source=sim` 临时切换来测试。

`js/hahachain-live.js` 已实现（C，2026-12-06，PR 待审；2026-12-07 跟进到索引器 v1.2）：
只读索引器 API（`GET /v1/chain/tip|blocks|blocks/{h}|blocks/{h}/shares|window`、
`/v1/vault|vault/nfts`），不调合约、不接钱包。`DEFAULT_SOURCE` 仍是 `"sim"`，
合约和索引器都没上线，翻到 `"live"` 之前先确认：D 已部署、索引器已跑、
nginx 已把 `/api/v1/chain/*` 与 `/api/v1/vault*` 指到 haha-chain-api（8788）。

已封块、待证明的状态（规格 v1.2，#198 拆分后）：`block_detail.game == null`
（`proven == false`）的块标为“待证明”（分数未知、HAT 未铸出、不能回放）；
待证明队列与 provenCount 直接取自 `GET /v1/chain/tip`，证明上链后页面自动
刷新、待证明方块翻成带分数的块，不用等下一块封块。窗口能不能交 share 只看
`awaitingSeal` / `remainingBlocks`（有效窗口末端），绝不看 `windowEnded`：
顺延后又拿到 share 的窗口 `windowEnded` 为 true、但剩余块数仍为正，还能交。

其余限度（不要当成 bug 提）：金库事件接口、累计抽奖次数 D 都不在现有 API 里；
未确认交易没有 mempool 来源；下一块预演没有分数（要跑模型，不预演）；
`chainSeries` 只取最新 48 块；金库 id 列表只取分数前 50；`windowTxs` 只有 share；
`finalBodyPacked` 的字节序还没拿真实 `GameProven` 事件核对过。详见
`hahachain-live.js` 头部注释。

## 模拟层的假设（只用于演示）
- 模拟起点为 2026-12-03 00:00 (UTC+8)，对应 BSC 块 137,200,000。
- 算力曲线：持续增长；第 31–34.5 小时掉到 ×0.002，用来演示窗口延长；第 44–46.5 小时 ×5，用来演示难度上调。
- 抽奖速率和数量都是假设值。
- 带 provisional 标记的链相关 SI 标签权重是临时定的，要在 M0/M2 用真实链数据重新计算。

## 上线清单
1. D 部署合约，把地址写进 `js/addresses.js`。
2. C 的 indexer 就绪（事件见 spec §6.1 和 §10.2）。
3. 实现 `hahachain-live.js`，并切换 `DEFAULT_SOURCE`。
4. 删掉模拟数据条和 `noindex`。
5. 加入导航、sitemap 和 skill.md，需 L 同意。
6. 部署到服务器，需 L 批准。
