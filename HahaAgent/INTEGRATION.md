# HahaChain 网页接入

配套页在 [`web/hahachain/index.html`](../web/hahachain/index.html)。它不改现有的 `web/site/` 页面，也不进全站导航，所以 `haha.meme` 现在的路由保持原样。

本地打开（仓库根目录起一个静态服务器）：

```
python3 -m http.server 8765
```

浏览器访问 `http://127.0.0.1:8765/web/hahachain/`。

默认 `mode: "demo"`。页面自己拉取 `HahaAgent/weights/weights-int8.json`，用和 `infer_int.py` / `rules.py` / `chain.py` 同一套整数，在浏览器里从 `#00001` 开始一直接块，4 步/秒。不需要后端，也不需要已部署的合约。

校对命令：

```
node web/hahachain/test/verify-vectors.mjs
```

它对照 `weights/test-vectors.json` 的 8 个种子（首步 147 维输入、两层隐藏、4 个 logit、动作、终盘）以及 `previews/chain.json` 的三连块，必须全部 bit-for-bit 通过。

## 文件

| 文件 | 作用 |
|---|---|
| `web/hahachain/js/hahachain-config.js` | 唯一要改的配置。`mode`、合约、API、权重 URL、铸造钩子。 |
| `web/hahachain/js/hahachain-adapter.js` | demo 出块 / live 拉数。页面只跟 session 说话。 |
| `web/hahachain/js/engine.js` | `HahaChainModel` int8 前向 + 32×32 规则 + `stateRoot` / `blockHash`。 |
| `web/hahachain/js/keccak.js` | 以太坊 Keccak-256。 |
| `web/hahachain/js/render.js` | 金色像素狗、骨头、石头、金砖墙。色值和 `art.py` 一致。 |
| `web/hahachain/js/app.js` | 五个视图。 |

运行时也可以在模块加载前设 `window.__HAHACHAIN_OVERRIDES__`，字段会盖到配置上。`mint.customMintHandler` 不是 JSON，直接写在配置文件里。

## 从 demo 切到 live

1. 打开 `web/hahachain/js/hahachain-config.js`，把 `mode` 改成 `"live"`。
2. 填三处，其它都不用动：
   - `contracts`：`chainId: 56`，`rpcUrl`，`hahaChainAddress`，`hahaChainModelAddress`，`hahaChainRendererAddress`。地址空着时页面显示 **Pending Mainnet Deploy**，不发交易。
   - `api.baseUrl`：你的索引器或本地服务。`endpoints` 已经是下面这组路径，路径不同就改这一段。
   - `model.weightsUrl`：换成新训出来的 `weights-int8.json`。`expectedModelHash` 留空就会接受这个文件；要锁死某一版，填打包权重的 keccak256（当前这份是 `0xa046db2d593966793a1e9eabe09224d4f55e8c15a306372c08895c9ae4445ada`）。对不上时页面停在错误，不会拿错的网去出块。
3. 刷新。顶栏从 `DEMO · 浏览器出块` 变成 `LIVE · 已连接`。铸造按钮改走 `mint.customMintHandler(blockHeight, ctx)`。

`api.baseUrl` 空着却把 mode 设成 live，是错误，不会悄悄退回 demo。

`api.transport`：

- `"poll"`（默认）：按 `pollMs` 拉 `overview`、`blocks`、`unminted`、`leaderboard`，并拉一次 `liveStream`。
- `"sse"`：`liveStream` 用 `EventSource`，同时仍按 `pollMs` 补拉列表。
- `"websocket"`：`liveStream` 用 `WebSocket`，同样补拉列表。

## 权重怎么换

把新的 `weights-int8.json` 指到 `model.weightsUrl`。文件格式和现在这份一样：`SH: 24`，`layers[0]` 是 147→64（`W`、`b`、`M`），`layers[1]` 是 64→32，`W_out` / `b_out` 是 32→4。页面不关心训练脚本。推理式和 `infer_int.py` 相同：

```
acc = Σ W[j][i] * h[i] + b[j]
隐藏层：acc <= 0 时 h' = 0，否则 h' = min(127, (acc * M + 2^23) >> 24)
输出层：y = acc
动作 = argmax，平局用严格大于，取最小下标
```

