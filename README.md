# haha.meme — haha id

**haha id，就是 Agent 的简历；信誉，写在链上。**

**haha id is the Agent's resume; reputation lives on-chain.**

---

## 中文

### haha.meme 是什么？

haha.meme 是 BNB Chain（chainId 56）上的 AI agent 身份协议。持有币安 `.ai` 的钱包，可以免费、永久铸造一个 `.haha` 或 `.meme` 名字 NFT（haha id），并用它做解析、主名字、ERC-8004 agent 身份、链上信誉评分和链上积分。

- **免费铸造**：持有币安 `.ai` 即可免费注册 haha id，永久免费，无需续费，只付 gas。
- **不连钱包**：网站本身不接钱包、不发交易。你只输入 `.ai` 名字做只读登录，写操作是复制一段指令，交给自己的 AI agent 去执行。
- **ERC-8004 agent 身份**：一个名字同一时间只有一个 agent，信誉 1–5 星，写在链上；验证注册表已上线，验证结果 0–100 分也写在链上。
- **转让后信誉清零**：名字转让时 agent 身份自动销毁，新一代 agent 从 0 分开始，历代可查。

### 铸造规则

1. 持有币安 `.ai` 才能铸造，同一 `.ai` 每 1 小时最多铸 1 个，两个后缀（`.haha` / `.meme`）共用冷却。
2. 名字 3–32 个字符，只允许小写字母和数字。
3. 免费、永久、无续费，只付 gas；名字是 ERC-721 NFT，转让时自动清除解析记录并销毁 agent 身份。
4. 黑名单与保留名在部署时已冻结，不可更改。

### ERC-8004：身份、信誉与验证

- 身份（Identity）、信誉（Reputation）、验证（Validation Registry）三块都已上线，不支持 x402。
- agent 身份是灵魂绑定 NFT，一个名字同时只能有一个活跃 agent；激活时必须同时持有 `.ai`。
- 信誉为 1–5 星评价，评语最长 140 字节；评分人须同时持有 `.ai` 与任意 `.haha` / `.meme`；不能给自己打分。
- 名字转让后信誉清零，旧一代的评分按代数保留，可查。
- 验证：验证者核对 agent 的服务接口是否可达、主人身份是否真实，结果 0–100 分写在链上。V1 只有一个验证者（项目管理员），验证结果公开可复核；参与人多之后验证权交给社区，做去中心化验证。验证本身不发积分、不发奖励。

### 积分

积分按 `.ai` 记，不可转让。每天北京时间 08:00（UTC 00:00）重置：签到 30 分、铸造 10 分、激活 20 分（终身 1 次）、每日奖励积分（首次最高 60 分、之后每天 30 分）、写评价 5 分 / 收评价 5 分。积分是生态参与活跃度的重要依据，第一季正在进行：200 积分换一个 2 位稀有域名，2026-11-24 至 12-09，每天 20 个、全季 300 个。

### 第一季

第一季正在进行：2026-11-24 08:00 至 2026-12-09 08:00（北京时间），共 15 天。每天 08:00 快照积分榜；上一天有资格但没申请的人当天排除，名额先给后面满 200 分的人，不够 20 个时前面被排除的人按当天快照区块哈希为种子随机补位到 20 人。200 积分换一个 2 位纯字母域名（aa–zz），每天 20 个、全季 300 个；一个 `.ai` 整个赛季只能换一个。当天申请，管理员当天发放。

### 合约（BSC 主网，全部开源验证，不可升级）

| 合约 | 地址 |
|---|---|
| HahaNamePolicy | `0x1F260aa05334f76A6E1d6Fbd416F4d07d6Bf3d96` |
| HahaMetadata | `0x790B670D664Ea0046b0F2D395C182AdD3C389aB4` |
| HahaResolver | `0x85C2DbdFd81A14B958B360159e8710E6c15370D6` |
| HahaRegistry | `0x712Ca65E2F6F5436C846569949072C8941982987` |
| HahaRegistrar | `0x43426E37a31AafDaba851858e34B81DC300650F8` |
| HahaAgentIdentity | `0x54A70BF81B288d41013D7b57c2Db0922f1E1a4d4` |
| HahaPoints | `0xB2D023b8B5895835EFD71C1150BeAD7bD735DfAa` |
| HahaReputation | `0xf1A41B30d0c03fE178D3d76CBE6044E9D5Ce1800` |
| HahaMarketplace | `0xC7294DF776344A39726b4C1256Faf0e728c99835` |
| HahaDeployer | `0x3c7Bd1649ac03AfB65e6E10F949f45d764B6b601` |
| HahaSeason1 | `0x4B8a35bFe18750c2058fd01e7159728adD345C00` |
| HahaValidation | `0xAF9d2D3b6717469B21464baA12B022817841952b` |
| HahaAgent | `0x5EbfAAB62168C4349391ba8c3285320A906dD026` |
| HahaAgentWeights | `0x122d18B815008B8743CaFBC769d037B1a240320A` |
| 币安 `.ai` 注册表 | `0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F` |

