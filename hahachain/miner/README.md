# haha-miner：家用电脑挖矿客户端

HahaChain（`hahachain/docs/HAHA_CHAIN_SPEC.md` v1.2）的命令行挖矿客户端：读当前窗口、在本地搜 PoW share、达标就 `submitShare`；窗口结束自动 `seal`；自己赢的块在后台调 `haha-prove` 生成证明再提交 `prove`。证明慢不挡挖矿：证明排队落盘，断点重启接着跑。

Python 3.11+，只用标准库，Windows 和 Linux 都能跑。不用装 web3，不用装 eth-account。

## 状态：#198 + #204 已合入 main，尚未部署（先读这段）

- 合约接口按**规格 v1.2**写：`submitShare(uint256)`、`seal(uint256)`、`prove(uint256,bytes,bytes)`、`currentWindow()`（14 个字段）。
- **2026-12-06 核实：A 的拆分 PR #198 已合入私密库 main（aca0d89）。** `hahachain/contracts/src/HahaChain.sol` 已是拆分后形态：`seal` / `prove` 分开、`currentWindow()` 14 个字段、`BlockSealed` 不含 score/tags、`PublicValues` 里已删 `prevGameHash`。本客户端已按该合约逐项核对过（见“对齐清单”）。
- **2026-12-07 复核（E，接手 C2）：按当前 main `e849bd7` 重新核对，含 #204 链上 Runner。** 接口没有漂移（选择器、`currentWindow` 14 字段、`sealedHeaderOf` 15 字段、`BlockSealed` topic0、种子链 A' 都与合约一致）。#204 的 `HahaChainRunner` 是真实的（`start` / `step` / `result`，`prove` 空 proof 时读 `RUNNER.result(height)`），但本客户端仍只提交 groth16 证明、不实现 Runner 路径（见 `prover.py`）。`status` 的 HAT 余额打的是 HAT（NFT）合约（即 `chain_address`，HahaChain ERC-721），不是 HAHA 代币——两个合约的 `balanceOf` 选择器一样，地址错了数字就会错，测试里已钉死目标地址。
- 但**还没有已部署的 HahaChain 地址**（`hahachain/indexer/env.example` 里的 `HAHA_CHAIN` 仍是 0x0 占位），所以：**现在不要对主网跑这个客户端。** `submitShare` / `shareHash` 的签名和哈希公式在 v1.1 和 v1.2 里完全一样，本地搜 share 的逻辑今天就是对的；但 `seal` / `prove` 在拆分合约部署之前没有可调的目标——`chain_address` 还是 0x0 时客户端拒绝启动。等合约部署后，把部署地址填进 `chain_address`，再跑 `check`（`check` 会把本地种子链和链上 `seedOf` 对一遍），对上接口后再挖。

## 功能

1. **挖矿**：调 `currentWindow()` 读窗口（走 BSC RPC 直读，不依赖索引器），本地搜 share，`share_hash < shareTarget` 就发 `submitShare(nonce)`。默认每窗口只交第一个有效 share（`max_submits_per_window = 1`，多交要多付 gas，见“策略”）。
2. **封块**：窗口关闭且有 share 时自动调 `seal(height)`。任何人都能 seal，不用等别人。
3. **证明**：自己赢的块进 durable 队列（`queue.json`，原子写盘）。后台线程逐个调 `haha-prove prove --height H --mode groth16` 生成证明，成功后发 `prove(height, publicValues, proof)`。HAT 铸给封块时定下的赢家，与谁交证明无关（规格 6.5.1）。8 GB 家用机设 `prove_enabled = false` 就不跑证明（见“8 GB 家用机：只挖矿模式”），赢的块只进队列，等大内存机器或别人证明。
4. **提前证明**：种子链是公开的（规格 4.3），`preprove --height N` 可以对还没封块的高度提前生成证明，封块赢了以后直接交，滞后接近 0。
5. **私钥只放本地**：见“密钥安全”。

## 硬件要求（实测，规格 5.6，B 2026-12-05）

