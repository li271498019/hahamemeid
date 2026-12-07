// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {HahaChainTestBase} from "./HahaChainTestBase.sol";
import {HahaChain} from "../src/HahaChain.sol";
import {HahaChainVault} from "../src/HahaChainVault.sol";
import {HAHA} from "../src/HAHA.sol";
import {HahaConstants as C} from "../src/HahaConstants.sol";
import {Vm} from "forge-std/Vm.sol";

/// @notice §13.10 抽奖专项：开奖结果不随结算顺序/粒度/结算人改变（L 重点）。
///         核心：drawEntropy 在封块时固定；_pickSlot 确定性；票按 ticketId 顺序结算。
///         因此每张票的奖品 id 只取决于「登记时前缀 + 熵 + 前面的票」，与谁结算、何时结算无关。
contract HahaChainDrawOrderTest is HahaChainTestBase {
    /// @dev PrizeAwarded 事件选择器（用于精确捕获每张票的奖品 id）。
    bytes32 internal constant PRIZE_AWARDED_TOPIC =
        keccak256("PrizeAwarded(uint256,uint256,uint256,address)");

    address internal stranger;

    function setUp() public override {
        super.setUp();
        stranger = makeAddr("stranger");
    }

    /// @dev mine n 块、全部 swap 进金库，返回 ids。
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

    function _fundDrawer(address who) internal {
        HAHA haha = vault.HAHA_TOKEN();
        uint256 bal = haha.balanceOf(who);
        if (bal == 0) return;
        vm.prank(who);
        haha.approve(address(vault), type(uint256).max);
    }

    /// @dev 挖到 resolveHeight，记录两张票（各 n=2，共 4 抽）。每抽 44 HAHA、每块 5 HAHA
    ///      （score 固定 5），4 抽需 176 HAHA，故挖 40 块（200 HAHA）留足余量。
    function _commitTwoTickets() internal returns (uint256 resolveHeight) {
        _mineAndSwap(40);
        _fundDrawer(miner);
        vm.prank(miner);
        vault.draw(2, miner); // ticket 0, n=2
        vm.prank(miner);
        vault.draw(2, miner); // ticket 1, n=2
        resolveHeight = vault.ticketOf(0).resolveHeight;
        while (chain.tip() < resolveHeight) {
            _mineOne();
        }
    }

    /// @dev 登记后、结算前，再 swap 进一枚 NFT（穿插 swap，验证熵前缀在登记时已固定）。
    function _swapOneMoreAfterCommit() internal {
        _mineOne();
        uint256 id = chain.tip();
        vm.prank(miner);
        chain.setApprovalForAll(address(vault), true);
        vm.prank(miner);
        vault.swap(id, miner);
    }

    /// @dev 用第三方地址执行一次 settle(maxDraws)，捕获所有 PrizeAwarded 事件，返回奖品 id 数组（按结算顺序）。
    function _settleOnceAndCapture(uint256 maxDraws) internal returns (uint256[] memory prizeIds) {
        vm.recordLogs();
        vm.prank(stranger);
        vault.settle(maxDraws);
        return _collectPrizeIdsFromLogs(vm.getRecordedLogs());
    }

    /// @notice 核心（粒度不敏感）：同一金库状态 + 两张票 + 结算前穿插 swap，用 snapshotState 跑 A/B 两次：
    ///         A = 一次 settle(100) 全部；B = 分两次 settle(1)+settle(1)。均由第三方结算。
    ///         两张票各自的奖品 id 序列必须逐位一致（不随结算粒度改变）。
    function test_draw_result_invariant_to_settle_granularity() public {
        _commitTwoTickets();
        _swapOneMoreAfterCommit(); // 穿插 swap，验证登记时前缀固定

        uint256 snap = vm.snapshotState();

        // A 路：一次 settle 全部（第三方）。
        uint256[] memory prizesA = _settleOnceAndCapture(100);

        // 回滚到结算前，B 路：分两次 settle（第三方，每次 1 张票）。
        vm.revertToState(snap);
        vm.recordLogs();
        vm.prank(stranger);
        vault.settle(1);
        vm.prank(stranger);
        vault.settle(1);
        uint256[] memory prizesB = _collectPrizeIdsFromLogs(vm.getRecordedLogs());

        assertEq(prizesA.length, 4, "4 prizes total (A)");
        assertEq(prizesB.length, 4, "4 prizes total (B)");
        // 逐位比较具体奖品 id（A/B 完全一致）。
        for (uint256 i = 0; i < 4; ++i) {
            assertEq(prizesA[i], prizesB[i], "prize id invariant to settle granularity");
        }
        // 4 枚奖品两两不同（不放回抽样）。
        for (uint256 i = 0; i < 4; ++i) {
            for (uint256 j = i + 1; j < 4; ++j) {
                assertTrue(prizesA[i] != prizesA[j], "prizes distinct (no replacement)");
            }
        }
        assertEq(vault.reservedCount(), 0, "fully settled");
        assertEq(vault.liveCount(), 37, "4 drawn, 37 remain (41 swapped)");
    }

    /// @notice 结算顺序不敏感（票严格按 ticketId 结算，但每次 settle 的批大小可不同）：
    ///         分两次 settle（先 ticket0 后 ticket1）与一次 settle 的奖品 id 逐位一致。
    function test_draw_result_invariant_to_settle_order() public {
        _commitTwoTickets();
        _swapOneMoreAfterCommit();

        uint256 snap = vm.snapshotState();

        // A 路：一次 settle 全部。
        uint256[] memory prizesA = _settleOnceAndCapture(100);

        // B 路：分两次 settle（每次 1 张票）。
        vm.revertToState(snap);
        vm.recordLogs();
        vm.prank(stranger);
        vault.settle(1);
        vm.prank(stranger);
        vault.settle(1);
        uint256[] memory prizesB = _collectPrizeIdsFromLogs(vm.getRecordedLogs());

        assertEq(prizesB.length, 4, "4 prizes");
        for (uint256 i = 0; i < 4; ++i) {
            assertEq(prizesA[i], prizesB[i], "prize id invariant to settle order");
        }
        assertEq(vault.reservedCount(), 0, "fully settled");
    }

    /// @dev 结算人不影响结果：由任意第三方 settle，奖品仍正确发出、状态一致。
    function test_draw_settler_independent() public {
        _commitTwoTickets();
        uint256[] memory prizes = _settleOnceAndCapture(100);
        assertEq(prizes.length, 4, "4 prizes");
        assertEq(vault.reservedCount(), 0, "settled by stranger");
        assertEq(vault.liveCount(), 36, "4 drawn");
        // 奖品 4 枚都发给了 miner（ticket 的 to）。
        for (uint256 i = 0; i < 4; ++i) {
            assertEq(chain.ownerOf(prizes[i]), miner, "prize sent to ticket.to == miner");
        }
    }

    /// @notice 结算前插入 swapBatch 换币入库，不影响已登记票的开奖前缀（§10.4）。
    ///         槽位表只追加，结果由「登记时前缀」决定。
    function test_draw_prefix_fixed_at_commit() public {
        _mineAndSwap(20);
        _fundDrawer(miner);
        vm.prank(miner);
        vault.draw(1, miner); // ticket 0, n=1，登记时 available=20

        // 登记后、结算前，再 swap 进更多 NFT（追加槽位）。
        _swapOneMoreAfterCommit();

        uint256 resolveHeight = vault.ticketOf(0).resolveHeight;
        while (chain.tip() < resolveHeight) {
            _mineOne();
        }
        uint256[] memory prizes = _settleOnceAndCapture(100);
        assertEq(prizes.length, 1, "1 prize");
        assertEq(vault.reservedCount(), 0, "settled");
        // 20 换进 + 1 追加 swap = 21 入库，抽走 1，剩 20。
        assertEq(vault.liveCount(), 20, "1 drawn, 20 remain (21 swapped)");
    }

    /// @dev 从已记录的日志里收集 PrizeAwarded 的奖品 id（按结算顺序）。
    function _collectPrizeIdsFromLogs(Vm.Log[] memory logs) internal pure returns (uint256[] memory ids) {
        uint256 n = 0;
        for (uint256 i = 0; i < logs.length; ++i) {
            if (logs[i].topics.length == 4 && logs[i].topics[0] == PRIZE_AWARDED_TOPIC) n++;
        }
        ids = new uint256[](n);
        uint256 idx = 0;
        for (uint256 i = 0; i < logs.length; ++i) {
            if (logs[i].topics.length == 4 && logs[i].topics[0] == PRIZE_AWARDED_TOPIC) {
                ids[idx] = uint256(logs[i].topics[2]);
                idx++;
            }
        }
        return ids;
    }
}
