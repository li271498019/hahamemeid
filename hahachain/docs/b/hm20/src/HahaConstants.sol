
// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @notice Frozen protocol constants for HahaChain.
/// @dev All values are fixed by HAHA_CHAIN_SPEC.md v1.1 section 16.1 and must not change.
library HahaConstants {
    // ---- Domains (section 4.1) ----
    bytes32 internal constant DOMAIN_GAME = keccak256("HAHA_CHAIN_GAME_V1");
    bytes32 internal constant DOMAIN_BLOCK = keccak256("HAHA_CHAIN_BLOCK_V1");
    bytes32 internal constant DOMAIN_SEED = keccak256("HAHA_CHAIN_SEED_V1");
    bytes32 internal constant DOMAIN_SHARE = keccak256("HAHA_CHAIN_SHARE_V1");
    bytes32 internal constant DOMAIN_DRAW = keccak256("HAHA_CHAIN_DRAW_V1");
    bytes32 internal constant DOMAIN_DRAW_PICK = keccak256("HAHA_CHAIN_DRAW_PICK_V1");

    // ---- Genesis (section 4.1, Q3) ----
    bytes32 internal constant GENESIS_SEED =
        0x98bd5f74b3de60112d763c48396460a0d4315f4042e28f16b999d79a34f40295; // keccak256("haha.meme")

    // ---- Game (section 3.2) ----
    uint256 internal constant MAP = 32;
    uint256 internal constant CENTER = 16;
    uint256 internal constant INITIAL_LENGTH = 3;
    uint256 internal constant MAX_STEPS = 12600;
    uint256 internal constant IN_DIM = 153;
    uint256 internal constant H1 = 96;
    uint256 internal constant H2 = 56;
    uint256 internal constant OUT = 4;
    uint256 internal constant PARAMS = 20444;
    uint256 internal constant SH = 24;

    // ---- Outcome (section 3.2) ----
    uint8 internal constant OUTCOME_WALL = 1;
    uint8 internal constant OUTCOME_OBSTACLE = 2;
    uint8 internal constant OUTCOME_SELF = 3;
    uint8 internal constant OUTCOME_CLEARED = 4;
    uint8 internal constant FATAL_CLEARED = 255;

    // ---- Chain timing (section 6.3, Q4) ----
    uint256 internal constant WINDOW_BLOCKS = 1333; // ~10 minutes at 0.45s/block

    // ---- PoW / difficulty (section 6.4, 8.2, Q7) ----
    uint256 internal constant TARGET_SHARES = 64;
    uint256 internal constant MAX_SHARE_SUBMISSIONS = 256;
    uint256 internal constant PENALTY_N = 32; // HahaChain blocks, not BSC blocks
    uint256 internal constant INITIAL_TARGET = 1 << 232;
    uint256 internal constant MIN_TARGET = 1 << 32;
    uint256 internal constant MAX_TARGET = 1 << 255;

    // ---- Vault (section 10.1) ----
    uint256 internal constant DRAW_PRICE = 44e18; // 44 HAHA
    uint256 internal constant MIN_VAULT_FOR_DRAW = 10; // strictly greater than
    uint256 internal constant MAX_DRAW_BATCH = 20; // may only be lowered
    uint256 internal constant MAX_DRAWS_PER_HEIGHT = 100;

    // ---- Model (immutable reference, section 2.2) ----
    bytes32 internal constant MODEL_HASH =
        0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550;
}

