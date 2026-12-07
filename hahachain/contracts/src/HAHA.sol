// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {ERC20} from "@openzeppelin/contracts/token/ERC20/ERC20.sol";
import {ERC20Permit} from "@openzeppelin/contracts/token/ERC20/extensions/ERC20Permit.sol";

/// @title HAHA
/// @notice The HahaChain fungible token. Only the vault may mint; there is no burn.
/// @dev Deployed by HahaChainVault's constructor, which is recorded as the sole minter.
///      name() and symbol() are both "HAHA". 18 decimals. EIP-2612 permit is supported.
contract HAHA is ERC20, ERC20Permit {
    error NotMinter(address caller);
    error ZeroTo();

    /// @notice The only address allowed to mint.
    address public immutable minter;

    constructor(address minter_) ERC20("HAHA", "HAHA") ERC20Permit("HAHA") {
        minter = minter_;
    }

    /// @notice Mints `amount` tokens to `to`. Only callable by the vault.
    function mint(address to, uint256 amount) external {
        if (msg.sender != minter) revert NotMinter(msg.sender);
        if (to == address(0)) revert ZeroTo();
        _mint(to, amount);
    }

    // No burn function. Total supply is monotonically non-decreasing.
}