| 机器 | 证明平均一局 | 说明 |
|---|---|---|
| 8 GB 内存（i5-8250U 等家用机） | **不能本地证明** | 证明峰值 RSS 约 15 GB，8 GB 机器跑不起来；设 `prove_enabled = false` 只挖矿（见“8 GB 家用机：只挖矿模式”） |
| 16 GB 内存、无 GPU | 25–40 分钟 | 必须配 32 GB 以上 swap（SSD），峰值 RSS 约 15 GB、峰值 swap 约 25 GB；内存不够会被 OOM kill |
| 32 GB 内存、8–16 核、无 GPU | 约 12–20 分钟（估计，未实测） | 可以把 `SP1_WORKER_NUM_CORE_WORKERS` 提到 2–4 |
| 消费级 NVIDIA GPU | 约 3–8 分钟（估计，未实测） | 必须 24 GB 以上显存且算力 8.0 以上（RTX 3090/4090/5090）；16 GB 及以下显卡 SP1 直接 panic，不支持 |

- 出块约 10 分钟一块，一台 8 核家用机证明平均局约 25 分钟，滞后约 2.5 个块；只证明自己赢的块时平均滞后约 3–4 个块。链本身不受证明快慢影响（规格 6.5.4）。
- 挖矿本身很轻：纯 Python 搜 share，CPU 占用随 `--workers` 走；一台家用机参与的前提是全网难度低（目标值会按算力自动调节，规格 6.4）。**说实话：这个客户端是参考实现，不是 competitive 矿机。** 纯 Python 的 keccak 在本虚拟机实测约每核每秒 3,000 次哈希；8 核家用机约 2 万次/秒，初始目标 2^232 下一个有效 share 期望要 2^24 次哈希（约 14 分钟），目标随算力收紧后会更慢。想认真挖请用多核 / 以后换 Rust 搜 share 的版本。

## 8 GB 家用机：只挖矿模式

i5-8250U / 8 GB 的家用机**不能本地证明**（证明峰值 RSS 约 15 GB，见上表），但完全可以挖矿 + 封块。证明没有截止时间、任何人都能交，HAT 永远铸给封块时定下的赢家（规格 6.5），所以赢的块不怕没人证明：

```toml
# miner.toml
prove_enabled = false   # 只挖矿；这台机器上不跑 haha-prove，也不用装它
workers = 4             # i5-8250U（4 核 / 8 线程）留一半核给日常使用
```

```bash
python -m haha_miner --config miner.toml check   # haha-prove 缺失也不报错
python -m haha_miner --config miner.toml mine    # 只挖矿 + 封块
```

赢的块会进 durable 队列（`data_dir/queue.json`，状态一直是 `queued`），三种办法把它证明出来：

1. **拷数据目录到大内存机器**：把整个数据目录（默认 `~/.haha-miner`，Windows 是 `%APPDATA%\haha-miner`）拷到 16 GB 以上的机器上，在那台机器上跑 `python -m haha_miner --config miner.toml worker`。证明文件按高度认，不认旧机器的绝对路径，拷过去直接能用。
2. **等别人证明**：任何人都能交你赢的块的证明，HAT 照样铸给你，不用你管。
3. **以后再说**：证明没有截止时间，队列落盘不会丢，什么时候有大内存机器什么时候再证。

只挖矿模式下 `status` 会显示队列里等证明的块；`check` 不再要求 haha-prove。

## 快速开始

