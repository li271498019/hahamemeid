// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @notice Shared types for HahaChain.
/// @dev Field layout mirrors HAHA_CHAIN_SPEC.md v1.2 section 4.2. Storage may repack slots,
///      but field names and semantics must remain unchanged.
library HahaTypes {
    /// @notice Seal-time header (section 4.2). Written by `seal`, then read-only.
    struct SealedHeader {
        bytes32 blockHash;
        bytes32 prevBlockHash;
        bytes32 seed;
        bytes32 winningShareHash;
        address miner;
        uint64 windowStart;
        uint32 shareCount;
        bytes32 aiId;
        uint64 windowEnd;
        uint64 sealedAt; // BSC block number of the seal transaction
        uint256 shareTarget; // target actually used, including empty-window relaxation
        uint16 extensions; // empty-window extensions; > 0 means P_LATE
        uint32 totalWinsAtSeal; // winner's win count including this block (P_DEBUT)
        uint8 handleBits; // bit0 short, bit1 numeric, bit2 palindrome
        bytes32 drawEntropy;
    }

    /// @notice Prove-time game record (section 4.2). Zero until `prove`.
    struct GameRecord {
        bytes32 gameHash;
        bytes32 stateRoot;
        bytes32 actionsHash;
        uint16 score;
        uint16 length;
        uint32 steps;
        uint8 outcome;
        uint8 fatal;
        uint16 finalFood;
        uint8 mode; // 1 = zk, 2 = runner
        uint64 provenAt; // BSC block number of the prove transaction
        address prover; // submitter; does not affect ownership
        uint256 tags;
        uint256 firstTags;
        address bodyPointer; // SSTORE2
    }

    /// @notice View of both halves plus `proven` (section 6.1 `headerOf`).
    /// @dev Unproven blocks return the sealed fields and zero game fields.
    struct Header {
        bytes32 blockHash;
        bytes32 prevBlockHash;
        bytes32 seed;
        bytes32 winningShareHash;
        address miner;
        uint64 windowStart;
        uint32 shareCount;
        bytes32 aiId;
        uint64 windowEnd;
        uint64 sealedAt;
        uint256 shareTarget;
        uint16 extensions;
        uint32 totalWinsAtSeal;
        uint8 handleBits;
        bytes32 drawEntropy;
        bytes32 gameHash;
        bytes32 stateRoot;
        bytes32 actionsHash;
        uint16 score;
        uint16 length;
        uint32 steps;
        uint8 outcome;
        uint8 fatal;
        uint16 finalFood;
        uint8 mode;
        uint64 provenAt;
        address prover;
        uint256 tags;
        uint256 firstTags;
        address bodyPointer;
        bool proven;
    }

    /// @notice Proof mode discriminator (section 4.2).
    uint8 constant MODE_ZK = 1;
    uint8 constant MODE_RUNNER = 2;
}
