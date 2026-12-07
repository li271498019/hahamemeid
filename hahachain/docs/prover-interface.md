# prover 接口说明（B → D）

状态：2026-12-05，v1.2（出块与证明拆开；guest 待审计后冻结）。对应规格 `HAHA_CHAIN_SPEC.md` v1.2 §3、§4.1、§5、§9.2。v1.2 相对 v1.1 的变化：`PublicValues` 删掉 `prevGameHash`；guest 私有输入里的 `prevGameHash` 换成 `seed`；种子链不再依赖 `gameHash`；`finalize` 改名 `prove`；programVkey 已更换；所有样本和向量重新生成，旧的在 `fixtures/old-vkey-002bda89/`（v1.1，勿用）。
代码在 `hahachain/prover/`，样本在 `hahachain/prover/fixtures/`，实测记录在 `hahachain/prover/M1_NOTES.md`。

## 1. PublicValues 的 Solidity 定义

字段顺序和规格 §5.2 一致，`ExtraStats` 的顺序和类型和 §9.2.2 一致，一个字段都不能调：

```solidity
struct ExtraStats {
    uint32 longestDry;
    uint16 longestStraight;
    uint32 turns;
    uint32 firstFoodStep;     // 没吃到食物时为 0xFFFFFFFF
    uint16 foodsIn100;
}

struct PublicValues {
    uint32  version;          // = 1
    uint256 chainId;
    address chain;
    uint64  height;
    bytes32 seed;             // 必须等于封块记录里的 seed_k（合约检查）
    bytes32 modelHash;
    uint32  maxSteps;         // 12600
    uint16  score;
    uint16  length;           // == 3 + score
    uint32  steps;
    uint8   outcome;          // 1 墙 2 障碍 3 自身 4 通关
    uint8   fatal;            // 0 上 1 右 2 下 3 左；通关为 255
    uint16  finalFood;        // 食物格子编号 = y*32 + x；棋盘上没有食物时为 0xFFFF
    bytes   finalBodyPacked;  // 2*length 字节，蛇头在前，每段一对 (x, y) 字节，x、y ∈ 0..31
    bytes   actionsPacked;    // ceil(n/4) 字节，n = steps + (outcome != 4 ? 1 : 0)
    bytes32 stateRoot;
    bytes32 actionsHash;
    bytes32 gameHash;
    ExtraStats stats;
}
```

编码约定：

- guest 提交的是 `abi.encode(PublicValues)`（对整个 struct 编码）。因为 struct 里有 `bytes`，它是动态类型，**最前面有一个 `0x20` 的偏移字**。Solidity 里必须写 `abi.decode(publicValues, (PublicValues))`，不要手工按位置切。
- `actionsPacked`：每步 2 位，记**世界方向**（0 上 1 右 2 下 3 左），第 0 步在第 0 字节的最高 2 位。致命的那一步也记进去。
- `finalBodyPacked`：`(x, y)`，`x = cell & 31`，`y = cell >> 5`。样本里蛇头是 `(5, 24)`，对应 `0x05 0x18`。
- `stateRoot` 用 `rules.py` 的 `result_hash`：`keccak(seed ‖ score u32 ‖ length u32 ‖ steps u32 ‖ steps/4 u32 ‖ outcome u8 ‖ fatal u8 ‖ board[1024])`，u32 都是大端，`board` 的取值是 0 空、2 障碍、3 食物、4 身、5 头。
- v1.2：`seed` 由合约按种子链 `seed_1 = keccak256("haha.meme")`、`seed_k = keccak256(abi.encode(DOMAIN_SEED, seed_{k-1}, k))` 给出；guest 不推种子，只把私有输入的 `seed` 原样写进 `publicValues`，`prove(k)` 检查 `pv.seed == sealedHeader[k].seed`。`HahaDecode.decodePublicValues` 的静态头比 v1.1 少一个字（`prevGameHash`），解码偏移全部前移。
- `gameHash` 按规格 §4.1 的 `abi.encode` 公式（含 `DOMAIN_GAME`、`chainid`、合约地址、`modelHash`、`PROGRAM_VKEY` 等），合约要自己算一遍再和 `pv.gameHash` 比。

## 2. SP1 验证合约

