"""HahaChain premium tag predicates (spec section 9.2, L 2026-12-06).

Bit number is the index in T. Removed tags stay in the list so the bit
numbers do not move, and their predicate is always false. Import T; do not
require measurement files.
"""
import json
from pathlib import Path

_MEAS = Path(__file__).resolve().parents[1] / "docs" / "measurements"
rows = []
N = 0

def pal_score(n):
    s = str(n)
    return n >= 100 and s == s[::-1] and not (n >= 111 and len(set(s)) == 1)

def rep_score(n):
    s = str(n)
    return n >= 111 and len(set(s)) == 1

def dead(r):
    return r["outcome"] in (1, 2, 3)

def corner(r):
    return r["hx"] in (0, 31) and r["hy"] in (0, 31)

T = []  # (name, class, description, pred(r) or None, theory)
def t(name, cls, desc, pred=None, theory=""):
    T.append((name, cls, desc, pred, theory))

def gone(name, cls, why):
    t(name, cls, "REMOVED（%s）" % why, lambda r: False)

# A score
t("S_ZERO", "P0", "score == 0", lambda r: r["score"] == 0)
gone("S_1_9", "P0", "普通分数段，不稀有")
gone("S_10_29", "P0", "普通分数段，不稀有")
gone("S_30_49", "P0", "普通分数段，不稀有")
gone("S_50_69", "P0", "普通分数段，不稀有")
gone("S_70_89", "P0", "普通分数段，不稀有")
gone("S_90_99", "P0", "普通分数段，不稀有")
t("S_100_PLUS", "P0", "score ≥ 100（Century）", lambda r: r["score"] >= 100)
t("S_PAR", "P0", "score == 44（等于抽奖价 DRAW_PRICE）", lambda r: r["score"] == 44)
t("S_PALINDROME", "P0", "score 十进制回文且 ≥ 100，且不是全同数字（101、121；111 只算 S_REPDIGIT）", lambda r: pal_score(r["score"]))
t("S_REPDIGIT", "P0", "score 全同数字且 ≥ 111（111、222、888…）；与回文重叠时只亮这一条", lambda r: rep_score(r["score"]))
gone("S_POW2", "P0", "常见分，没意思")
gone("S_PRIME", "P0", "常见分，没意思")
gone("S_TEN_MULT", "P0", "常见分，没意思")
t("S_RECORD", "S", "分数严格高于此前全链最高分（与 S_RECORD_TIE 互斥，只留更强的纪录）", None, "随高度递减")
t("S_RECORD_TIE", "S", "分数等于此前全链最高分且 score > 0（不与 S_RECORD 同时亮）", None, "")
# B steps
t("T_STILLBORN", "P0", "steps == 0（第一步就死）", lambda r: r["steps"] == 0)
gone("T_SPRINT", "P0", "普通短局，不稀有")
gone("T_MARATHON", "P0", "弱档，被 T_ULTRA 包含")
t("T_ULTRA", "P0", "steps ≥ 6000（含通关）", lambda r: r["steps"] >= 6000)
gone("T_HUNGRY", "P0", "被 T_GLUTTON 包含，且较常见")
t("T_GLUTTON", "P0", "score>0 且 steps ≤ 16×score（更快）", lambda r: r["score"] > 0 and r["steps"] <= 16 * r["score"])
t("T_SLOW", "P0", "score>0 且 steps ≥ 100×score（慢吞吞）", lambda r: r["score"] > 0 and r["steps"] >= 100 * r["score"])
gone("T_STEPS_PALINDROME", "P0", "步数数字形态，没意思")
gone("T_STEPS_REPDIGIT", "P0", "步数数字形态，没意思")
gone("T_STEPS_ROUND", "P0", "步数数字形态，没意思")
gone("T_STEPS_POW2", "P0", "步数数字形态，没意思")
gone("T_WHOLE_MINUTE", "P0", "没意思")
gone("T_STEPS_EQ_HEIGHT", "H", "与高度对数字，没意思")
t("T_RECORD_STEPS", "S", "步数严格高于此前全链最长（链状态）", None, "")
# C death
gone("D_WALL", "P0", "与卡面结果重复")
gone("D_OBSTACLE", "P0", "与卡面结果重复")
gone("D_SELF", "P0", "与卡面结果重复")
gone("D_CLEARED", "P0", "与卡面结果重复")
for _k, _n in enumerate(["UP", "RIGHT", "DOWN", "LEFT"]):
    gone("D_FATAL_" + _n, "P0", "几乎必中一个，不稀有")
