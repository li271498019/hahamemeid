// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {HahaChainTestBase} from "./HahaChainTestBase.sol";
import {HahaChain} from "../src/HahaChain.sol";
import {HahaConstants as C} from "../src/HahaConstants.sol";

/// @notice Unit tests for HahaChain: construction, .ai gate, share submission, window.
///         Difficulty retarget and finalize (proof) are covered in HahaChainFinalize.t.sol.
contract HahaChainTest is HahaChainTestBase {
    // ================= Construction =================

    function test_constructor_initialState() public view {
        assertEq(chain.tip(), 0, "tip should be 0 at genesis");
        assertEq(chain.MODEL_HASH(), C.MODEL_HASH, "model hash");
        assertEq(chain.GENESIS_SEED(), C.GENESIS_SEED, "genesis seed");
        assertEq(chain.WINDOW_BLOCKS(), WINDOW_BLOCKS, "window blocks");
        assertEq(chain.TARGET_SHARES(), TARGET_SHARES, "target shares");
        assertEq(chain.INITIAL_TARGET(), INITIAL_TARGET, "initial target");
    }

    function test_constructor_firstWindow() public view {
        (uint256 height, bytes32 prev, bytes32 seed, uint64 start, uint64 end, uint256 target,,,,,,,,) =
            chain.currentWindow();
        assertEq(height, 1, "first window height 1");
        assertEq(prev, bytes32(0), "genesis prev block hash 0");
        assertEq(seed, C.GENESIS_SEED, "genesis seed");
        assertEq(target, INITIAL_TARGET, "initial target");
        assertEq(uint256(end) - uint256(start), WINDOW_BLOCKS, "window span");
    }

    function test_frozenConstants() public pure {
        // Assert the production frozen values (section 16.1) are encoded correctly.
        assertEq(C.INITIAL_TARGET, 1 << 232, "INITIAL_TARGET = 2^232");
        assertEq(C.MIN_TARGET, 1 << 32, "MIN_TARGET = 2^32");
        assertEq(C.MAX_TARGET, 1 << 255, "MAX_TARGET = 2^255");
        assertEq(C.WINDOW_BLOCKS, 1333, "WINDOW_BLOCKS");
        assertEq(C.TARGET_SHARES, 64, "TARGET_SHARES");
        assertEq(C.MAX_SHARE_SUBMISSIONS, 256, "MAX_SHARE_SUBMISSIONS");
        assertEq(C.PENALTY_N, 32, "PENALTY_N");
        assertEq(C.DRAW_PRICE, 44e18, "DRAW_PRICE");
        assertEq(C.MIN_VAULT_FOR_DRAW, 10, "MIN_VAULT_FOR_DRAW");
        assertEq(C.MAX_DRAW_BATCH, 20, "MAX_DRAW_BATCH");
        assertEq(C.MAX_DRAWS_PER_HEIGHT, 100, "MAX_DRAWS_PER_HEIGHT");
        assertEq(C.MAX_STEPS, 12600, "MAX_STEPS");
        assertEq(C.IN_DIM, 153, "IN_DIM");
        assertEq(C.H1, 96, "H1");
        assertEq(C.H2, 56, "H2");
        assertEq(C.OUT, 4, "OUT");
        assertEq(C.PARAMS, 20444, "PARAMS");
    }

    function test_constructor_reverts_zeroRunner() public {
        vm.expectRevert(bytes("HahaChain: runner has no code"));
        new HahaChain(
            address(mockAgent),
            address(verifier),
            0,
            address(aiRegistry),
            address(renderer),
            address(0),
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

    function test_constructor_reverts_rendererWithoutCode() public {
        vm.expectRevert(bytes("HahaChain: renderer has no code"));
        new HahaChain(
            address(mockAgent),
            address(verifier),
            0,
            address(aiRegistry),
            address(0xBEEF),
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

    function test_constructor_reverts_badModelHash() public {
        MockBadAgent bad = new MockBadAgent();
        vm.expectRevert("HahaChain: bad model hash");
        new HahaChain(
            address(bad),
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

    // ================= .ai gate =================

    function test_isEligibleMiner_ok() public view {
        (bool ok, bytes32 aiId, string memory handle) = chain.isEligibleMiner(miner);
        assertTrue(ok, "miner should be eligible");
        assertEq(handle, minerHandle, "handle");
        assertEq(aiId, keccak256(bytes(minerHandle)), "aiId = keccak(handle)");
    }

    function test_isEligibleMiner_noHandle() public {
        address nobody = makeAddr("nobody");
        (bool ok,,) = chain.isEligibleMiner(nobody);
        assertFalse(ok, "nobody should not be eligible");
    }

    function test_submitShare_reverts_nonAiHolder() public {
        address nobody = makeAddr("nobody");
        vm.prank(nobody);
        vm.expectRevert(abi.encodeWithSelector(HahaChain.NotAiHolder.selector, nobody));
        chain.submitShare(0);
    }

    function test_submitShare_reverts_handleMismatch() public {
        address m = makeAddr("mismatch");
        aiRegistry.registerWithMismatchedOwnerOfHandle(m, "bob", makeAddr("other"));
        vm.prank(m);
        vm.expectRevert(abi.encodeWithSelector(HahaChain.NotAiHolder.selector, m));
        chain.submitShare(0);
    }

    function test_submitShare_reverts_ownerOfMismatch() public {
        address m = makeAddr("mismatch2");
        aiRegistry.registerWithMismatchedOwnerOf(m, "carol", makeAddr("other"));
        vm.prank(m);
        vm.expectRevert(abi.encodeWithSelector(HahaChain.NotAiHolder.selector, m));
        chain.submitShare(0);
    }

    // ================= Share submission (PoW) =================

    function test_submitShare_aboveTarget_reverts() public {
        uint256 nonce = _findNonceAboveTarget();
        vm.prank(miner);
        vm.expectRevert(HahaChain.AboveTarget.selector);
        chain.submitShare(nonce);
    }

    function test_submitShare_belowTarget_ok() public {
        uint256 nonce = _findWinningNonce();
        vm.prank(miner);
        chain.submitShare(nonce);

        (,,,,, uint256 target, uint32 shareCount, address bestMiner,,,,,,) = chain.currentWindow();
        assertEq(shareCount, 1, "one share recorded");
        assertEq(bestMiner, miner, "best miner set");
        assertEq(target, INITIAL_TARGET, "target unchanged on submit");
    }

    function test_submitShare_duplicate_reverts() public {
        uint256 nonce = _findWinningNonce();
        vm.prank(miner);
        chain.submitShare(nonce);
        vm.prank(miner);
        vm.expectRevert(); // ShareAlreadyUsed
        chain.submitShare(nonce);
    }

    function test_submitShare_windowClosed_reverts() public {
        // A non-empty window (shareCount > 0) past its end is closed: it must be finalized
        // (sealed), not accept more shares. Empty windows lazily extend (§6.3) instead.
        uint256 nonce = _findWinningNonce();
        vm.prank(miner);
        chain.submitShare(nonce); // shareCount -> 1
        _rollPastWindow(); // block.number -> end + 1
        vm.prank(miner);
        vm.expectRevert(HahaChain.WindowClosed.selector);
        chain.submitShare(nonce + 1);
    }

    function test_submitShare_updatesBestOnLowerEff() public {
        // Submit two winning shares from different miners; the lower-eff one should win.
        address m2 = _registerMiner2("bob");
        uint256 n1 = _findWinningNonce(miner);
        uint256 n2 = _findWinningNonce(m2);
        vm.prank(miner);
        chain.submitShare(n1);
        vm.prank(m2);
        chain.submitShare(n2);

        (,,,,,,, address bestMiner,,,,,,) = chain.currentWindow();
        // bestMiner is whichever produced the smaller effective hash.
        bytes32 h1 = chain.shareHash(1, bytes32(0), miner, n1);
        bytes32 h2 = chain.shareHash(1, bytes32(0), m2, n2);
        address expected = uint256(h1) < uint256(h2) ? miner : m2;
        assertEq(bestMiner, expected, "best miner = lowest hash");
    }

    // ================= ERC-721 vault guard (section 10.8 / 11.16) =================

    /// @notice 直接转 NFT 进金库必须 revert TransferToVaultOnlyViaSwap。
    ///         只有 vault 自己（swapBatch 的 transferFrom）能把 NFT 转进金库，
    ///         持有者即使授权了也不能直接 transferFrom 进金库（否则账外 NFT 破坏 I5）。
    function test_transferToVault_direct_reverts() public {
        _mineBlocks(1);
        uint256 id = 1;
        assertEq(chain.ownerOf(id), miner, "miner owns block 1 NFT");

        // miner 授权给 vault，然后直接 transferFrom 进 vault —— 必须被拒。
        vm.startPrank(miner);
        chain.setApprovalForAll(address(vault), true);
        vm.expectRevert(HahaChain.TransferToVaultOnlyViaSwap.selector);
        chain.transferFrom(miner, address(vault), id);
        vm.stopPrank();

        // NFT 仍在 miner 手中。
        assertEq(chain.ownerOf(id), miner, "NFT not moved");
    }

    /// @notice 正常 swap 路径（vault 自己 transferFrom）能成功转进金库，不被误伤。
    function test_transferToVault_viaSwap_ok() public {
        _mineBlocks(1);
        uint256 id = 1;
        vm.prank(miner);
        chain.setApprovalForAll(address(vault), true);
        vm.prank(miner);
        vault.swap(id, miner);
        assertEq(chain.ownerOf(id), address(vault), "swapped NFT now in vault");
        assertEq(vault.liveCount(), 1, "vault liveCount == 1");
    }

    // ================= Helpers =================

    function _findWinningNonce() internal view returns (uint256) {
        return _findWinningNonce(miner);
    }

    function _findNonceAboveTarget() internal view returns (uint256) {
        (uint256 height,, uint256 target,) = _window();
        bytes32 prev = _prevHash();
        for (uint256 nonce = 0; nonce < 5000; ++nonce) {
            bytes32 h = keccak256(abi.encode(C.DOMAIN_SHARE, block.chainid, address(chain), height, prev, miner, nonce));
            if (uint256(h) >= target) return nonce;
        }
        revert("no above-target nonce found");
    }
}

contract MockBadAgent {
    function infer(bytes calldata) external pure returns (int256, int256, int256, int256) {
        return (int256(0), int256(0), int256(0), int256(0));
    }

    function modelHash() external pure returns (bytes32) {
        return bytes32(uint256(1)); // wrong hash
    }
}