```bash
# 1. 准备 haha-prove（B 的 prover，hahachain/prover，SP1 v6.1.0）
#    只挖矿的机器（prove_enabled = false）不需要这一步
cargo build --release -p hahachain-script
# 把 target/release/haha-prove 放进 PATH，或在配置里写绝对路径

# 2. 首次 setup：生成配置 + 数据目录，检查密钥文件
#    （Windows 上把 python 换成 py）
python -m haha_miner --config miner.toml init
# 按提示把你自己的 .ai 密钥放进密钥文件（0600），再跑一次 init；
# init 绝不生成密钥、绝不覆盖已有配置
# 嫌麻烦也可手工操作：cp config.example.toml miner.toml，照模板填

# 3. 检查（不发任何交易）
python -m haha_miner --config miner.toml check

# 4. 跑起来：挖矿 + 后台证明
python -m haha_miner --config miner.toml mine

# 只跑证明队列（比如第二台机器专门证明）：
python -m haha_miner --config miner.toml worker

# 看状态（只读，不用密钥；显示当前窗口、HAT 余额、队列，
# 并把每个未证明任务和链上 isProven 对一遍——已在链上被别人
# 证明的任务会标“queue is stale”）：
python -m haha_miner --config miner.toml status

# 提前证明未来高度（种子公开，不用等封块）：
python -m haha_miner --config miner.toml preprove --height 42
```

## 密钥安全（硬规矩）

- 私钥只放在**你自己电脑上的一个文件**里，配置里只写路径，绝不写进配置、代码、测试、日志、仓库。
- 密钥文件：一个 32 字节 hex 私钥，可带 `0x` 前缀，别无他物。权限必须是 `0600`，否则客户端拒绝启动：
  ```bash
  umask 077
  printf '0x...' > ~/.haha-miner/key.txt   # 只写你自己的密钥
  chmod 600 ~/.haha-miner/key.txt
  ```
  Windows 上没有 Unix 权限位：把文件放在只有你能进的目录，不要共享、不要放进网盘同步目录。
- 客户端启动时只打印**地址**（由私钥派生），绝不打印私钥。日志、队列文件、证明文件里都没有私钥。
- 测试用的密钥在 `tests/` 里，统一标成 `TEST ONLY`，是公开的测试向量（`0x1111...1111`），不是任何人的真密钥。
- 丢了密钥 = 丢了这个 `.ai` 身份的挖矿权（`.ai` 本身是灵魂绑定、换不了地址）。备份请走你自己的密码管理器，不要用本客户端。

## 配置（miner.toml）

见 `config.example.toml`。关键项：

| 项 | 默认 | 说明 |
|---|---|---|
| `rpc_urls` | 3 个 BSC 公开节点 | 无 key，直连；第一个能用的胜出 |
| `chain_address` | 0x0（必须改） | 部署后的 HahaChain 地址；0x0 时拒绝启动 |
| `key_file` | （必填） | 私钥文件路径，0600 |
| `data_dir` | `~/.haha-miner` | 队列 + 证明文件 |
| `haha_prove` | `haha-prove` | 二进制路径或 PATH 里的名字 |
| `lowmem` | `true` | 低内存模式默认开（见下） |
| `prove_enabled` | `true` | 本机是否证明赢的块；`false` = 只挖矿（8 GB 家用机必须设 `false`，见“8 GB 家用机：只挖矿模式”） |
| `low_priority` | `false` | 低进程优先级（见“后台低优先级”） |
| `workers` | `0`（= 全部核） | 搜 share 的进程数；家用笔记本建议留一半核（i5-8250U 用 `4`） |
| `max_submits_per_window` | `1` | 每窗口最多交几个 share |
| `prove_max_attempts` | `3` | 证明失败重试次数 |
| `gas_price_cap_gwei` | `1` | gas 价上限；BSC 实测约 0.05 gwei |
| `poll_interval_seconds` | `5` | 窗口轮询间隔 |
| `receipt_timeout_seconds` | `180` | 等回执超时 |

## 低内存模式（默认开）

默认把 `hahachain/prover/lowmem.env.example` 的全部变量套到 `haha-prove` 子进程上：`SP1_PROVER=cpu`，所有 `SP1_WORKER_*` 都是 1，`RUST_LOG=info`。16 GB 机器必须开着。32 GB 以上的机器可以在启动环境里先设好更大的值再启动客户端——客户端**不覆盖**你已经设好的变量（比如 `SP1_WORKER_NUM_CORE_WORKERS=4`），只补没设过的。关掉低内存模式：`lowmem = false`。

## 后台低优先级