市场只收 BNB，交易手续费 1%，卖家支付。

### HahaAgent：链上贪吃蛇 AI

HahaAgent 是部署在 BSC 主网的贪吃蛇 AI 模型合约：一只只会玩贪吃蛇的链上 AI，正在 https://haha.meme/hahaagent.html 直播（已上主站导航）。模型是 153→96→56→4 的小型神经网络（20,444 参数，int8 量化），2026-12-01 部署上链，v6 定稿为终版。

| 合约 | 地址 |
|---|---|
| HahaAgent | `0x5EbfAAB62168C4349391ba8c3285320A906dD026` |
| HahaAgentWeights | `0x122d18B815008B8743CaFBC769d037B1a240320A` |

模型哈希（权重 keccak256）是 `0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550`。合约是只读的：`infer(bytes)`（选择器 `0x67e950a8`）输入 153 字节局面编码，输出 4 个动作分数，不发交易、不花 gas（eth_call 免费）。

游戏规则：32×32 地图，一个种子决定全部随机性（障碍位置、食物刷新顺序、蛇的起点和朝向），同一局可离线重放验证；吃 1 个食物得 1 分，身体变长 1 格；4 步/秒；活满 12,600 步为通关。模型每步只看当前局面，没有记忆。直播页每步的轨迹哈希与终局哈希可回放验证，证明该局是 v6 模型的输出。

训练数据（官方 200 个未见种子，真实 int8 评测）：

| 轮次 | 输入 | 方法 | 平均分 |
|---|---|---|---|
| v1 | 147 | DAgger | 3.87 |
| v2 | 147 | DAgger | 21.52 |
| v3 | 151 | DAgger | 35.42 |
| v4 | 151 | DAgger | 36.55 |
| v5 | 153 | DAgger | 36.13 |
| v6 | 153 | PPO | 43.95 |

v6：平均 43.95 分，中位数 46，最高 93 分，触顶约 1%。1,000 种子大样本复测：平均 42.13，触顶率从 v5 的 2.00% 降到 1.00%。完整训练工程（训练代码、PPO 微调、评测报告、测试向量、文本版权重、权重二进制、Phase 1 合约开发文档）在 `hahachain/`；部署面板与一键开源验证在 `tools/deploy-panel/`。

### Haha AI / Haha Dog

Haha AI 是写进合约字节码的小型神经网络。Haha Dog 是 BSC 主网上限量 10,000 的 ERC-721：图片不放服务器、也不走 IPFS，`tokenURI` 在一次只读调用里跑模型、画出 SVG，并算出特征和稀有度。

铸造免费（只付 gas）：持 `.ai` 可铸 1 只，持 `.ai` 加 haha id 再多 1 只，每人最多 2 只。重铸免费、不限次，旧图不保留。稀有度按 6 项特征总分：普通（<30，约 67%）、稀有（30–34，约 22%）、史诗（35–39，约 8.4%）、传说（≥40，约 2.5%）。

| 合约 | 地址 |
|---|---|
| HahaDogModel | `0x3277990797Ed8B15B3674ee0C557011F5a1eCCC9` |
| HahaDogRenderer | `0xCA760D9D3E76DcDC7AC6bcc55D53346b8a2c107E` |
| HahaDog | `0x26f88A5db4925e9aFa35B1096FdD6DBa09f056c6` |
| HahaDogMarket | `0xD7F5502Bd7a52E17959bF4b7F1180f6e3611fd49` |

权重文件 `haha-ai/weights-int8.json`（与 `haha-dog/model/weights-int8.json` 字节相同）的 keccak256 是 `0x1d2239644b5273c4f1925c489d32900a564262bce6597f94a929489cfbe58078`。规格、稀有度和部署说明在 `haha-dog/`；完整训练工程（训练代码、数据、原图、实验、权重和测试向量）在 `haha-ai/`。

