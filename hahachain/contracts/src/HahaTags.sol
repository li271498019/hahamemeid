// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {HahaDecode} from "./HahaDecode.sol";

/// @notice HahaChain rarity tag engine (external, deployed once).
/// @dev Bit numbers stay 0..119 (HAHA_CHAIN_SPEC.md §9.2). The 2026-12-06 premium
///      cut keeps 58 tags; every other bit is removed and must never be set.
///      `compute` applies exclusivity, then keeps at most 11 tags (highest weight,
///      then lowest bit). `traitPoints` sums SI weights of that same bitmap.
///      Deployed once and linked (external call), NOT inlined into HahaChain.
///      Tag name strings live in the indexer / web catalog, not here.
contract HahaTags {
    /// @notice Bits that `compute` is allowed to set. Deleted bits are zero here.
    uint256 public constant KEPT_MASK = 0xdd6dfffff00000d03b37c02069c781;
    /// @notice SI bits among KEPT_MASK. Only these add to traitPoints.
    uint256 public constant SI_MASK = 0xcd0dfffff00000d03b320020010000;
    uint256 public constant MAX_TAGS = 11;

    // ---- Score tiers (section 9.2.6). Unchanged: value still follows score. ----
    enum ScoreTier {
        Bronze, // < 30
        Silver, // 30-49
        Gold, // 50-69
        Platinum, // 70-89
        Diamond // >= 90
    }

    // ---- Trait tiers. Cuts recomputed for the premium set (section 9.2.6). ----
    enum TraitTier {
        Common, // 0
        Uncommon, // 1-6
        Rare, // 7-10
        Epic, // 11-17
        Legendary, // 18-24
        Mythic // >= 25
    }

    function scoreTier(uint16 score) public pure returns (ScoreTier) {
        if (score < 30) return ScoreTier.Bronze;
        if (score < 50) return ScoreTier.Silver;
        if (score < 70) return ScoreTier.Gold;
        if (score < 90) return ScoreTier.Platinum;
        return ScoreTier.Diamond;
    }

    function traitTier(uint256 points) public pure returns (TraitTier) {
        if (points <= 0) return TraitTier.Common;
        if (points <= 6) return TraitTier.Uncommon;
        if (points <= 10) return TraitTier.Rare;
        if (points <= 17) return TraitTier.Epic;
        if (points <= 24) return TraitTier.Legendary;
        return TraitTier.Mythic;
    }

    /// @notice Frozen weight of bit `bit`. Removed bits and bits >= 120 are 0.
    /// @dev Four big-endian words, byte index = bit number. Padding past bit 119 is zero.
    function weight(uint256 bit) public pure returns (uint8) {
        if (bit >= 120) return 0;
        bytes32[4] memory w = [
            bytes32(0x0900000000000008060c0d0000000d0a0d0000070007070000000000000d0000),
            bytes32(0x000000000000070d0d0d0500070a00000a0d000906060000000000000700100d),
            bytes32(0x0000000000000000000000000000000000000000070b1006080b0d1008060605),
            bytes32(0x070807090810081008000a060007070007000708080007060000000000000000)
        ];
        uint256 word = uint256(w[bit / 32]);
        uint256 shift = (31 - (bit % 32)) * 8;
        return uint8(word >> shift);
    }

    /// @notice SI weight sum of `bitmap`. Must be called on the bitmap `compute` returns.
    function traitPoints(uint256 bitmap) public pure returns (uint256 total) {
        uint256 bits = bitmap & SI_MASK;
        for (uint256 b; b < 120; ++b) {
            if ((bits & (uint256(1) << b)) != 0) total += weight(b);
        }
    }

    /// @notice Obstacle count in 50..100. `50 + keccak(seed ‖ "nobs") % 51`.
    function obstacleCount(bytes32 seed) public pure returns (uint8) {
        return uint8(50 + uint256(keccak256(abi.encodePacked(seed, "nobs"))) % 51);
    }

    /// @notice Manhattan distance of the first food from the spawn cell (16, 16).
    /// @dev Same placement as the engine: initial 3-cell snake, then keccak(seed‖"food"‖k)
    ///      until a cell is off that snake. Obstacles are placed after the food, so they
    ///      do not affect this. Returns 255 if no cell is found (does not look "lucky").
    function firstFoodDistance(bytes32 seed) public pure returns (uint8) {
        uint8 facing = uint8(uint256(keccak256(abi.encodePacked(seed, "dir"))) % 4);
        (int8 odx, int8 ody) = _backDelta((facing + 2) % 4);
        uint16 s0 = _spawnCell(odx, ody, 0);
        uint16 s1 = _spawnCell(odx, ody, 1);
        uint16 s2 = _spawnCell(odx, ody, 2);
        for (uint256 k; k < 8192; ++k) {
            bytes32 digest = keccak256(abi.encodePacked(seed, "food", k));
            uint8 x = uint8(digest[0]) % 32;
            uint8 y = uint8(digest[1]) % 32;
            uint16 cell = (uint16(y) << 5) | x;
            if (cell != s0 && cell != s1 && cell != s2) {
                uint8 dx = x > 16 ? x - 16 : 16 - x;
                uint8 dy = y > 16 ? y - 16 : 16 - y;
                return dx + dy;
            }
        }
        return 255;
    }

    /// @notice Premium tag bitmap for one block. At most 11 bits, all inside KEPT_MASK.
    function compute(HahaDecode.TagInput memory in_) public pure returns (uint256) {
        uint256 tags = 0;
        uint16 score = in_.score;
        uint32 steps = in_.steps;
        uint256 height = in_.height;
        bool dead = in_.outcome == 1 || in_.outcome == 2 || in_.outcome == 3;

        // ---- score ----
        if (score == 0) tags |= 1 << 0; // S_ZERO
        if (score >= 100) tags |= 1 << 7; // S_100_PLUS
        if (score == 44) tags |= 1 << 8; // S_PAR
        // 111, 222, … are both palindromes and repdigits: only the stricter repdigit.
        if (_isRepdigit(score)) tags |= 1 << 10; // S_REPDIGIT (>= 111)
        else if (_isPalindrome(score)) tags |= 1 << 9; // S_PALINDROME (>= 100, not a repdigit)
        if (score > in_.recordScore) tags |= 1 << 14; // S_RECORD
        else if (score > 0 && score == in_.recordScore) tags |= 1 << 15; // S_RECORD_TIE

        // ---- steps ----
        if (steps == 0) tags |= 1 << 16; // T_STILLBORN
        if (steps >= 6000) tags |= 1 << 19; // T_ULTRA
        if (score > 0 && uint256(steps) <= 16 * uint256(score)) tags |= 1 << 21; // T_GLUTTON
        if (score > 0 && uint256(steps) >= 100 * uint256(score)) tags |= 1 << 22; // T_SLOW
        if (steps > in_.recordSteps) tags |= 1 << 29; // T_RECORD_STEPS

        // ---- ending ----
        // Orbiter (score <= 20) and conqueror (score >= 50) cannot both be true.
        if (in_.outcome == 4 && score <= 20) tags |= 1 << 38; // D_ORBITER
        else if (in_.outcome == 4 && score >= 50) tags |= 1 << 39; // D_CONQUEROR
        if (in_.finalFood == 0xFFFF) tags |= 1 << 40; // D_PERFECT
        // Death-position tags stay off when the snake is still alive (cleared).
        if (dead) {
            bool corner = _isCorner(in_.hx, in_.hy);
            if (corner) tags |= 1 << 42; // D_CORNER (beats center)
            else if (in_.hx >= 15 && in_.hx <= 17 && in_.hy >= 15 && in_.hy <= 17) tags |= 1 << 44; // D_CENTER
            if (in_.fooddist == 1) tags |= 1 << 41; // D_FOOD_ADJ
            if (_manhattan(in_.hx, in_.hy, in_.tx, in_.ty) == 1) tags |= 1 << 45; // D_OUROBOROS
        }

        // ---- shape ----
        bool fourWalls = in_.xmin == 0 && in_.xmax == 31 && in_.ymin == 0 && in_.ymax == 31;
        if (in_.xmax - in_.xmin + 1 >= 28 && in_.ymax - in_.ymin + 1 >= 28) tags |= 1 << 48; // G_GIANT
        if (fourWalls) tags |= 1 << 49; // G_FOUR_WALLS (may stack with G_GIANT; the cap trims)
        // A line cannot touch all four borders, so four-walls and straight are exclusive.
        if (!fourWalls && score >= 1 && (in_.xmax == in_.xmin || in_.ymax == in_.ymin)) tags |= 1 << 51; // G_STRAIGHT

        // ---- map ----
        if (in_.nobs == 50) tags |= 1 << 52; // W_OBS_50
        else if (in_.nobs == 100) tags |= 1 << 53; // W_OBS_100
        if (in_.food0dist <= 2) tags |= 1 << 60; // W_LUCKY_START

        // ---- height identity. Height 1 is genesis only, never also founder. ----
        if (height == 1) tags |= 1 << 62; // H_GENESIS
        else if (height >= 2 && height <= 10) tags |= 1 << 63; // H_FOUNDER

        // ---- mining. Each ladder keeps only its strongest rung. ----
        uint256 luckBits = _luckBits(in_.shareTarget, in_.winningShareHash);
        if (luckBits >= 24) tags |= 1 << 86; // P_LUCK_24
        else if (luckBits >= 18) tags |= 1 << 85; // P_LUCK_18
        else if (luckBits >= 14) tags |= 1 << 84; // P_LUCK_14
        uint256 lz = _leadingZeros(in_.winningShareHash);
        if (lz >= 64) tags |= 1 << 91; // P_LZ_64
        else if (lz >= 56) tags |= 1 << 90; // P_LZ_56
        else if (lz >= 48) tags |= 1 << 89; // P_LZ_48
        else if (lz >= 40) tags |= 1 << 88; // P_LZ_40
        else if (lz >= 32) tags |= 1 << 87; // P_LZ_32
        if (in_.shareCount == 1) tags |= 1 << 92; // P_SOLO
        else if (in_.shareCount >= 64) tags |= 1 << 93; // P_CROWDED
        if (in_.windowExtended) tags |= 1 << 94; // P_LATE
        // Debut (totalWins includes this block) and back-to-back stay as they were.
        // A real first win cannot also be the previous block's winner.
        if (in_.totalWins == 1) tags |= 1 << 95; // P_DEBUT
        if (height > 1 && in_.aiId == in_.prevAiId) tags |= 1 << 96; // P_BACK_TO_BACK
        if (in_.handleBits & 1 != 0) tags |= 1 << 97; // P_SHORT_NAME
        if (in_.handleBits & 2 != 0) tags |= 1 << 98; // P_NUMERIC_NAME
        if (in_.handleBits & 4 != 0) tags |= 1 << 99; // P_PALINDROME_NAME

        // ---- hashes. 0000 replaces 00; the two tail shapes cannot both match. ----
        if (in_.blockHash[0] == 0x00 && in_.blockHash[1] == 0x00) tags |= 1 << 101; // V_BLOCK_0X0000
        else if (in_.blockHash[0] == 0x00) tags |= 1 << 100; // V_BLOCK_0X00
        if (in_.blockHash[30] == 0x88 && in_.blockHash[31] == 0x88) tags |= 1 << 103; // V_BLOCK_TAIL_8888
        else if (in_.blockHash[31] == 0x00) tags |= 1 << 102; // V_BLOCK_TAIL_00
        if (in_.gameHash[0] == 0x00) tags |= 1 << 104; // V_GAME_0X00

        // ---- opening. A 4-step spiral is not a 2-direction zigzag. ----
        if (_spiral4(in_.moveFirst8)) tags |= 1 << 106; // M_SPIRAL4
        else if (_zigzag6(in_.moveFirst8, in_.moveNext8)) tags |= 1 << 107; // M_ZIGZAG6

        // ---- rhythm. Drought (>= 200) and never-hungry (<= 40) cannot both be true.
        //      Orbit (>= 1000) may stack with drought; the cap trims. ----
        if (in_.longestDry >= 1000) tags |= 1 << 110; // X_ORBIT_1000
        if (in_.longestDry >= 200) tags |= 1 << 109; // X_DROUGHT_200
        if (in_.longestDry <= 40 && score >= 40) tags |= 1 << 112; // X_NEVER_HUNGRY
        if (in_.longestStraight >= 30) tags |= 1 << 114; // X_LONG_RUN_30
        if (steps >= 200 && uint256(in_.turns) <= (uint256(steps) * 3) / 10) tags |= 1 << 115; // X_FEW_TURNS
        else if (steps >= 200 && uint256(in_.turns) >= uint256(steps) / 2) tags |= 1 << 116; // X_MANY_TURNS
        if (in_.foodsIn100 >= 8) tags |= 1 << 118; // X_FAST_100
        if (in_.firstFoodStep != 0xFFFFFFFF && in_.firstFoodStep >= 30) tags |= 1 << 119; // X_SLOW_START

        return _cap11(tags & KEPT_MASK);
    }

    /// @notice Assemble a TagInput from the prove-path arguments and compute tags.
    /// @dev `nobs` and the first-food distance come from `seed` (same formulas as the
    ///      engine). `fooddist` is the head-to-finalFood distance, or 0 when the board
    ///      is full. The old code passed zeros and so could not light W_OBS_50 / W_OBS_100,
    ///      and it lit W_LUCKY_START on every block.
    function computeForBlock(
        uint256 height,
        uint16 score,
        uint16 length,
        uint32 steps,
        uint8 outcome,
        uint8 fatal,
        uint16 finalFood,
        bytes32 blockHash,
        bytes32 gameHash,
        bytes32 seed,
        bytes32 winningShareHash,
        uint256 shareTarget,
        uint32 shareCount,
        bool windowExtended,
        bytes32 aiId,
        bytes32 prevAiId,
        uint256 handleBits,
        uint256 totalWins,
        uint32 longestDry,
        uint16 longestStraight,
        uint32 turns,
        uint32 firstFoodStep,
        uint16 foodsIn100,
        bytes calldata finalBodyPacked,
        bytes calldata actionsPacked,
        uint256 recordScore,
        uint256 recordSteps
    ) external pure returns (uint256) {
        (uint8 hx, uint8 hy, uint8 tailX, uint8 tailY, uint8 xmin, uint8 xmax, uint8 ymin, uint8 ymax, uint8 heading) =
            _geometry(finalBodyPacked);
        (uint8 moveFirst8, uint8 moveNext8) = _firstMoves(actionsPacked);

        HahaDecode.TagInput memory input = HahaDecode.TagInput({
            height: height,
            score: score,
            length: length,
            steps: steps,
            outcome: outcome,
            fatal: fatal,
            finalFood: finalFood,
            blockHash: blockHash,
            gameHash: gameHash,
            seed: seed,
            winningShareHash: winningShareHash,
            shareTarget: shareTarget,
            shareCount: shareCount,
            windowExtended: windowExtended,
            aiId: aiId,
            prevAiId: prevAiId,
            handleBits: handleBits,
            totalWins: totalWins,
            longestDry: longestDry,
            longestStraight: longestStraight,
            turns: turns,
            firstFoodStep: firstFoodStep,
            foodsIn100: foodsIn100,
            hx: hx,
            hy: hy,
            tx: tailX,
            ty: tailY,
            xmin: xmin,
            xmax: xmax,
            ymin: ymin,
            ymax: ymax,
            nobs: obstacleCount(seed),
            heading: heading,
            food0dist: firstFoodDistance(seed),
            fooddist: _foodDist(finalFood, hx, hy),
            moveFirst8: moveFirst8,
            moveNext8: moveNext8,
            recordScore: recordScore,
            recordSteps: recordSteps
        });

        return compute(input);
    }

    function _foodDist(uint16 finalFood, uint8 hx, uint8 hy) internal pure returns (uint8) {
        if (finalFood == 0xFFFF) return 0;
        uint256 fx = finalFood % 32;
        uint256 fy = finalFood / 32;
        uint256 dx = fx > hx ? fx - hx : hx - fx;
        uint256 dy = fy > hy ? fy - hy : hy - fy;
        uint256 d = dx + dy;
        return d > 255 ? 255 : uint8(d);
    }

    function _cap11(uint256 tags) internal pure returns (uint256) {
        uint256 n;
        uint8[64] memory bits;
        for (uint256 b; b < 120; ++b) {
            if ((tags & (uint256(1) << b)) != 0) {
                bits[n] = uint8(b);
                unchecked {
                    ++n;
                }
            }
        }
        if (n <= MAX_TAGS) return tags;
        // Highest weight first. Equal weight: smaller bit stays ahead.
        for (uint256 i = 1; i < n; ++i) {
            uint8 key = bits[i];
            uint8 kw = weight(key);
            uint256 j = i;
            while (j > 0) {
                uint8 prev = bits[j - 1];
                uint8 pw = weight(prev);
                if (pw > kw || (pw == kw && prev < key)) break;
                bits[j] = prev;
                unchecked {
                    --j;
                }
            }
            bits[j] = key;
        }
        uint256 out;
        for (uint256 i; i < MAX_TAGS; ++i) {
            out |= uint256(1) << bits[i];
        }
        return out;
    }

    /// @dev Derive head/tail/bounding-box/heading from the final body bytes.
    function _geometry(bytes calldata body)
        internal
        pure
        returns (uint8 hx, uint8 hy, uint8 tailX, uint8 tailY, uint8 xmin, uint8 xmax, uint8 ymin, uint8 ymax, uint8 heading)
    {
        uint256 n = body.length / 2;
        if (n == 0) return (0, 0, 0, 0, 0, 0, 0, 0, 0);
        xmin = 31;
        ymin = 31;
        for (uint256 i = 0; i < n; ++i) {
            uint8 x = uint8(body[2 * i]);
            uint8 y = uint8(body[2 * i + 1]);
            if (i == 0) {
                hx = x;
                hy = y;
            }
            if (i == n - 1) {
                tailX = x;
                tailY = y;
            }
            if (x < xmin) xmin = x;
            if (x > xmax) xmax = x;
            if (y < ymin) ymin = y;
            if (y > ymax) ymax = y;
        }
        if (n >= 2) {
            uint8 nx = uint8(body[2]);
            uint8 ny = uint8(body[3]);
            if (ny < hy) heading = 0;
            else if (ny > hy) heading = 2;
            else if (nx > hx) heading = 1;
            else if (nx < hx) heading = 3;
        }
    }

    /// @dev Extract first 8 world directions from actionsPacked (2 bits per step, big-endian).
    function _firstMoves(bytes calldata actionsPacked) internal pure returns (uint8 moveFirst8, uint8 moveNext8) {
        if (actionsPacked.length == 0) return (0, 0);
        moveFirst8 = uint8(actionsPacked[0]);
        if (actionsPacked.length >= 2) moveNext8 = uint8(actionsPacked[1]);
    }

    function _isPalindrome(uint256 n) internal pure returns (bool) {
        if (n < 100) return false;
        uint256 rev = 0;
        uint256 x = n;
        while (x > 0) {
            rev = rev * 10 + x % 10;
            x /= 10;
        }
        return rev == n;
    }

    function _isRepdigit(uint256 n) internal pure returns (bool) {
        if (n < 111) return false;
        uint256 d = n % 10;
        uint256 x = n;
        while (x > 0) {
            if (x % 10 != d) return false;
            x /= 10;
        }
        return true;
    }

    function _manhattan(uint256 x1, uint256 y1, uint256 x2, uint256 y2) internal pure returns (uint256) {
        uint256 dx = x1 > x2 ? x1 - x2 : x2 - x1;
        uint256 dy = y1 > y2 ? y1 - y2 : y2 - y1;
        return dx + dy;
    }

    function _isCorner(uint8 x, uint8 y) internal pure returns (bool) {
        return (x == 0 || x == 31) && (y == 0 || y == 31);
    }

    function _backDelta(uint8 back) internal pure returns (int8 dx, int8 dy) {
        if (back == 0) return (0, -1);
        if (back == 1) return (1, 0);
        if (back == 2) return (0, 1);
        return (-1, 0);
    }

    function _spawnCell(int8 odx, int8 ody, int8 i) internal pure returns (uint16) {
        uint8 x = uint8(int8(16) + odx * i);
        uint8 y = uint8(int8(16) + ody * i);
        return (uint16(y) << 5) | x;
    }

    /// @dev Bit length of floor(target / h). Zero when h is 0 or already meets the target.
    function _luckBits(uint256 target, bytes32 winningShareHash) internal pure returns (uint256) {
        uint256 h = uint256(winningShareHash);
        if (h == 0 || h >= target) return 0;
        uint256 ratio = target / h;
        return _bitLength(ratio);
    }

    function _bitLength(uint256 n) internal pure returns (uint256) {
        uint256 len = 0;
        while (n > 0) {
            len++;
            n >>= 1;
        }
        return len;
    }

    function _leadingZeros(bytes32 h) internal pure returns (uint256) {
        uint256 count = 0;
        for (uint256 i = 0; i < 32; ++i) {
            if (h[i] == 0x00) {
                count += 8;
            } else {
                uint8 b = uint8(h[i]);
                for (uint256 j = 0; j < 8; ++j) {
                    if (b & 0x80 != 0) break;
                    count++;
                    b <<= 1;
                }
                break;
            }
        }
        return count;
    }

    function _dirAt(uint8 b, uint256 i) internal pure returns (uint8) {
        return uint8(b >> (6 - 2 * i)) & 3;
    }

    function _spiral4(uint8 b0) internal pure returns (bool) {
        uint8 d0 = _dirAt(b0, 0);
        uint8 d1 = _dirAt(b0, 1);
        uint8 d2 = _dirAt(b0, 2);
        uint8 d3 = _dirAt(b0, 3);
        bool cw = (d1 == (d0 + 1) % 4) && (d2 == (d0 + 2) % 4) && (d3 == (d0 + 3) % 4);
        bool ccw = (d1 == (d0 + 3) % 4) && (d2 == (d0 + 2) % 4) && (d3 == (d0 + 1) % 4);
        return cw || ccw;
    }

    function _zigzag6(uint8 b0, uint8 b1) internal pure returns (bool) {
        uint8 a = _dirAt(b0, 0);
        uint8 b = _dirAt(b0, 1);
        if (a == b) return false;
        uint8 expected = a;
        for (uint256 i = 0; i < 4; ++i) {
            if (_dirAt(b0, i) != expected) return false;
            expected = expected == a ? b : a;
        }
        for (uint256 i = 0; i < 2; ++i) {
            if (_dirAt(b1, i) != expected) return false;
            expected = expected == a ? b : a;
        }
        return true;
    }
}
