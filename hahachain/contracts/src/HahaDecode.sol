// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @notice External library holding the proof public-value types and their ABI decoding.
/// @dev Kept out of HahaChain to keep its runtime bytecode under the size budget.
///      Field order is FROZEN by HAHA_CHAIN_SPEC.md v1.2 (section 5.2 and 9.2.2) and must
///      match the SP1 guest program bit-for-bit. v1.2 dropped `prevGameHash`; do not reorder.
library HahaDecode {
    /// @notice Public values emitted by the zk guest (section 5.2).
    /// @dev abi.encode of this struct is what the SP1 verifier hashes into its single public
    ///      input. Static fields come first, then dynamic bytes. The guest appends ExtraStats
    ///      as a trailing struct; it is decoded separately.
    struct PublicValues {
        uint32 version; // = 1
        uint256 chainId; // binds chain
        address chain; // binds HahaChain address
        uint64 height;
        bytes32 seed; // must equal the sealed header's seed_k
        bytes32 modelHash; // must equal HahaAgent.modelHash()
        uint32 maxSteps; // = 12600
        uint16 score;
        uint16 length; // == 3 + score
        uint32 steps;
        uint8 outcome; // 1 wall, 2 obstacle, 3 self, 4 cleared
        uint8 fatal; // 255 when cleared
        uint16 finalFood; // 0xFFFF when board full
        bytes finalBodyPacked; // 2*length bytes
        bytes actionsPacked; // ceil(n/4) bytes, 2 bits per step (world direction)
        bytes32 stateRoot;
        bytes32 actionsHash;
        bytes32 gameHash; // guest computes; contract recomputes independently
        ExtraStats stats; // rarity-tag stats (section 9.2.2), NOT part of gameHash
    }

    /// @notice Extra statistics for rarity tags (section 9.2.2). NOT part of gameHash.
    /// @dev These are functions of data already in the proof, emitted only to save on-chain
    ///      recomputation gas. Field order is frozen and must match the guest.
    struct ExtraStats {
        uint32 longestDry; // longest consecutive steps without eating
        uint16 longestStraight; // longest consecutive same-direction steps
        uint32 turns; // direction change count
        uint32 firstFoodStep; // step of first food eaten; 0xFFFFFFFF if never
        uint16 foodsIn100; // foods eaten in first 100 steps
    }

    /// @notice Input assembled by HahaChain in prove for tag computation (section 9.2).
    /// @dev Geometry fields (hx/hy/tx/ty/xmin/xmax/ymin/ymax/nobs/heading/food0dist/fooddist)
    ///      are derived from finalBodyPacked by the caller (HahaChain or renderer) and passed
    ///      in, so HahaTags stays a pure function with no access to body bytes.
    struct TagInput {
        uint256 height;
        uint16 score;
        uint16 length;
        uint32 steps;
        uint8 outcome;
        uint8 fatal;
        uint16 finalFood; // 0xFFFF means no food (board full)
        bytes32 blockHash;
        bytes32 gameHash;
        bytes32 seed;
        bytes32 winningShareHash;
        uint256 shareTarget;
        uint32 shareCount;
        bool windowExtended;
        bytes32 aiId;
        bytes32 prevAiId; // previous block winner's aiId
        uint256 handleBits; // bit0 short, bit1 numeric, bit2 palindrome
        uint256 totalWins; // winner's total wins including this block
        // ExtraStats from guest (section 9.2.2)
        uint32 longestDry;
        uint16 longestStraight;
        uint32 turns;
        uint32 firstFoodStep; // 0xFFFFFFFF if never ate
        uint16 foodsIn100;
        // Derived geometry (computed from finalBodyPacked by the caller)
        uint8 hx;
        uint8 hy;
        uint8 tx;
        uint8 ty;
        uint8 xmin;
        uint8 xmax;
        uint8 ymin;
        uint8 ymax;
        uint8 nobs;
        uint8 heading;
        uint8 food0dist;
        uint8 fooddist;
        // Trajectory tags from first 8 moves of actionsPacked (M_* group).
        uint8 moveFirst8; // packed 2-bit world directions for first 4 steps (1 byte)
        uint8 moveNext8; // packed 2-bit world directions for steps 4..7 (1 byte)
        // Chain-state tags (S_* record tags), passed in from HahaChain storage.
        uint256 recordScore; // all-time high score before this block
        uint256 recordSteps; // all-time longest steps before this block
    }

    /// @notice Decode the full publicValues blob (including ExtraStats) from its abi.encode form.
    /// @dev The guest emits `abi.encode(PublicValues)`; Solidity decodes it back directly.
    ///      ExtraStats is a nested trailing struct, so it round-trips inside PublicValues.
    ///      `public` (not `internal`) so HahaDecode links as an external library and is not
    ///      inlined into HahaChain's runtime bytecode.
    function decodePublicValues(bytes calldata pvBytes)
        public
        pure
        returns (PublicValues memory pv, ExtraStats memory stats)
    {
        pv = abi.decode(pvBytes, (PublicValues));
        stats = pv.stats;
    }
}
