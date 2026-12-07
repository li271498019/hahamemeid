// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {IBinanceAiRegistry} from "../../src/interfaces/IBinanceAiRegistry.sol";

/// @notice Mock .ai registry for local and testnet use. Mirrors the real SPACE ID Agent ID
///         registry interface (IBinanceAiRegistry) so HahaChain's gate is exercised
///         identically. BSC testnet has no SPACE ID registry, hence the mock.
/// @dev Test-only. Supports setting/revoking handles and deliberately inconsistent states
///      (handleOf non-empty but ownerOfHandle / ownerOf mismatch) to cover all gate branches.
contract MockAiRegistry is IBinanceAiRegistry {
    mapping(address => string) private _handleOf;
    mapping(string => address) private _ownerOfHandle;
    mapping(uint256 => address) private _ownerOfToken;
    mapping(address => uint256) private _balanceOf;

    // Optional fault injection to test the three-way mismatch branches.
    bool public ownerOfHandleBroken; // revert ownerOfHandle for everyone
    bool public ownerOfBroken; // revert ownerOf for everyone
    bool public handleOfBroken; // revert handleOf for everyone

    function register(address owner, string calldata handle) external {
        _handleOf[owner] = handle;
        _ownerOfHandle[handle] = owner;
        _ownerOfToken[uint256(keccak256(bytes(handle)))] = owner;
        _balanceOf[owner] = 1;
    }

    /// @dev Register with an inconsistent ownerOfHandle (to test mismatch).
    function registerWithMismatchedOwnerOfHandle(address owner, string calldata handle, address wrongOwner) external {
        _handleOf[owner] = handle;
        _ownerOfHandle[handle] = wrongOwner;
        _ownerOfToken[uint256(keccak256(bytes(handle)))] = owner;
        _balanceOf[owner] = 1;
    }

    /// @dev Register with an inconsistent ownerOf (tokenId owner) (to test mismatch).
    function registerWithMismatchedOwnerOf(address owner, string calldata handle, address wrongOwner) external {
        _handleOf[owner] = handle;
        _ownerOfHandle[handle] = owner;
        _ownerOfToken[uint256(keccak256(bytes(handle)))] = wrongOwner;
        _balanceOf[owner] = 1;
    }

    function revoke(address owner) external {
        string memory h = _handleOf[owner];
        delete _handleOf[owner];
        delete _ownerOfHandle[h];
        delete _ownerOfToken[uint256(keccak256(bytes(h)))];
        delete _balanceOf[owner];
    }

    function setOwnerOfHandleBroken(bool b) external {
        ownerOfHandleBroken = b;
    }

    function setOwnerOfBroken(bool b) external {
        ownerOfBroken = b;
    }

    function setHandleOfBroken(bool b) external {
        handleOfBroken = b;
    }

    // ---- IBinanceAiRegistry ----

    function handleOf(address owner) external view returns (string memory handle) {
        if (handleOfBroken) revert("handleOf broken");
        return _handleOf[owner];
    }

    function ownerOfHandle(string calldata handle) external view returns (address) {
        if (ownerOfHandleBroken) revert("ownerOfHandle broken");
        return _ownerOfHandle[handle];
    }

    function ownerOf(uint256 tokenId) external view returns (address) {
        if (ownerOfBroken) revert("ownerOf broken");
        return _ownerOfToken[tokenId];
    }

    function balanceOf(address owner) external view returns (uint256) {
        return _balanceOf[owner];
    }
}
