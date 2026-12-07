// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {HahaChainTestBase} from "./HahaChainTestBase.sol";
import {HahaChain} from "../src/HahaChain.sol";
import {HahaChainVault} from "../src/HahaChainVault.sol";
import {HAHA} from "../src/HAHA.sol";
import {HahaConstants as C} from "../src/HahaConstants.sol";

/// @notice Vault tests: one-way HAT->HAHA swap, 44-HAHA raffle, slot table, invariants.
contract HahaChainVaultTest is HahaChainTestBase {
    function _approveAndSwapAll(uint256 n) internal {
        vm.prank(miner);
        chain.setApprovalForAll(address(vault), true);
        for (uint256 i = 1; i <= n; ++i) {
            vm.prank(miner);
            vault.swap(i, miner);
        }
    }

    // ---- swap ----

    function test_swap_mintsHAHA() public {
        _mineBlocks(1);
        uint16 score = chain.headerOf(1).score;
        uint256 expected = uint256(score) * 1e18;

        vm.prank(miner);
        chain.setApprovalForAll(address(vault), true);
        uint256 before = vault.HAHA_TOKEN().balanceOf(miner);
        vm.prank(miner);
        vault.swap(1, miner);
        uint256 after_ = vault.HAHA_TOKEN().balanceOf(miner);

        assertEq(after_ - before, expected, "minted score * 1e18");
    }

    function test_swap_movesNFTToVault() public {
        _mineBlocks(1);
        vm.prank(miner);
        chain.setApprovalForAll(address(vault), true);
        vm.prank(miner);
        vault.swap(1, miner);
        assertEq(chain.ownerOf(1), address(vault), "HAT now owned by vault");
        assertEq(vault.liveCount(), 1, "liveCount 1");
    }

    function test_swap_reverts_notOwner() public {
        _mineBlocks(1);
        vm.prank(makeAddr("other"));
        vm.expectRevert();
        vault.swap(1, makeAddr("other"));
    }

    // ---- draw ----

    function test_draw_commitsTicket() public {
        _mineBlocks(11);
        _approveAndSwapAll(11);

        HAHA haha = vault.HAHA_TOKEN();
        uint256 bal = haha.balanceOf(miner);
        vm.prank(miner);
        haha.approve(address(vault), bal);

        vm.prank(miner);
        uint256 ticketId = vault.draw(1, miner);
        assertEq(ticketId, 0, "first ticket id 0");
        assertEq(vault.reservedCount(), 1, "reserved 1");
    }

    function test_draw_reverts_vaultTooSmall() public {
        _mineBlocks(11);
        _approveAndSwapAll(11);
        HAHA haha = vault.HAHA_TOKEN();
        uint256 bal = haha.balanceOf(miner);
        vm.prank(miner);
        haha.approve(address(vault), bal);

        // available = liveCount - reserved = 11; need >= n + MIN_VAULT_FOR_DRAW(10) = 11.
        // n=2 -> need 12 -> revert.
        vm.prank(miner);
        vm.expectRevert(); // VaultTooSmall
        vault.draw(2, miner);
    }

    // ---- invariant: liveScoreSum == sum of vaulted scores ----

    function test_invariant_liveScoreSum() public {
        _mineBlocks(5);
        _approveAndSwapAll(5);
        // liveScoreSum should equal sum of scores of blocks 1..5
        uint256 expected = 0;
        for (uint256 i = 1; i <= 5; ++i) expected += chain.headerOf(i).score;
        assertEq(vault.liveScoreSum(), expected, "liveScoreSum == sum of scores");
    }
}