家用笔记本边挖矿边干别的活时，设 `low_priority = true`：启动 `mine` / `worker` 时把本进程降级（Linux/macOS：`nice 10`；Windows：below-normal 优先级），前台应用抢 CPU 时矿工先让路。降级是 best-effort——失败了也照常启动，不报错。`workers = 0` 默认占满全部核，笔记本建议同时把 `workers` 留一半（i5-8250U，4 核 8 线程：`workers = 4`）。`status` / `check` / `preprove` 是一次性命令，不降级。

## 策略说明

- **赢家是窗口内最小有效哈希**（`hEff = h * (1 + recentWins)`，规格 8.2），不是先到先得。窗口结束前交都算数。
- 默认只交第一个有效 share：多交 share 每次都要 gas，而期望收益只涨一点点。想多交可以调 `max_submits_per_window`，但客户端目前只会在找到比已交的更小的哈希时才追加提交。
- **防垄断惩罚**：过去 32 块里赢过的 `.ai`，有效哈希要乘 `(1 + 赢的次数)`（规格 8.3），连续赢会越来越难。
- **空窗顺延**：窗口到期 0 share 时不封块，门槛每 1333 块放宽 4 倍（上限 2^255），直到有人交 share（规格 6.3）。客户端读 `currentWindow()` 拿到的已经是放宽后的有效门槛。
- **只证明自己赢的块**：别人赢的块你证明了 HAT 也是别人的，没有奖励；客户端不做。
- **0 分局也照常证明**：规格 8.6，0 分局也出块、也能换币（换到 0 HAHA）。值不值得花 25 分钟证明一个 0 分局，由你自己定——队列里失败/超时的任务可以手动删（停掉客户端，改 `queue.json`）。

## 读窗口：走 RPC，不走索引器

客户端读窗口直接调合约 `currentWindow()`（`eth_call`，只读）。没走索引器 API，理由：窗口数据是共识关键（门槛、end、prevBlockHash 都直接决定 share 对不对），RPC 是权威源；索引器 `GET /v1/chain/window` 是给页面看的（`hahachain/indexer/api.py`，含展示用的剩余分钟数、难度方向），多一层缓存就多一层 stale 的可能。看链上大盘、排行榜再去用索引器 API。

## 目录结构

```
hahachain/miner/
  README.md                本文件
  config.example.toml      配置模板
  haha_miner/
    __init__.py  __main__.py  cli.py       命令行（mine/worker/status/check/preprove）
    keccak.py    纯 Python Keccak-256（不是 NIST SHA3）
    abi.py       最小 ABI 编解码
    crypto.py    secp256k1 签名（RFC 6979）+ 地址派生
    rlp.py       交易 RLP + EIP-155 签名
    rpc.py       BSC JSON-RPC（urllib，多节点 failover）
    chain.py     HahaChain 客户端：窗口/share/seed 链/tx
    search.py    本地搜 share（单进程/多进程）
    config.py    TOML 配置 + 密钥文件（0600 强制）+ 低内存默认
    queue.py     证明队列落盘（断点续跑）
    prover.py    haha-prove 子进程封装（低内存环境）
    engine.py    挖矿循环 + 后台证明线程
  tests/                   单元测试（mock RPC，不连主网，不发交易）
```

## 测试

```bash
python -m unittest discover -s tests -v
```

覆盖：keccak 向量（含规格给出的 `keccak256("haha.meme")` 创世种子）、share 哈希公式与前缀复用、种子链、空窗顺延公式（`bn == end` 时 ext 已是 1、目标 4 倍饱和）、队列落盘/断点续跑（proving 状态重启回 queued，submitted 状态重启后按链上状态解决）、配置解析与低内存默认开、密钥文件权限拒绝、交易签名验签（ecrecover 回地址）、#198 选择器钉死值（seal / prove / submitShare / currentWindow / seedOf / isProven / sealedHeaderOf / tip / shareHash / isEligibleMiner）、`BlockSealed` topic0 钉死值、`sealedHeaderOf` 15 字段解码、`currentWindow` 14 字段全字段解码；只挖矿模式（`prove_enabled=false` 时 `mine` 不启动证明器，证明换机器可用）、`init` 首次 setup、`status`（窗口、HAT 余额、链上 `isProven` 对照）、低优先级模式；HAT 余额的目标地址钉死为 HAT（NFT）合约、不是 HAHA 代币。测试不发真实交易、不连主网。

