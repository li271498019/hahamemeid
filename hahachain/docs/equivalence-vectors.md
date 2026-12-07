# §13.6 四端等价性测试向量（B → D）

状态：2026-12-05（v1.2 重新生成）。对应规格 `HAHA_CHAIN_SPEC.md` v1.2 §3.1、§4.1、§5.2、§13.6。v1.2 的变化：种子链不再依赖 `gameHash`（`seed_k = keccak256(abi.encode(DOMAIN_SEED, seed_{k-1}, k))`），`PublicValues` 没有 `prevGameHash`，programVkey 已更换，所有向量按新 vkey 重新生成。旧向量留在 `fixtures/old-vkey-002bda89/`（v1.1，勿用）。
文件在 `hahachain/prover/fixtures/game-vectors/`。重新生成（在 `prover/` 下）：

```
cargo build --release -p hahachain-tools
./target/release/vectors games --out-dir fixtures/game-vectors
# 等价：
./target/release/game-vectors --out-dir fixtures/game-vectors
```

可选参数：`--chain-id 56`、`--chain 0x000000000000000000000000000000000000c0de`、`--vkey 0x00ac48dc…0826`、`--chain-to 32`、`--every 20`。
这些向量全部由 guest 同一份代码（`hahachain-core`）在宿主机上原生跑出，**没有做 SP1 证明**。`publicValues` 是 `abi.encode(PublicValues)`，和 guest 提交的字节一致。

## 1. 文件

| 文件 | 内容 | 大约大小 |
|---|---|---|
| `meta.json` | 占位绑定、文件清单、创世种子、test-v2 标签、10 个快进不一致的种子号 | 2 KB |
| `testv2-000-499.json` | test-v2 种子 0–499，每局一条 | 1.98 MB |
| `testv2-500-999.json` | test-v2 种子 500–999 | 1.99 MB |
| `chain-1-32.json` | 种子链第 1–32 块（`seed_1 = keccak256("haha.meme")`，`seed_k` 见下）各自玩出的一局 | 115 KB |
| `seed-chain-1-100.json` | 种子链前 100 个种子（只有 `height`、`seed`；给 `seedOf` 测试用），含 `genesisSeed`、`domainSeed` | 12 KB |
| `steps.json` | 20 局里每隔 20 步（含第 0 步和最后一步）的逐步检查点 | 1.82 MB |

合计约 5.7 MB，低于 15 MB。JSON 可被 Foundry `vm.parseJson` / `stdJson` 直接读。

## 2. 占位绑定（所有文件共用）

```
chainId        = 56
chain          = 0x000000000000000000000000000000000000c0de
programVkey    = 0x00ac48dc18c9575ba3d959031f1ea6bf4097b0c1ed2de6b92fb41594c5d40826
```

这和已交付的 Groth16 样本 `fixtures/h81_groth16.json` 用的是同一组占位值和同一个 programVkey。它们**不是**已部署的 HahaChain 地址。合约里重算 `gameHash` 时必须用同一个 `PROGRAM_VKEY`。

两条语料的种子规则不同，看每条的 `seedMode`：

1. **`seedMode = "explicit"`（test-v2 1000 局）**  
   `height = 1`，但 **seed 不是** `seed_of(1) = GENESIS_SEED`。  
   seed = `keccak256(abi.encodePacked("haha-greedy-dog-test-v2", uint256(seedIndex)))`（标签是原始字节，没有长度前缀；`uint256` 是 32 字节大端）。  
   在 Solidity 里重算 `gameHash` 时，直接用向量里给出的 `seed`，**不要**再按高度推种子。这一组是为了和 Python `literal1000.json`、已有的 1000 局逐步执行口径对齐，包括 §3.1 那 10 个快进不一致的种子：84、230、402、498、604、638、682、713、899、925。

2. **`seedMode = "chained"`（创世链第 1–32 块）**  
   完全按规格 §4.1：  
   `seed_1 = keccak256(bytes("haha.meme")) = 0x98bd5f74…0295`  
   `seed_k = keccak256(abi.encode(DOMAIN_SEED, seed_{k-1}, k))`（`k ≥ 2`；`DOMAIN_SEED = keccak256("HAHA_CHAIN_SEED_V1")`；`abi.encode(bytes32, bytes32, uint256)` 共 96 字节）  
   种子只依赖创世种子和高度，**与任何一局的结果无关**，所以每个高度的局互相独立。`seed-chain-1-100.json` 给出前 100 个种子，已用 Rust、Python（`equiv/seed_chain_ref.py`）、JS（`equiv/seed_chain.mjs`）三份独立实现交叉核对，0 处不一致。  
   这一组用来测 `seedOf` 和 `gameHash` 公式。第 81 块与 `fixtures/h81.decoded.json` / `h81_groth16.json` 的字段一致（1066 步，score 45，outcome 3），在 `chain-1-32.json` 之外，所以由 `seed-chain-1-100.json` 取种子。