t("D_ORBITER", "P0", "通关且 score ≤ 20（与 D_CONQUEROR 互斥）", lambda r: r["outcome"] == 4 and r["score"] <= 20)
t("D_CONQUEROR", "P0", "通关且 score ≥ 50（与 D_ORBITER 互斥）", lambda r: r["outcome"] == 4 and r["score"] >= 50)
t("D_PERFECT", "P0", "finalFood==0xFFFF（棋盘吃满，无食物可放）", lambda r: r["food"] < 0)
t("D_FOOD_ADJ", "P1", "死时头与食物曼哈顿距离 == 1（通关不亮）", lambda r: dead(r) and r["fooddist"] == 1)
t("D_CORNER", "P1", "死时头在四个角之一（优先于 D_CENTER；通关不亮）", lambda r: dead(r) and corner(r))
gone("D_BORDER", "P1", "常见，且被 D_CORNER 包含")
t("D_CENTER", "P1", "死时头在中心 3×3，且不在角上（通关不亮）", lambda r: dead(r) and not corner(r) and 15 <= r["hx"] <= 17 and 15 <= r["hy"] <= 17)
t("D_OUROBOROS", "P1", "死时头与尾相邻（通关不亮）", lambda r: dead(r) and abs(r["hx"] - r["tx"]) + abs(r["hy"] - r["ty"]) == 1)
# D geometry
gone("G_WIDE", "P1", "普通形态")
gone("G_TALL", "P1", "普通形态")
t("G_GIANT", "P1", "横纵跨度都 ≥ 28（可与 G_FOUR_WALLS 同时亮，封顶再裁）", lambda r: r["xmax"] - r["xmin"] + 1 >= 28 and r["ymax"] - r["ymin"] + 1 >= 28)
t("G_FOUR_WALLS", "P1", "蛇身触到四条边界（与 G_STRAIGHT 互斥）", lambda r: r["xmin"] == 0 and r["xmax"] == 31 and r["ymin"] == 0 and r["ymax"] == 31)
gone("G_COMPACT", "P1", "普通形态")
t("G_STRAIGHT", "P1", "score ≥ 1 且蛇身一字排开，且没有贴满四边", lambda r: r["score"] >= 1 and (r["xmax"] == r["xmin"] or r["ymax"] == r["ymin"]) and not (r["xmin"] == 0 and r["xmax"] == 31 and r["ymin"] == 0 and r["ymax"] == 31))
# E world from seed
t("W_OBS_50", "P0", "障碍数恰为 50（最少；与 W_OBS_100 互斥）", lambda r: r["nobs"] == 50)
t("W_OBS_100", "P0", "障碍数恰为 100（最多；与 W_OBS_50 互斥）", lambda r: r["nobs"] == 100)
gone("W_FEW_OBS", "P0", "不稀有")
gone("W_MANY_OBS", "P0", "不稀有")
for _k, _n in enumerate(["UP", "RIGHT", "DOWN", "LEFT"]):
    gone("W_START_" + _n, "P0", "约四分之一的局，不稀有")