- BSC 主网 `0xb69f2584CBcFf99a58C4e7002E8b89Af54a6f4e2`，`VERSION()` 返回 `v6.1.0`。
- `verifyProof(bytes32 programVKey, bytes publicValues, bytes proofBytes)` **没有返回值**，验证失败就 revert。所以合约里直接调用，不要去读返回值；调用没有 revert 就是通过。
- 实测（只读 `eth_call`，BSC 主网）：
  - 用有效证明调用：返回 `0x`，没有 revert；`eth_estimateGas` = **264,469**（v1.2 样本 h81；v1.1 样本是 260,209）。
  - 把 `publicValues` 的最后一个字节翻转 1 个比特：revert，错误数据 `0x7fcdd1f4`。
  - 证据文件：`prover/measurements/hm20_onchain_verify_h81.json`（v1.2），旧的 `onchain_verify_h3.json` 是 v1.1。
- 证明字节的前 4 个字节是验证合约的 `VERIFIER_HASH` 前缀（`0x4388a21c`），这是 SP1 的格式，不是我们加的。

## 3. programVkey 怎么处理

- `programVkey`（bytes32）由 SP1 对 guest 程序做 setup 得到，命令：`haha-prove vkey`。v1.2 源码得到 `0x00ac48dc18c9575ba3d959031f1ea6bf4097b0c1ed2de6b92fb41594c5d40826`，guest ELF 的 sha256 是 `5ab60156a9ca729bb5294685607a61365d2d2cd7d5e0cb21ecd44e2490f51ad4`（本机 `cargo build` 产物；最终冻结前要用 `sp1 build --docker` 做可复现构建并重新核对）。v1.1 的 vkey `0x002bda89…d432`、更早的 `0x008dc8e8…24d2` 都作废。
- guest 程序没法知道自己的 vkey，所以 vkey 是 guest 的**私有输入**，只用来参与 `gameHash` 的计算。v1.2 起 guest 的私有输入是 `chainId | chain | height | seed | programVkey`（共 124 字节，与 v1.1 同长，第 4 项由 `prevGameHash` 换成 `seed`）。合约里的 `PROGRAM_VKEY` 是 immutable，合约既把它传给 `verifyProof`，又用它重新算 `gameHash`。vkey 传错了，要么 `gameHash` 对不上，要么证明验不过。
- guest 代码、`lib/` 里被 guest 用到的部分、权重文件任何一处改动，vkey 都会变，等于开一条新链。标签模块 `lib/src/tags.rs` 用 `#[cfg(not(target_os = "zkvm"))]` 隔开了，不会进 guest，改它不影响 vkey（已验证：加上 tags.rs 之后 vkey 保持不变）。
- 依赖版本很关键：`Cargo.lock` 把所有 `sp1-*`、`slop-*` 包锁在 6.1.0，和 BSC 上的验证合约对应。不要随便 `cargo update`，否则会解析到 6.10.x，证明在 6.1.0 的合约上验不过。

## 4. 样本证明（`prover/fixtures/`）

| 文件 | 内容 |
|---|---|
| `h81_groth16.json` | 一份 Groth16 证明（v1.2 种子链第 81 块，平均大小的一局）：`vkey`、`publicValues`、`proof`，以及周期数和耗时 |
| `h81.vkey`、`h81.publicValues.hex`、`h81.proof.hex` | 同一份数据拆成三个十六进制文件，方便 `vm.readFile` |
| `h81.decoded.json` | `publicValues` 解码后的字段 |
| `tag-vectors.json` | 标签测试向量（权重表按 20,000 局冻结，见第 6 节） |
| `game-vectors/seed-chain-1-100.json` | 种子链前 100 个种子（见 `docs/equivalence-vectors.md`） |

重要：这份样本绑定的是**占位值**，`chainId = 56`，`chain = 0x000000000000000000000000000000000000c0de`。它不是真实 HahaChain 的区块（真实地址要等 D 部署后才有）。游戏是种子链第 81 块（`seed = 0x701dc078…8523`，等于 `seed-chain-1-100.json` 的第 81 项）：1066 步，score 45，碰自身（outcome 3），`length` 48，42,736,886 个周期，接近平均大小。因为种子只依赖高度，不需要前一块的任何结果。

### 在 Foundry 里怎么用