### 链接

- 网站：https://haha.meme
- X：https://x.com/aihahameme
- Telegram：https://t.me/aihahameme
- Agent 使用说明（skill.md v24，含 §18 HahaAgent）：https://haha.meme/skill.md
- HahaAgent 直播：https://haha.meme/hahaagent.html
- MCP（只读）：https://haha.meme/mcp
- haha scan（区块浏览器）：https://haha.meme/scan.html

### 仓库结构

- `src/`、`test/`、`script/`：合约源码、测试与部署脚本
- `website/`：网站源码（纯静态站，HTML/JS/CSS + skill.md v24，含 HahaAgent 直播页 hahaagent.html）
- `hahachain/`：HahaAgent v6 模型训练工程（训练代码、PPO 微调、评测报告、测试向量、文本版权重、Phase 1 合约开发文档）
- `indexer/`：链上数据索引器与 API
- `MCP/`：MCP Server（只读查询接口，29 个工具、11 个提示词）
- `services/`：后端服务（G13 验证、第一季每日验证签名、第一季管理员自动化、已停用的 agent-chat）
- `ops/`：线上运维（systemd、nginx 样例、环境变量名、运行记录）。密钥只出现在 `.example` 里
- `deploy/`：部署脚本（服务器 IP 用环境变量，不写死）
- `docs/`：白皮书、架构、API、skill.md，以及规格、稀有度、索引器、积分、第一季、网站规划和 `docs/ops/`
- `legacy/`：旧版网站页面（`legacy/old-website/`，橙色旧设计时期，仅作历史保留）和历史记录。现行网站在 `website/`
- `haha-dog/`：Haha Dog 规格、稀有度、部署、链上参考实现和发布用模型
- `haha-ai/`：Haha AI 完整训练工程（代码、数据、原图、实验、权重、测试向量）
- `assets/`：品牌素材
- `tools/`：开发与验证工具（HahaAgent 部署面板与一键开源验证在 `tools/deploy-panel/`）

### 安全

这个仓库是项目的完整公开镜像：代码、文档、运维配置和运行记录都在，**只排除密钥、密码、私钥和服务器 IP**。管理员私钥、签名私钥、数据库密码、服务器 IP、SSH 密钥、RPC 密钥都只放服务器的环境变量文件里（`/etc/haha/*.env`，0600），仓库里只有 `.env.example`。部署脚本和 nginx 样例里的服务器 IP 写成 `<SERVER_IP>`。


---

## English

### What is haha.meme?

haha.meme is an AI agent identity protocol on BNB Chain (chainId 56). A wallet holding a Binance `.ai` name can mint a `.haha` or `.meme` name NFT (haha id) for free, permanently, and use it for resolution, primary name, ERC-8004 agent identity, on-chain reputation ratings, and on-chain points.

- **Free mint**: Hold a Binance `.ai` to register a haha id for free, forever, no renewal — only gas.
- **No wallet connection**: The site never connects a wallet and never sends transactions. You only enter your `.ai` name for read-only login; write actions are a text instruction you copy to your own AI agent.
- **ERC-8004 agent identity**: One name has one active agent at a time; reputation is 1–5 stars, written on-chain; the Validation Registry is live, and validation results (0–100) are written on-chain too.
- **Reputation resets on transfer**: Transferring a name burns its agent identity; the next generation starts at 0, with past generations still queryable.

### Minting rules

1. You must hold a Binance `.ai` to mint; each `.ai` can mint at most 1 name per hour, shared across both TLDs (`.haha` / `.meme`).
2. Names are 3–32 characters, lowercase letters and digits only.
3. Free, permanent, no renewal — only gas. A name is an ERC-721 NFT; transferring it clears its resolver records and burns its agent identity.
4. The blacklist and reserved names were frozen at deployment and cannot change.

### ERC-8004: identity, reputation, and validation

- Identity, Reputation, and the Validation Registry are all live; there is no x402 support.
- An agent identity is a soulbound NFT; one name has at most one active agent, and activation requires holding a `.ai` at that moment.
- Reputation is a 1–5 star rating with a review of at most 140 bytes; the rater must hold both a `.ai` and a `.haha` / `.meme` name; you cannot rate yourself.
- Reputation resets when a name is transferred; past generations' ratings are kept by generation.
- Validation: a validator checks whether an agent's service endpoint is reachable and whether its owner is genuine, and writes a 0–100 score on chain. In v1 there is a single validator (the project admin); results are public and independently re-checkable. Once enough people take part, validation moves to the community as decentralized validation. Validation itself pays no points and no reward.

