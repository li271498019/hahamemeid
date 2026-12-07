// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {HahaChainTestBase} from "./HahaChainTestBase.sol";
import {HahaChain} from "../src/HahaChain.sol";
import {HahaConstants as C} from "../src/HahaConstants.sol";
import {HahaDecode} from "../src/HahaDecode.sol";
import {HahaTypes as T} from "../src/HahaTypes.sol";

/// @notice Harness exposing HahaChain's internal pure helpers for direct unit testing.
contract HahaChainHarness is HahaChain {
    constructor(
        address hahaAgent,
        address sp1Verifier,
        bytes32 programVkey,
        address aiRegistry,
        address renderer,
        address runner,
        address tags,
        address vault,
        uint256 windowBlocks,
        uint256 targetShares,
        uint256 maxShareSubmissions,
        uint256 initialTarget,
        uint256 minTarget,
        uint256 maxTarget,
        uint256 penaltyN
    )
        HahaChain(
            hahaAgent,
            sp1Verifier,
            programVkey,
            aiRegistry,
            renderer,
            runner,
            tags,
            vault,
            windowBlocks,
            targetShares,
            maxShareSubmissions,
            initialTarget,
            minTarget,
            maxTarget,
            penaltyN
        )
    {}

    function workOf(bytes32 h) external pure returns (uint256) {
        return _work(h);
    }

    function retarget(uint256 oldTarget, uint32 shareCount) external view returns (uint256) {
        return _retarget(oldTarget, shareCount);
    }
}