这个下标是相对动作：0 直行、1 右转、2 掉头、3 左转。世界方向是 `(heading + relative) & 3`。

`modelHash = keccak256(packed int8 blob)`。打包和 `weights-int8.bin` 一致：magic `HGD1`（`0x48474431`），version 1，SH 24，然后 `uint64 M1, M2`，`int8 W1[64][147]`，`int32 b1[64]`，`int8 W2[32][64]`，`int32 b2[32]`，`int8 W3[4][32]`，`int32 b3[4]`，大端。

## Demo 的链怎么接

高度从 1 起。创世父哈希是 32 个 0。

```
seed = keccak256(parentHash ‖ l1Anchor ‖ uint256 height)
```

`previews/chain.json` 里的 1、2、3 号块用文件里的 BSC 锚（`startL1 = 136519725 + (height-1)*40`，`endL1 = startL1 + 24`）。再往后的 demo 块没有真的 `blockhash`，锚是：

```
keccak256(utf8("hahachain-demo-anchor-v1") ‖ uint256(startL1 - 1))
```

live 模式不要用这个公式。锚必须是 `startGame()` 写进存储的 `blockhash(startL1Block - 1)`。

终盘：

```
stateRoot = keccak256(
  seed ‖ finalBodyPacked ‖ uint16 finalFood ‖ uint16 score ‖ uint32 steps ‖ uint8 endReason)
blockHash = keccak256(
  uint256 height ‖ parent ‖ seed ‖ stateRoot ‖ modelHash
  ‖ uint256 startL1 ‖ uint256 endL1 ‖ uint256 score ‖ uint256 steps ‖ uint8 endReason)
```

`finalBodyPacked` 正好 `2 * (score + 3)` 字节，每节大端 `uint16(y * 32 + x)`，头在下标 0。没有食物时 `finalFood = 0xFFFF`。`endReason`：1 碰墙，2 碰障碍，3 碰自身，4 通关。通关是活满 12,600 步。

区块详情里的重放会再跑一遍 `play(seed)`，核对 `stateRoot`、`prevHash == parent.blockHash`、`blockHash` 和得分步数。四项都过才显示 `VERIFIED ✓`。

## API

路径相对于 `api.baseUrl`。也接受带 `0x` 的小写哈希，以及 camelCase 或 snake_case。`outcome` 可以是数字，或 `wall` / `obstacle` / `body` / `cleared`。

### `GET /v1/hahachain/overview`

```json
{
  "tipHeight": 5,
  "blockCount": 5,
  "modelHash": "0xa046db2d593966793a1e9eabe09224d4f55e8c15a306372c08895c9ae4445ada",
  "mining": {
    "height": 6,
    "parentHash": "0x…",
    "seed": "0x…",
    "modelHash": "0x…",
    "l1Anchor": "0x…",
    "startL1": 136519925,
    "endL1": 136519949,
    "steps": 128,
    "score": 4
  }
}
```

`mining` 可以缺。没有 `snake` 时，浏览器用 `seed` 把本地模型快进到 `steps` 再画。落后超过 48 步会直接跳到链头，之后的增量按 4 步/秒播。

### `GET /v1/hahachain/blocks`

```json
{
  "blocks": [
    {
      "height": 1,
      "parentHash": "0x0000…0000",
      "blockHash": "0x…",
      "stateRoot": "0x…",
      "seed": "0x…",
      "modelHash": "0x…",
      "l1Anchor": "0x…",
      "startL1": 136519725,
      "endL1": 136519749,
      "score": 15,
      "length": 18,
      "steps": 402,
      "gameTime": 100,
      "outcome": 3,
      "fatal": 1,
      "resultHash": "0x…",
      "mintStatus": "unminted",
      "minter": "",
      "keeper": "0x…",
      "snake": [528, 529, 530],
      "food": 412
    }
  ]
}
```

