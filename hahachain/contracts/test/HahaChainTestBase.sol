// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {Test} from "forge-std/Test.sol";
import {HahaChain} from "../src/HahaChain.sol";
import {HAHA} from "../src/HAHA.sol";
import {HahaTags} from "../src/HahaTags.sol";
import {HahaChainRenderer} from "../src/HahaChainRenderer.sol";
import {HahaChainRunner} from "../src/HahaChainRunner.sol";
import {HahaChainVault} from "../src/HahaChainVault.sol";
import {HahaConstants as C} from "../src/HahaConstants.sol";
import {HahaDecode} from "../src/HahaDecode.sol";
import {HahaTypes as T} from "../src/HahaTypes.sol";
import {ISp1Verifier} from "../src/interfaces/IExternal.sol";
import {MockAiRegistry} from "./mocks/MockAiRegistry.sol";

/// @notice Shared deployment harness for HahaChain tests.
/// @dev Deploys the full stack against a mock .ai registry and a mock HahaAgent. The real
///      HahaAgent / SP1 verifier / SPACE ID registry are used only in fork tests (§13.5).
abstract contract HahaChainTestBase is Test {
    MockAiRegistry internal aiRegistry;
    HahaTags internal tags;
    HahaChainRenderer internal renderer;
    HahaChainRunner internal runner;
    HahaChain internal chain;
    HahaChainVault internal vault;
    MockSp1Verifier internal verifier;
    MockHahaAgent internal mockAgent;

    // Default constructor parameters (section 6.1 / 16.2).
    // NOTE: INITIAL_TARGET is deliberately a *test-friendly* value (1<<248) so that a
    //       winning PoW nonce is found in a handful of attempts (prob ~1/256) AND
    //       `target * TARGET_SHARES` does not overflow (must stay < 2^256). The production
    //       frozen value (1<<232) is asserted separately against HahaConstants.INITIAL_TARGET.
    uint256 internal WINDOW_BLOCKS = 1333;
    uint256 internal TARGET_SHARES = 64;
    uint256 internal MAX_SHARE_SUBMISSIONS = 256;
    uint256 internal INITIAL_TARGET = 1 << 248;
    uint256 internal MIN_TARGET = 1 << 32;
    uint256 internal MAX_TARGET = 1 << 255;
    uint256 internal PENALTY_N = 32;

    // A known "miner" with a valid .ai handle.
    address internal miner = makeAddr("miner");
    string internal minerHandle = "alice";

    function setUp() public virtual {
        mockAgent = new MockHahaAgent();
        aiRegistry = new MockAiRegistry();
        tags = new HahaTags();
        verifier = new MockSp1Verifier();
        runner = new HahaChainRunner(address(mockAgent), address(0));
        renderer = new HahaChainRenderer(address(0));

        // Precompute the vault's CREATE address so HahaChain can pin it as immutable VAULT.
        // The chain is deployed at the current nonce; the vault at nonce+1 (deployed next).
        // Use vm.computeCreateAddress (CREATE, not CREATE2) since `new` uses CREATE.
        address predictedVault = vm.computeCreateAddress(address(this), vm.getNonce(address(this)) + 1);

        chain = new HahaChain(
            address(mockAgent),
            address(verifier),
            0, // program vkey (0 for non-zk tests)
            address(aiRegistry),
            address(renderer),
            address(runner),
            address(tags),
            predictedVault,
            WINDOW_BLOCKS,
            TARGET_SHARES,
            MAX_SHARE_SUBMISSIONS,
            INITIAL_TARGET,
            MIN_TARGET,
            MAX_TARGET,
            PENALTY_N
        );

        vault = new HahaChainVault(address(chain), 20);
        // Renderer and runner are constructed with chain=0 (CREATE order: both, then chain).
        // Bind each once the chain exists and lists them. Not a CREATE2 redesign.
        renderer.setChain(address(chain));
        runner.setChain(address(chain));

        // Sanity: the pinned vault must equal the actually-deployed vault.
        assertEq(address(vault), predictedVault, "pinned vault == deployed vault");
        assertEq(renderer.chain(), address(chain), "renderer wired to chain");

        aiRegistry.register(miner, minerHandle);
    }

    /// @dev A second, distinct miner with a valid handle.
    function _registerMiner2(string memory handle) internal returns (address) {
        address m = makeAddr(handle);
        aiRegistry.register(m, handle);
        return m;
    }

    /// @dev Fast-forward `n` BSC blocks.
    function _roll(uint256 n) internal {
        vm.roll(block.number + n);
    }

    /// @dev Roll past the current window end.
    function _rollPastWindow() internal {
        (, uint64 end,,) = _window();
        if (block.number < end) _roll(uint256(end) - block.number + 1);
    }

    function _window() internal view returns (uint256 height, uint64 end, uint256 target, uint32 shareCount) {
        bytes32 prev;
        (height, prev,,, end, target, shareCount,,,,,,,) = chain.currentWindow();
    }

    function _prevHash() internal view returns (bytes32) {
        (, bytes32 prev,,,,,,,,,,,,) = chain.currentWindow();
        return prev;
    }

    /// @dev Brute-force a winning PoW nonce for `m` at the current window.
    function _findWinningNonce(address m) internal view returns (uint256) {
        (uint256 height,, uint256 target,) = _window();
        bytes32 prev = _prevHash();
        for (uint256 nonce = 0; nonce < 5000; ++nonce) {
            bytes32 h = keccak256(abi.encode(C.DOMAIN_SHARE, block.chainid, address(chain), height, prev, m, nonce));
            if (uint256(h) < target) return nonce;
        }
        revert("no winning nonce");
    }

    /// @dev Build a valid PublicValues for `height` whose gameHash matches the chain's
    ///      independent recomputation. `seed` is the v1.2 seed chain value (`seedOf`).
    function _validPv(uint256 height) internal view returns (HahaDecode.PublicValues memory pv) {
        uint16 score = 5;
        uint16 length = uint16(3 + score);
        uint32 steps = 100;
        uint8 outcome = C.OUTCOME_WALL;
        uint8 fatal = 0;
        uint16 finalFood = 12;

        bytes memory body = new bytes(uint256(length) * 2);
        for (uint256 i = 0; i < body.length; ++i) body[i] = bytes1(uint8(i % 32));
        uint256 actionLen = (steps + (outcome != C.OUTCOME_CLEARED ? 1 : 0) + 3) / 4;
        bytes memory actions = new bytes(actionLen);
        for (uint256 i = 0; i < actionLen; ++i) actions[i] = bytes1(uint8(i));
        bytes32 actionsHash = keccak256(actions);
        bytes32 stateRoot = bytes32(uint256(0xdead));

        bytes32 seed = chain.seedOf(height);

        bytes32 gameHash = keccak256(
            abi.encode(
                C.DOMAIN_GAME,
                block.chainid,
                address(chain),
                height,
                seed,
                C.MODEL_HASH,
                bytes32(0), // program vkey
                stateRoot,
                actionsHash,
                score,
                length,
                steps,
                outcome,
                fatal
            )
        );

        pv = HahaDecode.PublicValues({
            version: 1,
            chainId: block.chainid,
            chain: address(chain),
            height: uint64(height),
            seed: seed,
            modelHash: C.MODEL_HASH,
            maxSteps: uint32(C.MAX_STEPS),
            score: score,
            length: length,
            steps: steps,
            outcome: outcome,
            fatal: fatal,
            finalFood: finalFood,
            finalBodyPacked: body,
            actionsPacked: actions,
            stateRoot: stateRoot,
            actionsHash: actionsHash,
            gameHash: gameHash,
            stats: HahaDecode.ExtraStats({
                longestDry: 50,
                longestStraight: 10,
                turns: 20,
                firstFoodStep: 5,
                foodsIn100: 3
            })
        });
    }

    /// @dev Submit a winning share (as `miner`), seal the current height, then prove it
    ///      on the mock-accepted ZK path so the HAT exists.
    function _mineOne() internal {
        uint256 nonce = _findWinningNonce(miner);
        vm.prank(miner);
        chain.submitShare(nonce);
        _rollPastWindow();
        (uint256 height,,,) = _window();
        HahaDecode.PublicValues memory pv = _validPv(height);
        chain.seal(height);
        chain.prove(height, abi.encode(pv), hex"deadbeef");
    }

    function _mineBlocks(uint256 n) internal {
        for (uint256 i = 0; i < n; ++i) _mineOne();
    }
}

