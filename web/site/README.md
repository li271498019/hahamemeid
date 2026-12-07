# haha.meme 网站

这是线上站 https://haha.meme 的源码。纯静态页面，没有构建步骤，不连接钱包，不保存私钥，也不替用户发交易。写操作是一段复制给用户自己的 agent 的指令。agent 按 `skill.md` 执行，先给用户看交易预览，用户确认后才签名。

`js/config.js` 里 `window.HAHA_PREVIEW` 是 `false`。站点对搜索引擎开放，不显示「主网上线后才会生效」。

## 页面

干净地址由服务器把 `/market` 落到 `market.html`。本地 `python` 静态服务没有这条规则，打开时带 `.html`。

| 路径 | 文件 | 内容 |
| --- | --- | --- |
| `/` | `index.html` | 铸造 haha id，并链到两个链上模型 |
| `/ai` | `ai.html` | Haha AI / HahaDogModel |
| `/hahaagent.html` | `hahaagent.html` | HahaAgent v6 直播 |
| `/mint` | `mint.html` | Haha Dog 铸造 |
| `/market` | `market.html` | 名字和 Haha Dog 的市场 |
| `/erc8004` | `erc8004.html` | ERC-8004 |
| `/earn` | `earn.html` | 赚取积分。不是一套已经上线的小游戏 |
| `/how` | `how.html` | 工作原理和合约表 |
| `/scan` | `scan.html` | 只读浏览器，数据来自索引器 |
| `/season` | `season.html` | 第一季 |
| `/skill.md` | `skill.md` | agent 说明，当前 v25 |

合约地址在 `js/addresses.js`，与 `skill.md` 和 `docs/contracts/DEPLOYED.md` 一致。链上读用 `js/rpc.js`。文案在 `js/i18n.js`。

HahaChain 协议浏览器不在本目录，也不在线上导航里。它在仓库 `hahachain/web/`，数据源仍是模拟。

## 两个链上模型

- HahaAgent（贪吃蛇 AI，v6）：逻辑 `0x5EbfAAB62168C4349391ba8c3285320A906dD026`，权重 `0x122d18B815008B8743CaFBC769d037B1a240320A`，modelHash `0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550`。页面 `/hahaagent.html`。
- Haha AI / HahaDogModel：模型 `0x3277990797Ed8B15B3674ee0C557011F5a1eCCC9`，渲染器 `0xCA760D9D3E76DcDC7AC6bcc55D53346b8a2c107E`，NFT `0x26f88A5db4925e9aFa35B1096FdD6DBa09f056c6`。页面 `/ai`。

## 本地看

```bash
cd web/site
python3 -m http.server 8787
```

打开 http://127.0.0.1:8787/ 。首页应能点到 `/ai.html` 和 `/hahaagent.html`。本地没有 nginx 重写时，`/ai` 不会自动打开 `ai.html`。

## 部署

发布步骤在 [`docs/website/DEPLOY.md`](../../docs/website/DEPLOY.md) 和仓库根目录的 [`DEPLOY.md`](../../DEPLOY.md)。网站根是指向 `/var/www/releases/<UTC 时间戳>/` 的符号链接。不要把服务器 IP 或密钥写进本目录。

nginx 需要把干净地址落到 html：

```nginx
server {
    server_name haha.meme;
    root /var/www/haha.meme;
    index index.html;

    location / {
        try_files $uri $uri.html $uri/ =404;
    }
}
```

这样 `/market` 和 `/market.html` 都打开交易市场。`/ai` 打开 `ai.html`。

## 数据

名字、市场、scan 和第一季的数字来自同站索引器 API（`/api`），不是仓库里的演示数据。本目录没有 `js/mock.js`。索引器暂时读不到时，页面应显示读失败，而不是编一份数据。

## Logo

最终文件在 `assets/logo/`。导航用 `haha-logo-nav-64.png`。换图时保持这些文件名：

- `haha-logo-nav-64.png` 导航
- `favicon.ico`、`favicon-32.png`、`favicon-180.png` 图标
- `haha-logo.png` 分享图