t("W_LUCKY_START", "P0", "第一颗食物离出生点（16,16）曼哈顿距离 ≤ 2", lambda r: r["food0dist"] <= 2)
gone("W_FAR_START", "P0", "常见")
# H heights: only identity. Digit shapes repeat the height printed on the card.
t("H_GENESIS", "H", "高度 == 1（此时不亮 H_FOUNDER）", None, "按高度确定")
t("H_FOUNDER", "H", "高度 2–10（含 2 和 10；高度 1 不亮）", None, "按高度确定")
for _n, _why in [
    ("H_EARLY_100", "高度数字/阶段形态，与卡面高度重复"),
    ("H_EARLY_1000", "高度数字/阶段形态，与卡面高度重复"),
    ("H_ROUND_10", "高度数字形态，与卡面高度重复"),
    ("H_ROUND_100", "高度数字形态，与卡面高度重复"),
    ("H_ROUND_1000", "高度数字形态，与卡面高度重复"),
    ("H_POW2", "高度数字形态，与卡面高度重复"),
    ("H_REPDIGIT", "高度数字形态，与卡面高度重复"),
    ("H_PALINDROME", "高度数字形态，与卡面高度重复"),
    ("H_SEQ_ASC", "高度数字形态，与卡面高度重复"),
    ("H_SEQ_DESC", "高度数字形态，与卡面高度重复"),
    ("H_FIBONACCI", "高度数字形态，与卡面高度重复"),
    ("H_SQUARE", "高度数字形态，与卡面高度重复"),
    ("H_CUBE", "高度数字形态，与卡面高度重复"),
    ("H_MEME", "高度数字形态，与卡面高度重复"),
]:
    gone(_n, "H", _why)
