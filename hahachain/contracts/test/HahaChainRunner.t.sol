// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {stdJson} from "forge-std/StdJson.sol";
import {console2} from "forge-std/console2.sol";
import {HahaChainRunner} from "../src/HahaChainRunner.sol";
import {HahaRunEngine} from "../src/HahaRunEngine.sol";
import {HahaConstants as C} from "../src/HahaConstants.sol";
import {HahaDecode} from "../src/HahaDecode.sol";
import {HahaTypes as T} from "../src/HahaTypes.sol";
import {HahaChainTestBase} from "./HahaChainTestBase.sol";

interface ISetRel {
    function setRel(uint8 r) external;
}

/// @notice Chain stand-in: one seed per height, fixture vkey, this runner listed as RUNNER.
contract SeedBox {
    address public immutable RUNNER;
    bytes32 public immutable vkey;
    mapping(uint256 => bytes32) public seeds;

    constructor(address runner_, bytes32 vkey_) {
        RUNNER = runner_;
        vkey = vkey_;
    }

    function setSeed(uint256 height, bytes32 seed) external {
        seeds[height] = seed;
    }

    function seedOf(uint256 h) external view returns (bytes32) {
        return seeds[h];
    }

    function tip() external pure returns (uint256) {
        return 100000;
    }

    function isProven(uint256) external pure returns (bool) {
        return false;
    }

    function blockHashOf(uint256) external pure returns (bytes32) {
        return bytes32(uint256(1));
    }

    function programVkey() external view returns (bytes32) {
        return vkey;
    }
}

/// @notice Logits whose argmax is the relative action the guest took.
contract ScriptedAgent {
    uint8 public rel = 0;

    function setRel(uint8 r) external {
        rel = r;
    }

    function infer(bytes calldata) external view returns (int256, int256, int256, int256) {
        if (rel == 0) return (int256(1), int256(0), int256(0), int256(0));
        if (rel == 1) return (int256(0), int256(1), int256(0), int256(0));
        if (rel == 2) return (int256(0), int256(0), int256(1), int256(0));
        return (int256(0), int256(0), int256(0), int256(1));
    }

    function modelHash() external pure returns (bytes32) {
        return C.MODEL_HASH;
    }
}

/// @notice Raw guest logits, so argmax is tested on the real numbers rather than 0/1.
contract LogitAgent {
    int256 public y0;
    int256 public y1;
    int256 public y2;
    int256 public y3;

    function set(int256 a, int256 b, int256 c, int256 d) external {
        y0 = a;
        y1 = b;
        y2 = c;
        y3 = d;
    }

    function infer(bytes calldata) external view returns (int256, int256, int256, int256) {
        return (y0, y1, y2, y3);
    }

    function modelHash() external pure returns (bytes32) {
        return C.MODEL_HASH;
    }
}

