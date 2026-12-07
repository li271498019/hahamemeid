// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {Test} from "forge-std/Test.sol";
import {stdJson} from "forge-std/StdJson.sol";
import {console2} from "forge-std/console2.sol";
import {HahaChainRunner} from "../src/HahaChainRunner.sol";
import {HahaRunEngine} from "../src/HahaRunEngine.sol";
import {HahaConstants as C} from "../src/HahaConstants.sol";
import {IHahaAgent} from "../src/interfaces/IExternal.sol";
import {LogitAgent, SeedBox} from "./HahaChainRunner.t.sol";

interface IAgentInfo {
    function weights() external view returns (address);
    function MAX_STEPS() external view returns (uint256);
}

/// @notice Gas of the deployed BSC HahaAgent, and of one Runner living step that calls it.
/// @dev Forks BSC and executes the official runtime locally. `infer` is a pure function
///      of the 153-byte observation and the weights blob, so its gas does not depend on
///      which block we fork, only on that bytecode. Each sample reverts to a snapshot
///      taken before the agent is touched. A second call in the same transaction did
///      not get cheaper. A living `step` shares its transaction with `start`, so engine
///      storage is warm; the clearing step is measured in `HahaChainRunnerClearTest`.
///      EIP-7825 caps a BSC user transaction at 16,777,216 gas. The assertion uses
///      callee execution (`lastCallGas`) plus the 21,000 intrinsic and the calldata
///      cost of `step(uint256)`.
contract HahaChainRunnerInferGasTest is Test {
    using stdJson for string;

    address internal constant AGENT = 0x5EbfAAB62168C4349391ba8c3285320A906dD026;
    uint256 internal constant TX_GAS_CAP = 16_777_216;
    string internal constant STEPS = "../prover/fixtures/game-vectors/steps.json";
    string internal constant DEFAULT_RPC = "https://bsc-dataseed.bnbchain.org";

    function test_official_infer_gas_samples() public {
        uint256 snap = _fork();
        string memory j = vm.readFile(STEPS);
        uint256 lo = type(uint256).max;
        uint256 hi;

        (lo, hi) = _fold(lo, hi, _direct(snap, j, "testv2-0", 0, true));
        (lo, hi) = _fold(lo, hi, _direct(snap, j, "testv2-0", 20, false));
        (lo, hi) = _fold(lo, hi, _direct(snap, j, "testv2-0", 1149, false));
        (lo, hi) = _fold(lo, hi, _direct(snap, j, "testv2-84", 0, false));
        (lo, hi) = _fold(lo, hi, _direct(snap, j, "testv2-84", 6000, false));
        (lo, hi) = _fold(lo, hi, _direct(snap, j, "testv2-84", 12580, false));
        (lo, hi) = _fold(lo, hi, _direct(snap, j, "testv2-84", 12599, false));
        (lo, hi) = _fold(lo, hi, _direct(snap, j, "testv2-230", 0, false));
        (lo, hi) = _fold(lo, hi, _direct(snap, j, "testv2-230", 283, false));
        (lo, hi) = _fold(lo, hi, _direct(snap, j, "testv2-498", 12599, false));
        (lo, hi) = _fold(lo, hi, _direct(snap, j, "testv2-925", 12599, false));
        (lo, hi) = _fold(lo, hi, _direct(snap, j, "chain-3", 0, false));
        (lo, hi) = _fold(lo, hi, _bound(snap, "all-zero", new bytes(153)));
        bytes memory hot = new bytes(153);
        for (uint256 i; i < 153; ++i) hot[i] = bytes1(uint8(127));
        (lo, hi) = _fold(lo, hi, _bound(snap, "all-127", hot));

        console2.log("infer used min", lo);
        console2.log("infer used max", hi);
        console2.log("infer used spread", hi - lo);
        assertGt(lo, 11_000_000, "real infer, not a stub");
        assertLt(hi, 13_000_000, "infer stays in the measured band");
        assertLt(hi - lo, 100_000, "nearby observations agree");
    }

    function test_living_step_with_official_infer() public {
        uint256 snap = _fork();
        string memory j = vm.readFile(STEPS);
        bytes memory cd = abi.encodeWithSelector(HahaChainRunner.step.selector, uint256(1));
        uint256 intrinsic = 21_000 + _calldataCost(cd);
        console2.log("step calldata gas", _calldataCost(cd));
        console2.log("step tx intrinsic", intrinsic);

        _living(snap, j, "testv2-0", intrinsic);
        _living(snap, j, "testv2-84", intrinsic);
        _living(snap, j, "testv2-230", intrinsic);
        _openingRun(j, "testv2-0", 20, intrinsic);
    }

    /// @dev The id is returned in memory. A snapshot revert rolls contract storage back,
    ///      so the id must not live in storage.
    function _fork() internal returns (uint256 snap) {
        vm.createSelectFork(vm.envOr("BSC_RPC_URL", DEFAULT_RPC));
        assertEq(block.chainid, 56, "BSC");
        assertGe(block.gaslimit, TX_GAS_CAP, "block can hold one capped tx");
        console2.log("fork block", block.number);
        console2.log("block gasLimit", block.gaslimit);
        // Snapshot before touching the agent so later infers pay cold account access.
        snap = vm.snapshotState();
        assertEq(IHahaAgent(AGENT).modelHash(), C.MODEL_HASH, "official modelHash");
        assertEq(IAgentInfo(AGENT).MAX_STEPS(), C.MAX_STEPS, "official MAX_STEPS");
        address weights = IAgentInfo(AGENT).weights();
        assertEq(weights.code.length, 20_936, "weights blob");
        console2.log("agent codesize", AGENT.code.length);
        console2.log("weights", weights);
        vm.revertToState(snap);
    }

    function _direct(uint256 snap, string memory j, string memory id, uint256 step, bool alsoWarm)
        internal
        returns (uint256 used)
    {
        (, string memory cp) = _checkpoint(j, id, step);
        bytes memory obs = j.readBytes(string.concat(cp, ".obs"));
        uint256 delta;
        int256 y0;
        int256 y1;
        int256 y2;
        int256 y3;
        (used, delta, y0, y1, y2, y3) = _infer(obs);
        _logits(j, cp, y0, y1, y2, y3);
        console2.log("INFER", id);
        console2.log("  step", step);
        console2.log("  used", used);
        console2.log("  delta", delta);
        if (alsoWarm) {
            (uint256 warmUsed, uint256 warmDelta,,,,) = _infer(obs);
            console2.log("  warmUsed", warmUsed);
            console2.log("  warmDelta", warmDelta);
            console2.log("  coldMinusWarm", used - warmUsed);
        }
        vm.revertToState(snap);
    }

    function _bound(uint256 snap, string memory label, bytes memory obs) internal returns (uint256 used) {
        uint256 delta;
        (used, delta,,,,) = _infer(obs);
        console2.log("INFER", label);
        console2.log("  used", used);
        console2.log("  delta", delta);
        vm.revertToState(snap);
    }

    function _fold(uint256 lo, uint256 hi, uint256 used) internal pure returns (uint256, uint256) {
        if (used < lo) lo = used;
        if (used > hi) hi = used;
        return (lo, hi);
    }

    function _living(uint256 snap, string memory j, string memory id, uint256 intrinsic) internal {
        (uint256 gi, string memory cp) = _checkpoint(j, id, 0);
        bytes32 seed = j.readBytes32(string.concat(".games[", vm.toString(gi), "].seed"));
        bytes memory obs = j.readBytes(string.concat(cp, ".obs"));
        (uint256 inferUsed,, int256 y0, int256 y1, int256 y2, int256 y3) = _infer(obs);
        _logits(j, cp, y0, y1, y2, y3);
        vm.revertToState(snap);

        (HahaChainRunner r,) = _open(AGENT, 1, seed);
        assertEq(r.observe(1), obs, id);
        uint256 g = gasleft();
        r.step(1);
        uint256 stepDelta = g - gasleft();
        uint256 stepUsed = vm.lastCallGas().gasTotalUsed;
        uint8 got = uint8(r.actionsPackedOf(1)[0]) >> 6;
        assertEq(uint256(got), j.readUint(string.concat(cp, ".world")), "official infer action");
        vm.expectRevert(abi.encodeWithSelector(HahaRunEngine.RunnerNotDone.selector, uint256(1)));
        r.result(1);
        vm.revertToState(snap);

        LogitAgent stub = new LogitAgent();
        stub.set(y0, y1, y2, y3);
        (HahaChainRunner sr,) = _open(address(stub), 1, seed);
        g = gasleft();
        sr.step(1);
        uint256 stubDelta = g - gasleft();
        uint256 stubUsed = vm.lastCallGas().gasTotalUsed;
        g = gasleft();
        stub.infer(obs);
        uint256 stubInferDelta = g - gasleft();
        uint256 stubInferUsed = vm.lastCallGas().gasTotalUsed;

        uint256 marginal = stepUsed - stubUsed;
        console2.log("STEP", id);
        console2.log("  inferUsed", inferUsed);
        console2.log("  stepUsed", stepUsed);
        console2.log("  stepDelta", stepDelta);
        console2.log("  stubUsed", stubUsed);
        console2.log("  stubDelta", stubDelta);
        console2.log("  stubInferUsed", stubInferUsed);
        console2.log("  stubInferDelta", stubInferDelta);
        console2.log("  marginal", marginal);
        console2.log("  txGas", stepUsed + intrinsic);

        assertGt(stepUsed, inferUsed, "step includes infer");
        assertLt(stepUsed + intrinsic, TX_GAS_CAP, "living step fits in the BSC tx cap");
        assertApproxEqAbs(marginal, inferUsed - stubInferUsed, 200_000, "infer isolated from the step");
        vm.revertToState(snap);
    }

    /// @notice First `n` decisions of a real game, official agent, same transaction.
    ///         Step 0 is a cold infer; later steps see a warm agent. Observation at
    ///         `n` must match the guest checkpoint.
    function _openingRun(string memory j, string memory id, uint256 n, uint256 intrinsic) internal {
        (uint256 gi,) = _checkpoint(j, id, 0);
        bytes32 seed = j.readBytes32(string.concat(".games[", vm.toString(gi), "].seed"));
        (HahaChainRunner r,) = _open(AGENT, 1, seed);
        for (uint256 k; k < n; ++k) {
            uint256 g = gasleft();
            r.step(1);
            uint256 delta = g - gasleft();
            uint256 used = vm.lastCallGas().gasTotalUsed;
            if (k == 0 || k == 1 || k == 2 || k == 10 || k == n - 1) {
                console2.log("RUN", id);
                console2.log("  k", k);
                console2.log("  used", used);
                console2.log("  delta", delta);
                console2.log("  txGas", used + intrinsic);
                assertLt(used + intrinsic, TX_GAS_CAP, "opening step fits");
            }
        }
        (, string memory cp) = _checkpoint(j, id, n);
        assertEq(r.observe(1), j.readBytes(string.concat(cp, ".obs")), "obs after real steps");
        vm.expectRevert(abi.encodeWithSelector(HahaRunEngine.RunnerNotDone.selector, uint256(1)));
        r.result(1);
    }

    function _infer(bytes memory obs)
        internal
        returns (uint256 used, uint256 delta, int256 y0, int256 y1, int256 y2, int256 y3)
    {
        uint256 g = gasleft();
        (y0, y1, y2, y3) = IHahaAgent(AGENT).infer(obs);
        delta = g - gasleft();
        used = vm.lastCallGas().gasTotalUsed;
    }

    function _logits(string memory j, string memory cp, int256 y0, int256 y1, int256 y2, int256 y3) internal pure {
        assertEq(y0, vm.parseJsonInt(j, string.concat(cp, ".logits[0]")), "logit0");
        assertEq(y1, vm.parseJsonInt(j, string.concat(cp, ".logits[1]")), "logit1");
        assertEq(y2, vm.parseJsonInt(j, string.concat(cp, ".logits[2]")), "logit2");
        assertEq(y3, vm.parseJsonInt(j, string.concat(cp, ".logits[3]")), "logit3");
    }

    function _checkpoint(string memory j, string memory id, uint256 step)
        internal
        pure
        returns (uint256 gi, string memory cp)
    {
        uint256 n = j.readUint(".count");
        for (uint256 i; i < n; ++i) {
            string memory g = string.concat(".games[", vm.toString(i), "]");
            if (keccak256(bytes(j.readString(string.concat(g, ".id")))) != keccak256(bytes(id))) continue;
            uint256 ncp = j.readUint(string.concat(g, ".nCheckpoints"));
            uint256 c = step % 20 == 0 ? step / 20 : ncp - 1;
            cp = string.concat(g, ".checkpoints[", vm.toString(c), "]");
            assertEq(j.readUint(string.concat(cp, ".step")), step, "checkpoint");
            return (i, cp);
        }
        revert(string.concat("missing ", id));
    }

    function _open(address agent, uint256 height, bytes32 seed)
        internal
        returns (HahaChainRunner r, SeedBox box)
    {
        r = new HahaChainRunner(agent, address(0));
        box = new SeedBox(address(r), bytes32(0));
        box.setSeed(height, seed);
        r.setChain(address(box));
        r.start(height);
    }

    function _calldataCost(bytes memory cd) internal pure returns (uint256 c) {
        for (uint256 i; i < cd.length; ++i) {
            c += cd[i] == 0 ? 4 : 16;
        }
    }
}
