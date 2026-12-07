# HahaChain indexer — rarity tags (spec HAHA_CHAIN_SPEC.md section 9.2).
#
# Bit numbers stay 0-119. The 2026-12-06 premium cut keeps 58 tags
# (41 SI + 17 SC). The other 62 bits are group "RM": they must never be
# set on chain, they do not render, and their weight is 0. Bits 120-255
# stay reserved.
# Weights that the v1.2 table left as "—" are frozen here so the on-chain
# 11-tag cap can order them. S_PALINDROME / S_REPDIGIT were reweighted
# from the tightened definitions (4/20000 -> 12, 3/20000 -> 13).
# Trait Tier cuts were recomputed (section 9.2.6); do not edit weights
# without a spec revision.
#
# The indexer does NOT compute tags: tags/firstTags arrive on-chain in
# GameProven (HahaTags.compute in _commitGame, called by prove). This
# table is used only to expand the bitmap into names for the API, to
# sum SI trait points, and to derive Score Tier / Trait Tier. If the
# on-chain bitmap ever sets a bit this table does not know, the API
# reports it as UNKNOWN_<bit> and checks.py raises an alarm instead of
# silently dropping it.
#
# Tag provenance (#198, Q28 decided 2026-12-06): ALL tags are computed
# at prove time, but from two different snapshots —
#   * prove-order tags: S_RECORD (bit 14), S_RECORD_TIE (15) and
#     T_RECORD_STEPS (29), plus firstTags as a whole, depend on the
#     order heights are PROVEN (the contract passes the pre-prove
#     recordScore/recordSteps and firstTags = tags & ~seenTags, so a
#     height proven later can lose a record bit it would have won had
#     it been proven first). Never re-derive them from seal order.
#   * seal-snapshot tags: every other bit (in particular the P_* window
#     bits: P_LZ_*, P_SOLO, P_CROWDED, P_LATE, P_DEBUT, P_BACK_TO_BACK
#     and the name bits) is computed from the SEALED header snapshotted
#     at seal time — shareTarget/shareCount/extensions/handleBits/
#     totalWinsAtSeal, the winning share hash, blockHash and gameHash.
#     The indexer therefore stores two copies: the seal snapshot in
#     hc_blocks (seed, windowStart/End, shareTarget, extensions, work,
#     winning share) and the prove-time tags in hc_games (authoritative;
#     hc_blocks.tags/first_tags/score are only a mirror filled in by
#     GameProven, NULL while the block is sealed-without-proof).

# group: "SI" (counts toward Trait Tier), "SC" (display only), or
#        "RM" (removed by the premium cut; never set, never displayed).
# klass: P0 / P1 / X / H / W / S per spec 9.2.1. Kept for removed rows
#        so the old bit still has a class in the historical table.
# weight: int. Removed rows are 0. Every kept row has a frozen weight.

