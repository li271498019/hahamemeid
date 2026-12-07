// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {Test} from "forge-std/Test.sol";
import {stdJson} from "forge-std/StdJson.sol";
import {HahaDecode} from "../src/HahaDecode.sol";
import {HahaConstants as C} from "../src/HahaConstants.sol";

/// @notice §13.6 四端等价性测试（B 提供的 game-vectors 语料，本地可跑、不依赖 RPC）。
///         覆盖文档 `hahachain/docs/equivalence-vectors.md` 要求的：
///         1) 任意一局 publicValues 的 abi.decode + gameHash 独立重算（test-v2 显式种子语料）；
///         2) 创世种子链第 1–32 块：seed_k = keccak(DOMAIN_SEED, seed_{k-1}, k) + gameHash 重算；
///         3) length == 3 + score、actionsHash == keccak(actionsPacked) 等结构不变量。
///
///         占位绑定（所有向量共用，来自 meta.json / 文档 §1）：
///           chainId = 56, chain = 0x…c0de, programVkey = 0x008dc8e8…
///         gameHash 公式（§4.1）不含 finalFood / finalBodyPacked / stats。
///         fork 上的 infer 对账在 HahaChainEquivalenceForkTest（需要 BSC_RPC_URL）。
contract HahaChainEquivalenceTest is Test {
    using stdJson for string;

    // ---- 占位绑定（equivalence-vectors.md §2 / meta.json）----
    uint256 internal constant PLACEHOLDER_CHAIN_ID = 56;
    address internal constant PLACEHOLDER_CHAIN = 0x000000000000000000000000000000000000c0DE;
    // v1.2 fixture vkey (not a frozen deployment value; the ELF still embeds CARGO_HOME).
    bytes32 internal constant PROGRAM_VKEY =
        0x00ac48dc18c9575ba3d959031f1ea6bf4097b0c1ed2de6b92fb41594c5d40826;

    string internal constant TESTV2_A = "../prover/fixtures/game-vectors/testv2-000-499.json";
    string internal constant TESTV2_B = "../prover/fixtures/game-vectors/testv2-500-999.json";
    string internal constant CHAIN_1_32 = "../prover/fixtures/game-vectors/chain-1-32.json";

    /// @dev 用向量里给出的字段独立重算 gameHash（§4.1）。seed 直接用向量值（不按高度推）。
    function _recomputeGameHash(
        uint256 chainId,
        address chain,
        uint256 height,
        bytes32 seed,
        bytes32 modelHash,
        bytes32 stateRoot,
        bytes32 actionsHash,
        uint16 score,
        uint16 length,
        uint32 steps,
        uint8 outcome,
        uint8 fatal
    ) internal pure returns (bytes32) {
        return keccak256(
            abi.encode(
                C.DOMAIN_GAME,
                chainId,
                chain,
                height,
                seed,
                modelHash,
                PROGRAM_VKEY,
                stateRoot,
                actionsHash,
                score,
                length,
                steps,
                outcome,
                fatal
            )
        );
    }

    /// @dev 对单局做完整校验：解码 publicValues、重算 gameHash、结构不变量。
    function _checkGame(string memory json, string memory path) internal view {
        uint256 height = json.readUint(string.concat(path, ".height"));
        bytes32 seed = json.readBytes32(string.concat(path, ".seed"));
        bytes32 stateRoot = json.readBytes32(string.concat(path, ".stateRoot"));
        bytes32 actionsHash = json.readBytes32(string.concat(path, ".actionsHash"));
        uint256 score = json.readUint(string.concat(path, ".score"));
        uint256 length = json.readUint(string.concat(path, ".length"));
        uint256 steps = json.readUint(string.concat(path, ".steps"));
        uint256 outcome = json.readUint(string.concat(path, ".outcome"));
        uint256 fatal = json.readUint(string.concat(path, ".fatal"));
        bytes32 wantGameHash = json.readBytes32(string.concat(path, ".gameHash"));

        // abi.decode 整份 publicValues（含 ExtraStats），验证与逐字段一致。
        bytes memory pv = json.readBytes(string.concat(path, ".publicValues"));
        (HahaDecode.PublicValues memory decoded,) = HahaDecode.decodePublicValues(pv);

        assertEq(decoded.height, height, "decoded.height");
        assertEq(decoded.seed, seed, "decoded.seed");
        assertEq(decoded.score, uint16(score), "decoded.score");
        assertEq(decoded.steps, uint32(steps), "decoded.steps");
        assertEq(decoded.gameHash, wantGameHash, "decoded.gameHash");

        // gameHash 独立重算（§4.1）。modelHash 用冻结常量（所有向量共用 C.MODEL_HASH）。
        bytes32 computed = _recomputeGameHash(
            PLACEHOLDER_CHAIN_ID,
            PLACEHOLDER_CHAIN,
            height,
            seed,
            C.MODEL_HASH,
            stateRoot,
            actionsHash,
            uint16(score),
            uint16(length),
            uint32(steps),
            uint8(outcome),
            uint8(fatal)
        );
        assertEq(computed, wantGameHash, "gameHash recomputed");

        // 结构不变量。
        assertEq(length, 3 + score, "length == 3 + score");
        assertEq(keccak256(decoded.actionsPacked), actionsHash, "actionsHash == keccak(actionsPacked)");
        assertEq(decoded.actionsPacked.length, (decoded.steps + (decoded.outcome != C.OUTCOME_CLEARED ? 1 : 0) + 3) / 4, "actions length");
        assertEq(decoded.finalBodyPacked.length, 2 * length, "body length == 2 * length");
    }

    /// @notice test-v2 显式种子语料抽样：第 0 局 + 快进不一致种子 84/230/402（§3.1 的 10 个）。
    function test_testv2_sample0() public {
        string memory j = vm.readFile(TESTV2_A);
        _checkGame(j, ".games[0]");
    }

    function test_testv2_seed84_fastforwardDisagree() public {
        string memory j = vm.readFile(TESTV2_A);
        _assertGameIndex(j, ".games[84]", 84);
        _checkGame(j, ".games[84]");
    }

    function test_testv2_seed230_fastforwardDisagree() public {
        string memory j = vm.readFile(TESTV2_A);
        _assertGameIndex(j, ".games[230]", 230);
        _checkGame(j, ".games[230]");
    }

    function test_testv2_seed402_fastforwardDisagree() public {
        string memory j = vm.readFile(TESTV2_A);
        _assertGameIndex(j, ".games[402]", 402);
        _checkGame(j, ".games[402]");
    }

    function test_testv2_seed999() public {
        string memory j = vm.readFile(TESTV2_B);
        _assertGameIndex(j, ".games[499]", 999); // index 499 in file B == seed 999
        _checkGame(j, ".games[499]");
    }

    /// @dev 断言按下标取到的局，其 id/seed 确为预期，防止语料顺序变动时静默测错局。
    ///      seed 必须等于 keccak256(abi.encodePacked("haha-greedy-dog-test-v2", uint256(seedIndex)))
    ///      （equivalence-vectors.md §2 seedMode=explicit），不能只查非 0。
    function _assertGameIndex(string memory j, string memory path, uint256 seedIndex) internal view {
        string memory gotId = j.readString(string.concat(path, ".id"));
        assertEq(gotId, string.concat("testv2-", vm.toString(seedIndex)), "game id mismatch at index");
        bytes32 seed = j.readBytes32(string.concat(path, ".seed"));
        bytes32 wantSeed = keccak256(abi.encodePacked("haha-greedy-dog-test-v2", seedIndex));
        assertEq(seed, wantSeed, "seed == keccak(haha-greedy-dog-test-v2 ++ seedIndex)");
    }

    /// @notice 创世链第 1–32 块：种子链 A′（seedMode=chained），与 gameHash 无关。
    function test_seedChain_heights_1_to_32() public {
        string memory j = vm.readFile(CHAIN_1_32);
        uint256 n = j.readUint(".count");
        assertEq(n, 32, "32 blocks");

        bytes32 prevSeed = C.GENESIS_SEED;
        for (uint256 i = 0; i < n; ++i) {
            string memory p = string.concat(".games[", vm.toString(i), "]");
            uint256 height = j.readUint(string.concat(p, ".height"));
            assertEq(height, i + 1, "height sequential");

            bytes32 seed = j.readBytes32(string.concat(p, ".seed"));
            if (i == 0) {
                assertEq(seed, C.GENESIS_SEED, "seed_1 == GENESIS_SEED");
            } else {
                bytes32 want = keccak256(abi.encode(C.DOMAIN_SEED, prevSeed, height));
                assertEq(seed, want, "seed_k = keccak(DOMAIN_SEED, seed_{k-1}, k)");
            }
            prevSeed = seed;

            _checkGame(j, p);
        }
    }

    /// @notice 种子链前 100 个值与 Rust/Python fixture 逐一相等。
    function test_seedChain_heights_1_to_100() public {
        string memory j = vm.readFile("../prover/fixtures/game-vectors/seed-chain-1-100.json");
        assertEq(j.readUint(".count"), 100, "100 seeds");
        bytes32 seed = C.GENESIS_SEED;
        for (uint256 k = 1; k <= 100; ++k) {
            if (k >= 2) seed = keccak256(abi.encode(C.DOMAIN_SEED, seed, k));
            string memory p = string.concat(".seeds[", vm.toString(k - 1), "]");
            assertEq(j.readUint(string.concat(p, ".height")), k, "height");
            assertEq(j.readBytes32(string.concat(p, ".seed")), seed, "seed matches fixture");
        }
    }

    /// @notice 种子链第 3 块。v1.2 的种子不再经过 gameHash，所以这不是旧的 h3（143 步 / score 7）。
    ///         当前 oracle：steps 1332、score 58、outcome 自身、seed 等于 seed-chain 第 3 项。
    function test_chainBlock3_matchesH3Fixture() public {
        string memory j = vm.readFile(CHAIN_1_32);
        string memory p = ".games[2]"; // height 3
        assertEq(j.readUint(string.concat(p, ".steps")), 1332, "steps == 1332");
        assertEq(j.readUint(string.concat(p, ".score")), 58, "score == 58");
        assertEq(j.readUint(string.concat(p, ".outcome")), uint256(C.OUTCOME_SELF), "outcome == self");
        bytes32 seed = bytes32(0x5aed3f79efb32973ec170cf7e9477d53b625553f8fe70dc0beb344e6036a6259);
        assertEq(j.readBytes32(string.concat(p, ".seed")), seed, "block3 seed");
        string memory seeds = vm.readFile("../prover/fixtures/game-vectors/seed-chain-1-100.json");
        assertEq(seeds.readBytes32(".seeds[2].seed"), seed, "matches seed-chain height 3");
        _checkGame(j, p);
    }
}
