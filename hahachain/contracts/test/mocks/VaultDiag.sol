// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {HahaChainVault} from "../../src/HahaChainVault.sol";

/// @notice Diagnostic harness that exposes HahaChainVault's internal Fenwick-tree and
///         slot-table operations so tests can assert invariants (fuzz / determinism).
/// @dev Constructed like the real vault but only used to poke internal state directly.
contract VaultDiag is HahaChainVault {
    constructor(address chain, uint256 maxSwapBatch) HahaChainVault(chain, maxSwapBatch) {}

    function diagAppendSlot(uint256 id, uint16 score) external {
        _appendSlot(id, score);
    }

    function diagRemoveSlot(uint256 id) external {
        _removeSlot(id);
    }

    function diagFenwickSum(uint256 idx) external view returns (uint256) {
        return _fenwickSum(idx);
    }

    function diagFenwickAt(uint256 idx) external view returns (uint256) {
        return _fenwick[idx];
    }

    function diagFenwickLength() external view returns (uint256) {
        return _fenwick.length;
    }

    function diagSlotsLength() external view returns (uint256) {
        return _slots.length;
    }

    function diagSlotId(uint256 idx) external view returns (uint256) {
        return _slots[idx].id;
    }

    function diagPickSlot(uint256 j) external view returns (uint256) {
        return _pickSlot(j);
    }
}
