// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {Test} from "forge-std/Test.sol";
import {HahaTags} from "../src/HahaTags.sol";
import {HahaDecode} from "../src/HahaDecode.sol";
import {HahaConstants as C} from "../src/HahaConstants.sol";

/// @notice Premium tag engine: 58 kept bits, at most 11 per NFT, real obstacle counts.
contract HahaTagsTest is Test {
    HahaTags internal tags;

    function setUp() public {
        tags = new HahaTags();
    }

    function _input(uint16 score, uint32 steps, uint256 height) internal pure returns (HahaDecode.TagInput memory) {
        return HahaDecode.TagInput({
            height: height,
            score: score,
            length: uint16(3 + score),
            steps: steps,
            outcome: C.OUTCOME_WALL,
            fatal: 0,
            finalFood: 1,
            blockHash: bytes32(uint256(1)),
            gameHash: bytes32(uint256(1)),
            seed: bytes32(0),
            winningShareHash: bytes32(uint256(1)),
            shareTarget: 1,
            shareCount: 2,
            windowExtended: false,
            aiId: bytes32(0),
            prevAiId: bytes32(uint256(1)),
            handleBits: 0,
            totalWins: 2,
            longestDry: 50,
            longestStraight: 0,
            turns: 0,
            firstFoodStep: 5,
            foodsIn100: 0,
            hx: 8,
            hy: 8,
            tx: 8,
            ty: 10,
            xmin: 8,
            xmax: 12,
            ymin: 8,
            ymax: 12,
            nobs: 75,
            heading: 0,
            food0dist: 10,
            fooddist: 4,
            moveFirst8: 0,
            moveNext8: 0,
            recordScore: type(uint256).max,
            recordSteps: type(uint256).max
        });
    }

    function _pop(uint256 bitmap) internal pure returns (uint256 n) {
        for (uint256 b; b < 120; ++b) {
            if ((bitmap & (uint256(1) << b)) != 0) n++;
        }
    }

    function _siSum(uint256 bitmap) internal view returns (uint256 total) {
        for (uint256 b; b < 120; ++b) {
            if ((bitmap & (uint256(1) << b)) != 0 && (tags.SI_MASK() & (uint256(1) << b)) != 0) {
                total += tags.weight(b);
            }
        }
    }

    function test_masks_and_weights() public view {
        assertEq(_pop(tags.KEPT_MASK()), 58, "58 kept");
        assertEq(_pop(tags.SI_MASK()), 41, "41 SI");
        assertEq(tags.SI_MASK() & ~tags.KEPT_MASK(), 0, "SI is a subset of kept");
        assertEq(tags.weight(0), 9, "S_ZERO");
        assertEq(tags.weight(9), 12, "S_PALINDROME reweighted");
        assertEq(tags.weight(10), 13, "S_REPDIGIT reweighted");
        assertEq(tags.weight(14), 13, "S_RECORD");
        assertEq(tags.weight(15), 10, "S_RECORD_TIE");
        assertEq(tags.weight(29), 13, "T_RECORD_STEPS");
        assertEq(tags.weight(87), 6, "P_LZ_32");
        assertEq(tags.weight(91), 16, "P_LZ_64");
        assertEq(tags.weight(95), 5, "P_DEBUT");
        assertEq(tags.weight(99), 9, "P_PALINDROME_NAME");
        assertEq(tags.weight(1), 0, "deleted S_1_9 has no weight");
        assertEq(tags.weight(200), 0, "out of range");
    }

    function test_scoreTier() public view {
        assertEq(uint8(tags.scoreTier(0)), 0, "bronze");
        assertEq(uint8(tags.scoreTier(30)), 1, "silver");
        assertEq(uint8(tags.scoreTier(50)), 2, "gold");
        assertEq(uint8(tags.scoreTier(70)), 3, "platinum");
        assertEq(uint8(tags.scoreTier(90)), 4, "diamond");
    }

    function test_traitTier_premium_cuts() public view {
        assertEq(uint8(tags.traitTier(0)), 0, "common");
        assertEq(uint8(tags.traitTier(1)), 1, "uncommon");
        assertEq(uint8(tags.traitTier(6)), 1, "uncommon top");
        assertEq(uint8(tags.traitTier(7)), 2, "rare");
        assertEq(uint8(tags.traitTier(10)), 2, "rare top");
        assertEq(uint8(tags.traitTier(11)), 3, "epic");
        assertEq(uint8(tags.traitTier(17)), 3, "epic top");
        assertEq(uint8(tags.traitTier(18)), 4, "legendary");
        assertEq(uint8(tags.traitTier(24)), 4, "legendary top");
        assertEq(uint8(tags.traitTier(25)), 5, "mythic");
    }

    function test_score_zero_and_stillborn() public view {
        HahaDecode.TagInput memory in_ = _input(0, 0, 100);
        uint256 t = tags.compute(in_);
        assertTrue(t & (1 << 0) != 0, "S_ZERO");
        assertTrue(t & (1 << 16) != 0, "T_STILLBORN");
    }

    function test_deleted_score_bands_stay_off() public view {
        uint16[7] memory scores = [uint16(5), 20, 40, 60, 80, 95, 44];
        uint256 deleted = (1 << 1) | (1 << 2) | (1 << 3) | (1 << 4) | (1 << 5) | (1 << 6);
        for (uint256 i; i < scores.length; ++i) {
            uint256 t = tags.compute(_input(scores[i], 200, 100));
            assertEq(t & deleted, 0, "score band deleted");
        }
        assertTrue(tags.compute(_input(44, 200, 100)) & (1 << 8) != 0, "S_PAR");
        assertTrue(tags.compute(_input(100, 200, 100)) & (1 << 7) != 0, "S_100_PLUS");
        assertTrue(tags.compute(_input(111, 200, 100)) & (1 << 7) != 0, "111 is also century");
    }

    function test_palindrome_and_repdigit() public view {
        // Two-digit palindromes are too common.
        assertEq(tags.compute(_input(11, 200, 100)) & ((1 << 9) | (1 << 10)), 0, "11");
        assertEq(tags.compute(_input(22, 200, 100)) & ((1 << 9) | (1 << 10)), 0, "22");
        assertEq(tags.compute(_input(66, 200, 100)) & ((1 << 9) | (1 << 10)), 0, "66");
        assertEq(tags.compute(_input(100, 200, 100)) & ((1 << 9) | (1 << 10)), 0, "100 is not a palindrome");

        uint256 pal = tags.compute(_input(101, 200, 100));
        assertTrue(pal & (1 << 9) != 0, "101 palindrome");
        assertTrue(pal & (1 << 10) == 0, "101 is not a repdigit");

        uint256 pal2 = tags.compute(_input(121, 200, 100));
        assertTrue(pal2 & (1 << 9) != 0, "121 palindrome");
        assertTrue(pal2 & (1 << 10) == 0, "121 is not a repdigit");

        // 111 is both. Only the stricter repdigit stays on.
        uint256 rep = tags.compute(_input(111, 200, 100));
        assertTrue(rep & (1 << 10) != 0, "111 repdigit");
        assertTrue(rep & (1 << 9) == 0, "111 does not also light palindrome");
        uint256 rep2 = tags.compute(_input(222, 200, 100));
        assertTrue(rep2 & (1 << 10) != 0 && rep2 & (1 << 9) == 0, "222 repdigit only");
    }

    function test_record_exclusive() public view {
        HahaDecode.TagInput memory beat = _input(50, 100, 100);
        beat.recordScore = 40;
        beat.recordSteps = 1000;
        uint256 t = tags.compute(beat);
        assertTrue(t & (1 << 14) != 0, "S_RECORD");
        assertTrue(t & (1 << 15) == 0, "not a tie");

        HahaDecode.TagInput memory tie = _input(40, 100, 100);
        tie.recordScore = 40;
        tie.recordSteps = 1000;
        uint256 u = tags.compute(tie);
        assertTrue(u & (1 << 15) != 0, "S_RECORD_TIE");
        assertTrue(u & (1 << 14) == 0, "tie is not a new record");

        HahaDecode.TagInput memory zero = _input(0, 0, 100);
        zero.recordScore = 0;
        assertTrue(tags.compute(zero) & (1 << 15) == 0, "score 0 does not tie");
    }

    function test_height_identity() public view {
        uint256 h1 = tags.compute(_input(10, 200, 1));
        assertTrue(h1 & (1 << 62) != 0, "H_GENESIS");
        assertTrue(h1 & (1 << 63) == 0, "height 1 is not founder");

        assertTrue(tags.compute(_input(10, 200, 2)) & (1 << 63) != 0, "height 2 is founder");
        assertTrue(tags.compute(_input(10, 200, 10)) & (1 << 63) != 0, "height 10 is founder");
        uint256 h11 = tags.compute(_input(10, 200, 11));
        assertTrue(h11 & ((1 << 62) | (1 << 63)) == 0, "height 11 is neither");

        // Deleted height shapes, including ones that used to fire on these heights.
        uint256 morphs = (1 << 64) | (1 << 66) | (1 << 69) | (1 << 71) | (1 << 74) | (1 << 75) | (1 << 77);
        assertEq(tags.compute(_input(10, 200, 1024)) & morphs, 0, "1024 morphs removed");
        assertEq(tags.compute(_input(10, 200, 69)) & (1 << 77), 0, "meme removed");
        assertEq(tags.compute(_input(10, 200, 123)) & (1 << 72), 0, "seq asc removed");
        assertEq(tags.compute(_input(10, 200, 210)) & (1 << 73), 0, "seq desc removed");
    }

    function test_death_tags_only_when_dead() public view {
        HahaDecode.TagInput memory cleared = _input(10, 12600, 100);
        cleared.outcome = C.OUTCOME_CLEARED;
        cleared.fatal = C.FATAL_CLEARED;
        cleared.hx = 0;
        cleared.hy = 0;
        cleared.tx = 0;
        cleared.ty = 1;
        cleared.fooddist = 1;
        uint256 alive = tags.compute(cleared);
        uint256 deathBits = (1 << 41) | (1 << 42) | (1 << 44) | (1 << 45);
        assertEq(alive & deathBits, 0, "cleared snake does not take death-position tags");
        assertTrue(alive & (1 << 33) == 0, "D_CLEARED removed");
        assertTrue(alive & (1 << 38) != 0, "D_ORBITER still lights on a low clear");
        assertTrue(alive & (1 << 39) == 0, "not a conqueror");

        HahaDecode.TagInput memory dead = _input(10, 200, 100);
        dead.hx = 0;
        dead.hy = 0;
        dead.tx = 1;
        dead.ty = 0;
        dead.fooddist = 1;
        uint256 corner = tags.compute(dead);
        assertTrue(corner & (1 << 42) != 0, "D_CORNER");
        assertTrue(corner & (1 << 44) == 0, "corner beats center");
        assertTrue(corner & (1 << 41) != 0, "D_FOOD_ADJ");
        assertTrue(corner & (1 << 45) != 0, "D_OUROBOROS");

        HahaDecode.TagInput memory center = _input(10, 200, 100);
        center.hx = 16;
        center.hy = 16;
        uint256 mid = tags.compute(center);
        assertTrue(mid & (1 << 44) != 0, "D_CENTER");
        assertTrue(mid & (1 << 42) == 0, "center is not a corner");

        HahaDecode.TagInput memory hi = _input(50, 12600, 100);
        hi.outcome = C.OUTCOME_CLEARED;
        hi.fatal = C.FATAL_CLEARED;
        uint256 conq = tags.compute(hi);
        assertTrue(conq & (1 << 39) != 0, "D_CONQUEROR");
        assertTrue(conq & (1 << 38) == 0, "not an orbiter");
    }

    function test_luck_and_lz_strongest_only() public view {
        HahaDecode.TagInput memory top = _input(10, 200, 100);
        top.winningShareHash = bytes32(uint256(1));
        top.shareTarget = uint256(1) << 23;
        uint256 t = tags.compute(top);
        assertTrue(t & (1 << 86) != 0, "P_LUCK_24");
        assertTrue(t & ((1 << 84) | (1 << 85) | (1 << 83)) == 0, "weaker luck off");
        assertTrue(t & (1 << 91) != 0, "P_LZ_64");
        assertTrue(t & ((1 << 87) | (1 << 88) | (1 << 89) | (1 << 90)) == 0, "weaker lz off");

        HahaDecode.TagInput memory mid = _input(10, 200, 100);
        mid.winningShareHash = bytes32(uint256(1) << (255 - 40));
        mid.shareTarget = uint256(mid.winningShareHash) << 17; // ratio 2^17, bit length 18
        uint256 m = tags.compute(mid);
        assertTrue(m & (1 << 85) != 0, "P_LUCK_18");
        assertTrue(m & ((1 << 84) | (1 << 86)) == 0, "only 18");
        assertTrue(m & (1 << 88) != 0, "P_LZ_40");
        assertTrue(m & ((1 << 87) | (1 << 89) | (1 << 90) | (1 << 91)) == 0, "only 40");

        HahaDecode.TagInput memory low = _input(10, 200, 100);
        low.winningShareHash = bytes32(uint256(1));
        low.shareTarget = uint256(1) << 12; // bit length 13, below the kept ladder
        uint256 lo = tags.compute(low);
        assertTrue(lo & ((1 << 83) | (1 << 84) | (1 << 85) | (1 << 86)) == 0, "P_LUCK_10 removed and 13 is below 14");
    }

    function test_hash_shapes_strongest_only() public view {
        HahaDecode.TagInput memory both = _input(10, 200, 100);
        both.blockHash = bytes32(uint256(0x8888)); // 0x0000…8888
        uint256 t = tags.compute(both);
        assertTrue(t & (1 << 101) != 0, "V_BLOCK_0X0000");
        assertTrue(t & (1 << 100) == 0, "00 is not also lit");
        assertTrue(t & (1 << 103) != 0, "V_BLOCK_TAIL_8888");
        assertTrue(t & (1 << 102) == 0, "tail 00 is not also lit");

        HahaDecode.TagInput memory weak = _input(10, 200, 100);
        weak.blockHash = bytes32(uint256(0x01) << 240); // second byte 0x01, first byte 0
        // last byte is 0, so tail 00 lights; 8888 does not.
        weak.blockHash = bytes32((uint256(0x01) << 240) | 0x0100);
        uint256 w = tags.compute(weak);
        assertTrue(w & (1 << 100) != 0, "V_BLOCK_0X00");
        assertTrue(w & (1 << 101) == 0, "not 0000");
        assertTrue(w & (1 << 102) != 0, "tail 00");
        assertTrue(w & (1 << 103) == 0, "not 8888");

        HahaDecode.TagInput memory oneByte = _input(10, 200, 100);
        oneByte.blockHash = bytes32(uint256(0x88));
        assertTrue(tags.compute(oneByte) & (1 << 103) == 0, "single 0x88 byte does not fire");
    }

    function test_opening_moves_exclusive() public view {
        HahaDecode.TagInput memory spiral = _input(10, 200, 100);
        spiral.moveFirst8 = 0x1B; // 0,1,2,3
        uint256 s = tags.compute(spiral);
        assertTrue(s & (1 << 106) != 0, "M_SPIRAL4");
        assertTrue(s & (1 << 107) == 0, "spiral is not a zigzag");
        assertTrue(s & (1 << 105) == 0, "M_STRAIGHT8 removed");

        HahaDecode.TagInput memory zig = _input(10, 200, 100);
        zig.moveFirst8 = 0x11; // 0,1,0,1
        zig.moveNext8 = 0x10; // 0,1,_,_
        uint256 z = tags.compute(zig);
        assertTrue(z & (1 << 107) != 0, "M_ZIGZAG6");
        assertTrue(z & (1 << 106) == 0, "zigzag is not a spiral");
    }

    function test_turns_and_hunger_exclusive() public view {
        HahaDecode.TagInput memory few = _input(10, 1000, 100);
        few.turns = 100; // 100 <= 300, and 100 < 500
        few.longestDry = 40;
        few.score = 40;
        uint256 f = tags.compute(few);
        assertTrue(f & (1 << 115) != 0, "X_FEW_TURNS");
        assertTrue(f & (1 << 116) == 0, "not many");
        assertTrue(f & (1 << 112) != 0, "X_NEVER_HUNGRY");
        assertTrue(f & ((1 << 109) | (1 << 110)) == 0, "not a drought");

        HahaDecode.TagInput memory dry = _input(10, 6000, 100);
        dry.longestDry = 1000;
        dry.turns = 4000;
        uint256 d = tags.compute(dry);
        assertTrue(d & (1 << 109) != 0, "X_DROUGHT_200");
        assertTrue(d & (1 << 110) != 0, "X_ORBIT_1000 stacks with drought");
        assertTrue(d & (1 << 111) == 0, "X_ORBIT_5000 removed");
        assertTrue(d & (1 << 112) == 0, "never-hungry conflicts");
        assertTrue(d & (1 << 116) != 0, "X_MANY_TURNS");
        assertTrue(d & (1 << 115) == 0, "not few");
        assertTrue(d & (1 << 108) == 0, "X_DROUGHT_100 removed");
        assertTrue(d & (1 << 113) == 0, "X_LONG_RUN_25 removed");
    }

    function test_debut_and_back_to_back() public view {
        HahaDecode.TagInput memory first = _input(10, 200, 1);
        first.totalWins = 1;
        first.aiId = bytes32(uint256(0x1234));
        first.prevAiId = first.aiId;
        uint256 h1 = tags.compute(first);
        assertTrue(h1 & (1 << 95) != 0, "P_DEBUT");
        assertTrue(h1 & (1 << 96) == 0, "no back-to-back at height 1");

        HahaDecode.TagInput memory again = _input(10, 200, 2);
        again.totalWins = 2;
        again.aiId = bytes32(uint256(0x1234));
        again.prevAiId = again.aiId;
        uint256 h2 = tags.compute(again);
        assertTrue(h2 & (1 << 96) != 0, "P_BACK_TO_BACK");
        assertTrue(h2 & (1 << 95) == 0, "second win is not a debut");
    }

    function test_obstacles_from_seed() public view {
        assertEq(tags.obstacleCount(bytes32(uint256(11))), 50, "seed 11 has 50 obstacles");
        assertEq(tags.obstacleCount(bytes32(uint256(73))), 100, "seed 73 has 100 obstacles");
        assertEq(tags.obstacleCount(bytes32(0)), 92, "seed 0");
        assertEq(tags.firstFoodDistance(bytes32(0)), 14, "seed 0 first food");

        HahaDecode.TagInput memory few = _input(10, 200, 100);
        few.nobs = 50;
        assertTrue(tags.compute(few) & (1 << 52) != 0, "W_OBS_50");
        assertTrue(tags.compute(few) & (1 << 53) == 0, "not 100");
        assertTrue(tags.compute(few) & ((1 << 54) | (1 << 55)) == 0, "few/many removed");

        HahaDecode.TagInput memory many = _input(10, 200, 100);
        many.nobs = 100;
        assertTrue(tags.compute(many) & (1 << 53) != 0, "W_OBS_100");
        assertTrue(tags.compute(many) & (1 << 52) == 0, "not 50");
    }

    function test_computeForBlock_passes_real_world() public view {
        bytes memory body = hex"0a0a0a0b0a0c"; // (10,10), (10,11), (10,12)
        bytes memory actions = hex"1b10";
        bytes32 seed = bytes32(uint256(11)); // 50 obstacles
        uint256 t1 = tags.computeForBlock(
            100, 10, 13, 200, C.OUTCOME_WALL, 0, 331, bytes32(uint256(1)), bytes32(uint256(1)), seed,
            bytes32(uint256(1)), 1, 2, false, bytes32(0), bytes32(uint256(1)), 0, 2, 50, 0, 0, 5, 0, body, actions,
            type(uint256).max, type(uint256).max
        );
        HahaDecode.TagInput memory in_ = _input(10, 200, 100);
        in_.length = 13;
        in_.finalFood = 331; // (11, 10): one cell right of the head
        in_.seed = seed;
        in_.hx = 10;
        in_.hy = 10;
        in_.tx = 10;
        in_.ty = 12;
        in_.xmin = 10;
        in_.xmax = 10;
        in_.ymin = 10;
        in_.ymax = 12;
        in_.heading = 2;
        in_.nobs = tags.obstacleCount(seed);
        in_.food0dist = tags.firstFoodDistance(seed);
        in_.fooddist = 1;
        in_.moveFirst8 = 0x1b;
        in_.moveNext8 = 0x10;
        uint256 t2 = tags.compute(in_);
        assertEq(t1, t2, "computeForBlock feeds real nobs, food0dist, fooddist");
        assertTrue(t1 & (1 << 52) != 0, "50 obstacles light on the prove path");
        assertTrue(t1 & (1 << 41) != 0, "adjacent final food lights on a death");
    }

    function test_cap_keeps_eleven_highest() public view {
        HahaDecode.TagInput memory in_ = _input(111, 6000, 5);
        in_.recordScore = 0;
        in_.recordSteps = 0;
        in_.outcome = C.OUTCOME_WALL;
        in_.hx = 0;
        in_.hy = 0;
        in_.tx = 0;
        in_.ty = 1;
        in_.xmin = 0;
        in_.xmax = 31;
        in_.ymin = 0;
        in_.ymax = 31;
        in_.nobs = 50;
        in_.food0dist = 0;
        in_.fooddist = 1;
        in_.winningShareHash = bytes32(uint256(1));
        in_.shareTarget = uint256(1) << 23;
        in_.shareCount = 1;
        in_.windowExtended = true;
        in_.totalWins = 1;
        in_.aiId = bytes32(uint256(2));
        in_.prevAiId = bytes32(uint256(3));
        in_.handleBits = 7;
        in_.blockHash = bytes32(uint256(0x8888));
        in_.gameHash = bytes32(uint256(1));
        in_.moveFirst8 = 0x1B;
        in_.longestDry = 200;
        in_.longestStraight = 30;
        in_.turns = 100;
        in_.foodsIn100 = 8;
        in_.firstFoodStep = 30;

        uint256 got = tags.compute(in_);
        assertEq(_pop(got), 11, "exactly 11");
        assertEq(got & ~tags.KEPT_MASK(), 0, "no deleted bits");

        // Top 11 by weight, then bit: 86, 91, 101, 103, 10, 14, 29, 41, 49, 63, 45.
        uint256 want = (uint256(1) << 86) | (uint256(1) << 91) | (uint256(1) << 101) | (uint256(1) << 103)
            | (uint256(1) << 10) | (uint256(1) << 14) | (uint256(1) << 29) | (uint256(1) << 41)
            | (uint256(1) << 49) | (uint256(1) << 63) | (uint256(1) << 45);
        assertEq(got, want, "highest weights kept");
        // G_GIANT (48, weight 10) loses the tie to D_OUROBOROS (45, weight 10).
        assertTrue(got & (1 << 48) == 0, "giant dropped");
        assertTrue(got & (1 << 95) == 0, "debut weight 5 dropped");
        assertEq(tags.traitPoints(got), _siSum(got), "trait points match the capped bitmap");
        assertEq(tags.traitPoints(got), 126, "SI sum of the kept eleven");
    }

    function test_under_cap_keeps_every_hit() public view {
        HahaDecode.TagInput memory in_ = _input(44, 200, 2);
        in_.nobs = 50;
        in_.food0dist = 1;
        uint256 t = tags.compute(in_);
        assertTrue(t & (1 << 8) != 0, "S_PAR");
        assertTrue(t & (1 << 52) != 0, "W_OBS_50");
        assertTrue(t & (1 << 60) != 0, "W_LUCKY_START");
        assertTrue(t & (1 << 63) != 0, "H_FOUNDER");
        assertLe(_pop(t), 11, "under the cap");
        assertEq(tags.traitPoints(t), _siSum(t), "points follow the bitmap");
    }

    function testFuzz_never_deleted_and_at_most_eleven(
        uint16 score,
        uint32 steps,
        uint64 height,
        uint8 outcome,
        uint8 nobs,
        uint8 hx,
        uint8 hy,
        uint32 dry,
        uint256 luckTarget
    ) public view {
        score = uint16(bound(score, 0, 2000));
        height = uint64(bound(height, 1, 1_000_000));
        outcome = uint8(bound(outcome, 1, 4));
        nobs = uint8(bound(nobs, 0, 120));
        hx = uint8(bound(hx, 0, 31));
        hy = uint8(bound(hy, 0, 31));
        HahaDecode.TagInput memory in_ = _input(score, steps, height);
        in_.outcome = outcome;
        in_.nobs = nobs;
        in_.hx = hx;
        in_.hy = hy;
        in_.tx = hx;
        in_.ty = hy == 0 ? 1 : hy - 1;
        in_.longestDry = dry;
        in_.shareTarget = bound(luckTarget, 1, type(uint256).max);
        in_.recordScore = score / 2;
        in_.recordSteps = steps / 2;
        uint256 t = tags.compute(in_);
        assertEq(t & ~tags.KEPT_MASK(), 0, "deleted bit set");
        assertLe(_pop(t), 11, "over cap");
        assertEq(tags.traitPoints(t), _siSum(t), "points drifted from bitmap");
    }

    function test_relation_and_common_tags_removed() public view {
        HahaDecode.TagInput memory in_ = _input(10, 100, 10);
        in_.steps = 10; // would have been steps == height
        uint256 removed = (1 << 17) | (1 << 18) | (1 << 20) | (1 << 23) | (1 << 28) | (1 << 30) | (1 << 31)
            | (1 << 32) | (1 << 34) | (1 << 43) | (1 << 46) | (1 << 50) | (1 << 56) | (1 << 61) | (1 << 78)
            | (1 << 82) | (1 << 105) | (1 << 117);
        assertEq(tags.compute(in_) & removed, 0, "removed families stay dark");
    }
}