**做法 A（推荐，测验证路径）：fork BSC 主网，直接调验证合约。** 不检查 `chainId`、`chain`，只验证“这份证明确实对应这个 vkey 和这份 publicValues”：

```solidity
interface ISP1Verifier { function verifyProof(bytes32 vkey, bytes calldata pv, bytes calldata proof) external view; }

function test_sampleProofVerifies() public {
    vm.createSelectFork(vm.envString("BSC_RPC_URL")); // 不要把 RPC key 写进仓库
    ISP1Verifier v = ISP1Verifier(0xb69f2584CBcFf99a58C4e7002E8b89Af54a6f4e2);
    bytes32 vkey = vm.parseBytes32(vm.readLine("prover/fixtures/h81.vkey"));      // 或 vm.parseJsonBytes32
    bytes memory pv = vm.parseBytes(vm.readLine("prover/fixtures/h81.publicValues.hex"));
    bytes memory proof = vm.parseBytes(vm.readLine("prover/fixtures/h81.proof.hex"));
    v.verifyProof(vkey, pv, proof);                       // 不 revert 就是通过
    pv[pv.length - 1] ^= 0x01;
    vm.expectRevert();
    v.verifyProof(vkey, pv, proof);                       // 篡改后必须 revert
}
```

**做法 B（测 `prove` 的完整解码和校验）：** 要用这份样本走 `HahaChain.prove(81, pv, proof)`，必须让合约看到同样的占位绑定：
- 用 `vm.chainId(56)`，并在地址 `0x…c0de` 上用 `deployCodeTo` 或 `vm.etch` 部署被测合约；
- 链状态要设成“高度 81 已封块，且 `sealedHeader[81].seed == 0x701dc078…8523`”（种子链第 81 项；v1.2 不再需要前一块的 `gameHash`）；
- `PROGRAM_VKEY` 设成 `h81.vkey`，`MODEL_HASH` 设成 `0xd7751bf5…6550`。
这样很绕，建议只用 `abi.decode(pv, (PublicValues))` 加各项检查的纯函数测试来覆盖解码和校验顺序，证明验证部分用做法 A。真实的端到端 fixture 等 HahaChain 部署地址确定后，由 B 重新生成（部署前最后一步，要用最终冻结的 guest 和真实地址、chainId）。

## 5. 原型 CLI（B 的工具）

```
haha-prove vkey
haha-prove chain --to N [--chain 0x… --chain-id 56]      # 原生玩种子链前 N 块（v1.2：各块互相独立）
haha-prove execute --from A --to B                          # SP1 execute，不出证明，输出周期数
haha-prove prove --height H --mode core|groth16 [--out p.json]
```
生成证明很吃内存（见 `M1_NOTES.md`、`HM20_NOTES.md`）：这台 15 GB 的机器靠 48 GB swap 才能跑完一份平均大小局的 Groth16：h81（42.7M 周期）实测 prove 2,127 秒、含启动的墙钟 2,355 秒，峰值 RSS 14.9 GB、swap 25.7 GB（v1.1 的平均局曾测到 1,467 秒，这次慢是因为机器同时在换页，数字随机器负载浮动）。D 的测试不需要自己生成证明，直接用样本。

## 6. 标签测试向量

- 文件：`prover/fixtures/tag-vectors.json`。1000 个真实对局（`game-<i>`，test-v2 种子 i）加 600 个人工构造的边界用例（`syn-<i>`）。
- 每个向量有 `input`（全部输入）、`expected`（256 位大端位图的十六进制，第 i 位 = 第 i 号标签）、`traitPoints`、`traitTier`、`scoreTier`。顶层的 `tags` 数组是 120 个标签名，下标就是位号。
- `input` 字段：`height, score, steps, outcome, fatal, finalFood, seed, body, actionsHead, stats{…}, blockHash, gameHash, winningShareHash, target, shareCount, late, handle, prevAiId, totalWinsBefore, recordScoreBefore, recordStepsBefore`。
  - `body` 就是 `finalBodyPacked`；`actionsHead` 是 `actionsPacked` 的前 2 个字节（标签只用前 8 步）；`target` 是该窗口生效的准入门槛（顺延放宽之后的值）；`handle` 是 `.ai` 名字去掉 `.ai` 后缀的小写 ASCII，`aiId = keccak256(handle)`。