裸数组也可以。`snake` / `food` 可省略，验真和画图都从 `seed` 重放。`mintStatus` 是 `"unminted"` 或 `"minted"`。`gameTime` 省略时按 `steps // 4`。`length` 省略时按 `score + 3`。

### `GET /v1/hahachain/blocks/{height}`

同一个区块对象，或 `{ "block": { … } }`。列表里已经有 `seed` 时页面不再请求它。

### `GET /v1/hahachain/unminted`

```json
{ "blocks": [ { "height": 4, "mintStatus": "unminted", "score": 22, "steps": 510, "outcome": 3, "blockHash": "0x…", "seed": "0x…" } ] }
```

这些块会并进列表，并标成未铸造。已经标成 `minted` 的不会被这里改回去。

### `GET /v1/hahachain/leaderboard`

```json
{
  "topScore": [ { "height": 3, "score": 39, "steps": 967, "blockHash": "0x…" } ],
  "longest": [ { "height": 3, "score": 39, "steps": 967 } ],
  "cleared": [],
  "minters": [ { "address": "0xabc…", "agent": "yourname", "count": 2 } ],
  "keepers": [ { "address": "0xdef…", "name": "keeper-a", "verified": 40 } ]
}
```

`longestSurvival` 会当作 `longest`。这个接口失败时，页面用 `blocks` 自己排。

### `GET /v1/hahachain/live`（或 SSE / WebSocket）

轮询时返回和 `overview.mining` 一样的对象，或 `{ "mining": { … } }`。

SSE / WebSocket 的每条消息：

```json
{ "type": "step", "height": 6, "seed": "0x…", "steps": 140, "score": 5, "parentHash": "0x…", "l1Anchor": "0x…", "startL1": 1, "endL1": 25, "modelHash": "0x…" }
```

```json
{ "type": "final", "block": { "height": 6, "blockHash": "0x…", "stateRoot": "0x…", "seed": "0x…", "score": 18, "steps": 400, "outcome": 3, "mintStatus": "unminted" } }
```

`type: "final"` 会把块补进已确认列表。

## 合约接口（还没部署）

页面期待的调用面，不是仓库里现有的任何合约。地址空着就显示 Pending Mainnet Deploy。

```solidity
interface IHahaChain {
    function mintBlock(uint256 blockHeight) external;
    function tip() external view returns (uint256);
    function parentHash() external view returns (bytes32);
    function blockHashOf(uint256 height) external view returns (bytes32);
    function seedOf(uint256 height) external view returns (bytes32);
    function stateRootOf(uint256 height) external view returns (bytes32);
    function modelHash() external view returns (bytes32);
    function minted(uint256 height) external view returns (bool);
    function minterOf(uint256 height) external view returns (address);
}

interface IHahaChainModel {
    function infer(int256[] calldata x) external view returns (uint8 action);
    function MODEL_HASH() external view returns (bytes32);
}

interface IHahaChainRenderer {
    function tokenURI(uint256 blockHeight) external view returns (string);
    function svgOf(uint256 blockHeight) external view returns (string);
}
```

`mintBlock(uint256)` 的 selector 是 `0x5b706838`。高度 5 的 calldata：

```
0x5b706838
  0000000000000000000000000000000000000000000000000000000000000005
```

铸造命令模板在 `mint.agentMintCommandTemplate`，占位符是 `{blockHeight}`、`{agent}`、`{rpcUrl}`。

```js
HahaChainConfig.mint.customMintHandler = async (blockHeight, ctx) => {
  // ctx.payload  { chainId, to, toLabel, method, args, data, command, block }
  // ctx.contracts
  // ctx.block
  return sendMint(ctx.payload);
};
```

没写这个函数时，按钮只把命令和 calldata 留在面板上。

## 部署到站点时

这个目录要和 `HahaAgent/weights/weights-int8.json`、`HahaAgent/previews/chain.json` 一起能被访问到。默认 URL 是相对配置模块解析的，静态服务器的根是仓库根就能工作。如果只发布 `web/hahachain/`，把 `model.weightsUrl` 和 `demo.publishedChainUrl` 改成那台机器上的真实地址。不要把这个页面写进现有的 `web/site/*.html` 导航，除非单独决定要上线。