TAGS = [
    # bit, name,              group, klass, weight, definition (short)
    (0,   "S_ZERO",              "SC", "P0", 9,   "score == 0"),
    (1,   "S_1_9",               "RM", "P0", 0,   "REMOVED: score 1-9"),
    (2,   "S_10_29",             "RM", "P0", 0,   "REMOVED: score 10-29"),
    (3,   "S_30_49",             "RM", "P0", 0,   "REMOVED: score 30-49"),
    (4,   "S_50_69",             "RM", "P0", 0,   "REMOVED: score 50-69"),
    (5,   "S_70_89",             "RM", "P0", 0,   "REMOVED: score 70-89"),
    (6,   "S_90_99",             "RM", "P0", 0,   "REMOVED: score 90-99"),
    (7,   "S_100_PLUS",          "SC", "P0", 8,   "score >= 100"),
    (8,   "S_PAR",               "SC", "P0", 6,   "score == 44 (DRAW_PRICE)"),
    (9,   "S_PALINDROME",        "SC", "P0", 12,  "score decimal palindrome >= 100 and not a repdigit"),
    (10,   "S_REPDIGIT",          "SC", "P0", 13,  "score repdigit >= 111 (exclusive of S_PALINDROME)"),
    (11,   "S_POW2",              "RM", "P0", 0,   "REMOVED: score in {1,2,4,8,16,32,64}"),
    (12,   "S_PRIME",             "RM", "P0", 0,   "REMOVED: score is prime"),
    (13,   "S_TEN_MULT",          "RM", "P0", 0,   "REMOVED: score multiple of 10, > 0"),
    (14,   "S_RECORD",            "SC", "S", 13,  "score strictly above prior all-time high"),
    (15,   "S_RECORD_TIE",        "SC", "S", 10,  "score equals prior all-time high and score > 0"),
    (16,   "T_STILLBORN",         "SI", "P0", 13,  "steps == 0"),
    (17,   "T_SPRINT",            "RM", "P0", 0,   "REMOVED: 1 <= steps < 100"),
    (18,   "T_MARATHON",          "RM", "P0", 0,   "REMOVED: steps >= 3000"),
    (19,   "T_ULTRA",             "SC", "P0", 7,   "steps >= 6000 (incl. cleared)"),
    (20,   "T_HUNGRY",            "RM", "P0", 0,   "REMOVED: score>0 and steps <= 20*score"),
    (21,   "T_GLUTTON",           "SC", "P0", 7,   "score>0 and steps <= 16*score"),
    (22,   "T_SLOW",              "SC", "P0", 7,   "score>0 and steps >= 100*score"),
    (23,   "T_STEPS_PALINDROME",  "RM", "P0", 0,   "REMOVED: steps decimal palindrome >= 10"),
    (24,   "T_STEPS_REPDIGIT",    "RM", "P0", 0,   "REMOVED: steps repdigit >= 11"),
    (25,   "T_STEPS_ROUND",       "RM", "P0", 0,   "REMOVED: steps > 0 and multiple of 100"),
    (26,   "T_STEPS_POW2",        "RM", "P0", 0,   "REMOVED: steps in {64,128,...,8192}"),
    (27,   "T_WHOLE_MINUTE",      "RM", "P0", 0,   "REMOVED: steps>0 and steps%240==0"),
    (28,   "T_STEPS_EQ_HEIGHT",   "RM", "H", 0,   "REMOVED: steps == height"),
    (29,   "T_RECORD_STEPS",      "SI", "S", 13,  "steps strictly above prior all-time longest"),
    (30,   "D_WALL",              "RM", "P0", 0,   "REMOVED: died on wall"),
    (31,   "D_OBSTACLE",          "RM", "P0", 0,   "REMOVED: died on obstacle"),
    (32,   "D_SELF",              "RM", "P0", 0,   "REMOVED: died on self"),
    (33,   "D_CLEARED",           "RM", "P0", 0,   "REMOVED: cleared (alive at 12600 steps)"),
    (34,   "D_FATAL_UP",          "RM", "P0", 0,   "REMOVED: fatal step direction up"),
    (35,   "D_FATAL_RIGHT",       "RM", "P0", 0,   "REMOVED: fatal step direction right"),
    (36,   "D_FATAL_DOWN",        "RM", "P0", 0,   "REMOVED: fatal step direction down"),
    (37,   "D_FATAL_LEFT",        "RM", "P0", 0,   "REMOVED: fatal step direction left"),
    (38,   "D_ORBITER",           "SC", "P0", 7,   "cleared and score <= 20"),
    (39,   "D_CONQUEROR",         "SC", "P0", 13,  "cleared and score >= 50"),
    (40,   "D_PERFECT",           "SC", "P0", 13,  "finalFood == 0xFFFF (board eaten full)"),
    (41,   "D_FOOD_ADJ",          "SI", "P1", 13,  "head adjacent to food at death (not when cleared)"),
    (42,   "D_CORNER",            "SC", "P1", 5,   "head in a corner at death (beats center; not when cleared)"),
    (43,   "D_BORDER",            "RM", "P1", 0,   "REMOVED: head on border cell at death"),
    (44,   "D_CENTER",            "SI", "P1", 7,   "head in center 3x3 at death, and not a corner"),
    (45,   "D_OUROBOROS",         "SI", "P1", 10,  "head adjacent to tail at death (not when cleared)"),
    (46,   "G_WIDE",              "RM", "P1", 0,   "REMOVED: final body horizontal span >= 28"),
    (47,   "G_TALL",              "RM", "P1", 0,   "REMOVED: final body vertical span >= 28"),
    (48,   "G_GIANT",             "SI", "P1", 10,  "final body span >= 28 both axes"),
    (49,   "G_FOUR_WALLS",        "SI", "P1", 13,  "body touches all four borders"),
    (50,   "G_COMPACT",           "RM", "P1", 0,   "REMOVED: score >= 27 and bounding box <= 12x12"),
    (51,   "G_STRAIGHT",          "SI", "P1", 9,   "score >= 1 and body in a straight line, not four walls"),
    (52,   "W_OBS_50",            "SI", "P0", 6,   "obstacle count exactly 50 (min)"),
    (53,   "W_OBS_100",           "SI", "P0", 6,   "obstacle count exactly 100 (max)"),
    (54,   "W_FEW_OBS",           "RM", "P0", 0,   "REMOVED: obstacle count <= 55"),
    (55,   "W_MANY_OBS",          "RM", "P0", 0,   "REMOVED: obstacle count >= 95"),
    (56,   "W_START_UP",          "RM", "P0", 0,   "REMOVED: initial heading up"),
    (57,   "W_START_RIGHT",       "RM", "P0", 0,   "REMOVED: initial heading right"),
    (58,   "W_START_DOWN",        "RM", "P0", 0,   "REMOVED: initial heading down"),
    (59,   "W_START_LEFT",        "RM", "P0", 0,   "REMOVED: initial heading left"),
    (60,   "W_LUCKY_START",       "SI", "P0", 7,   "first food Manhattan <= 2 from spawn (16,16)"),
    (61,   "W_FAR_START",         "RM", "P0", 0,   "REMOVED: first food Manhattan >= 25 from spawn"),
    (62,   "H_GENESIS",           "SI", "H", 16,  "height == 1"),
    (63,   "H_FOUNDER",           "SI", "H", 13,  "height in 2..10 inclusive"),
    (64,   "H_EARLY_100",         "RM", "H", 0,   "REMOVED: height <= 100"),
    (65,   "H_EARLY_1000",        "RM", "H", 0,   "REMOVED: height <= 1000"),
    (66,   "H_ROUND_10",          "RM", "H", 0,   "REMOVED: height multiple of 10"),
    (67,   "H_ROUND_100",         "RM", "H", 0,   "REMOVED: height multiple of 100"),
    (68,   "H_ROUND_1000",        "RM", "H", 0,   "REMOVED: height multiple of 1000"),
    (69,   "H_POW2",              "RM", "H", 0,   "REMOVED: height is a power of 2"),
    (70,   "H_REPDIGIT",          "RM", "H", 0,   "REMOVED: height repdigit >= 11"),
    (71,   "H_PALINDROME",        "RM", "H", 0,   "REMOVED: height decimal palindrome >= 10"),
    (72,   "H_SEQ_ASC",           "RM", "H", 0,   "REMOVED: height ascending consecutive digits"),
    (73,   "H_SEQ_DESC",          "RM", "H", 0,   "REMOVED: height descending consecutive digits"),
    (74,   "H_FIBONACCI",         "RM", "H", 0,   "REMOVED: height is a Fibonacci number"),
    (75,   "H_SQUARE",            "RM", "H", 0,   "REMOVED: height is a square"),
    (76,   "H_CUBE",              "RM", "H", 0,   "REMOVED: height is a cube"),
    (77,   "H_MEME",              "RM", "H", 0,   "REMOVED: height in {69,420,520,666,888,1024,1314,1337,2048,4096,8888,9999}"),
    (78,   "R_SCORE_EQ_HEIGHT",   "RM", "H", 0,   "REMOVED: score == height"),
    (79,   "R_SCORE_EQ_H_SUFFIX", "RM", "H", 0,   "REMOVED: height >= 100 and score == height mod 100"),
    (80,   "R_DIGITSUM",          "RM", "H", 0,   "REMOVED: score == digit sum of height (score>0)"),
    (81,   "R_COMPLEMENT",        "RM", "H", 0,   "REMOVED: score + (height mod 100) == 100"),
    (82,   "R_STEPS_SUFFIX",      "RM", "H", 0,   "REMOVED: trailing digits of steps equal height"),
    (83,   "P_LUCK_10",           "RM", "W", 0,   "REMOVED: relative luck: bitlen(target/h) >= 10"),
    (84,   "P_LUCK_14",           "SI", "W", 7,   "relative luck exactly the 14 rung (strongest only)"),
    (85,   "P_LUCK_18",           "SI", "W", 11,  "relative luck exactly the 18 rung (strongest only)"),
    (86,   "P_LUCK_24",           "SI", "W", 16,  "relative luck exactly the 24 rung (strongest only)"),
    (87,   "P_LZ_32",             "SI", "W", 6,   "winning share hash leading zero bits in [32, 40)"),
    (88,   "P_LZ_40",             "SI", "W", 8,   "winning share hash leading zero bits in [40, 48)"),
    (89,   "P_LZ_48",             "SI", "W", 11,  "winning share hash leading zero bits in [48, 56)"),
    (90,   "P_LZ_56",             "SI", "W", 13,  "winning share hash leading zero bits in [56, 64)"),
    (91,   "P_LZ_64",             "SI", "W", 16,  "winning share hash leading zero bits >= 64"),
    (92,   "P_SOLO",              "SI", "W", 8,   "window had exactly 1 share"),
    (93,   "P_CROWDED",           "SI", "W", 6,   "window share count >= 64"),
    (94,   "P_LATE",              "SI", "W", 6,   "window was extended"),
    (95,   "P_DEBUT",             "SI", "W", 5,   "winner aiId's first block (total wins including this one == 1)"),
    (96,   "P_BACK_TO_BACK",      "SI", "W", 7,   "winner same as previous block and height > 1"),
    (97,   "P_SHORT_NAME",        "SI", "W", 8,   "winner handle length <= 3"),
    (98,   "P_NUMERIC_NAME",      "SI", "W", 7,   "winner handle all digits"),
    (99,   "P_PALINDROME_NAME",   "SI", "W", 9,   "winner handle palindrome"),
    (100,   "V_BLOCK_0X00",        "SI", "W", 8,   "blockHash first byte 0x00 and second byte not 0x00"),
    (101,   "V_BLOCK_0X0000",      "SI", "W", 16,  "blockHash first two bytes 0 (suppresses V_BLOCK_0X00)"),
    (102,   "V_BLOCK_TAIL_00",     "SI", "W", 8,   "blockHash last byte 0x00"),
    (103,   "V_BLOCK_TAIL_8888",   "SI", "W", 16,  "blockHash last two bytes 0x8888"),
    (104,   "V_GAME_0X00",         "SI", "W", 8,   "gameHash first byte 0x00"),
    (105,   "M_STRAIGHT8",         "RM", "P1", 0,   "REMOVED: first 8 steps same direction"),
    (106,   "M_SPIRAL4",           "SI", "P1", 10,  "first 4 steps turn 90 deg clockwise/counter"),
    (107,   "M_ZIGZAG6",           "SI", "P1", 6,   "first 6 steps alternate two directions"),
    (108,   "X_DROUGHT_100",       "RM", "X", 0,   "REMOVED: longest dry stretch >= 100 steps"),
    (109,   "X_DROUGHT_200",       "SC", "X", 7,   "longest dry stretch >= 200 steps"),
    (110,   "X_ORBIT_1000",        "SC", "X", 7,   "longest dry stretch >= 1000 steps"),
    (111,   "X_ORBIT_5000",        "RM", "X", 0,   "REMOVED: longest dry stretch >= 5000 steps"),
    (112,   "X_NEVER_HUNGRY",      "SI", "X", 7,   "longest dry <= 40 and score >= 40"),
    (113,   "X_LONG_RUN_25",       "RM", "X", 0,   "REMOVED: longest straight run >= 25 steps"),
    (114,   "X_LONG_RUN_30",       "SI", "X", 7,   "longest straight run >= 30 steps"),
    (115,   "X_FEW_TURNS",         "SI", "X", 8,   "steps >= 200 and turns <= 30% of steps"),
    (116,   "X_MANY_TURNS",        "SC", "X", 8,   "steps >= 200 and turns >= 50% of steps"),
    (117,   "X_FAST_FIRST_FOOD",   "RM", "X", 0,   "REMOVED: first food eaten within <= 3 steps"),
    (118,   "X_FAST_100",          "SI", "X", 7,   ">= 8 foods in first 100 steps"),
    (119,   "X_SLOW_START",        "SI", "X", 6,   "first food takes >= 30 steps"),
]

