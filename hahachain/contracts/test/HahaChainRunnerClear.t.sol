// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {Test} from "forge-std/Test.sol";
import {stdJson} from "forge-std/StdJson.sol";
import {console2} from "forge-std/console2.sol";
import {HahaChainRunner} from "../src/HahaChainRunner.sol";
import {HahaRunEngine} from "../src/HahaRunEngine.sol";
import {HahaConstants as C} from "../src/HahaConstants.sol";
import {HahaDecode} from "../src/HahaDecode.sol";
import {IHahaAgent} from "../src/interfaces/IExternal.sol";
import {ISetRel, ScriptedAgent, SeedBox} from "./HahaChainRunner.t.sol";

/// @notice Guest clear games (outcome 4, 12,600 living steps) and the cap-decision death.
/// @dev `game.rs::play` and `HahaAgent/rules.py::play` both step until death or
///      `MAX_STEPS` living steps, with no loop detection and no fast-forward.
///      These tests call `step` once per guest action. They fail if the engine
///      finishes early, never finishes, treats the 12,600th decision as a fatal
///      extra action, or clears a decision that actually kills the snake.
///      Gas metering is paused across the replay so the run fits in Foundry's
///      gas limit; it is resumed only around the steps whose gas is logged.
contract HahaChainRunnerClearTest is Test {
    using stdJson for string;

    uint256 internal constant PLACEHOLDER_CHAIN_ID = 56;
    address internal constant PLACEHOLDER_CHAIN = 0x000000000000000000000000000000000000c0DE;
    bytes32 internal constant FIXTURE_VKEY =
        0x00ac48dc18c9575ba3d959031f1ea6bf4097b0c1ed2de6b92fb41594c5d40826;

    string internal constant STEPS = "../prover/fixtures/game-vectors/steps.json";
    string internal constant GAMES_LO = "../prover/fixtures/game-vectors/testv2-000-499.json";
    string internal constant GAMES_HI = "../prover/fixtures/game-vectors/testv2-500-999.json";

    /// @notice Stepwise tape of the fast-forward disagreement seed. The guest dies
    ///         on an obstacle at step 283; the removed fast-forward used to clear it.
    function test_testv2_230_dies_not_cleared() public {
        _playRecorded(GAMES_LO, 230, "testv2-230", false);
    }

    function test_clear_testv2_84() public {
        _playClear(GAMES_LO, 84, "testv2-84", true);
    }

    function test_clear_testv2_498() public {
        _playClear(GAMES_LO, 498, "testv2-498", false);
    }

    function test_clear_testv2_638() public {
        _playClear(GAMES_HI, 138, "testv2-638", false);
    }

    function test_clear_testv2_682() public {
        _playClear(GAMES_HI, 182, "testv2-682", false);
    }

    function test_clear_testv2_925() public {
        _playClear(GAMES_HI, 425, "testv2-925", false);
    }

    /// @notice The cap decision of a real clear, with the deployed BSC agent.
    ///         The first 12,599 decisions replay the guest tape. The 12,600th
    ///         `infer` is the official contract, on the observation the guest recorded.
    ///         Engine storage is warm (same transaction as the replay); the official
    ///         agent is cold until that call. `testv2-925` is the heaviest scripted finish.
    function test_clear_testv2_84_real_infer_on_cap_step() public {
        _playClearReal(GAMES_LO, 84, "testv2-84");
    }

    function test_clear_testv2_925_real_infer_on_cap_step() public {
        _playClearReal(GAMES_HI, 425, "testv2-925");
    }

    /// @notice The 12,600th decision is not a clear if that move kills the snake.
    ///         Prefix is the guest tape of testv2-84 through step 12599; the cap
    ///         action is then a reversal into the neck instead of the surviving move.
    function test_cap_decision_death_is_not_clear() public {
        vm.chainId(PLACEHOLDER_CHAIN_ID);
        string memory games = vm.readFile(GAMES_LO);
        string memory p = ".games[84]";
        assertEq(games.readString(string.concat(p, ".id")), "testv2-84", "id");
        assertEq(games.readUint(string.concat(p, ".steps")), C.MAX_STEPS, "fixture clears");
        assertEq(uint8(games.readUint(string.concat(p, ".outcome"))), C.OUTCOME_CLEARED, "fixture outcome");

        string memory steps = vm.readFile(STEPS);
        uint256 si = _stepsIndex(steps, "testv2-84");
        ScriptedAgent agent = new ScriptedAgent();
        uint256 height = 1;
        (HahaChainRunner r,) = _open(address(agent), height, games.readBytes32(string.concat(p, ".seed")));
        bytes memory packed = games.readBytes(string.concat(p, ".actionsPacked"));

        vm.pauseGasMetering();
        for (uint256 k; k < C.MAX_STEPS - 1; ++k) {
            if (k == 6000 || k == 12580) {
                _assertObs(r, height, steps, si, k, "testv2-84 prefix");
            }
            _drive(r, height, packed, k, address(agent));
        }
        _assertObs(r, height, steps, si, C.MAX_STEPS - 1, "testv2-84 at cap");
        vm.resumeGasMetering();
        vm.expectRevert(abi.encodeWithSelector(HahaRunEngine.RunnerNotDone.selector, height));
        r.result(height);

        uint8 face = r.facingOf(height);
        uint8 world = (face + 2) & 3;
        bytes memory before = r.actionsPackedOf(height);
        ISetRel(address(agent)).setRel(2);
        r.step(height);

        (HahaDecode.PublicValues memory pv,) = r.result(height);
        assertEq(pv.steps, uint32(C.MAX_STEPS - 1), "death does not increment steps");
        assertEq(pv.outcome, C.OUTCOME_SELF, "reversal into the neck");
        assertEq(pv.fatal, world, "fatal direction");
        assertTrue(pv.outcome != C.OUTCOME_CLEARED, "a fatal cap decision is not a clear");
        assertTrue(pv.fatal != C.FATAL_CLEARED, "fatal is not the clear sentinel");
        assertEq(uint256(pv.length), 3 + uint256(pv.score), "length = 3 + score");
        assertEq(pv.actionsPacked.length, 3150, "fatal action is packed");
        assertEq(uint8(pv.actionsPacked[3149]) & 3, world, "last packed action");
        assertEq(uint8(before[before.length - 1]) | world, uint8(pv.actionsPacked[3149]), "only the low bits change");
        assertEq(keccak256(pv.actionsPacked), pv.actionsHash, "actionsHash");
        assertTrue(pv.stateRoot != bytes32(0) && pv.gameHash != bytes32(0), "finish wrote the hashes");

        vm.expectRevert(abi.encodeWithSelector(HahaRunEngine.AlreadyDone.selector, height));
        r.step(height);
    }

    /// @dev Death games pack `steps + 1` actions (the fatal one). Metering stays paused;
    ///      this is the harness check that a short guest death still matches, including
    ///      seed 230, which a loop fast-forward would have cleared.
    function _playRecorded(string memory gamesFile, uint256 index, string memory id, bool clear) internal {
        vm.chainId(PLACEHOLDER_CHAIN_ID);
        string memory games = vm.readFile(gamesFile);
        string memory p = string.concat(".games[", vm.toString(index), "]");
        assertEq(games.readString(string.concat(p, ".id")), id, "id");
        uint256 stepsN = games.readUint(string.concat(p, ".steps"));
        uint8 outcome = uint8(games.readUint(string.concat(p, ".outcome")));
        uint256 n = stepsN;
        if (outcome != C.OUTCOME_CLEARED) n += 1;
        assertEq(clear, outcome == C.OUTCOME_CLEARED, "clear flag");

        ScriptedAgent agent = new ScriptedAgent();
        uint256 height = 1;
        (HahaChainRunner r, SeedBox box) =
            _open(address(agent), height, games.readBytes32(string.concat(p, ".seed")));
        bytes memory packed = games.readBytes(string.concat(p, ".actionsPacked"));

        vm.pauseGasMetering();
        for (uint256 k; k < n; ++k) {
            _drive(r, height, packed, k, address(agent));
        }
        vm.resumeGasMetering();

        (HahaDecode.PublicValues memory pv, HahaDecode.ExtraStats memory stats) = r.result(height);
        _assertFields(games, p, pv, stats);
        assertEq(pv.chain, address(box), "chain binding");
        assertEq(pv.chainId, PLACEHOLDER_CHAIN_ID, "chain id binding");
        assertEq(pv.gameHash, _gameHash(PLACEHOLDER_CHAIN_ID, address(box), height, pv, FIXTURE_VKEY), "runner hash");
        assertEq(
            _gameHash(PLACEHOLDER_CHAIN_ID, PLACEHOLDER_CHAIN, height, pv, FIXTURE_VKEY),
            games.readBytes32(string.concat(p, ".gameHash")),
            "placeholder bindings reproduce the guest gameHash"
        );
        assertTrue(pv.outcome != C.OUTCOME_CLEARED, "death is not a clear");
        assertTrue(pv.steps != uint32(C.MAX_STEPS), "died before the cap");
        vm.expectRevert(abi.encodeWithSelector(HahaRunEngine.AlreadyDone.selector, height));
        r.step(height);
    }

    function _playClearReal(string memory gamesFile, uint256 index, string memory id) internal {
        vm.createSelectFork(vm.envOr("BSC_RPC_URL", string("https://bsc-dataseed.bnbchain.org")));
        assertEq(block.chainid, PLACEHOLDER_CHAIN_ID, "BSC");
        vm.chainId(PLACEHOLDER_CHAIN_ID);

        string memory games = vm.readFile(gamesFile);
        string memory p = string.concat(".games[", vm.toString(index), "]");
        assertEq(games.readString(string.concat(p, ".id")), id, "id");
        string memory steps = vm.readFile(STEPS);
        uint256 si = _stepsIndex(steps, id);

        CapRealAgent agent = new CapRealAgent(IHahaAgent(0x5EbfAAB62168C4349391ba8c3285320A906dD026));
        uint256 height = 1;
        (HahaChainRunner r, SeedBox box) =
            _open(address(agent), height, games.readBytes32(string.concat(p, ".seed")));
        bytes memory packed = games.readBytes(string.concat(p, ".actionsPacked"));

        vm.pauseGasMetering();
        for (uint256 k; k < C.MAX_STEPS - 1; ++k) {
            _drive(r, height, packed, k, address(agent));
        }
        _assertObs(r, height, steps, si, C.MAX_STEPS - 1, id);
        vm.resumeGasMetering();
        vm.expectRevert(abi.encodeWithSelector(HahaRunEngine.RunnerNotDone.selector, height));
        r.result(height);

        _arm(r, height, packed, C.MAX_STEPS - 1, address(agent));
        agent.arm();
        uint256 g = gasleft();
        r.step(height);
        uint256 delta = g - gasleft();
        uint256 used = vm.lastCallGas().gasTotalUsed;
        bytes memory cd = abi.encodeWithSelector(HahaChainRunner.step.selector, height);
        uint256 txGas = 21_000 + _cdCost(cd) + used;
        console2.log("CLEAR_REAL", id);
        console2.log("  gasleft", delta);
        console2.log("  lastCall", used);
        console2.log("  txGas", txGas);
        assertGt(used, 11_000_000, "cap step called the official agent");
        assertLt(txGas, 16_777_216, "clearing step fits in the BSC tx cap");

        (HahaDecode.PublicValues memory pv, HahaDecode.ExtraStats memory stats) = r.result(height);
        assertEq(pv.outcome, C.OUTCOME_CLEARED, "real cap decision still clears");
        assertEq(pv.steps, uint32(C.MAX_STEPS), "steps");
        assertEq(pv.fatal, C.FATAL_CLEARED, "fatal");
        _assertFields(games, p, pv, stats);
        assertEq(pv.chain, address(box), "chain binding");
        assertEq(pv.gameHash, _gameHash(PLACEHOLDER_CHAIN_ID, address(box), height, pv, FIXTURE_VKEY), "runner hash");
        assertEq(
            _gameHash(PLACEHOLDER_CHAIN_ID, PLACEHOLDER_CHAIN, height, pv, FIXTURE_VKEY),
            games.readBytes32(string.concat(p, ".gameHash")),
            "placeholder bindings reproduce the guest gameHash"
        );
    }

    function _cdCost(bytes memory cd) internal pure returns (uint256 c) {
        for (uint256 i; i < cd.length; ++i) {
            c += cd[i] == 0 ? 4 : 16;
        }
    }

    function _playClear(string memory gamesFile, uint256 index, string memory id, bool detail) internal {
        vm.chainId(PLACEHOLDER_CHAIN_ID);
        string memory games = vm.readFile(gamesFile);
        string memory p = string.concat(".games[", vm.toString(index), "]");
        assertEq(games.readString(string.concat(p, ".id")), id, "id");
        uint256 n = games.readUint(string.concat(p, ".steps"));
        assertEq(n, C.MAX_STEPS, "fixture steps");
        assertEq(uint8(games.readUint(string.concat(p, ".outcome"))), C.OUTCOME_CLEARED, "fixture outcome");
        assertEq(uint8(games.readUint(string.concat(p, ".fatal"))), C.FATAL_CLEARED, "fixture fatal");
        assertEq(games.readUint(string.concat(p, ".height")), 1, "placeholder height");

        string memory steps = vm.readFile(STEPS);
        uint256 si = _stepsIndex(steps, id);
        ScriptedAgent agent = new ScriptedAgent();
        uint256 height = 1;
        (HahaChainRunner r, SeedBox box) =
            _open(address(agent), height, games.readBytes32(string.concat(p, ".seed")));
        bytes memory packed = games.readBytes(string.concat(p, ".actionsPacked"));
        _assertObs(r, height, steps, si, 0, id);

        vm.pauseGasMetering();
        uint256 calls;
        for (uint256 k; k < n; ++k) {
            if (k == 6000 || k == C.MAX_STEPS - 1 || (detail && (k == 20 || k == 12580))) {
                _assertObs(r, height, steps, si, k, id);
            }
            if (k == 6000 || k == C.MAX_STEPS - 1) {
                vm.resumeGasMetering();
                vm.expectRevert(abi.encodeWithSelector(HahaRunEngine.RunnerNotDone.selector, height));
                r.result(height);
                vm.pauseGasMetering();
            }
            bool measure = k == C.MAX_STEPS - 1 || (detail && (k == 0 || k == 6000 || k == 12598));
            if (measure) {
                (uint256 delta, uint256 used) = _driveMeasured(r, height, packed, k, address(agent));
                console2.log(id);
                console2.log("scripted step", k);
                console2.log("  gasleft", delta);
                console2.log("  lastCall", used);
            } else {
                _drive(r, height, packed, k, address(agent));
            }
            unchecked {
                ++calls;
            }
        }
        vm.resumeGasMetering();
        assertEq(calls, C.MAX_STEPS, "one step() per living step, no fast-forward");

        (HahaDecode.PublicValues memory pv, HahaDecode.ExtraStats memory stats) = r.result(height);
        assertEq(pv.steps, uint32(C.MAX_STEPS), "cleared at the cap");
        assertEq(pv.outcome, C.OUTCOME_CLEARED, "still-alive branch");
        assertEq(pv.fatal, C.FATAL_CLEARED, "no fatal direction");
        assertEq(pv.actionsPacked.length, C.MAX_STEPS / 4, "exactly steps actions, no fatal extra");
        _assertFields(games, p, pv, stats);
        assertEq(pv.chain, address(box), "chain binding");
        assertEq(pv.chainId, PLACEHOLDER_CHAIN_ID, "chain id binding");
        assertEq(pv.gameHash, _gameHash(PLACEHOLDER_CHAIN_ID, address(box), height, pv, FIXTURE_VKEY), "runner hash");
        assertEq(
            _gameHash(PLACEHOLDER_CHAIN_ID, PLACEHOLDER_CHAIN, height, pv, FIXTURE_VKEY),
            games.readBytes32(string.concat(p, ".gameHash")),
            "placeholder bindings reproduce the guest gameHash"
        );

        vm.expectRevert(abi.encodeWithSelector(HahaRunEngine.AlreadyDone.selector, height));
        r.step(height);
    }

    function _assertObs(
        HahaChainRunner r,
        uint256 height,
        string memory steps,
        uint256 si,
        uint256 step,
        string memory id
    ) internal view {
        string memory cp = _checkpoint(steps, si, step);
        assertEq(r.observe(height), steps.readBytes(string.concat(cp, ".obs")), string.concat(id, " obs"));
    }

    function _checkpoint(string memory steps, uint256 si, uint256 step) internal pure returns (string memory cp) {
        string memory g = string.concat(".games[", vm.toString(si), "]");
        uint256 n = steps.readUint(string.concat(g, ".nCheckpoints"));
        uint256 i = step % 20 == 0 ? step / 20 : n - 1;
        cp = string.concat(g, ".checkpoints[", vm.toString(i), "]");
        assertEq(steps.readUint(string.concat(cp, ".step")), step, "checkpoint index");
    }

    function _stepsIndex(string memory steps, string memory id) internal pure returns (uint256) {
        uint256 n = steps.readUint(".count");
        for (uint256 i; i < n; ++i) {
            string memory got = steps.readString(string.concat(".games[", vm.toString(i), "].id"));
            if (keccak256(bytes(got)) == keccak256(bytes(id))) return i;
        }
        revert(string.concat("missing ", id));
    }

    function _assertFields(
        string memory games,
        string memory p,
        HahaDecode.PublicValues memory pv,
        HahaDecode.ExtraStats memory stats
    ) internal pure {
        assertEq(pv.version, 1, "version");
        assertEq(pv.seed, games.readBytes32(string.concat(p, ".seed")), "seed");
        assertEq(pv.modelHash, C.MODEL_HASH, "model");
        assertEq(pv.maxSteps, uint32(C.MAX_STEPS), "maxSteps");
        assertEq(pv.score, uint16(games.readUint(string.concat(p, ".score"))), "score");
        assertEq(pv.length, uint16(games.readUint(string.concat(p, ".length"))), "length");
        assertEq(pv.steps, uint32(games.readUint(string.concat(p, ".steps"))), "steps");
        assertEq(pv.outcome, uint8(games.readUint(string.concat(p, ".outcome"))), "outcome");
        assertEq(pv.fatal, uint8(games.readUint(string.concat(p, ".fatal"))), "fatal");
        assertEq(pv.finalFood, uint16(games.readUint(string.concat(p, ".finalFood"))), "finalFood");
        assertEq(pv.stateRoot, games.readBytes32(string.concat(p, ".stateRoot")), "stateRoot");
        assertEq(pv.actionsHash, games.readBytes32(string.concat(p, ".actionsHash")), "actionsHash");
        assertEq(pv.actionsPacked, games.readBytes(string.concat(p, ".actionsPacked")), "actions");
        assertEq(pv.finalBodyPacked, games.readBytes(string.concat(p, ".finalBodyPacked")), "body");
        assertEq(uint256(pv.length), 3 + uint256(pv.score), "length = 3 + score");
        string memory s = string.concat(p, ".stats");
        assertEq(stats.longestDry, uint32(games.readUint(string.concat(s, ".longestDry"))), "longestDry");
        assertEq(stats.longestStraight, uint16(games.readUint(string.concat(s, ".longestStraight"))), "straight");
        assertEq(stats.turns, uint32(games.readUint(string.concat(s, ".turns"))), "turns");
        assertEq(stats.firstFoodStep, uint32(games.readUint(string.concat(s, ".firstFoodStep"))), "firstFood");
        assertEq(stats.foodsIn100, uint16(games.readUint(string.concat(s, ".foodsIn100"))), "foodsIn100");
        assertEq(keccak256(pv.actionsPacked), pv.actionsHash, "actionsHash preimage");
    }

    function _gameHash(
        uint256 chainId,
        address ch,
        uint256 height,
        HahaDecode.PublicValues memory pv,
        bytes32 vkey
    ) internal pure returns (bytes32) {
        return keccak256(
            abi.encode(
                C.DOMAIN_GAME,
                chainId,
                ch,
                height,
                pv.seed,
                pv.modelHash,
                vkey,
                pv.stateRoot,
                pv.actionsHash,
                pv.score,
                pv.length,
                pv.steps,
                pv.outcome,
                pv.fatal
            )
        );
    }

    function _open(address agent, uint256 height, bytes32 seed)
        internal
        returns (HahaChainRunner r, SeedBox box)
    {
        r = new HahaChainRunner(agent, address(0));
        box = new SeedBox(address(r), FIXTURE_VKEY);
        box.setSeed(height, seed);
        r.setChain(address(box));
        r.start(height);
    }

    function _drive(HahaChainRunner r, uint256 height, bytes memory packed, uint256 k, address agent) internal {
        _arm(r, height, packed, k, agent);
        r.step(height);
    }

    function _driveMeasured(HahaChainRunner r, uint256 height, bytes memory packed, uint256 k, address agent)
        internal
        returns (uint256 delta, uint256 used)
    {
        _arm(r, height, packed, k, agent);
        vm.resumeGasMetering();
        uint256 g = gasleft();
        r.step(height);
        delta = g - gasleft();
        used = vm.lastCallGas().gasTotalUsed;
        vm.pauseGasMetering();
    }

    function _arm(HahaChainRunner r, uint256 height, bytes memory packed, uint256 k, address agent) internal {
        uint8 world = (uint8(packed[k >> 2]) >> uint8(6 - 2 * (k & 3))) & 3;
        uint8 face = r.facingOf(height);
        uint8 rel;
        unchecked {
            rel = (world - face) & 3;
        }
        ISetRel(agent).setRel(rel);
    }
}

/// @notice Scripted logits for 12,599 steps, then the official `infer` once.
/// @dev `infer` stays `view` because the engine staticcalls it. `arm` is a normal
///      call made by the test before the cap step.
contract CapRealAgent {
    IHahaAgent public immutable REAL;
    uint8 public rel;
    bool public realNext;

    constructor(IHahaAgent real) {
        REAL = real;
    }

    function setRel(uint8 r) external {
        rel = r;
    }

    function arm() external {
        realNext = true;
    }

    function infer(bytes calldata input) external view returns (int256, int256, int256, int256) {
        if (realNext) return REAL.infer(input);
        if (rel == 0) return (int256(1), int256(0), int256(0), int256(0));
        if (rel == 1) return (int256(0), int256(1), int256(0), int256(0));
        if (rel == 2) return (int256(0), int256(0), int256(1), int256(0));
        return (int256(0), int256(0), int256(0), int256(1));
    }

    function modelHash() external pure returns (bytes32) {
        return C.MODEL_HASH;
    }
}