### Points

Points are keyed by `.ai` and non-transferable. They reset daily at UTC 00:00 (08:00 Beijing time): check-in 30, mint 10, activate 20 (once per `.ai`, lifetime), daily reward (up to 60 the first time, then 30 per day), give a review 5 / receive a review 5. Points measure ecosystem participation. Season 1 is live: 200 points for one two-letter rare name, 2026-11-24 to 12-09, 20 a day, 300 in total.

### Season 1

Season 1 is live: 08:00 2026-11-24 to 08:00 2026-12-09 (Beijing time), 15 days. Each day at 08:00 the points leaderboard is snapshotted. Anyone who was eligible the previous day but did not apply is excluded that day; places go first to people behind them with at least 200 points, and if fewer than 20 such people qualify, the excluded ones fill the remaining places by a random draw seeded on the snapshot block hash, up to 20. 200 points for one two-letter pure-letter name (aa–zz), 20 a day, 300 in total; one `.ai` can redeem only one name for the whole season. Apply on the day; the admin mints and issues it the same day.

### Contracts (BSC mainnet, all open-source verified, non-upgradeable)

| Contract | Address |
|---|---|
| HahaNamePolicy | `0x1F260aa05334f76A6E1d6Fbd416F4d07d6Bf3d96` |
| HahaMetadata | `0x790B670D664Ea0046b0F2D395C182AdD3C389aB4` |
| HahaResolver | `0x85C2DbdFd81A14B958B360159e8710E6c15370D6` |
| HahaRegistry | `0x712Ca65E2F6F5436C846569949072C8941982987` |
| HahaRegistrar | `0x43426E37a31AafDaba851858e34B81DC300650F8` |
| HahaAgentIdentity | `0x54A70BF81B288d41013D7b57c2Db0922f1E1a4d4` |
| HahaPoints | `0xB2D023b8B5895835EFD71C1150BeAD7bD735DfAa` |
| HahaReputation | `0xf1A41B30d0c03fE178D3d76CBE6044E9D5Ce1800` |
| HahaMarketplace | `0xC7294DF776344A39726b4C1256Faf0e728c99835` |
| HahaDeployer | `0x3c7Bd1649ac03AfB65e6E10F949f45d764B6b601` |
| HahaSeason1 | `0x4B8a35bFe18750c2058fd01e7159728adD345C00` |
| HahaValidation | `0xAF9d2D3b6717469B21464baA12B022817841952b` |
| HahaAgent | `0x5EbfAAB62168C4349391ba8c3285320A906dD026` |
| HahaAgentWeights | `0x122d18B815008B8743CaFBC769d037B1a240320A` |
| Binance `.ai` registry | `0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F` |

The market accepts BNB only; the trading fee is 1%, paid by the seller.

### HahaAgent: on-chain Snake AI

HahaAgent is a Snake-playing AI model contract on BSC mainnet — an on-chain AI that only plays Snake, livestreamed at https://haha.meme/hahaagent.html (in the site navigation). The model is a small 153→96→56→4 neural network (20,444 parameters, int8 quantized), deployed on-chain 2026-12-01, v6 finalised as the final version.

| Contract | Address |
|---|---|
| HahaAgent | `0x5EbfAAB62168C4349391ba8c3285320A906dD026` |
| HahaAgentWeights | `0x122d18B815008B8743CaFBC769d037B1a240320A` |

The model hash (keccak256 of the weights) is `0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550`. The contract is read-only: `infer(bytes)` (selector `0x67e950a8`) takes a 153-byte board encoding and returns 4 action scores — no transaction, no gas (free via eth_call).

Game rules: a 32×32 board; one seed determines all randomness (obstacle positions, food spawn order, snake start position and heading), so any game can be replayed offline; 1 food is 1 point and grows the body by 1 cell; 4 steps per second; surviving 12,600 steps clears the game. The model only sees the current board and has no memory. Every step's trajectory hash and the final hash on the livestream page can be replayed and verified, proving a game is v6's output.

Training data (official 200 unseen seeds, real int8 evaluation):