`gameHash` 公式（§4.1）对两种语料都适用：用向量里的 `chainId`、`chain`、`height`、`seed`、`modelHash`、`programVkey`、`stateRoot`、`actionsHash`、`score`、`length`、`steps`、`outcome`、`fatal` 做 `abi.encode`，再 `keccak256`。`ExtraStats` **不进入** `gameHash`。

其它编码约定与 `docs/prover-interface.md` 相同：`finalFood = y*32+x`（没有食物时为 `0xFFFF`）；`finalBodyPacked` 是蛇头在前的 `(x, y)` 字节对；`actionsPacked` 每步 2 位，记世界方向，致命的那一步也记进去；`stateRoot` 是 `rules.py` 的 `result_hash`。

## 3. 每局字段（testv2 / chain）

每条 `games[i]`：

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string | `testv2-<i>` 或 `chain-<height>` |
| `corpus` | string | `testv2` / `genesis-chain` |
| `seedMode` | string | `explicit` / `chained` |
| `seedIndex` | uint 或 null | 仅 test-v2 |
| `height`, `seed` | | 见上一节（v1.2 没有 `prevGameHash`） |
| `score`, `length`, `steps`, `outcome`, `fatal`, `finalFood` | 整数 | `length == 3 + score` |
| `stateRoot`, `actionsHash`, `gameHash` | bytes32 十六进制 | 带 `0x` |
| `stats.longestDry` 等 | 整数 | ExtraStats；没吃到食物时 `firstFoodStep = 4294967295`（`0xFFFFFFFF`） |
| `finalBodyPacked`, `actionsPacked` | bytes 十六进制 | |
| `publicValues` | bytes 十六进制 | 整份 `abi.encode(PublicValues)`，可直接 `abi.decode` |

顶层还有 `version`、`spec`、`placeholder`、`count`。

## 4. 逐步检查点（`steps.json`）

20 局：test-v2 的 0、3、6、9、15、42、50、84、99、230、402、498、604、638、682、713、899、925（含全部 10 个快进不一致的种子），加上创世链第 1 块和第 3 块。

每隔 `every=20` 步记一次，**一定包含第 0 步和最后一次决策**（死亡时 hook 的 step 等于终局 `steps`，因为 `apply` 在死亡时不增加步数；通关时最后一次决策的 step 是 12599，随后 `apply` 把步数加到 12600）。

每个检查点：

| 字段 | 说明 |
|---|---|
| `step` | 这一步决策时已经完成的存活步数（开局为 0） |
| `obs` | 153 个有符号 int8，按补码打成 153 字节，十六进制。可直接作为 `HahaAgent.infer(bytes)` 的 payload |
| `obsHash` | `keccak256(obs)`，用来做便宜的编码对账 |
| `logits` | 4 个十进制**字符串**（有符号，和 `infer` 返回的 int256 一致），避免 JSON 数字精度问题 |
| `rel` | 相对动作，logits 的 argmax，平局取最小下标 |
| `world` | 世界方向 = `(facing + rel) & 3` |

## 5. 四端分别对什么

规格 §13.6 要求四端逐步执行语义一致（没有循环快进）：

| 端 | 是什么 | 怎么对 |
|---|---|---|
| 1. Rust 原生 | `hahachain-core`（和 guest 同一份代码） | 本向量就是这一端的输出，作为基准 |
| 2. SP1 guest | `haha-prove execute`（不出证明） | 把同一组 `GuestInput` 交给 guest，`publicValues` 必须和向量逐字节相同。v1.2 已对种子链高度 1–100 全部验证过（100/100 的 `publicValues` 与原生逐字节相同；v1.2 种子链前 100 个高度里没有通关局，最大一局 89.1M 周期） |
| 3. Python 参考 | `HahaAgent/rules.py` + `infer_int.py`，`detect_loop=False` | test-v2 1000 局的 `score` / `steps` / `outcome` 已与 `literal1000.json` 对过，0 处不一致。逐步的 obs、logits、动作用 `steps.json` 和 `prover/equiv/py_ref_1000.json` 的滚动哈希交叉检查 |
| 4. 链上 `HahaAgent.infer` / 未来的 Runner | 已部署的 `0x5EbfAAB62168C4349391ba8c3285320A906dD026`；Runner 尚在开发 | fork BSC，用检查点里的 `obs` 做 `eth_call infer(obs)`，4 个 logit 必须和向量一致。Runner 就绪后，用同一颗 seed 逐步执行，对 `obsHash`、logits、`world`，终局再对 `stateRoot` / `actionsHash` / `gameHash`。Solidity 端全量逐步跑 1000 局太贵：建议 **20 局逐步全对**（就是 `steps.json` 这 20 局），其余 980 局只对终局字段 |

网站 JS 引擎是第四端之外的补充，修完快进之后再用同一组向量回归（C 的活）。

## 6. 在 Foundry 里怎么用（stdJson）

