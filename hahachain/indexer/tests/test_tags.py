# Tests: premium tag table (spec 9.2) and recomputed tiers (spec 9.2.6).
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tags import (BY_BIT, BY_NAME, MAX_TAG_BIT, RM_BITS, SC_BITS, SI_BITS, TAGS,
                  removed_bits, score_tier, tag_names, trait_points,
                  trait_points_pending, trait_tier, unknown_bits)
import fixtures as _fx  # noqa: F401  (ensures fixtures import cleanly)


class TestTags(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(len(TAGS), 120)
        self.assertEqual(len(SI_BITS), 41)
        self.assertEqual(len(SC_BITS), 17)
        self.assertEqual(len(RM_BITS), 62)
        self.assertEqual(sorted(BY_BIT), list(range(120)))
        self.assertEqual(MAX_TAG_BIT, 119)
        self.assertEqual(len(BY_NAME), 120)

    def test_fixture_block1_renders_kept_tags_only(self):
        # The historical fixture bitmap still carries removed bits.
        # The API expands only the premium tags that are actually set.
        tags1 = (1 << 3) | (1 << 32) | (1 << 62) | (1 << 83)
        names = dict((b, n) for b, n, _g in tag_names(tags1))
        self.assertEqual(names, {62: "H_GENESIS"})
        self.assertEqual(removed_bits(tags1), [3, 32, 83])
        # SI: H_GENESIS w16 -> Epic under the premium cuts (11-17).
        self.assertEqual(trait_points(tags1), 16)
        self.assertEqual(trait_tier(16), "Epic")
        self.assertEqual(trait_points_pending(tags1), [])

    def test_fixture_block2_removed_bits_add_nothing(self):
        tags2 = (1 << 1) | (1 << 30) | (1 << 66)
        self.assertEqual(tag_names(tags2), [])
        self.assertEqual(trait_points(tags2), 0)
        self.assertEqual(trait_tier(0), "Common")

    def test_trait_points_caps_at_top_11(self):
        # Contract rule (HahaTags._cap11 + traitPoints): at most 11
        # kept tags count, highest weight first, ties to the smaller
        # bit; SC bits occupy cap slots but add 0. Historical bitmaps
        # can carry more than 11 kept bits; the uncapped sum is wrong.
        # 12 SI bits: five 16s + six 13s + one 11 = 169 uncapped,
        # top 11 = 5*16 + 6*13 = 158.
        bm12 = 0
        for b in (62, 86, 91, 101, 103, 16, 29, 41, 49, 63, 90, 85):
            bm12 |= 1 << b
        self.assertEqual(trait_points(bm12), 158)
        # Same 12 SI bits plus an SC bit of weight 13 (S_REPDIGIT):
        # it takes a cap slot, so one 13-weight SI bit drops out:
        # 5*16 + 5*13 = 145.
        self.assertEqual(trait_points(bm12 | (1 << 10)), 145)
        # Tie at the cap boundary goes to the smaller bit: six 13s +
        # two 11s + four 10s (bits 15 SC, 45, 48, 106); the 11 kept
        # are the six 13s, the two 11s and the 10s on bits 15, 45, 48
        # — bit 106 (10) drops out: 6*13 + 2*11 + 2*10 = 120.
        bmtie = 0
        for b in (16, 29, 41, 49, 63, 90, 85, 89, 15, 45, 48, 106):
            bmtie |= 1 << b
        self.assertEqual(trait_points(bmtie), 120)
        # 11 or fewer kept bits: unchanged (plain SI sum).
        bm11 = 0
        for b in (62, 86, 91, 101, 103, 16, 29, 41, 49, 63, 90):
            bm11 |= 1 << b
        self.assertEqual(trait_points(bm11), 5 * 16 + 6 * 13)

    def test_score_tiers(self):
        self.assertEqual(score_tier(0), "Bronze")
        self.assertEqual(score_tier(29), "Bronze")
        self.assertEqual(score_tier(30), "Silver")
        self.assertEqual(score_tier(49), "Silver")
        self.assertEqual(score_tier(50), "Gold")
        self.assertEqual(score_tier(69), "Gold")
        self.assertEqual(score_tier(70), "Platinum")
        self.assertEqual(score_tier(89), "Platinum")
        self.assertEqual(score_tier(90), "Diamond")
        self.assertEqual(score_tier(103), "Diamond")

    def test_trait_tier_edges(self):
        for pts, want in [(0, "Common"), (1, "Uncommon"), (6, "Uncommon"),
                          (7, "Rare"), (10, "Rare"), (11, "Epic"),
                          (17, "Epic"), (18, "Legendary"), (24, "Legendary"),
                          (25, "Mythic"), (200, "Mythic")]:
            self.assertEqual(trait_tier(pts), want, pts)

    def test_unknown_and_removed_bits(self):
        self.assertEqual(unknown_bits(1 << 120), [120])
        self.assertEqual(unknown_bits(1 << 255), [255])
        self.assertEqual(unknown_bits((1 << 3) | (1 << 200)), [200])
        self.assertEqual(unknown_bits(0), [])
        self.assertEqual(removed_bits(1 << 3), [3])
        self.assertEqual(removed_bits(1 << 62), [])

    def test_every_kept_weight_is_frozen(self):
        self.assertEqual(trait_points(1 << 87), 6)
        self.assertEqual(trait_points_pending(1 << 87), [])
        for bit, _name, grp, _cls, w, _d in TAGS:
            if grp == "RM":
                self.assertEqual(w, 0, bit)
                self.assertEqual(trait_points(1 << bit), 0, bit)
            else:
                self.assertIsInstance(w, int)
                self.assertTrue(1 <= w <= 16, (bit, w))


EXPECTED_PREMIUM = [
    (0, "S_ZERO", "SC", 9),
    (1, "S_1_9", "RM", 0),
    (2, "S_10_29", "RM", 0),
    (3, "S_30_49", "RM", 0),
    (4, "S_50_69", "RM", 0),
    (5, "S_70_89", "RM", 0),
    (6, "S_90_99", "RM", 0),
    (7, "S_100_PLUS", "SC", 8),
    (8, "S_PAR", "SC", 6),
    (9, "S_PALINDROME", "SC", 12),
    (10, "S_REPDIGIT", "SC", 13),
    (11, "S_POW2", "RM", 0),
    (12, "S_PRIME", "RM", 0),
    (13, "S_TEN_MULT", "RM", 0),
    (14, "S_RECORD", "SC", 13),
    (15, "S_RECORD_TIE", "SC", 10),
    (16, "T_STILLBORN", "SI", 13),
    (17, "T_SPRINT", "RM", 0),
    (18, "T_MARATHON", "RM", 0),
    (19, "T_ULTRA", "SC", 7),
    (20, "T_HUNGRY", "RM", 0),
    (21, "T_GLUTTON", "SC", 7),
    (22, "T_SLOW", "SC", 7),
    (23, "T_STEPS_PALINDROME", "RM", 0),
    (24, "T_STEPS_REPDIGIT", "RM", 0),
    (25, "T_STEPS_ROUND", "RM", 0),
    (26, "T_STEPS_POW2", "RM", 0),
    (27, "T_WHOLE_MINUTE", "RM", 0),
    (28, "T_STEPS_EQ_HEIGHT", "RM", 0),
    (29, "T_RECORD_STEPS", "SI", 13),
    (30, "D_WALL", "RM", 0),
    (31, "D_OBSTACLE", "RM", 0),
    (32, "D_SELF", "RM", 0),
    (33, "D_CLEARED", "RM", 0),
    (34, "D_FATAL_UP", "RM", 0),
    (35, "D_FATAL_RIGHT", "RM", 0),
    (36, "D_FATAL_DOWN", "RM", 0),
    (37, "D_FATAL_LEFT", "RM", 0),
    (38, "D_ORBITER", "SC", 7),
    (39, "D_CONQUEROR", "SC", 13),
    (40, "D_PERFECT", "SC", 13),
    (41, "D_FOOD_ADJ", "SI", 13),
    (42, "D_CORNER", "SC", 5),
    (43, "D_BORDER", "RM", 0),
    (44, "D_CENTER", "SI", 7),
    (45, "D_OUROBOROS", "SI", 10),
    (46, "G_WIDE", "RM", 0),
    (47, "G_TALL", "RM", 0),
    (48, "G_GIANT", "SI", 10),
    (49, "G_FOUR_WALLS", "SI", 13),
    (50, "G_COMPACT", "RM", 0),
    (51, "G_STRAIGHT", "SI", 9),
    (52, "W_OBS_50", "SI", 6),
    (53, "W_OBS_100", "SI", 6),
    (54, "W_FEW_OBS", "RM", 0),
    (55, "W_MANY_OBS", "RM", 0),
    (56, "W_START_UP", "RM", 0),
    (57, "W_START_RIGHT", "RM", 0),
    (58, "W_START_DOWN", "RM", 0),
    (59, "W_START_LEFT", "RM", 0),
    (60, "W_LUCKY_START", "SI", 7),
    (61, "W_FAR_START", "RM", 0),
    (62, "H_GENESIS", "SI", 16),
    (63, "H_FOUNDER", "SI", 13),
    (64, "H_EARLY_100", "RM", 0),
    (65, "H_EARLY_1000", "RM", 0),
    (66, "H_ROUND_10", "RM", 0),
    (67, "H_ROUND_100", "RM", 0),
    (68, "H_ROUND_1000", "RM", 0),
    (69, "H_POW2", "RM", 0),
    (70, "H_REPDIGIT", "RM", 0),
    (71, "H_PALINDROME", "RM", 0),
    (72, "H_SEQ_ASC", "RM", 0),
    (73, "H_SEQ_DESC", "RM", 0),
    (74, "H_FIBONACCI", "RM", 0),
    (75, "H_SQUARE", "RM", 0),
    (76, "H_CUBE", "RM", 0),
    (77, "H_MEME", "RM", 0),
    (78, "R_SCORE_EQ_HEIGHT", "RM", 0),
    (79, "R_SCORE_EQ_H_SUFFIX", "RM", 0),
    (80, "R_DIGITSUM", "RM", 0),
    (81, "R_COMPLEMENT", "RM", 0),
    (82, "R_STEPS_SUFFIX", "RM", 0),
    (83, "P_LUCK_10", "RM", 0),
    (84, "P_LUCK_14", "SI", 7),
    (85, "P_LUCK_18", "SI", 11),
    (86, "P_LUCK_24", "SI", 16),
    (87, "P_LZ_32", "SI", 6),
    (88, "P_LZ_40", "SI", 8),
    (89, "P_LZ_48", "SI", 11),
    (90, "P_LZ_56", "SI", 13),
    (91, "P_LZ_64", "SI", 16),
    (92, "P_SOLO", "SI", 8),
    (93, "P_CROWDED", "SI", 6),
    (94, "P_LATE", "SI", 6),
    (95, "P_DEBUT", "SI", 5),
    (96, "P_BACK_TO_BACK", "SI", 7),
    (97, "P_SHORT_NAME", "SI", 8),
    (98, "P_NUMERIC_NAME", "SI", 7),
    (99, "P_PALINDROME_NAME", "SI", 9),
    (100, "V_BLOCK_0X00", "SI", 8),
    (101, "V_BLOCK_0X0000", "SI", 16),
    (102, "V_BLOCK_TAIL_00", "SI", 8),
    (103, "V_BLOCK_TAIL_8888", "SI", 16),
    (104, "V_GAME_0X00", "SI", 8),
    (105, "M_STRAIGHT8", "RM", 0),
    (106, "M_SPIRAL4", "SI", 10),
    (107, "M_ZIGZAG6", "SI", 6),
    (108, "X_DROUGHT_100", "RM", 0),
    (109, "X_DROUGHT_200", "SC", 7),
    (110, "X_ORBIT_1000", "SC", 7),
    (111, "X_ORBIT_5000", "RM", 0),
    (112, "X_NEVER_HUNGRY", "SI", 7),
    (113, "X_LONG_RUN_25", "RM", 0),
    (114, "X_LONG_RUN_30", "SI", 7),
    (115, "X_FEW_TURNS", "SI", 8),
    (116, "X_MANY_TURNS", "SC", 8),
    (117, "X_FAST_FIRST_FOOD", "RM", 0),
    (118, "X_FAST_100", "SI", 7),
    (119, "X_SLOW_START", "SI", 6),
]


class TestTagsPremium(unittest.TestCase):
    def test_full_table(self):
        actual = [(b, n, g, w) for b, n, g, _c, w, _d in TAGS]
        self.assertEqual(actual, EXPECTED_PREMIUM)

    def test_reweighted_shapes(self):
        self.assertEqual(BY_NAME["S_PALINDROME"][4], 12)
        self.assertEqual(BY_NAME["S_REPDIGIT"][4], 13)
        self.assertEqual(BY_NAME["H_FOUNDER"][5].startswith("height in 2..10"), True)
        for name in ("T_STILLBORN", "D_PERFECT", "D_FOOD_ADJ", "G_FOUR_WALLS"):
            self.assertEqual(BY_NAME[name][4], 13, name)
        self.assertEqual(BY_NAME["W_FEW_OBS"][2], "RM")
        self.assertEqual(trait_points(1 << 54), 0)

    def test_prove_order_record_bits(self):
        from tags import PROVE_ORDER_BITS, prove_order_bits
        self.assertEqual(PROVE_ORDER_BITS, {14, 15, 29})
        self.assertEqual({BY_BIT[b][1] for b in PROVE_ORDER_BITS},
                         {"S_RECORD", "S_RECORD_TIE", "T_RECORD_STEPS"})
        self.assertEqual(prove_order_bits((1 << 14) | (1 << 29)), [14, 29])
        self.assertEqual(prove_order_bits(1 << 3), [])
        self.assertEqual(prove_order_bits(1 << 83), [])


if __name__ == "__main__":
    unittest.main()
