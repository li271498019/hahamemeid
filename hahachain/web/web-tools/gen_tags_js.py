"""Generate web/js/hahachain-tags.js from measurements/tag_analysis_20000.json (spec v1.2 §9.2, 20,000 games, frozen 2026-12-05 L t210u)."""
import json
d = json.load(open('/workspace/haha-chain/measurements/tag_analysis_20000.json'))
assert d['N'] == 20000
EN = {
'S_ZERO':'score == 0','S_1_9':'score 1–9','S_10_29':'score 10–29','S_30_49':'score 30–49','S_50_69':'score 50–69','S_70_89':'score 70–89','S_90_99':'score 90–99','S_100_PLUS':'score ≥ 100 (Century)',
'S_PAR':'score == 44 (equals the draw price)','S_PALINDROME':'score is a palindrome ≥ 10','S_REPDIGIT':'score is a repdigit ≥ 11','S_POW2':'score ∈ {1,2,4,…,64}','S_PRIME':'score is prime','S_TEN_MULT':'score is a positive multiple of 10',
'S_RECORD':'new all-time high score on the chain','S_RECORD_TIE':'ties the all-time high score',
'T_STILLBORN':'died on the first step','T_SPRINT':'1 ≤ steps < 100','T_MARATHON':'steps ≥ 3000','T_ULTRA':'steps ≥ 6000 (incl. clears)','T_HUNGRY':'steps ≤ 20 × score (fast eater)','T_GLUTTON':'steps ≤ 16 × score (faster)','T_SLOW':'steps ≥ 100 × score (slowpoke)',
'T_STEPS_PALINDROME':'steps is a palindrome ≥ 10','T_STEPS_REPDIGIT':'steps is a repdigit ≥ 11','T_STEPS_ROUND':'steps is a multiple of 100','T_STEPS_POW2':'steps is a power of two (64…8192)','T_WHOLE_MINUTE':'game time is a whole minute (steps % 240 == 0)','T_STEPS_EQ_HEIGHT':'steps == height','T_RECORD_STEPS':'longest game on the chain so far',
'D_WALL':'hit the wall','D_OBSTACLE':'hit a rock','D_SELF':'bit itself','D_CLEARED':'cleared (alive after 12,600 steps)','D_FATAL_UP':'fatal move was up','D_FATAL_RIGHT':'fatal move was right','D_FATAL_DOWN':'fatal move was down','D_FATAL_LEFT':'fatal move was left',
'D_ORBITER':'cleared with score ≤ 20 (orbited to the end)','D_CONQUEROR':'cleared with score ≥ 50','D_PERFECT':'board full, no food left','D_FOOD_ADJ':'died one cell from food','D_CORNER':'died in a corner','D_BORDER':'died on the border','D_CENTER':'died in the center 3×3','D_OUROBOROS':'died with head next to tail',
'G_WIDE':'body spans ≥ 28 columns','G_TALL':'body spans ≥ 28 rows','G_GIANT':'body spans ≥ 28 both ways','G_FOUR_WALLS':'body touches all four borders','G_COMPACT':'score ≥ 27 inside a 12×12 box','G_STRAIGHT':'body in one straight line',
'W_OBS_50':'exactly 50 rocks (minimum)','W_OBS_100':'exactly 100 rocks (maximum)','W_FEW_OBS':'≤ 55 rocks','W_MANY_OBS':'≥ 95 rocks','W_START_UP':'starts facing up','W_START_RIGHT':'starts facing right','W_START_DOWN':'starts facing down','W_START_LEFT':'starts facing left','W_LUCKY_START':'first food ≤ 2 cells from spawn','W_FAR_START':'first food ≥ 25 cells from spawn',
'H_GENESIS':'height 1','H_FOUNDER':'height ≤ 10','H_EARLY_100':'height ≤ 100','H_EARLY_1000':'height ≤ 1000','H_ROUND_10':'height multiple of 10','H_ROUND_100':'height multiple of 100','H_ROUND_1000':'height multiple of 1000','H_POW2':'height is a power of two','H_REPDIGIT':'height is a repdigit ≥ 11','H_PALINDROME':'height is a palindrome ≥ 10','H_SEQ_ASC':'height digits ascend (123…)','H_SEQ_DESC':'height digits descend (321…)','H_FIBONACCI':'height is a Fibonacci number','H_SQUARE':'height is a square','H_CUBE':'height is a cube','H_MEME':'meme height (69, 420, 520, 666, 888, 1024, 1314, 1337…)',
'R_SCORE_EQ_HEIGHT':'score == height','R_SCORE_EQ_H_SUFFIX':'score == height mod 100 (height ≥ 100)','R_DIGITSUM':'score == digit sum of height','R_COMPLEMENT':'score + (height mod 100) == 100','R_STEPS_SUFFIX':'steps ends with the height digits',
'P_LUCK_10':'winning share ≥ 2^10 below the target','P_LUCK_14':'winning share ≥ 2^14 below the target','P_LUCK_18':'winning share ≥ 2^18 below the target','P_LUCK_24':'winning share ≥ 2^24 below the target',
'P_LZ_32':'winning share hash has ≥ 32 leading zero bits','P_LZ_40':'≥ 40 leading zero bits','P_LZ_48':'≥ 48 leading zero bits','P_LZ_56':'≥ 56 leading zero bits','P_LZ_64':'≥ 64 leading zero bits',
'P_SOLO':'only one share in the window','P_CROWDED':'≥ 64 shares in the window','P_LATE':'window was extended','P_DEBUT':'winner\'s first block','P_BACK_TO_BACK':'same winner as the previous block','P_SHORT_NAME':'winner handle ≤ 3 chars','P_NUMERIC_NAME':'winner handle is all digits','P_PALINDROME_NAME':'winner handle is a palindrome',
'V_BLOCK_0X00':'blockHash starts with 0x00','V_BLOCK_0X0000':'blockHash starts with 0x0000','V_BLOCK_TAIL_00':'blockHash ends with 00','V_BLOCK_TAIL_8888':'blockHash ends with 8888','V_GAME_0X00':'gameHash starts with 0x00',
'M_STRAIGHT8':'first 8 moves in one direction','M_SPIRAL4':'first 4 moves spiral','M_ZIGZAG6':'first 6 moves zigzag',
'X_DROUGHT_100':'went ≥ 100 steps without food','X_DROUGHT_200':'went ≥ 200 steps without food','X_ORBIT_1000':'≥ 1000 steps without food (orbiting)','X_ORBIT_5000':'≥ 5000 steps without food','X_NEVER_HUNGRY':'never > 40 steps without food, score ≥ 40',
'X_LONG_RUN_25':'straight run ≥ 25 steps','X_LONG_RUN_30':'straight run ≥ 30 steps','X_FEW_TURNS':'turned on ≤ 30% of steps','X_MANY_TURNS':'turned on ≥ 50% of steps','X_FAST_FIRST_FOOD':'first food within 3 steps','X_FAST_100':'≥ 8 food in the first 100 steps','X_SLOW_START':'first food took ≥ 30 steps',
}
ZHFIX = {'D_FATAL_UP':'致命一步向上','D_FATAL_RIGHT':'致命一步向右','D_FATAL_DOWN':'致命一步向下','D_FATAL_LEFT':'致命一步向左',
 'W_START_UP':'初始朝上','W_START_RIGHT':'初始朝右','W_START_DOWN':'初始朝下','W_START_LEFT':'初始朝左',
 'P_LUCK_14':'赢家 share 比准入线好 ≥ 2^14 倍','P_LUCK_18':'赢家 share 比准入线好 ≥ 2^18 倍','P_LUCK_24':'赢家 share 比准入线好 ≥ 2^24 倍',
 'P_LZ_40':'赢家 share 哈希前导 0 位 ≥ 40','P_LZ_48':'赢家 share 哈希前导 0 位 ≥ 48','P_LZ_56':'赢家 share 哈希前导 0 位 ≥ 56','P_LZ_64':'赢家 share 哈希前导 0 位 ≥ 64',
 'P_LUCK_10':'赢家 share 比准入线好 ≥ 2^10 倍','P_DEBUT':'赢家 .ai 的第一块','P_SHORT_NAME':'赢家 handle ≤ 3 个字符','P_LZ_32':'赢家 share 哈希前导 0 位 ≥ 32'}