/// @notice Finalize (ZK proof) tests: build a valid PublicValues, submit a share, seal a
///         block, and verify retarget / state transitions / invariants.
contract HahaChainFinalizeTest is HahaChainTestBase {
    function _submitAndFinalize() internal {
        uint256 nonce = _findWinningNonce(miner);
        vm.prank(miner);
        chain.submitShare(nonce);
        _rollPastWindow();
        HahaDecode.PublicValues memory pv = _validPv(1);
        chain.seal(1);
        chain.prove(1, abi.encode(pv), hex"deadbeef");
    }

    function test_finalize_sealsBlock() public {
        _submitAndFinalize();

        assertEq(chain.tip(), 1, "tip advanced to 1");
        assertEq(chain.ownerOf(1), miner, "miner minted the HAT");
        T.Header memory h = chain.headerOf(1);
        assertEq(h.score, 5, "header score");
        assertEq(h.length, 8, "header length");
        assertEq(h.miner, miner, "header miner");
        assertEq(h.mode, T.MODE_ZK, "zk mode");
    }

    function test_finalize_advancesWindowAndRetarget() public {
        _submitAndFinalize();

        (uint256 height,, uint256 target,) = _window();
        assertEq(height, 2, "next window height 2");

        // shareCount was 1 -> retarget relaxes toward 4x (clamped to MAX_TARGET).
        uint256 expected = INITIAL_TARGET * 4;
        if (expected > MAX_TARGET) expected = MAX_TARGET;
        assertEq(target, expected, "slow window relaxes target");
    }

    function test_finalize_reverts_wrongHeight() public {
        uint256 nonce = _findWinningNonce(miner);
        vm.prank(miner);
        chain.submitShare(nonce);
        _rollPastWindow();

        vm.expectRevert(HahaChain.WrongHeight.selector);
        chain.seal(2);
    }

    function test_finalize_reverts_beforeWindowEnd() public {
        uint256 nonce = _findWinningNonce(miner);
        vm.prank(miner);
        chain.submitShare(nonce);
        // do NOT roll past window

        vm.expectRevert(HahaChain.WindowNotEnded.selector);
        chain.seal(1);
    }

    function test_finalize_reverts_noShares() public {
        _rollPastWindow();
        vm.expectRevert(HahaChain.NoShares.selector);
        chain.seal(1);
    }

    function test_finalize_reverts_badLength() public {
        uint256 nonce = _findWinningNonce(miner);
        vm.prank(miner);
        chain.submitShare(nonce);
        _rollPastWindow();

        chain.seal(1);
        HahaDecode.PublicValues memory pv = _validPv(1);
        pv.length = pv.length - 1; // break length == 3 + score
        vm.expectRevert(HahaChain.BadLength.selector);
        chain.prove(1, abi.encode(pv), hex"deadbeef");
    }

    function test_finalize_reverts_badGameHash() public {
        uint256 nonce = _findWinningNonce(miner);
        vm.prank(miner);
        chain.submitShare(nonce);
        _rollPastWindow();

        chain.seal(1);
        HahaDecode.PublicValues memory pv = _validPv(1);
        pv.gameHash = bytes32(uint256(1)); // tamper
        vm.expectRevert(HahaChain.BadGameHash.selector);
        chain.prove(1, abi.encode(pv), hex"deadbeef");
    }

    function test_finalize_reverts_badProof() public {
        uint256 nonce = _findWinningNonce(miner);
        vm.prank(miner);
        chain.submitShare(nonce);
        _rollPastWindow();

        chain.seal(1);
        verifier.setAccept(false); // verifier now rejects
        HahaDecode.PublicValues memory pv = _validPv(1);
        vm.expectRevert(); // real SP1 verifier reverts with no message
        chain.prove(1, abi.encode(pv), hex"deadbeef");
    }

    function test_finalize_reverts_alreadySealed() public {
        _submitAndFinalize();
        vm.expectRevert(abi.encodeWithSelector(HahaChain.AlreadySealed.selector, uint256(1)));
        chain.seal(1);
        HahaDecode.PublicValues memory pv = _validPv(1);
        bytes memory encoded = abi.encode(pv);
        vm.expectRevert(abi.encodeWithSelector(HahaChain.AlreadyProven.selector, uint256(1)));
        chain.prove(1, encoded, hex"deadbeef");
    }

    // ================= multi-block chain =================

    function test_chain_twoBlocks() public {
        _submitAndFinalize();

        address m2 = _registerMiner2("bob");
        uint256 nonce = _findWinningNonce(m2);
        vm.prank(m2);
        chain.submitShare(nonce);
        _rollPastWindow();

        HahaDecode.PublicValues memory pv = _validPv(2);
        chain.seal(2);
        chain.prove(2, abi.encode(pv), hex"deadbeef");

        assertEq(chain.tip(), 2, "two blocks");
        assertEq(chain.ownerOf(2), m2, "m2 minted block 2");
    }

    // ================= work formula (section 4.1) =================

    function test_work_formula_pow2_minus_1() public {
        // work = floor(2^256 / (h+1)). For h = 2^k - 1 (k >= 1), h+1 = 2^k divides 2^256
        // exactly, so floor(2^256/2^k) = 2^(256-k). The exact form must match (the naive
        // max/(h+1) is off by one here). Note h = 0 (k = 0) is excluded: work would be 2^256,
        // unrepresentable, but a zero share hash is unreachable (probability 2^-256).
        uint256 max = type(uint256).max;
        uint256[5] memory ks = [uint256(1), 8, 64, 128, 255];
        for (uint256 i = 0; i < ks.length; i++) {
            uint256 k = ks[i];
            bytes32 h = bytes32((uint256(1) << k) - 1);
            uint256 expected = uint256(1) << (256 - k);
            assertEq(_h().workOf(h), expected, "work(2^k - 1)");
            // The exact form equals the spec formula floor(2^256/(h+1)).
            assertEq((max - uint256(h)) / (uint256(h) + 1) + 1, expected, "exact form identity");
        }
    }

    function test_work_formula_arbitrary() public {
        // For non-power-of-two h+1, floor(2^256/(h+1)) == (max - h)/(h+1) + 1.
        uint256 max = type(uint256).max;
        uint256[3] memory hs = [uint256(1), uint256(12345), uint256(2) ** 200 + 7];
        for (uint256 i = 0; i < hs.length; i++) {
            uint256 h = hs[i];
            uint256 exact = (max - h) / (h + 1) + 1;
            assertEq(_h().workOf(bytes32(h)), exact, "work exact form");
        }
    }

    // ================= retarget (section 6.4) =================

    function test_retarget_overflow_drops_target() public {
        // oldTarget near 2^255, shareCount = 256 (> TARGET_SHARES=64): target must DROP to
        // oldTarget/4, not wrongly relax to 4x. Regression for the old overflow clamp bug.
        uint256 oldTarget = uint256(1) << 255; // MAX_TARGET
        uint256 got = _h().retarget(oldTarget, 256);
        assertEq(got, oldTarget / 4, "256 shares -> target / 4");
    }

    function test_retarget_single_share_relaxes() public {
        // shareCount = 1 <= 64 -> relax toward 4x. Near-overflow oldTarget must clamp to hi,
        // not panic.
        uint256 oldTarget = uint256(1) << 250;
        uint256 got = _h().retarget(oldTarget, 1);
        assertEq(got, oldTarget * 4, "1 share -> 4x");
    }

    function test_retarget_no_overflow_exact() public {
        // Non-overflow path: oldTarget small enough that mulDiv is exact.
        uint256 oldTarget = uint256(1) << 100;
        assertEq(_h().retarget(oldTarget, 64), oldTarget, "64 shares -> unchanged");
        assertEq(_h().retarget(oldTarget, 128), oldTarget / 2, "128 shares -> half");
        assertEq(_h().retarget(oldTarget, 32), oldTarget * 2, "32 shares -> double");
    }

    /// @dev A shared harness deployed with the same params as the test base, for pure-helper tests.
    function _h() internal returns (HahaChainHarness) {
        return new HahaChainHarness(
            address(mockAgent),
            address(verifier),
            0,
            address(aiRegistry),
            address(renderer),
            address(runner),
            address(tags),
            address(vault),
            WINDOW_BLOCKS,
            TARGET_SHARES,
            MAX_SHARE_SUBMISSIONS,
            INITIAL_TARGET,
            MIN_TARGET,
            MAX_TARGET,
            PENALTY_N
        );
    }
}