- 三份独立实现：
  - Rust：`prover/lib/src/tags.rs`；
  - JS：`prover/equiv/tags.mjs`（自带 keccak，不依赖 Rust）；
  - Python：`prover/equiv/check_tags.py`，对 `tools/tagdefs.py` 的谓词做逐位比对。
- 交叉验证结果：Rust 对 JS，1600 个位图 0 处不一致；`tagdefs.py` 对 Rust，73 个有谓词的标签 × 1000 局 = 73,000 次比较，0 处不一致；120 个标签在向量里都至少出现 1 次；高度类标签在 1–100000 上的频率和规格 §9.2.4 的表一致。
- v1.2：`blockHash`/`gameHash` 的含义变了（`blockHash` 在 `seal` 时算、含 `seed`；`gameHash` 在 `prove` 时算），`input.blockHash`、`input.gameHash` 只是任意 32 字节的向量输入，位图不受影响（`expected` 位图与 v1.1 逐位相同，只有 `traitPoints`、`traitTier` 因权重冻结而变化，1600 个向量中 319 个）。
- 合约和向量的对齐方法：把 `input` 组装成 `HahaTags.compute` 的输入，输出和 `expected` 逐位比较；`traitPoints` 用 §9.2.6 的权重表求和，`traitTier` 用阈值 `[8, 15, 24, 34, 50]`。

### 7. 规格没写死、我按下面这样定的（请 D 确认）

1. `P_LUCK_n`：`(target >> (n-1)) >= max(winningShareHash, 1)`，等价于 `bitlen(floor(target / h)) >= n`，不需要 256 位除法，也不会溢出。
2. `P_LZ_n`：`winningShareHash` 的前导零**比特**数 ≥ n。
3. 记录类：`recordScoreBefore`、`recordStepsBefore` 在第 1 块之前都是 0。`S_RECORD` 是 `score > recordScoreBefore`；`S_RECORD_TIE` 要求 `height > 1` 且 `score == recordScoreBefore`；`T_RECORD_STEPS` 是 `steps > recordStepsBefore`。
4. `P_DEBUT`：`totalWinsBefore == 0`；`P_BACK_TO_BACK`：`height > 1` 且上一块赢家的 `aiId` 等于本块赢家。
5. 名字类：`P_SHORT_NAME` 是 1 ≤ 长度 ≤ 3；`P_NUMERIC_NAME` 是长度 ≥ 1 且全为数字；`P_PALINDROME_NAME` 是长度 ≥ 2 且是回文。
6. `M_*` 只看前 `min(8, n)` 步，n = steps + (outcome != 4 ? 1 : 0)，致命的那一步也算。
7. `H_SEQ_ASC`：至少 3 位，每位比前一位大 1；`H_SEQ_DESC`：至少 3 位，每位比前一位小 1（可以以 0 结尾，如 210）。`H_FIBONACCI` 含 1，`H_SQUARE`、`H_CUBE`、`H_POW2` 都含 1。
8. `R_STEPS_SUFFIX`：`steps % 10^(height 的位数) == height`。
9. `X_FEW_TURNS`、`X_MANY_TURNS` 用整数运算：`turns*10 <= 3*steps`、`turns*2 >= steps`，不用浮点。
10. `V_BLOCK_TAIL_8888`：blockHash 的最后两个字节等于 `0x8888`。
11. 用 seed 就能得到的世界类标签（`W_*`）：障碍数 = `50 + keccak(seed‖"nobs") % 51`，初始朝向 = `keccak(seed‖"dir") % 4`，第一颗食物 = 依次取 `keccak(seed‖"food"‖k)` 的前两个字节模 32，取第一个不在初始蛇身 3 格上的格子（障碍是在食物之后才放的，所以不影响）。
12. 标签权重表来自 `web/js/hahachain-tags.js`，v1.2 按 20,000 局冻结（L t210u，规格 §9.2、Q30）：`S_70_89` 3、`S_REPDIGIT` 4、`T_STILLBORN`/`D_PERFECT`/`D_FOOD_ADJ`/`G_FOUR_WALLS` 一律 13、`W_FEW_OBS` 改入 SC（75 个 SI + 45 个 SC）。`traitPoints` 因此与 v1.1 的向量不同，D 的 `HahaTags` 常量和 C 的 `tags.py` 要同步；链上数据类标签的权重仍是临时值。
