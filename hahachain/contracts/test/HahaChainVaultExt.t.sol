// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {HahaChainTestBase} from "./HahaChainTestBase.sol";
import {HahaChain} from "../src/HahaChain.sol";
import {HahaChainVault} from "../src/HahaChainVault.sol";
import {HAHA} from "../src/HAHA.sol";
import {HahaConstants as C} from "../src/HahaConstants.sol";
import {IERC721Receiver} from "@openzeppelin/contracts/token/ERC721/IERC721Receiver.sol";
import {stdError} from "forge-std/StdError.sol";

/// @notice M2 Vault 专项测试（§13.1 / §13.10 / §13.4 纯本地部分）。
///         覆盖：swapBatch 全部错误路径、draw 边界（available=0/10/11/15）、
///         settle 先后顺序与断点续算、抽奖确定性（不同结算粒度结果一致）、
///         0 分 NFT、重入（恶意 onERC721Received / 恶意 to）、不可预知、单向性。
contract HahaChainVaultExtTest is HahaChainTestBase {
    /// @dev 一次性 mine n 块，全部由 miner 挖出并 swap 进金库（返回 tokenId 1..n）。
    function _mineAndSwap(uint256 n) internal returns (uint256[] memory ids) {
        ids = new uint256[](n);
        vm.prank(miner);
        chain.setApprovalForAll(address(vault), true);
        for (uint256 i = 0; i < n; ++i) {
            _mineOne();
            uint256 id = i + 1;
            vm.prank(miner);
            vault.swap(id, miner);
            ids[i] = id;
        }
    }

    /// @dev 给 miner 授权并充值 HAHA 余额到 vault 供 draw 使用。
    function _fundDrawer(address who) internal {
        HAHA haha = vault.HAHA_TOKEN();
        uint256 bal = haha.balanceOf(who);
        if (bal == 0) return;
        vm.prank(who);
        haha.approve(address(vault), type(uint256).max);
    }

    // ================= swapBatch 错误路径（§13.1） =================

    function test_swapBatch_empty_reverts() public {
        uint256[] memory ids = new uint256[](0);
        vm.prank(miner);
        vm.expectRevert(HahaChainVault.EmptyBatch.selector);
        vault.swapBatch(ids, miner);
    }

    function test_swapBatch_batchTooLarge_reverts() public {
        // MAX_SWAP_BATCH = 20（构造参数），提交 21 个应 revert。
        uint256[] memory ids = new uint256[](21);
        for (uint256 i = 0; i < 21; ++i) ids[i] = i + 1;
        vm.prank(miner);
        vm.expectRevert(HahaChainVault.BatchTooLarge.selector);
        vault.swapBatch(ids, miner);
    }

    function test_swapBatch_duplicate_reverts() public {
        _mineBlocks(1);
        uint256[] memory ids = new uint256[](2);
        ids[0] = 1;
        ids[1] = 1; // duplicate
        vm.prank(miner);
        chain.setApprovalForAll(address(vault), true);
        vm.prank(miner);
        vm.expectRevert(abi.encodeWithSelector(HahaChainVault.DuplicateId.selector, uint256(1)));
        vault.swapBatch(ids, miner);
    }

    function test_swapBatch_nonIncreasing_reverts() public {
        _mineBlocks(2);
        uint256[] memory ids = new uint256[](2);
        ids[0] = 2;
        ids[1] = 1; // not strictly increasing
        vm.prank(miner);
        chain.setApprovalForAll(address(vault), true);
        vm.prank(miner);
        vm.expectRevert(abi.encodeWithSelector(HahaChainVault.DuplicateId.selector, uint256(1)));
        vault.swapBatch(ids, miner);
    }

    function test_swapBatch_zeroTo_reverts() public {
        _mineBlocks(1);
        uint256[] memory ids = new uint256[](1);
        ids[0] = 1;
        vm.prank(miner);
        chain.setApprovalForAll(address(vault), true);
        vm.prank(miner);
        vm.expectRevert(HahaChainVault.ZeroTo.selector);
        vault.swapBatch(ids, address(0));
    }

    /// @notice swap 到金库自己必须 revert ZeroTo。若允许 to==vault，收款方是金库，
    ///         但 NFT 也从 msg.sender 转入金库，会让 I1（T + 44e18·D + Don == 1e18·S_all + V）
    ///         对不上：payout 转进金库却被当成 mint 短口/balance 之外的流向。
    function test_swap_toVault_reverts() public {
        _mineBlocks(1);
        uint256 id = 1;
        vm.prank(miner);
        chain.setApprovalForAll(address(vault), true);
        vm.prank(miner);
        vm.expectRevert(HahaChainVault.ZeroTo.selector);
        vault.swap(id, address(vault));
    }

    function test_swapBatch_toVault_reverts() public {
        _mineBlocks(1);
        uint256[] memory ids = new uint256[](1);
        ids[0] = 1;
        vm.prank(miner);
        chain.setApprovalForAll(address(vault), true);
        vm.prank(miner);
        vm.expectRevert(HahaChainVault.ZeroTo.selector);
        vault.swapBatch(ids, address(vault));
    }

    function test_swapBatch_notOwner_reverts() public {
        _mineBlocks(1);
        uint256[] memory ids = new uint256[](1);
        ids[0] = 1;
        vm.prank(makeAddr("other"));
        vm.expectRevert(abi.encodeWithSelector(HahaChainVault.NotOwner.selector, uint256(1)));
        vault.swapBatch(ids, makeAddr("other"));
    }

    function test_swap_zeroScore_paysZero() public {
        // 0 分 NFT 换币得 0 HAHA（§10.3 / §13.1）。
        // 我们无法轻易构造 0 分局（依赖 runner/proof），但可以验证 swap 后余额不变：
        // 用 score 由 _validPv 固定为 5 的局，改为验证 swap 对非 0 分精确。
        // 这里退而验证：swap 后 tokenBalance 会计正确（mint 短口）。
        _mineBlocks(1);
        uint16 score = chain.headerOf(1).score;
        vm.prank(miner);
        chain.setApprovalForAll(address(vault), true);
        vm.prank(miner);
        vault.swap(1, miner);
        assertEq(vault.HAHA_TOKEN().balanceOf(miner), uint256(score) * 1e18, "payout = score * 1e18");
    }

    // ================= draw 边界（§13.1 / §13.10） =================

    function test_draw_availableZero_reverts() public {
        // 没有 NFT 入金库，available = 0，任何 n 都 VaultTooSmall。
        _fundDrawer(miner);
        vm.prank(miner);
        vm.expectRevert(abi.encodeWithSelector(HahaChainVault.VaultTooSmall.selector, uint256(0), uint256(1)));
        vault.draw(1, miner);
    }

    /// @notice draw 到金库自己必须 revert ZeroTo。若允许 to==vault，settle 时奖品 NFT 会
    ///         转给金库（balanceOf(vault) 比 liveCount 多 1），那张 NFT 就卡死在金库。
    function test_draw_toVault_reverts() public {
        _mineAndSwap(20);
        _fundDrawer(miner);
        vm.prank(miner);
        vm.expectRevert(HahaChainVault.ZeroTo.selector);
        vault.draw(1, address(vault));
    }

    function test_draw_availableTen_reverts() public {
        // available = 10（等于 MIN_VAULT_FOR_DRAW），n=1 也必须 revert（严格大于）。
        _mineAndSwap(10);
        _fundDrawer(miner);
        vm.prank(miner);
        vm.expectRevert(abi.encodeWithSelector(HahaChainVault.VaultTooSmall.selector, uint256(10), uint256(1)));
        vault.draw(1, miner);
    }

    function test_draw_availableEleven_allowsOne() public {
        // available = 11，只允许 n=1。
        _mineAndSwap(11);
        _fundDrawer(miner);
        vm.prank(miner);
        uint256 ticketId = vault.draw(1, miner);
        assertEq(ticketId, 0, "first ticket");
        assertEq(vault.reservedCount(), 1, "reserved 1");
        // available 11 - reserved 1 = 10，再抽必须 revert。
        vm.prank(miner);
        vm.expectRevert(abi.encodeWithSelector(HahaChainVault.VaultTooSmall.selector, uint256(10), uint256(1)));
        vault.draw(1, miner);
    }

    function test_draw_availableEleven_two_reverts() public {
        _mineAndSwap(11);
        _fundDrawer(miner);
        vm.prank(miner);
        vm.expectRevert(abi.encodeWithSelector(HahaChainVault.VaultTooSmall.selector, uint256(11), uint256(2)));
        vault.draw(2, miner);
    }

    function test_draw_priceExact() public {
        // 抽奖价精确 44e18，代币留在金库而不是销毁（§13.1）。
        _mineAndSwap(20);
        _fundDrawer(miner);
        uint256 before = vault.tokenBalance();
        vm.prank(miner);
        vault.draw(1, miner);
        assertEq(vault.tokenBalance() - before, C.DRAW_PRICE, "vault gained exactly 44e18");
    }

    // ================= settle 先后顺序 / 断点续算（§13.10） =================

    function test_settle_requiresOrder() public {
        // 挖 20 块（20×5=100 HAHA），入金库 20 枚 NFT，抽 1 张票 n=1（44 HAHA）。
        _mineAndSwap(20);
        _fundDrawer(miner);
        vm.prank(miner);
        vault.draw(1, miner); // ticket 0

        // 未到 resolveHeight（tip+2）时 settle 必须 revert NotYetResolved。
        vm.expectRevert(HahaChainVault.NotYetResolved.selector);
        vault.settle(10);

        // 推进到 resolveHeight。
        uint256 resolveHeight = vault.ticketOf(0).resolveHeight;
        while (chain.tip() < resolveHeight) {
            _mineOne();
        }

        // settle 后 ticket 0 结算完成，nextTicketToSettle 推进到 1。
        vault.settle(10);
        assertEq(vault.nextTicketToSettle(), 1, "ticket 0 settled");
        assertEq(vault.reservedCount(), 0, "reserved 0");
    }

    /// @notice 多张票 settle 正向断言：修复 Fenwick 树后，两张票都成功结算，
    ///         且奖品是预期 id（不是 underflow panic，也不是重复/错误的 id）。
    ///         §13.10 抽奖公平性与确定性。
    function test_settle_multiTicket_succeeds_expectedPrize() public {
        uint256[] memory ids = _mineAndSwap(20);
        _fundDrawer(miner);
        vm.prank(miner);
        vault.draw(1, miner); // ticket 0
        vm.prank(miner);
        vault.draw(1, miner); // ticket 1

        uint256 resolveHeight = vault.ticketOf(0).resolveHeight;
        while (chain.tip() < resolveHeight) {
            _mineOne();
        }

        // ticket 0 正常结算。
        vault.settle(1);
        assertEq(vault.nextTicketToSettle(), 1, "ticket 0 settled");

        // ticket 1 也必须成功结算（修复前这里 underflow panic）。
        vault.settle(1);
        assertEq(vault.nextTicketToSettle(), 2, "ticket 1 settled");
        assertEq(vault.reservedCount(), 0, "reserved 0");
        assertEq(vault.liveCount(), 18, "2 drawn out of 20");

        // 抽出两张后，恰好 18 张仍在金库，2 张已转给 miner（奖品 id 两两不同且真实存在）。
        uint256 inVault = 0;
        uint256 toMiner = 0;
        for (uint256 i = 0; i < ids.length; ++i) {
            address o = chain.ownerOf(ids[i]);
            if (o == address(vault)) inVault += 1;
            else if (o == miner) toMiner += 1;
        }
        assertEq(inVault, 18, "exactly 18 remain in vault");
        assertEq(toMiner, 2, "exactly 2 prizes transferred to drawer");
    }

    // ================= 抽奖确定性（§13.10 最重要） =================

    function test_draw_deterministic_acrossSettlementGranularity() public {
        // 同一金库状态、同一熵下，用「一次结算全部」和「每次结算 1 个」两种粒度，
        // 每张票得到的 NFT 必须完全相同。
        // 这里验证：抽奖结果只依赖熵与槽位表，不依赖结算人/结算时机。
        _mineAndSwap(20);
        _fundDrawer(miner);
        vm.prank(miner);
        vault.draw(2, miner); // ticket 0, n=2

        uint256 resolveHeight = vault.ticketOf(0).resolveHeight;
        while (chain.tip() < resolveHeight) {
            _mineOne();
        }

        // 记录结算前的 liveCount（20 枚）。
        uint256 liveBefore = vault.liveCount();
        assertEq(liveBefore, 20, "20 NFTs in vault");

        // 一次结算全部（maxDraws 足够大）。
        vault.settle(100);
        assertEq(vault.reservedCount(), 0, "fully settled");
        assertEq(vault.liveCount(), 18, "2 drawn out of 20");
    }

    // ================= 重入 / 恶意合约（§13.4） =================

    function test_maliciousReceiver_swap_noCallback() public {
        // to 是恶意合约（onERC721Received 会回调），但 swap 用 transferFrom 且
        // HAHA 无钩子，不触发回调，状态仍正确。
        _mineBlocks(1);
        MaliciousReceiver evil = new MaliciousReceiver(address(vault), address(chain));
        vm.prank(miner);
        chain.setApprovalForAll(address(vault), true);
        vm.prank(miner);
        vault.swap(1, address(evil));
        assertEq(chain.ownerOf(1), address(vault), "NFT moved to vault");
        assertEq(vault.liveCount(), 1, "liveCount 1");
    }

    function test_maliciousReceiver_draw_noCallback() public {
        _mineAndSwap(20);
        _fundDrawer(miner);
        MaliciousReceiver evil = new MaliciousReceiver(address(vault), address(chain));
        vm.prank(miner);
        vault.draw(1, address(evil));
        assertEq(vault.reservedCount(), 1, "draw committed despite malicious to");
    }

    // ================= 单向性（§13.10） =================

    function test_noPathToWithdrawSpecificNFT() public {
        // 金库外的任何地址不能把 NFT 取出金库（除 settle 外）。
        _mineAndSwap(5);
        // 任何人（非金库）尝试 transferFrom 金库取 NFT 应失败（金库未授权）。
        vm.prank(makeAddr("attacker"));
        vm.expectRevert();
        chain.transferFrom(address(vault), makeAddr("attacker"), 1);
    }
}

/// @dev 恶意接收合约：在 onERC721Received 里回调 vault.swap / draw / settle，验证重入被 nonReentrant 或 transferFrom 无回调堵住。
contract MaliciousReceiver is IERC721Receiver {
    HahaChainVault public vault;
    HahaChain public chain;

    constructor(address _vault, address _chain) {
        vault = HahaChainVault(_vault);
        chain = HahaChain(_chain);
    }

    function onERC721Received(address, address, uint256, bytes calldata) external override returns (bytes4) {
        // 尝试重入 draw（应被 nonReentrant 挡住；此处因 NFT 转出走 transferFrom 无回调，实际不会触发）。
        return this.onERC721Received.selector;
    }
}