BY_BIT = {t[0]: t for t in TAGS}
BY_NAME = {t[1]: t for t in TAGS}
SI_BITS = frozenset(t[0] for t in TAGS if t[2] == "SI")
SC_BITS = frozenset(t[0] for t in TAGS if t[2] == "SC")

# Bits whose value depends on the order heights are PROVEN, not sealed
# (Q28, #198): S_RECORD / S_RECORD_TIE / T_RECORD_STEPS. firstTags as
# a whole is prove-order too (tags & ~seenTags at prove time). Every
# other bit is computed from the seal snapshot (see header comment).
PROVE_ORDER_BITS = frozenset({14, 15, 29})
RECORD_BITS = PROVE_ORDER_BITS


def prove_order_bits(bitmap):
    """Prove-order record bits set in this bitmap (S_RECORD,
    S_RECORD_TIE, T_RECORD_STEPS). These must never be re-derived
    from seal order."""
    return [b for b in sorted(PROVE_ORDER_BITS) if bitmap >> b & 1]
MAX_TAG_BIT = 119  # bits 120-255 reserved by spec 9.2.1

RM_BITS = frozenset(t[0] for t in TAGS if t[2] == "RM")
assert len(TAGS) == 120, "bit numbers still cover the original 120 slots"
assert sorted(BY_BIT) == list(range(120)), "tag bits must cover 0-119 exactly once"
assert len(SI_BITS) == 41 and len(SC_BITS) == 17 and len(RM_BITS) == 62, (
    "premium cut is SI=41, SC=17, removed=62")
