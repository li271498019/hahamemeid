// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {HahaChainTestBase} from "./HahaChainTestBase.sol";
import {VaultDiag} from "./mocks/VaultDiag.sol";

/// @notice Fenwick 树修复专项测试（B 在 PR #176 决策的修法）。
///         §13.10：抽奖公平性与确定性。覆盖：
///         1) 随机 append/remove 序列后，对所有 i 断言 _fenwickSum(i) == 朴素前缀计数；
///         2) 同一状态 + 同一熵 → 同一 _pickSlot 结果（确定性）；
///         3) O(1) 定位（_slotIndexPlusOne）正确性：remove 后再 remove 应 revert。
contract HahaChainVaultFenwickTest is HahaChainTestBase {
    VaultDiag internal diag;

    function setUp() public override {
        super.setUp();
        diag = new VaultDiag(address(chain), 20);
    }

    /// @dev 朴素前缀计数：前 idx 个槽里 id != 0 的个数（O(n)，只用于对账）。
    function _naivePrefix(uint256 idx) internal view returns (uint256) {
        uint256 c = 0;
        uint256 n = diag.diagSlotsLength();
        for (uint256 i = 1; i <= idx && i <= n; ++i) {
            if (diag.diagSlotId(i - 1) != 0) c += 1;
        }
        return c;
    }

    /// @notice Fuzz：随机 append/remove 序列后，Fenwick 前缀和与朴素计数逐位一致。
    function testFuzz_fenwick_prefix_matches_naive(uint256 seed) public {
        // 伪随机序列：用 seed 派生操作。上限约束到合理规模避免 O(n^2) 过重。
        uint256 n = 1 + (seed % 40); // 1..40 次 append
        uint256[] memory appended = new uint256[](n);
        for (uint256 i = 0; i < n; ++i) {
            uint256 id = 1 + i; // id 递增，score 随意
            diag.diagAppendSlot(id, uint16(i % 65536));
            appended[i] = id;
        }

        // 随机删掉其中一部分（seed 决定删哪些，隔一个删一个地打散）。
        for (uint256 i = 0; i < n; ++i) {
            if ((seed >> (i % 256)) & 1 == 1) {
                diag.diagRemoveSlot(appended[i]);
            }
        }

        // 对所有 i 断言 Fenwick 前缀和 == 朴素计数。
        uint256 m = diag.diagSlotsLength();
        for (uint256 i = 1; i <= m; ++i) {
            assertEq(diag.diagFenwickSum(i), _naivePrefix(i), "prefix mismatch");
        }
        // 总占用数也必须一致（full range）。
        assertEq(diag.diagFenwickSum(m), _naivePrefix(m), "total occupied mismatch");
    }

    /// @notice 确定性：同一状态 + 同一 j → _pickSlot 返回同一 id（读两次一致）。
    ///         （B 在 PR #178 建议：加上 seed 派生的随机删除，覆盖有空槽时的 _pickSlot。）
    function testFuzz_pickSlot_deterministic(uint256 seed) public {
        uint256 n = 1 + (seed % 30);
        for (uint256 i = 0; i < n; ++i) {
            diag.diagAppendSlot(1 + i, uint16(i));
        }
        // seed 派生随机删除：制造空槽后，_pickSlot 仍须确定且正确跳过空槽。
        uint256[] memory appended = new uint256[](n);
        for (uint256 i = 0; i < n; ++i) appended[i] = 1 + i;
        for (uint256 i = 0; i < n; ++i) {
            if ((seed >> (i % 256)) & 1 == 1) {
                diag.diagRemoveSlot(appended[i]);
            }
        }
        uint256 occupied = _naivePrefix(diag.diagSlotsLength());
        if (occupied == 0) return;

        uint256 j = seed % occupied;
        uint256 a = diag.diagPickSlot(j);
        uint256 b = diag.diagPickSlot(j);
        assertEq(a, b, "pickSlot not deterministic");
        assertTrue(a != 0, "picked a non-existent slot");
    }

    /// @notice _pickSlot 依次抽出全部占用槽，抽出的 id 两两不同且都在原集合中。
    function test_pickSlot_iterates_all_occupied() public {
        uint256 n = 8;
        uint256[] memory ids = new uint256[](n);
        for (uint256 i = 0; i < n; ++i) {
            uint256 id = 100 + i;
            ids[i] = id;
            diag.diagAppendSlot(id, uint16(i));
        }
        // 依次抽出 0..n-1。
        for (uint256 j = 0; j < n; ++j) {
            uint256 id = diag.diagPickSlot(j);
            assertEq(id, ids[j], "should pick in slot order");
        }
    }

    /// @notice O(1) 定位正确性：删除已删的 id 必须 revert（而非线性扫描找不到也返回）。
    function test_removeSlot_twice_reverts() public {
        diag.diagAppendSlot(7, 5);
        diag.diagRemoveSlot(7);
        vm.expectRevert("slot not found");
        diag.diagRemoveSlot(7);
    }

    /// @notice 删除后槽位腾空，后续 append 追加新槽（不复用空槽）、前缀和仍正确。
    ///         （B 在 PR #178 指出原测试名误导：实现是追加新槽，不是复用空槽。）
    function test_remove_then_append_appends_new_slot() public {
        diag.diagAppendSlot(1, 1);
        diag.diagAppendSlot(2, 2);
        diag.diagRemoveSlot(1);
        assertEq(diag.diagFenwickSum(2), 1, "one occupied after removal");
        diag.diagAppendSlot(3, 3);
        assertEq(diag.diagFenwickSum(3), 2, "two occupied after re-append");
        assertEq(_naivePrefix(3), 2, "naive agrees");
        // 追加的是新槽（_slots.length 增到 3），而非复用已删的第 1 个槽。
        assertEq(diag.diagSlotsLength(), 3, "append adds a new slot, not reuse");
    }
}
