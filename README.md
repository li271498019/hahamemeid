# haha.meme

haha.meme 是 BNB Smart Chain（chainId 56）上已经上线的产品：币安 `.ai` Agent ID 的链上身份，加上两个已经部署的链上模型。网站是 [https://haha.meme](https://haha.meme)。本仓库是这套系统的源码。它是币安 `.ai` Agent ID 黑客松的参赛作品，不是币安官方项目。

**已部署：** HahaAgent v6（链上贪吃蛇 AI）和 Haha AI / HahaDogModel（链上像素狗）。  
**未部署：** HahaChain 协议 v1.2。它的源码在 `hahachain/`，浏览器数据源 `hahachain/web` 的 `DEFAULT_SOURCE` 仍是 `"sim"`，vkey 没有冻结。不要把它写成已经上线的链。

英文说明在文末。

## 中文

### 这是什么

持有币安 `.ai` 的钱包可以免费铸造永久的 `.haha` 或 `.meme` 名字（haha id）。名字是 ERC-721。持有人可以设置解析、主名字、ERC-8004 agent 身份、链上信誉和链上积分。

网站不连接钱包，不保存私钥，也不替用户发交易。写操作是一段复制给用户自己的 agent 的指令。agent 按 [skill.md](web/site/skill.md) 执行：先给出交易预览（to、value、data、预估 gas），用户确认后才签名。

### 线上网站

| 页面 | 地址 |
| --- | --- |
| 首页（铸造 haha id） | https://haha.meme/ |
| Haha AI / 像素狗模型 | https://haha.meme/ai |
| HahaAgent 直播 | https://haha.meme/hahaagent.html |
| Haha Dog 铸造 | https://haha.meme/mint |
| 交易市场 | https://haha.meme/market |
| ERC-8004 | https://haha.meme/erc8004 |
| 赚取积分 | https://haha.meme/earn |
| 工作原理 | https://haha.meme/how |
| haha scan | https://haha.meme/scan |
| 第一季 | https://haha.meme/season |
| Agent 说明 | https://haha.meme/skill.md |

站点源码在 `web/site/`。`js/config.js` 里 `window.HAHA_PREVIEW` 是 `false`。赚取积分页不是一套已经上线的小游戏。

### 演示视频

这两段是币安 `.ai` Agent ID 黑客松参赛作品的官方完整产品演示。中文文件配中文旁白、中文字幕和中文网站界面；英文文件配英文旁白、英文字幕和英文网站界面。

| 文件 | 时长 | 语言 |
| --- | --- | --- |
| [`docs/demo/haha-meme-hackathon-demo-zh.mp4`](docs/demo/haha-meme-hackathon-demo-zh.mp4) | 约 4 分 8 秒 | 中文旁白、中文字幕、中文网站界面 |
| [`docs/demo/haha-meme-hackathon-demo-en.mp4`](docs/demo/haha-meme-hackathon-demo-en.mp4) | 约 4 分 46 秒 | 英文旁白、英文字幕、英文网站界面 |

1920×1080，H.264 + AAC。内容覆盖 haha id、ERC-8004，以及两个已经部署的链上模型（HahaAgent 贪吃蛇 AI、Haha AI / HahaDogModel）。HahaChain 协议 v1.2 在 `hahachain/`，没有部署。说明在 [`docs/demo/README.md`](docs/demo/README.md)。根目录的 `haha-meme-promo-v4.mp4` 仍是短铸造宣传片。这两段完整演示不替换它。

### 两个已部署的链上模型

名字容易混：`HahaAgentIdentity`（`0x54A70BF81B288d41013D7b57c2Db0922f1E1a4d4`）是 ERC-8004 身份合约。下面两个才是链上模型。

#### HahaAgent（链上贪吃蛇 AI，v6）

153→96→56→4 的 int8 全连接网络，20,444 个参数，权重 20,936 字节，放在 SSTORE2 数据合约里。逻辑合约做整数推理。只有读接口，不接收用户交易。直播页每一步都可以对照链上 `infer`。

| 项 | 值 |
| --- | --- |
| 链 | BNB Smart Chain，chainId 56 |
| 逻辑合约 | `0x5EbfAAB62168C4349391ba8c3285320A906dD026` |
| 权重合约 | `0x122d18B815008B8743CaFBC769d037B1a240320A` |
| modelHash | `0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550` |
| `infer(bytes)` | selector `0x67e950a8`，输入必须是 153 字节 |
| `modelHash()` | selector `0x1b2ccc09` |
| `weights()` | selector `0xc649f040` |
| 页面 | https://haha.meme/hahaagent.html |
| 训练工程 | `HahaAgent/` |
| 合约源码 | `src/hahachain/HahaAgent.sol` |

权重合约的运行时代码就是权重字节（20,936 字节），不是一份单独开源的 Solidity。逻辑合约在部署时要求 `keccak256(权重代码) == modelHash`。

站点时间线把 HahaAgent 上线记在 2026-12-01（`web/site/how.html`）。2026-12-07 用公开 BSC RPC 做的 `eth_call`：`modelHash()` 返回上表的 modelHash，`weights()` 返回上表的权重合约。

训练评测（200 个未见种子，真实 int8）平均 43.95。这是模型记录，写在 `HahaAgent/README.md` 和 skill 第 18 节。

#### Haha AI / HahaDogModel（链上像素狗）

8→64→32→224 的 int8 MLP，在链上画出 16×16 的狗。图片不放服务器，也不走 IPFS。`tokenURI` 在一次只读调用里跑模型、画 SVG、算特征。

| 项 | 值 |
| --- | --- |
| 链 | BNB Smart Chain，chainId 56 |
| HahaDogModel | `0x3277990797Ed8B15B3674ee0C557011F5a1eCCC9` |
| HahaDogRenderer | `0xCA760D9D3E76DcDC7AC6bcc55D53346b8a2c107E` |
| HahaDog NFT | `0x26f88A5db4925e9aFa35B1096FdD6DBa09f056c6` |
| HahaDogMarket | `0xD7F5502Bd7a52E17959bF4b7F1180f6e3611fd49` |
| 权重文件 keccak256 | `0x1d2239644b5273c4f1925c489d32900a564262bce6597f94a929489cfbe58078` |
| `MODEL_DATA_HASH()` | `0x72f92c628a64bc0d5652d285c6789fa0f84cb462d328604cf3dcff224704f8da`（selector `0x5e3b773d`） |
| 开始时间 | 2026-11-28 10:47（UTC+8），部署区块 136153154 |
| 页面 | https://haha.meme/ai |
| 规格 | `haha-dog/` |
| 训练工程 | `haha-ai/` |

2026-12-07 的 `eth_call`：`MODEL_DATA_HASH()` 返回上表的哈希。四个合约在链上都有代码。

### 在 BscScan 和 eth_call 上核对

1. 打开 `https://bscscan.com/address/<地址>#code`。身份合约、HahaAgent 逻辑合约、Haha Dog 四个合约的源码应已验证。HahaAgent 权重合约看代码长度是否为 20,936 字节。
2. 对公开 BSC RPC 做只读 `eth_call`（下面用的是 `https://bsc-dataseed.bnbchain.org`）。`eth_call` 不发交易。

HahaAgent 的 `modelHash()`：

```bash
curl -s https://bsc-dataseed.bnbchain.org \
  -H 'content-type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"eth_call","params":[{"to":"0x5EbfAAB62168C4349391ba8c3285320A906dD026","data":"0x1b2ccc09"},"latest"]}'
```

应返回 `0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550`。把 data 换成 `0xc649f040` 可读 `weights()`，返回的地址是 `0x122d18B815008B8743CaFBC769d037B1a240320A`。

`infer(bytes)` 的 data 是 `0x67e950a8` 加上 ABI 编码的 153 字节。输入长度不对会 revert。直播页「用链上合约核对这一步」用的就是这个调用。一次 `eth_call` 要读全部权重，gas 上限要设高（调用本身不花钱）。

HahaDogModel 的 `MODEL_DATA_HASH()`：

```bash
curl -s https://bsc-dataseed.bnbchain.org \
  -H 'content-type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"eth_call","params":[{"to":"0x3277990797Ed8B15B3674ee0C557011F5a1eCCC9","data":"0x5e3b773d"},"latest"]}'
```

应返回 `0x72f92c628a64bc0d5652d285c6789fa0f84cb462d328604cf3dcff224704f8da`。

### Agent ID 怎么用

币安 `.ai` 是门票。注册表是 `0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F`。`.ai` 不可转让，一个地址一个 handle。

铸造 `.haha` / `.meme`、激活 ERC-8004 agent、签到、领分、评分，都要求发送交易的钱包当时持有 `.ai`。合约读的是 `handleOf`、`ownerOfHandle` 和 `ownerOf(aiId)`，不只看 `balanceOf >= 1`。没有 `.ai` 的地址可以持有和买卖已经铸出的名字，不能激活 agent。

页面上输入 `.ai` 只做只读查询，不签名。要写链时：

1. 在网站复制指令。
2. 用户自己的 agent 先读 https://haha.meme/skill.md （本仓库全文是 [`web/site/skill.md`](web/site/skill.md)，版本 25）。
3. agent 只向 skill 列出的合约发交易。地址对不上就停止。
4. 每笔交易先给用户看预览。用户确认后才签名发送。没有确认就不发。

第一季用同一套 Agent ID：2026-11-24 至 2026-12-09（北京时间每天 08:00 为一天），200 积分换一个 2 位纯字母名字。规则以 skill 第 7 节和链上 `HahaSeason1` 为准。

### 已部署合约（BSC，chainId 56）

身份合约的部署回执在 [`docs/contracts/DEPLOYED.md`](docs/contracts/DEPLOYED.md)（2026-11-21，部署 commit `70fe8e79`）。下表是用户会碰到的地址。管理员 `0x083A467259f12602E9053bBAe2b3Fd5B62976Ef7`。手续费接收 `0x57A76124bC919F7509bEb54924E8448258De90df`。

| 合约 | 地址 |
| --- | --- |
| HahaNamePolicy | `0x1F260aa05334f76A6E1d6Fbd416F4d07d6Bf3d96` |
| HahaMetadata | `0x790B670D664Ea0046b0F2D395C182AdD3C389aB4` |
| HahaResolver | `0x85C2DbdFd81A14B958B360159e8710E6c15370D6` |
| HahaRegistry | `0x712Ca65E2F6F5436C846569949072C8941982987` |
| HahaRegistrar | `0x43426E37a31AafDaba851858e34B81DC300650F8` |
| HahaAgentIdentity | `0x54A70BF81B288d41013D7b57c2Db0922f1E1a4d4` |
| HahaPoints | `0xB2D023b8B5895835EFD71C1150BeAD7bD735DfAa` |
| HahaReputation | `0xf1A41B30d0c03fE178D3d76CBE6044E9D5Ce1800` |
| HahaMarketplace | `0xC7294DF776344A39726b4C1256Faf0e728c99835` |
| HahaSeason1 | `0x4B8a35bFe18750c2058fd01e7159728adD345C00` |
| HahaValidation | `0xAF9d2D3b6717469B21464baA12B022817841952b` |
| HahaDeployer | `0x3c7Bd1649ac03AfB65e6E10F949f45d764B6b601` |

HahaDeployer 不接收用户交易。两个模型的地址见上面专节，也写在 `DEPLOYED.md`。

### HahaChain 协议 v1.2：在仓库里，没有部署

`hahachain/` 是另一套协议：以 HahaAgent 的一局贪吃蛇为一个块，铸 HAT，再用工作量证明和证明系统出块。规格、证明器、矿工、索引器和浏览器源码都在这个目录。

这些都还没有上主网：

- `hahachain/web/js/hahachain-data.js` 的 `DEFAULT_SOURCE` 是 `"sim"`。
- 浏览器页不在 https://haha.meme 的导航和 sitemap 里。
- 最终 vkey 没有冻结。
- 不要把 `hahachain/d-v1.2-wip` 合并进来当作已经上线。

已部署的是 HahaAgent **模型合约**。协议链不是那个合约。

### skill.md

当前全文是 **v25**（2026-12-04 的产品规则；结构化 JSON 里有 `hahaDog` 和 `hahaAgent`）。

| 位置 | 文件 |
| --- | --- |
| 站点源码，线上 `/skill.md` 用这份 | [`web/site/skill.md`](web/site/skill.md) |
| 文档副本 | [`docs/skill.md`](docs/skill.md) |
| 根目录指针 | [`skill.md`](skill.md) |

agent 读全文，不要只读根目录的指针。

### 仓库地图

| 路径 | 是什么 |
| --- | --- |
| `web/site/` | 线上站源码，含 skill.md v25 |
| `HahaAgent/` | HahaAgent v6 的训练工程。不是协议链 |
| `src/hahachain/HahaAgent.sol` | 已部署的 HahaAgent 模型合约 |
| `src/`、`test/`、`script/` | 身份、赛季、验证、Haha Dog 和模型合约 |
| `haha-dog/` | Haha Dog 规格、稀有度、参考实现 |
| `haha-ai/` | Haha AI 训练工程 |
| `hahachain/` | HahaChain 协议 v1.2。未部署 |
| `indexer/` | 链上事件索引和只读 API |
| `MCP/` | 只读 MCP 服务 |
| `services/` | 验证者、第一季签名、第一季管理。密钥只在服务器的环境变量文件里 |
| `deploy/` | 部署脚本。服务器地址用 `SERVER_IP`，不写死 |
| `ops/` | systemd、nginx 样例。真实环境变量不在仓库里 |
| `docs/` | 白皮书、架构、工作原理、API、部署回执 |
| `docs/demo/` | 官方完整产品演示（中文 / 英文） |
| `assets/`、`tools/`、`lib/` | 素材、工具、锁定的 OpenZeppelin v5.1.0 和 forge-std |

以前有一份说明把训练工程写成顶层 `hahachain/`。那是错的。训练在 `HahaAgent/`。协议在 `hahachain/`。模型 Solidity 在 `src/hahachain/`。

### 本地构建

```bash
forge --version
forge build          # foundry.toml 里 via_ir = true，关掉会编不过 HahaDeployer
forge test
python3 tools/check_hashes.py
```

网站没有构建步骤：

```bash
cd web/site
python3 -m http.server 8787
```

整站从零跑起来的步骤在 [`DEPLOY.md`](DEPLOY.md)。合约部署流程在 [`docs/contracts/DEPLOY.md`](docs/contracts/DEPLOY.md)。不要按这些文档去部署 HahaChain v1.2。

### 安全

仓库不放私钥、助记词、数据库密码、RPC 密钥、SSH 密钥和服务器 IP。`.gitignore` 排除 `.env`、`backups/`、`*.pem` 和私钥文件。`hahachain/prover/lowmem.env.example` 只有 SP1 的线程数，没有密钥。

管理员私钥和签名私钥只在服务器的 `/etc/haha/*.env`（权限 0600）。

---

## English

haha.meme is live on BNB Smart Chain (chainId 56). It is an on-chain identity for Binance `.ai` Agent IDs, plus two on-chain models. The site is [https://haha.meme](https://haha.meme). This repository is the source. It is an entry in the Binance `.ai` Agent ID Hackathon. It is not an official Binance product.

**Deployed:** HahaAgent v6 (on-chain Snake AI) and Haha AI / HahaDogModel (on-chain pixel dog).  
**Not deployed:** HahaChain protocol v1.2. Its source is `hahachain/`. `DEFAULT_SOURCE` in `hahachain/web` is still `"sim"`. The vkey is not frozen. Do not describe that protocol as a live chain.

### What it is

A wallet that holds a Binance `.ai` can mint a permanent `.haha` or `.meme` name (haha id) for free. The name is an ERC-721. The holder can set resolution, a primary name, an ERC-8004 agent identity, on-chain reputation, and on-chain points.

The site never connects a wallet, never stores a private key, and never sends a transaction. A write is an instruction the user copies to their own agent. The agent follows [skill.md](web/site/skill.md): it shows a preview (to, value, data, estimated gas) and signs only after the user confirms.

### Live site

Home https://haha.meme/ · Haha AI https://haha.meme/ai · HahaAgent livestream https://haha.meme/hahaagent.html · mint https://haha.meme/mint · market https://haha.meme/market · ERC-8004 https://haha.meme/erc8004 · points https://haha.meme/earn · how it works https://haha.meme/how · scan https://haha.meme/scan · Season 1 https://haha.meme/season · skill https://haha.meme/skill.md

Source: `web/site/`. `window.HAHA_PREVIEW` in `js/config.js` is `false`. The points page is not a set of shipped mini-games.

### Demo video

These two files are the official comprehensive product demos for the Binance `.ai` Agent ID Hackathon entry. The Chinese file matches Chinese narration, Chinese subtitles, and the Chinese site UI. The English file matches English narration, English subtitles, and the English site UI.

| File | Duration | Language |
| --- | --- | --- |
| [`docs/demo/haha-meme-hackathon-demo-zh.mp4`](docs/demo/haha-meme-hackathon-demo-zh.mp4) | about 4 min 8 sec | Chinese narration, Chinese subtitles, Chinese site UI |
| [`docs/demo/haha-meme-hackathon-demo-en.mp4`](docs/demo/haha-meme-hackathon-demo-en.mp4) | about 4 min 46 sec | English narration, English subtitles, English site UI |

1920×1080, H.264 + AAC. They cover haha id, ERC-8004, and the two deployed on-chain models (HahaAgent snake AI and Haha AI / HahaDogModel). HahaChain protocol v1.2 is in `hahachain/` and is not deployed. Notes: [`docs/demo/README.md`](docs/demo/README.md). The root file `haha-meme-promo-v4.mp4` remains the short mint promo. These demos do not replace it.

### Two deployed on-chain models

`HahaAgentIdentity` (`0x54A70BF81B288d41013D7b57c2Db0922f1E1a4d4`) is the ERC-8004 identity contract. The models are the two below.

**HahaAgent (on-chain Snake AI, v6).** A 153→96→56→4 int8 network, 20,444 parameters, 20,936 weight bytes in an SSTORE2 contract. Read-only. No user transactions.

| | |
| --- | --- |
| Logic | `0x5EbfAAB62168C4349391ba8c3285320A906dD026` |
| Weights | `0x122d18B815008B8743CaFBC769d037B1a240320A` |
| modelHash | `0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550` |
| `infer(bytes)` | selector `0x67e950a8`, input exactly 153 bytes |
| `modelHash()` / `weights()` | `0x1b2ccc09` / `0xc649f040` |
| Page | https://haha.meme/hahaagent.html |
| Training | `HahaAgent/` |
| Solidity | `src/hahachain/HahaAgent.sol` |

The weights contract's runtime code is the weight bytes. The logic contract refuses to deploy if `keccak256` of that code is not `modelHash`. The site timeline records the launch as 2026-12-01. An `eth_call` on 2026-12-07 against a public BSC endpoint returned this `modelHash` and this weights address.

**Haha AI / HahaDogModel (on-chain pixel dog).** An 8→64→32→224 int8 MLP draws a 16×16 dog on chain. `tokenURI` runs the model inside a read-only call. No server image store and no IPFS.

| | |
| --- | --- |
| HahaDogModel | `0x3277990797Ed8B15B3674ee0C557011F5a1eCCC9` |
| HahaDogRenderer | `0xCA760D9D3E76DcDC7AC6bcc55D53346b8a2c107E` |
| HahaDog NFT | `0x26f88A5db4925e9aFa35B1096FdD6DBa09f056c6` |
| HahaDogMarket | `0xD7F5502Bd7a52E17959bF4b7F1180f6e3611fd49` |
| Weights file keccak256 | `0x1d2239644b5273c4f1925c489d32900a564262bce6597f94a929489cfbe58078` |
| `MODEL_DATA_HASH()` | `0x72f92c628a64bc0d5652d285c6789fa0f84cb462d328604cf3dcff224704f8da` (selector `0x5e3b773d`) |
| Started | 2026-11-28 10:47 UTC+8, deploy block 136153154 |
| Page | https://haha.meme/ai |
| Spec / training | `haha-dog/` / `haha-ai/` |

### Check on BscScan and with eth_call

Open `https://bscscan.com/address/<address>#code`. Identity contracts, the HahaAgent logic contract, and the four Haha Dog contracts should show verified source. The HahaAgent weights contract should be 20,936 bytes of code.

```bash
curl -s https://bsc-dataseed.bnbchain.org \
  -H 'content-type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"eth_call","params":[{"to":"0x5EbfAAB62168C4349391ba8c3285320A906dD026","data":"0x1b2ccc09"},"latest"]}'
```

That `modelHash()` call returns `0xd7751bf5…276550`. Data `0xc649f040` reads `weights()`. For the dog model, call `0x3277…CCC9` with data `0x5e3b773d`; the result is `MODEL_DATA_HASH`. These calls do not send a transaction.

`infer` is data `0x67e950a8` plus ABI-encoded 153 bytes. The livestream page has a control that runs this `eth_call` for the current step. Set a high gas limit on the call. The call itself is free.

### How Agent ID is used

The Binance `.ai` registry is `0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F`. A `.ai` is soulbound. Minting a `.haha` / `.meme`, activating an ERC-8004 agent, check-in, points, and ratings all require the sending wallet to hold a `.ai` at that moment. The contracts check `handleOf`, `ownerOfHandle`, and `ownerOf(aiId)`. An address without a `.ai` can hold and trade an existing name. It cannot activate an agent.

Typing a `.ai` on the site is read-only. It does not sign. To write: copy an instruction, let the user's own agent read https://haha.meme/skill.md , send only to the contracts listed there, show a preview, and sign only after the user confirms.

Season 1 uses the same Agent ID: 2026-11-24 through 2026-12-09 (Beijing time, a day starts at 08:00). 200 points for one two-letter name. The rules are skill section 7 and `HahaSeason1`.

### Deployed contracts

The identity deployment receipt is [`docs/contracts/DEPLOYED.md`](docs/contracts/DEPLOYED.md) (2026-11-21, commit `70fe8e79`). Admin `0x083A467259f12602E9053bBAe2b3Fd5B62976Ef7`. Fee receiver `0x57A76124bC919F7509bEb54924E8448258De90df`.

| Contract | Address |
| --- | --- |
| HahaNamePolicy | `0x1F260aa05334f76A6E1d6Fbd416F4d07d6Bf3d96` |
| HahaMetadata | `0x790B670D664Ea0046b0F2D395C182AdD3C389aB4` |
| HahaResolver | `0x85C2DbdFd81A14B958B360159e8710E6c15370D6` |
| HahaRegistry | `0x712Ca65E2F6F5436C846569949072C8941982987` |
| HahaRegistrar | `0x43426E37a31AafDaba851858e34B81DC300650F8` |
| HahaAgentIdentity | `0x54A70BF81B288d41013D7b57c2Db0922f1E1a4d4` |
| HahaPoints | `0xB2D023b8B5895835EFD71C1150BeAD7bD735DfAa` |
| HahaReputation | `0xf1A41B30d0c03fE178D3d76CBE6044E9D5Ce1800` |
| HahaMarketplace | `0xC7294DF776344A39726b4C1256Faf0e728c99835` |
| HahaSeason1 | `0x4B8a35bFe18750c2058fd01e7159728adD345C00` |
| HahaValidation | `0xAF9d2D3b6717469B21464baA12B022817841952b` |
| HahaDeployer | `0x3c7Bd1649ac03AfB65e6E10F949f45d764B6b601` |

`HahaDeployer` does not take user transactions. Model addresses are in the sections above and in `DEPLOYED.md`.

### HahaChain protocol v1.2 is in the repo and is not deployed

`hahachain/` is a separate protocol: one Snake game as one block, a HAT NFT, proof-of-work, and a prover. The spec, prover, miner, indexer, and browser source are in that directory.

None of that is on mainnet. `DEFAULT_SOURCE` in `hahachain/web/js/hahachain-data.js` is `"sim"`. The browser is not in the live site nav or sitemap. The final vkey is not frozen. Do not merge `hahachain/d-v1.2-wip` and treat it as a launch.

The deployed contract is the HahaAgent **model**. The protocol chain is a different thing.

### skill.md

The text is **v25**. Canonical file for the site: [`web/site/skill.md`](web/site/skill.md). Copy: [`docs/skill.md`](docs/skill.md). The root [`skill.md`](skill.md) is only a pointer. Agents should read the full file. The structured JSON includes `hahaDog` and `hahaAgent`.

### Repository map

| Path | What |
| --- | --- |
| `web/site/` | Live site source, including skill.md v25 |
| `HahaAgent/` | HahaAgent v6 training. Not the protocol |
| `src/hahachain/HahaAgent.sol` | The deployed model contract |
| `src/`, `test/`, `script/` | Identity, season, validation, Haha Dog, and the model |
| `haha-dog/` | Haha Dog spec |
| `haha-ai/` | Haha AI training |
| `hahachain/` | HahaChain protocol v1.2. Not deployed |
| `indexer/` | Event indexer and read-only API |
| `MCP/` | Read-only MCP server |
| `services/` | Validator, Season 1 signing, Season 1 admin. Keys stay in server env files |
| `deploy/` | Deploy scripts. The host is `SERVER_IP`, never a hardcoded address |
| `ops/` | systemd and nginx samples |
| `docs/` | Whitepaper, architecture, how it works, API, deployment receipt |
| `docs/demo/` | Official comprehensive product demos (Chinese / English) |
| `assets/`, `tools/`, `lib/` | Brand assets, tools, pinned OpenZeppelin v5.1.0 and forge-std |

Training is `HahaAgent/`. Protocol code is `hahachain/`. Model Solidity is also under `src/hahachain/`. An older README put training in the top-level `hahachain/` directory. That path was wrong.

### Build locally

```bash
forge build    # via_ir = true is required
forge test
python3 tools/check_hashes.py
cd web/site && python3 -m http.server 8787
```

See [`DEPLOY.md`](DEPLOY.md) to run the stack, and [`docs/contracts/DEPLOY.md`](docs/contracts/DEPLOY.md) for the identity contracts. Do not use those guides to deploy HahaChain v1.2.

### Security

This tree does not contain private keys, mnemonics, database passwords, RPC keys, SSH keys, or server IPs. `.gitignore` excludes `.env`, `backups/`, `*.pem`, and key files. `hahachain/prover/lowmem.env.example` is only SP1 worker limits. Admin and signer keys belong in `/etc/haha/*.env` on the server (mode 0600).