/// @notice Runner equivalence against game.rs fixtures, then the empty-proof prove path.
/// @dev Fixtures bind gameHash to chain 0xc0de / chainId 56 / the recorded vkey. The runner
///      binds gameHash to the chain it was given. State fields are compared directly; gameHash
///      is recomputed both ways.
contract HahaChainRunnerTest is HahaChainTestBase {
    using stdJson for string;

    uint256 internal constant PLACEHOLDER_CHAIN_ID = 56;
    address internal constant PLACEHOLDER_CHAIN = 0x000000000000000000000000000000000000c0DE;
    bytes32 internal constant FIXTURE_VKEY =
        0x00ac48dc18c9575ba3d959031f1ea6bf4097b0c1ed2de6b92fb41594c5d40826;

    uint256 internal constant EIP170 = 24576;
    uint256 internal constant EIP7825 = 16_777_216;

    function test_runtime_sizes() public view {
        uint256 chainSize = address(chain).code.length;
        uint256 runnerSize = address(runner).code.length;
        uint256 engineSize = address(runner.engine()).code.length;
        uint256 encSize = address(runner.engine().coder()).code.length;
        assertLt(chainSize, 20481, "HahaChain runtime");
        assertLt(runnerSize, EIP170, "runner runtime");
        assertLt(engineSize, EIP170, "engine runtime");
        assertLt(encSize, EIP170, "encoder runtime");
        assertEq(chain.programVkey(), bytes32(0), "test chain vkey stays unset");
    }

    function test_sizes_logged() public view {
        console2.log("HahaChain runtime", address(chain).code.length);
        console2.log("HahaChainRunner runtime", address(runner).code.length);
        console2.log("HahaRunEngine runtime", address(runner.engine()).code.length);
        console2.log("HahaRunEncode runtime", address(runner.engine().coder()).code.length);
    }

    function test_start_requires_sealed_unproven() public {
        vm.expectRevert(abi.encodeWithSelector(HahaRunEngine.NotSealed.selector, 1));
        runner.start(1);

        uint256 h = _sealOnly();
        assertEq(h, 1, "first seal");
        runner.start(1);
        vm.expectRevert(abi.encodeWithSelector(HahaRunEngine.AlreadyStarted.selector, 1));
        runner.start(1);

        // Anyone may take the step. The base agent is unscripted, so argmax is 0.
        address stranger = makeAddr("stranger");
        vm.prank(stranger);
        runner.step(1);
        assertEq(runner.actionsPackedOf(1).length, 1, "one packed byte after one action");
    }

    /// @notice Step-0 observations for guest checkpoints, including a fast-forward disagreement seed.
    function test_step0_obs_matches_guest() public {
        string memory steps = vm.readFile("../prover/fixtures/game-vectors/steps.json");
        // games: 0 = testv2-0, 7 = testv2-84, 9 = testv2-230, 18 = chain-1.
        _assertStep0(steps, 0, 1);
        _assertStep0(steps, 7, 2);
        _assertStep0(steps, 9, 3);
        _assertStep0(steps, 18, 4);
    }

    /// @notice argmax of the guest's step-0 logits is the guest's relative action.
    function test_argmax_matches_guest_logits() public {
        string memory steps = vm.readFile("../prover/fixtures/game-vectors/steps.json");
        string memory cp = ".games[0].checkpoints[0]";
        assertEq(steps.readUint(string.concat(cp, ".step")), 0, "step 0");
        int256 y0 = vm.parseInt(steps.readString(string.concat(cp, ".logits[0]")));
        int256 y1 = vm.parseInt(steps.readString(string.concat(cp, ".logits[1]")));
        int256 y2 = vm.parseInt(steps.readString(string.concat(cp, ".logits[2]")));
        int256 y3 = vm.parseInt(steps.readString(string.concat(cp, ".logits[3]")));
        uint256 wantRel = steps.readUint(string.concat(cp, ".rel"));
        uint256 wantWorld = steps.readUint(string.concat(cp, ".world"));

        LogitAgent agent = new LogitAgent();
        agent.set(y0, y1, y2, y3);
        (HahaChainRunner r,) = _open(address(agent), 1, steps.readBytes32(".games[0].seed"));
        uint8 face = r.facingOf(1);
        assertEq(uint256((face + uint8(wantRel)) & 3), wantWorld, "guest world = facing + rel");
        r.step(1);
        uint8 got = uint8(r.actionsPackedOf(1)[0]) >> 6;
        assertEq(uint256(got), wantWorld, "runner argmax world action");
    }

    /// @notice After 20 guest actions, the next observation matches the guest checkpoint.
    function test_obs_at_step_20_matches_guest() public {
        string memory steps = vm.readFile("../prover/fixtures/game-vectors/steps.json");
        string memory games = vm.readFile("../prover/fixtures/game-vectors/testv2-000-499.json");
        assertEq(steps.readUint(".games[0].checkpoints[1].step"), 20, "second checkpoint");
        assertEq(games.readString(".games[0].id"), "testv2-0", "same game");

        ScriptedAgent agent = new ScriptedAgent();
        (HahaChainRunner r,) = _open(address(agent), 1, games.readBytes32(".games[0].seed"));
        bytes memory packed = games.readBytes(".games[0].actionsPacked");
        _replay(r, 1, packed, 20, address(agent));
        assertEq(r.observe(1), steps.readBytes(".games[0].checkpoints[1].obs"), "obs at step 20");
    }

    /// @notice Short guest game: public values, extra stats, and both gameHash bindings.
    function test_testv2_430_matches_guest() public {
        vm.chainId(PLACEHOLDER_CHAIN_ID);
        string memory games = vm.readFile("../prover/fixtures/game-vectors/testv2-000-499.json");
        string memory p = ".games[430]";
        assertEq(games.readString(string.concat(p, ".id")), "testv2-430", "id");
        _assertFullGame(games, p, 1);
    }

    /// @notice Seal the real seed chain through height 7 and prove with an empty proof.
    function test_prove_empty_proof_chain7() public {
        string memory games = vm.readFile("../prover/fixtures/game-vectors/chain-1-32.json");
        string memory p = ".games[6]";
        _mineBlocks(6);
        uint256 h = _sealOnly();
        assertEq(chain.seedOf(h), games.readBytes32(string.concat(p, ".seed")), "seed");

        uint256 gasStart = gasleft();
        runner.start(h);
        console2.log("start gas", gasStart - gasleft());

        bytes memory packed = games.readBytes(string.concat(p, ".actionsPacked"));
        uint256 n = games.readUint(string.concat(p, ".steps"));
        uint8 outcome = uint8(games.readUint(string.concat(p, ".outcome")));
        if (outcome != C.OUTCOME_CLEARED) n += 1;

        uint256 gasStep = gasleft();
        _replayOne(runner, h, packed, 0, address(mockAgent));
        uint256 stepGas = gasStep - gasleft();
        console2.log("step gas", stepGas);
        assertLt(stepGas, EIP7825, "one decision exceeds EIP-7825");
        for (uint256 k = 1; k < n; ++k) {
            _replayOne(runner, h, packed, k, address(mockAgent));
        }

        (HahaDecode.PublicValues memory pv, HahaDecode.ExtraStats memory stats) = runner.result(h);
        _assertFields(games, p, pv, stats);
        assertEq(pv.chain, address(chain), "bound to this chain");
        assertEq(pv.chainId, block.chainid, "bound to this chain id");
        assertEq(pv.gameHash, _gameHash(block.chainid, address(chain), h, pv, bytes32(0)), "runner gameHash");
        bytes32 fixtureHash = _gameHash(PLACEHOLDER_CHAIN_ID, PLACEHOLDER_CHAIN, h, pv, FIXTURE_VKEY);
        assertEq(fixtureHash, games.readBytes32(string.concat(p, ".gameHash")), "fixture gameHash from the same fields");

        address prover = makeAddr("prover");
        vm.prank(prover);
        chain.prove(h, "", "");
        T.Header memory hd = chain.headerOf(h);
        assertEq(hd.mode, T.MODE_RUNNER, "empty proof");
        assertEq(hd.gameHash, pv.gameHash, "chain stored the runner gameHash");
        assertEq(hd.stateRoot, pv.stateRoot, "stateRoot");
        assertEq(hd.score, pv.score, "score");
        assertEq(hd.steps, pv.steps, "steps");
        assertEq(hd.outcome, pv.outcome, "outcome");
        assertEq(hd.prover, prover, "prover");
        assertEq(chain.ownerOf(h), miner, "HAT minted to the sealed miner");
    }

    function _assertStep0(string memory steps, uint256 gameIndex, uint256 height) internal {
        string memory g = string.concat(".games[", vm.toString(gameIndex), "]");
        bytes32 seed = steps.readBytes32(string.concat(g, ".seed"));
        (HahaChainRunner r,) = _open(address(new ScriptedAgent()), height, seed);
        bytes memory obs = r.observe(height);
        assertEq(obs, steps.readBytes(string.concat(g, ".checkpoints[0].obs")), "step0 obs");
        assertEq(steps.readUint(string.concat(g, ".checkpoints[0].step")), 0, "checkpoint is step 0");

        int32 food = r.foodOf(height);
        assertGe(food, 0, "opening food");
        uint256 cell = uint256(uint32(food));
        uint8 x = uint8(cell & 31);
        uint8 y = uint8(cell >> 5);
        uint8 dist = (x > 16 ? x - 16 : 16 - x) + (y > 16 ? y - 16 : 16 - y);
        assertEq(dist, tags.firstFoodDistance(seed), "first food matches HahaTags");
    }

    function _assertFullGame(string memory games, string memory p, uint256 height) internal {
        ScriptedAgent agent = new ScriptedAgent();
        (HahaChainRunner r, SeedBox box) = _open(address(agent), height, games.readBytes32(string.concat(p, ".seed")));
        bytes memory packed = games.readBytes(string.concat(p, ".actionsPacked"));
        uint256 n = games.readUint(string.concat(p, ".steps"));
        uint8 outcome = uint8(games.readUint(string.concat(p, ".outcome")));
        if (outcome != C.OUTCOME_CLEARED) n += 1;

        uint256 gasStep = gasleft();
        _replayOne(r, height, packed, 0, address(agent));
        console2.log("vector step gas", gasStep - gasleft());
        for (uint256 k = 1; k < n; ++k) {
            _replayOne(r, height, packed, k, address(agent));
        }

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

    function _replay(
        HahaChainRunner r,
        uint256 height,
        bytes memory packed,
        uint256 n,
        address agent
    ) internal {
        for (uint256 k; k < n; ++k) {
            _replayOne(r, height, packed, k, agent);
        }
    }

    function _replayOne(
        HahaChainRunner r,
        uint256 height,
        bytes memory packed,
        uint256 k,
        address agent
    ) internal {
        uint8 world = (uint8(packed[k >> 2]) >> uint8(6 - 2 * (k & 3))) & 3;
        uint8 face = r.facingOf(height);
        uint8 rel;
        unchecked {
            rel = (world - face) & 3;
        }
        ISetRel(agent).setRel(rel);
        r.step(height);
    }

    function _sealOnly() internal returns (uint256 height) {
        uint256 nonce = _findWinningNonce(miner);
        vm.prank(miner);
        chain.submitShare(nonce);
        _rollPastWindow();
        (height,,,) = _window();
        chain.seal(height);
    }
}