gone("R_SCORE_EQ_HEIGHT", "H", "分数和高度都印在卡上，对数字没意思")
gone("R_SCORE_EQ_H_SUFFIX", "H", "分数和高度都印在卡上，对数字没意思")
gone("R_DIGITSUM", "H", "分数和高度都印在卡上，对数字没意思")
gone("R_COMPLEMENT", "H", "分数和高度都印在卡上，对数字没意思")
gone("R_STEPS_SUFFIX", "H", "步数和高度对数字，没意思")
# P PoW & miner. Luck and leading-zero ladders light only the strongest rung.
gone("P_LUCK_10", "W", "太常见")
t("P_LUCK_14", "W", "相对幸运位长 ≥ 14 且 < 18（只亮最高档）", None, "")
t("P_LUCK_18", "W", "相对幸运位长 ≥ 18 且 < 24（只亮最高档）", None, "")
t("P_LUCK_24", "W", "相对幸运位长 ≥ 24（只亮最高档）", None, "")
t("P_LZ_32", "W", "赢家 share 哈希前导 0 位 ≥ 32 且 < 40（只亮最高档）", None, "")
t("P_LZ_40", "W", "前导 0 位 ≥ 40 且 < 48（只亮最高档）", None, "")
t("P_LZ_48", "W", "前导 0 位 ≥ 48 且 < 56（只亮最高档）", None, "")
t("P_LZ_56", "W", "前导 0 位 ≥ 56 且 < 64（只亮最高档）", None, "")
t("P_LZ_64", "W", "前导 0 位 ≥ 64（只亮最高档）", None, "")
t("P_SOLO", "W", "窗口里只有 1 个 share（与 P_CROWDED 互斥）", None, "")
t("P_CROWDED", "W", "窗口里 share 数 ≥ 64（与 P_SOLO 互斥）", None, "")
t("P_LATE", "W", "窗口发生过顺延", None, "")
t("P_DEBUT", "W", "赢家 aiId 的第一块（totalWins 含本块 == 1；与回头中在真实链状态下互斥）", None, "")
t("P_BACK_TO_BACK", "W", "高度 > 1 且赢家与上一块相同", None, "")
t("P_SHORT_NAME", "W", "赢家 handle 长度 ≤ 3（可与其它名字标签叠）", None, "")
t("P_NUMERIC_NAME", "W", "赢家 handle 全为数字（可叠）", None, "")
t("P_PALINDROME_NAME", "W", "赢家 handle 回文（可叠）", None, "")
t("V_BLOCK_0X00", "W", "blockHash 首字节为 0x00，且第二字节不是 0x00", None, "1/256 量级，扣掉 0000")
t("V_BLOCK_0X0000", "W", "blockHash 前两字节为 0（此时不亮 V_BLOCK_0X00）", None, "1/65536")
t("V_BLOCK_TAIL_00", "W", "blockHash 末字节 0x00（与末尾 8888 互斥）", None, "1/256")
t("V_BLOCK_TAIL_8888", "W", "blockHash 末两字节 0x8888（与末尾 00 互斥）", None, "1/65536")
t("V_GAME_0X00", "W", "gameHash 首字节 0x00", None, "1/256")
gone("M_STRAIGHT8", "P1", "太常见")
t("M_SPIRAL4", "P1", "前 4 步方向依次顺时针或逆时针转 90°（与 M_ZIGZAG6 互斥）", lambda r: len(r["first8"]) >= 4 and (all((r["first8"][k + 1] - r["first8"][k]) % 4 == 1 for k in range(3)) or all((r["first8"][k] - r["first8"][k + 1]) % 4 == 1 for k in range(3))))
t("M_ZIGZAG6", "P1", "前 6 步只用两个方向交替，且不是前 4 步螺旋", lambda r: len(r["first8"]) >= 6 and len(set(r["first8"][:6])) == 2 and all(r["first8"][k] != r["first8"][k + 1] for k in range(5)) and not (len(r["first8"]) >= 4 and (all((r["first8"][k + 1] - r["first8"][k]) % 4 == 1 for k in range(3)) or all((r["first8"][k] - r["first8"][k + 1]) % 4 == 1 for k in range(3)))))
gone("X_DROUGHT_100", "X", "弱档，被 X_DROUGHT_200 包含")
t("X_DROUGHT_200", "X", "最长未进食连续步数 ≥ 200（可与 X_ORBIT_1000 同时亮）", lambda r: r["longest_dry"] >= 200)
t("X_ORBIT_1000", "X", "最长未进食连续步数 ≥ 1000（原地绕圈）", lambda r: r["longest_dry"] >= 1000)
gone("X_ORBIT_5000", "X", "同一故事的更高弱叠")
t("X_NEVER_HUNGRY", "X", "最长未进食 ≤ 40 步且 score ≥ 40（与干旱/绕圈互斥）", lambda r: r["longest_dry"] <= 40 and r["score"] >= 40)
gone("X_LONG_RUN_25", "X", "弱档，被 X_LONG_RUN_30 包含")
t("X_LONG_RUN_30", "X", "最长直线连走 ≥ 30 步", lambda r: r["longest_straight"] >= 30)
t("X_FEW_TURNS", "X", "steps ≥ 200 且转向次数 ≤ 30% × steps（与 X_MANY_TURNS 互斥）", lambda r: r["steps"] >= 200 and r["turns"] <= (r["steps"] * 3) // 10)
t("X_MANY_TURNS", "X", "steps ≥ 200 且转向次数 ≥ 50% × steps（与 X_FEW_TURNS 互斥）", lambda r: r["steps"] >= 200 and r["turns"] >= r["steps"] // 2 and not (r["turns"] <= (r["steps"] * 3) // 10))
gone("X_FAST_FIRST_FOOD", "X", "太常见")
t("X_FAST_100", "X", "前 100 步吃到 ≥ 8 颗", lambda r: r["foods100"] >= 8)
t("X_SLOW_START", "X", "第一颗食物要 ≥ 30 步才吃到", lambda r: r["first_food"] is not None and r["first_food"] >= 30)

assert len(T) == 120, len(T)

if __name__ == "__main__":
    facts = _MEAS / "tagfacts.json"
    if facts.exists():
        rows = json.load(open(facts))
        N = len(rows)
    kept = 0
    for b, (n, c, d, p, th) in enumerate(T):
        f = ""
        if p and rows and not d.startswith("REMOVED"):
            k = sum(1 for r in rows if p(r))
            f = f"{k}/{N}"
        if not d.startswith("REMOVED"):
            kept += 1
        print(b, n, c, f)
    print("kept", kept, "of", len(T))