把 `prover/fixtures/game-vectors/` 放进仓库（或 `tests/testdata/` 的符号链接）。建议写三个测试文件，不要在一个测试里把 5.9 MB 全部 `parseJson`。

```solidity
import {stdJson} from "forge-std/StdJson.sol";
import {Test} from "forge-std/Test.sol";

interface IHahaAgent {
    function infer(bytes calldata input) external view returns (int256[4] memory);
    function modelHash() external view returns (bytes32);
}

contract EquivalenceTest is Test {
    using stdJson for string;

    string constant DEFAULT_RPC = "https://bsc-dataseed.bnbchain.org";
    address constant AGENT = 0x5EbfAAB62168C4349391ba8c3285320A906dD026;

    function _rpc() internal view returns (string memory) {
        // CI 不需要密钥。若要自建节点，设环境变量 BSC_RPC_URL（不要写进仓库）。
        try vm.envString("BSC_RPC_URL") returns (string memory u) {
            if (bytes(u).length > 0) return u;
        } catch {}
        return DEFAULT_RPC;
    }

    function test_decodeAndGameHash_testv2_0() public {
        string memory j = vm.readFile("prover/fixtures/game-vectors/testv2-000-499.json");
        bytes memory pv = j.readBytes(".games[0].publicValues");
        uint256 score = j.readUint(".games[0].score");
        bytes32 want = j.readBytes32(".games[0].gameHash");
        // PublicValues 的 Solidity 结构见 docs/prover-interface.md
        // PublicValues memory decoded = abi.decode(pv, (PublicValues));
        // assertEq(decoded.score, uint16(score));
        // assertEq(recomputeGameHash(decoded, PROGRAM_VKEY), want);
        pv; score; want;
    }

    function test_seedChain_heights_1_to_100() public {
        string memory j = vm.readFile("prover/fixtures/game-vectors/seed-chain-1-100.json");
        bytes32 seed = keccak256(bytes("haha.meme"));
        bytes32 domain = keccak256("HAHA_CHAIN_SEED_V1");
        for (uint256 k = 1; k <= 100; k++) {
            if (k >= 2) seed = keccak256(abi.encode(domain, seed, k));
            string memory p = string.concat(".seeds[", vm.toString(k - 1), "]");
            assertEq(j.readUint(string.concat(p, ".height")), k);
            assertEq(j.readBytes32(string.concat(p, ".seed")), seed);
        }
        // 再对 chain-1-32.json：seed 与上面一致，gameHash 重算一致
    }

    function test_forkInfer_checkpoints() public {
        vm.createSelectFork(_rpc());
        IHahaAgent agent = IHahaAgent(AGENT);
        assertEq(agent.modelHash(), bytes32(hex"d7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550"));

        string memory j = vm.readFile("prover/fixtures/game-vectors/steps.json");
        // 先抽一局做冒烟，再循环 20 局。logits 是字符串，用 parseJsonInt。
        bytes memory obs = j.readBytes(".games[0].checkpoints[0].obs");
        int256[4] memory y = agent.infer(obs);
        int256 y0 = vm.parseJsonInt(j, ".games[0].checkpoints[0].logits[0]");
        assertEq(y[0], y0);
    }
}
```

注意：

- `logits` 是字符串，请用 `vm.parseJsonInt`，不要用 `readUint`。
- `firstFoodStep` 可能是 `4294967295`，用 `uint32` 接。
- `publicValues` 因为含有 `bytes`，ABI 最前面有一个 `0x20` 偏移字，必须 `abi.decode(pv, (PublicValues))`，不要按固定偏移去切。
- fork 测试用公共 RPC 即可，例如 `https://bsc-dataseed.bnbchain.org` 或 `https://bsc-rpc.publicnode.com`。限流时换另一个公共节点，或用环境变量 `BSC_RPC_URL`。仓库和 CI 配置里都不要放带 API key 的 URL。

## 7. 生成时已经做过的校验

- 每局：`abi.decode(publicValues)` 往返一致；用同一套公式重算的 `gameHash` 一致；`keccak256(actionsPacked) == actionsHash`；`length == 3 + score`；`modelHash` 为 `0xd7751bf5…6550`。
- test-v2 1000 局的 `(score, steps, outcome)` 与 `literal1000.json` 对比，0 处不一致。
- 种子链：Rust 与 Python、JS 各自独立重算前 100 个种子，0 处不一致；Python 用 `rules.py` + `infer_int.py` 重放创世链第 1–32 局，`seed`、`score`、`steps`、`outcome`、`stateRoot`、`actionsHash`、`gameHash` 全部一致（`equiv/seed_chain_report.json`）。
- `steps.json` 20 局都从 step 0 起，`obs` 都是 153 字节。

D 在 CI 里至少要覆盖：任意一局 `publicValues` 的解码、`gameHash` 重算、种子链前 100 个、以及 fork 上对 `steps.json` 抽样（建议包括创世链第 3 块和至少一个快进不一致的种子，例如 230）做 `infer` 对账。