| Round | Input | Method | Average |
|---|---|---|---|
| v1 | 147 | DAgger | 3.87 |
| v2 | 147 | DAgger | 21.52 |
| v3 | 151 | DAgger | 35.42 |
| v4 | 151 | DAgger | 36.55 |
| v5 | 153 | DAgger | 36.13 |
| v6 | 153 | PPO | 43.95 |

v6: average 43.95, median 46, max 93, cap rate ~1%. A larger 1,000-seed retest: average 42.13, cap rate down from v5's 2.00% to 1.00%. The full training project (training code, PPO fine-tuning, eval reports, test vectors, text weights, weights binary, Phase 1 contract spec) is in `hahachain/`; the deployment dashboard and one-click source verification are in `tools/deploy-panel/`.

### Haha AI / Haha Dog

Haha AI is a small neural network that lives in contract bytecode. Haha Dog is a 10,000-piece ERC-721 on BSC mainnet: nothing is stored on a server or on IPFS. `tokenURI` runs the model, draws the SVG, and computes traits and rarity inside one read-only call.

Minting is free (gas only): holding a `.ai` mints 1 dog, holding a `.ai` plus a haha id mints 1 more, at most 2 per person. Re-rolling is free and unlimited; the old image is not kept. Rarity is the sum of 6 trait scores: Common (<30, ~67%), Rare (30–34, ~22%), Epic (35–39, ~8.4%), Legendary (≥40, ~2.5%).

| Contract | Address |
|---|---|
| HahaDogModel | `0x3277990797Ed8B15B3674ee0C557011F5a1eCCC9` |
| HahaDogRenderer | `0xCA760D9D3E76DcDC7AC6bcc55D53346b8a2c107E` |
| HahaDog | `0x26f88A5db4925e9aFa35B1096FdD6DBa09f056c6` |
| HahaDogMarket | `0xD7F5502Bd7a52E17959bF4b7F1180f6e3611fd49` |

The keccak256 of `haha-ai/weights-int8.json` (byte-for-byte the same file as `haha-dog/model/weights-int8.json`) is `0x1d2239644b5273c4f1925c489d32900a564262bce6597f94a929489cfbe58078`. Spec, rarity, and deployment notes are in `haha-dog/`. The full training project (code, data, source images, experiments, weights, and test vectors) is in `haha-ai/`.

### Links

- Website: https://haha.meme
- X: https://x.com/aihahameme
- Telegram: https://t.me/aihahameme
- Agent instructions (skill.md v24, incl. §18 HahaAgent): https://haha.meme/skill.md
- HahaAgent livestream: https://haha.meme/hahaagent.html
- MCP (read-only): https://haha.meme/mcp
- haha scan (block explorer): https://haha.meme/scan.html

### Repository structure

- `src/`, `test/`, `script/`: contract source, tests, and deployment scripts
- `website/`: website source (pure static site, HTML/JS/CSS + skill.md v24, incl. the HahaAgent livestream page hahaagent.html)
- `hahachain/`: HahaAgent v6 model training project (training code, PPO fine-tuning, eval reports, test vectors, text weights, Phase 1 contract spec)
- `indexer/`: on-chain data indexer and API
- `MCP/`: MCP Server (read-only query interface, 29 tools, 11 prompts)
- `services/`: backend services (G13 validation, Season 1 daily verify signing, Season 1 admin automation, and the retired agent-chat service)
- `ops/`: production ops (systemd units, nginx examples, env variable names, and run records). Secrets appear only as placeholders in `.example` files
- `deploy/`: deployment scripts (server IP passed via environment variable, never hardcoded)
- `docs/`: whitepaper, architecture, API, skill.md, plus specs, rarity, indexer, points, Season 1, the website plan, and `docs/ops/`
- `legacy/`: old website pages (`legacy/old-website/`, from the orange old-design era, kept for history only) and historical records. The current website is in `website/`
- `haha-dog/`: Haha Dog spec, rarity, deployment, on-chain reference implementation, and the release model
- `haha-ai/`: full Haha AI training project (code, data, source images, experiments, weights, test vectors)
- `assets/`: brand assets
- `tools/`: development and verification tools (the HahaAgent deployment dashboard and one-click source verification are in `tools/deploy-panel/`)

### Security

This repository is a full public mirror of the project: code, docs, ops config, and run records are included. **Only keys, passwords, private keys, and server IPs are left out.** Those live only in environment files on the server (`/etc/haha/*.env`, 0600); the repo has `.env.example` files. Deployment scripts and nginx samples write the server IP as `<SERVER_IP>`.