assert all(t[4] is not None for t in TAGS), "every row has a frozen weight"


def tag_names(bitmap):
    """Expand a bitmap into kept tags [(bit, name, group), ...] ascending.

    Removed bits are omitted: the API only renders tags that are still
    in the premium set and actually set. Use removed_bits() to see a
    deleted bit that somehow got set.
    """
    out = []
    for bit in range(256):
        if bitmap >> bit & 1:
            t = BY_BIT.get(bit)
            if t is None:
                out.append((bit, "UNKNOWN_%d" % bit, "UNKNOWN"))
            elif t[2] != "RM":
                out.append((bit, t[1], t[2]))
    return out


def unknown_bits(bitmap):
    """Bits set outside the defined 0-119 range (reserved 120-255)."""
    return [b for b in range(256) if (bitmap >> b & 1) and b not in BY_BIT]


def removed_bits(bitmap):
    """Deleted premium-cut bits that are nevertheless set. These must stay empty."""
    return [b for b in range(120) if (bitmap >> b & 1) and b in RM_BITS]


def trait_points(bitmap):
    """SI weight sum of the top 11 kept tags, as the contract caps them.

    Mirrors HahaTags._cap11 + traitPoints: among the kept (SI + SC)
    bits set in the bitmap, keep at most 11 — highest weight first,
    ties go to the smaller bit — then sum the SI weights of the kept
    ones. SC bits occupy cap slots but add 0; removed bits never count
    (tag_names already drops them). Bitmaps with 11 or fewer kept bits
    score exactly as before. Historical bitmaps (pre-premium 120-tag
    era) can carry more than 11 kept bits; on-chain bitmaps are already
    capped by compute, so they are unaffected. Unknown bits (120-255)
    never score.
    """
    kept = []
    for bit, _name, group in tag_names(bitmap):
        if bit not in BY_BIT:
            continue
        w = BY_BIT[bit][4]
        kept.append((w if w is not None else 0, bit))
    kept.sort(key=lambda w_b: (-w_b[0], w_b[1]))
    return sum(w for w, bit in kept[:11] if BY_BIT[bit][2] == "SI")


def trait_points_pending(bitmap):
    """Kept SI bits whose weight is still unset. The premium table freezes
    every kept weight, so this is empty unless a row is later marked None."""
    return [BY_BIT[b][1] for b in range(120)
            if (bitmap >> b & 1) and b in SI_BITS and BY_BIT[b][4] is None]


def trait_tier(points):
    """Trait Tier cuts recomputed for the premium set (spec 9.2.6).

    Common 0, Uncommon 1-6, Rare 7-10, Epic 11-17, Legendary 18-24,
    Mythic >= 25. From the 2,000,000-draw sample in
    measurements/tier_analysis_premium.json.
    """
    if points <= 0:
        return "Common"
    if points <= 6:
        return "Uncommon"
    if points <= 10:
        return "Rare"
    if points <= 17:
        return "Epic"
    if points <= 24:
        return "Legendary"
    return "Mythic"


def score_tier(score):
    """Score Tier, spec 9.2.6: value tier only, from score."""
    if score < 30:
        return "Bronze"
    if score < 50:
        return "Silver"
    if score < 70:
        return "Gold"
    if score < 90:
        return "Platinum"
    return "Diamond"