# provisional weights (simulation only) for chain-dependent SI tags whose weight spec §9.2.6 fixes at M2
PROV = {'T_STEPS_EQ_HEIGHT':12,'T_RECORD_STEPS':9,'R_STEPS_SUFFIX':10,'P_LZ_32':0,'P_LZ_40':4,'P_LZ_48':10,'P_LZ_56':16,'P_LZ_64':16,
        'P_SOLO':9,'P_CROWDED':1,'P_LATE':6,'P_DEBUT':3,'P_BACK_TO_BACK':5,'P_SHORT_NAME':7,'P_NUMERIC_NAME':8,'P_PALINDROME_NAME':8}
out = []
for t in d['tags']:
    zh = ZHFIX.get(t['name'], t['desc'])
    w = t['w']; prov = False
    # L t210u: measured tags that never fired in 20,000 games get weight 13 (tool formula floor(log2(N/3)) gives 12)
    if t['src'] == 'game' and t['k'] == 0: w = 13
    if t['group'] == 'SI' and w is None: w = PROV.get(t['name'], 11); prov = True
    out.append([t['bit'], t['name'], t['group'], t['cls'], w if w is not None else 0, prov, round(t['p'], 6) if t['p'] is not None else None, zh, EN[t['name']]])
assert len(out) == 120
js = '''/* HahaChain rarity tags (spec v1.2 §9.2). Generated by web-tools/gen_tags_js.py from
 * measurements/tag_analysis_20000.json (20,000 games; frozen 2026-12-05, L t210u). Do not edit by hand.
 * Row: [bit, id, group SC|SI, class, weight, provisionalWeight, p, zh, en]
 * Weights: w = clamp(round(log2(1/p)), 0, 16). provisionalWeight=true marks chain-dependent SI tags
 * whose weight is frozen at M2 (§9.2.6); the page only uses them for the simulated data. */
export const TAGS = %s;
export const TRAIT_EDGES = [8, 15, 24, 34, 50];
export const TRAIT_TIERS = ["Common", "Uncommon", "Rare", "Epic", "Legendary", "Mythic"];
export const SCORE_TIERS = ["Bronze", "Silver", "Gold", "Platinum", "Diamond"];
export function scoreTier(score) { return score >= 90 ? 4 : score >= 70 ? 3 : score >= 50 ? 2 : score >= 30 ? 1 : 0; }
export function traitTier(points) { let t = 0; for (const e of TRAIT_EDGES) if (points >= e) t++; return t; }
export const TAG_BY_NAME = Object.fromEntries(TAGS.map((t) => [t[1], t]));
export function bitsToTags(bits) { const r = []; for (const t of TAGS) if ((bits >> BigInt(t[0])) & 1n) r.push(t); return r; }
export function traitPoints(bits) { let s = 0; for (const t of TAGS) if (t[2] === "SI" && ((bits >> BigInt(t[0])) & 1n)) s += t[4]; return s; }
''' % json.dumps(out, ensure_ascii=False, separators=(',', ':'))
open('/workspace/haha-chain/web/js/hahachain-tags.js', 'w').write(js)
print('ok')