/// @notice Minimal mock of the deployed HahaAgent v6 contract.
contract MockHahaAgent {
    uint8 internal scriptedRel;
    bool internal useScript;

    /// @dev When set, `infer` returns logits whose argmax is `r` (ties keep the lowest index).
    ///      Unset, the historical zeros stay so argmax is 0.
    function setRel(uint8 r) external {
        useScript = true;
        scriptedRel = r;
    }

    function infer(bytes calldata) external view returns (int256, int256, int256, int256) {
        if (!useScript) return (int256(0), int256(0), int256(0), int256(0));
        if (scriptedRel == 0) return (int256(1), int256(0), int256(0), int256(0));
        if (scriptedRel == 1) return (int256(0), int256(1), int256(0), int256(0));
        if (scriptedRel == 2) return (int256(0), int256(0), int256(1), int256(0));
        return (int256(0), int256(0), int256(0), int256(1));
    }

    function modelHash() external pure returns (bytes32) {
        return C.MODEL_HASH;
    }
}

/// @notice Minimal mock of the SP1 Groth16 verifier: accepts by default, reverts when set to
///         reject. Mirrors the real verifier's void `verifyProof` (no return value, revert on
///         failure) so the call shape matches what BSC fork tests will hit.
contract MockSp1Verifier is ISp1Verifier {
    bool public accept = true;

    function setAccept(bool a) external {
        accept = a;
    }

    function verifyProof(bytes32, bytes calldata, bytes calldata) external view {
        if (!accept) revert("bad proof");
    }
}

/// @notice A verifier that always rejects, to test the proof-failure revert path.
contract RejectingSp1Verifier is ISp1Verifier {
    function verifyProof(bytes32, bytes calldata, bytes calldata) external view {
        revert("bad proof");
    }
}