## 对齐清单（按 #198 + #204 核对，2026-12-07，main `e849bd7`）

以下已按合入 main 的拆分合约（#198，aca0d89）与链上 Runner（#204，`e849bd7`）核对过，测试里钉死了选择器与事件 topic0：

1. ✅ `seal(uint256)` / `prove(uint256,bytes,bytes)` 的函数签名与行为：选择器 `86fe212d` / `3623cd36`，与合约一致；`prove` 的 `bytes` 参数用 head/tail 编码。
2. ✅ `currentWindow()` 的 14 字段返回：顺序 height、prevBlockHash、seed、start、end、shareTarget、shareCount、bestMiner、bestAiId、bestHash、bestEff、extended、extensions、awaitingSeal，与合约一致；11 字段旧回复仍容忍（只为本地/测试部署留的后路，真实部署只会返回 14 字段）。
3. ✅ `sealedHeaderOf` 的字段顺序：15 个字段按 `HahaTypes.SealedHeader` 结构解（miner 是第 5 个字），`check` 与 `sealed_miner` 共用同一份解码。
4. ✅ `BlockSealed` / `GameProven` / `WindowExtended` 事件：`BlockSealed` 的 topic0 已钉死，indexed 只有 height / blockHash / miner，data 顺序 prevBlockHash、seed、drawEntropy、aiId、winningShareHash、work、shareCount、windowStart、windowEnd、shareTarget、extensions；`WindowExtended` 多了 `extensions` 字段；`GameProven` 带 tags / firstTags，不再带 score/tags 的是 `BlockSealed`。矿工只解析 `BlockSealed`（从回执里取赢家），`GameProven` / `WindowExtended` 没有解析的地方，不用改。
5. ⏳ 部署地址与 `PROGRAM_VKEY` / `MODEL_HASH`：待部署后确认。`haha-prove` 必须用部署时的真实 `--chain` 地址跑，否则 `prove` 的 `pv.chain` 对不上会 revert。vkey 尚未冻结：B 记录的 guest 值（vkey `0x00ac48dc…0826`，ELF sha256 `5ab60156…1ad4`）在 docker 可复现构建里对不上（docker 值：ELF `81c2a83d…b37ed0`，vkey `0x0092f0f3…350c4c`），冻结方向等 L 定（见 `hahachain/docs/repro-build-20261206.md`，PR #197）。
6. ⏳ gas 实测：三个写函数的真实 gas 待部署后实测（目前先 `eth_estimateGas`，失败回退 25 万 / 50 万 / 100 万）。
7. ✅ #204 链上 Runner（`e849bd7`，2026-12-07 复核）：`HahaChainRunner` 是真实的——`start(height)` / `step(height)`（每笔交易一步）/ `result(height)`，`HahaChain.prove` 空 proof 时读 `RUNNER.result(height)`，`RUNNER` 为 0 时回滚 `RunnerDisabled`。矿工仍只提交 groth16 证明，`run_prove` 拒绝空 proof，不发 `start`/`step` 交易（见 `prover.py`）；这是有意的取舍，不是 Runner 不存在。
8. ✅ HAT 余额目标地址（2026-12-07 复核）：`status` 的 `balance_of` 用 `eth_call` 打 `chain_address`，即 HahaChain ERC-721（`ERC721("HAT", "HAT")`），不是 HahaChainVault 部署的 HAHA ERC-20 代币。两者 `balanceOf(address)` 选择器同为 `0x70a08231`，只有目标地址能区分；矿工配置里根本没有 HAHA 代币地址。测试 `test_balance_of_targets_hat_not_haha_token` 用两个不同地址钉死了这一点。
