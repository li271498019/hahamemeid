"""Recompute premium-tag frequencies and Trait Tier thresholds.

Method (documented in HAHA_CHAIN_SPEC.md §9.2.6):
- Game facts: hahachain/measurements/tagfacts_20000.json (seeds 0–19999).
- Kept tags only, with the tightened predicates and exclusivity rules.
- Chain-state tags (records, P_LZ_*, P_SOLO/CROWDED/LATE/DEBUT/BACK_TO_BACK,
  name tags) are NOT in the 20k facts and are excluded from the quantile
  sample, same as the v1.2 freeze. Their weights still exist for the cap.
- Synthetic sample: 2_000_000 draws of (game × uniform height 1..100000
  × independent hash shapes × one strongest P_LUCK tier). RNG seed 20261206.
- Cap: if more than 11 tags, keep the 11 with highest weight, then lowest bit.
- traitPoints = sum of SI weights among the surviving tags.
"""
import json, math
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
rows = json.load(open(ROOT / "measurements" / "tagfacts_20000.json"))
N = len(rows)
assert N == 20000

def is_pal(n):
    s = str(n)
    return n >= 100 and s == s[::-1]

def is_rep(n):
    s = str(n)
    return n >= 111 and len(set(s)) == 1

# weights for score tags after measuring
pal_k = sum(1 for r in rows if is_pal(r["score"]) and not is_rep(r["score"]))
rep_k = sum(1 for r in rows if is_rep(r["score"]))
both_k = sum(1 for r in rows if is_pal(r["score"]) and is_rep(r["score"]))
print("pal_only", pal_k, "rep", rep_k, "both_would_be", both_k)

def w_of(k, n=N):
    if k == 0:
        return 13  # unobserved: round(log2(N/3)) = 13, same freeze rule
    return int(max(0, min(16, round(-math.log2(k / n)))))

print("w_pal", w_of(pal_k), "w_rep", w_of(rep_k), "p_pal", pal_k / N, "p_rep", rep_k / N)

# Show which scores
from collections import Counter
print("pal scores", Counter(r["score"] for r in rows if is_pal(r["score"]) and not is_rep(r["score"])))
print("rep scores", Counter(r["score"] for r in rows if is_rep(r["score"])))

W_PAL = w_of(pal_k)
W_REP = w_of(rep_k)

# (bit, weight, is_si)
# Game tags
def game_mask(r):
    score = r["score"]
    steps = r["steps"]
    o = r["outcome"]
    dead = o in (1, 2, 3)
    hx, hy, tx, ty = r["hx"], r["hy"], r["tx"], r["ty"]
    corner = hx in (0, 31) and hy in (0, 31)
    center = 15 <= hx <= 17 and 15 <= hy <= 17
    tags = []  # (bit, w, si)
    def add(bit, w, si, cond):
        if cond:
            tags.append((bit, w, si))
    add(0, 9, False, score == 0)
    add(7, 8, False, score >= 100)
    add(8, 6, False, score == 44)
    rep = is_rep(score)
    add(9, W_PAL, False, is_pal(score) and not rep)
    add(10, W_REP, False, rep)
    add(14, 13, False, False)  # record excluded
    add(16, 13, True, steps == 0)
    add(19, 7, False, steps >= 6000)
    add(21, 7, False, score > 0 and steps <= 16 * score)
    add(22, 7, False, score > 0 and steps >= 100 * score)
    add(29, 13, True, False)  # record steps excluded
    add(38, 7, False, o == 4 and score <= 20)
    add(39, 13, False, o == 4 and score >= 50)
    add(40, 13, False, r["food"] < 0)
    add(41, 13, True, dead and r["fooddist"] == 1)
    add(42, 5, False, dead and corner)
    add(44, 7, True, dead and center and not corner)
    add(45, 10, True, dead and abs(hx - tx) + abs(hy - ty) == 1)
    wide = r["xmax"] - r["xmin"] + 1 >= 28
    tall = r["ymax"] - r["ymin"] + 1 >= 28
    four = r["xmin"] == 0 and r["xmax"] == 31 and r["ymin"] == 0 and r["ymax"] == 31
    add(48, 10, True, wide and tall)
    add(49, 13, True, four)
    add(51, 9, True, score >= 1 and (r["xmax"] == r["xmin"] or r["ymax"] == r["ymin"]) and not four)
    add(52, 6, True, r["nobs"] == 50)
    add(53, 6, True, r["nobs"] == 100)
    add(60, 7, True, r["food0dist"] <= 2)
    f8 = r["first8"]
    spiral = False
    if len(f8) >= 4:
        cw = all((f8[k + 1] - f8[k]) % 4 == 1 for k in range(3))
        ccw = all((f8[k] - f8[k + 1]) % 4 == 1 for k in range(3))
        spiral = cw or ccw
    zz = len(f8) >= 6 and len(set(f8[:6])) == 2 and all(f8[k] != f8[k + 1] for k in range(5))
    add(106, 10, True, spiral)
    add(107, 6, True, zz and not spiral)
    dry = r["longest_dry"]
    add(109, 7, False, dry >= 200)
    add(110, 7, False, dry >= 1000)
    add(112, 7, True, dry <= 40 and score >= 40)
    add(114, 7, True, r["longest_straight"] >= 30)
    if steps >= 200:
        add(115, 8, True, r["turns"] <= (steps * 3) // 10)
        add(116, 8, False, r["turns"] >= steps // 2)
    ff = r["first_food"]
    add(118, 7, True, r["foods100"] >= 8)
    add(119, 6, True, ff is not None and ff >= 30)
    return tags

game_tags = [game_mask(r) for r in rows]
counts = [len(t) for t in game_tags]
print("game tag count: max", max(counts), "mean", sum(counts)/N, "p>11", sum(c>11 for c in counts)/N)

# per-tag frequency among games
from collections import Counter
cbits = Counter()
for ts in game_tags:
    for b, w, si in ts:
        cbits[b] += 1
print("game frequencies (bit, k, p):")
for b, k in sorted(cbits.items()):
    print(f"  {b:3d} {k:5d} {k/N:.5f}")

rng = np.random.default_rng(20261206)
S = 2_000_000
HMAX = 100_000
g = rng.integers(0, N, S)
h = rng.integers(1, HMAX + 1, S)
# hash
b2 = rng.integers(0, 65536, S)
tail = rng.integers(0, 65536, S)
gh = rng.integers(0, 256, S)
# luck tiers from 200k windows
Ks = 1_000_000
m = rng.poisson(64, Ks)
m = m[m > 0]
# vectorized min of uniforms is expensive per-row; sample exponential order stat:
# min of m i.i.d. U(0,1) has CDF 1-(1-x)^m. Use rng.random ** (1/m)
mm = m[:200_000].astype(np.float64)
# min of m i.i.d. Uniform(0,1): 1 - (1-U)^(1/m)
mins = 1.0 - (1.0 - rng.random(len(mm))) ** (1.0 / mm)
luck = 1.0 / mins
# strongest tier: 0 none, 14, 18, 24
luck_tier = np.zeros(len(luck), dtype=np.int8)
luck_tier[luck >= 2 ** 13] = 14
luck_tier[luck >= 2 ** 17] = 18
luck_tier[luck >= 2 ** 23] = 24
print("luck tier rates", {t: float((luck_tier == t).mean()) for t in (0, 14, 18, 24)})
lk = rng.choice(luck_tier, S)

# precompute game SI points and full tag tuples as python objects; loop samples
# To speed the cap, store parallel arrays.

scores = np.array([r["score"] for r in rows])

def cap_points(tags):
    if len(tags) <= 11:
        return sum(w for _b, w, si in tags if si)
    tags = sorted(tags, key=lambda t: (-t[1], t[0]))[:11]
    return sum(w for _b, w, si in tags if si)

# This python loop of 2e6 with list copies may be slow. Let's time a subset approach:
# Pre-split static extras.

def extras(i):
    tags = []
    hi = int(h[i])
    if hi == 1:
        tags.append((62, 16, True))
    elif 2 <= hi <= 10:
        tags.append((63, 13, True))
    rv = int(b2[i])
    if rv == 0:
        tags.append((101, 16, True))
    elif rv < 256:
        tags.append((100, 8, True))
    tv = int(tail[i])
    if tv == 0x8888:
        tags.append((103, 16, True))
    elif (tv & 0xFF) == 0:
        tags.append((102, 8, True))
    if int(gh[i]) == 0:
        tags.append((104, 8, True))
    lt = int(lk[i])
    if lt == 24:
        tags.append((86, 16, True))
    elif lt == 18:
        tags.append((85, 11, True))
    elif lt == 14:
        tags.append((84, 7, True))
    return tags

# histogram via loop — use numba? not available. Pure python.
# Optimize: most samples have game tags + 0-2 extras. Copying lists is the cost.
# Store points if total tags <= 11 (common) as si_sum + extra si, else slow path.

game_si = np.array([sum(w for _b, w, si in ts if si) for ts in game_tags], dtype=np.int16)
game_n = np.array([len(ts) for ts in game_tags], dtype=np.int16)
# max game tags
print("max game tags", int(game_n.max()))

pts = np.empty(S, dtype=np.int16)
capped = 0
# We'll do the loop in chunks and print progress
import time
t0 = time.time()
for i in range(S):
    base = game_tags[int(g[i])]
    ex = extras(i)
    n = len(base) + len(ex)
    if n <= 11:
        pts[i] = game_si[int(g[i])] + sum(w for _b, w, si in ex if si)
    else:
        capped += 1
        pts[i] = cap_points(base + ex)
    if i == 20000:
        print("20k elapsed", time.time() - t0, "eta", (time.time()-t0) * (S/20000))
print("done", time.time()-t0, "capped", capped, "capped_rate", capped/S)

qs = [60, 90, 99, 99.9, 99.99]
thr = [float(np.percentile(pts, q)) for q in qs]
print("percentiles", dict(zip(qs, thr)))
print("mean", float(pts.mean()), "max", int(pts.max()), "min", int(pts.min()))
# histogram of values
vals, cnts = np.unique(pts, return_counts=True)
print("value histogram (v, count, cdf):")
cdf = 0
for v, c in zip(vals.tolist(), cnts.tolist()):
    cdf += c
    if c > S * 0.0005 or v < 40:
        print(f"  {v:4d} {c:8d} {cdf/S:.5f}")

# correlation of game SI points vs score (no height/hash/luck, no cap — cap rare)
corr = float(np.corrcoef(game_si.astype(float), scores)[0, 1])
print("corr game SI vs score", corr)

# proposed edges: lower-tier top = round(percentile), next tier starts at that+1
# print a few candidate edge sets and their fractions
def frac(edges, arr):
    # edges are the START of Uncommon, Rare, Epic, Legendary, Mythic
    idx = np.searchsorted(edges, arr, side="right")
    return [float((idx == i).mean()) for i in range(6)]

candidates = []
# method A: edge = round(p)+1
edges_a = [int(round(p)) + 1 for p in thr]
candidates.append(("round+1", edges_a))
# method B: edge = ceil(p)+? 
# method C: choose cuts from the histogram near the quantiles so tiers are non-empty and ordered
# We'll also try keeping a spread if percentiles collapse.

low_idx = np.where(scores <= 44)[0]
hi_idx = np.where(scores > 44)[0]
# resample games
gl = rng.choice(low_idx, S)
gh_i = rng.choice(hi_idx, S)

def points_for(gidx):
    out = np.empty(S, dtype=np.int16)
    for i in range(S):
        base = game_tags[int(gidx[i])]
        ex = extras(i)  # SAME extras as the all-sample (height/hash/luck aligned)
        n = len(base) + len(ex)
        if n <= 11:
            out[i] = int(game_si[int(gidx[i])]) + sum(w for _b, w, si in ex if si)
        else:
            out[i] = cap_points(base + ex)
    return out

print("computing low/high — this reuses extras so i must match S")
# WARNING: extras(i) uses h[i], b2[i] which are length S. Good.
ptsl = points_for(gl)
ptsh = points_for(gh_i)
print("low percentiles", [float(np.percentile(ptsl, q)) for q in qs])
print("high percentiles", [float(np.percentile(ptsh, q)) for q in qs])

for name, edges in candidates:
    print(name, edges)
    print("  all", frac(np.array(edges), pts))
    print("  low", frac(np.array(edges), ptsl))
    print("  high", frac(np.array(edges), ptsh))

# also dump a compact summary
summary = {
    "N_games": N,
    "S": S,
    "rng": 20261206,
    "pal_k": pal_k,
    "rep_k": rep_k,
    "w_pal": W_PAL,
    "w_rep": W_REP,
    "percentiles": dict(zip([str(q) for q in qs], thr)),
    "mean": float(pts.mean()),
    "max": int(pts.max()),
    "corr_game_si_vs_score": corr,
    "capped_rate": capped / S,
    "edges_round_plus_1": edges_a,
    "frac_all": frac(np.array(edges_a), pts),
    "frac_low": frac(np.array(edges_a), ptsl),
    "frac_high": frac(np.array(edges_a), ptsh),
}
summary["method"] = "20k tagfacts x 2e6 synthetic draws; edges = round(percentile)+1"
summary["tier_names"] = ["Common", "Uncommon", "Rare", "Epic", "Legendary", "Mythic"]
summary["tier_tops"] = [0, 6, 10, 17, 24]
out = ROOT / "measurements" / "tier_analysis_premium.json"
json.dump(summary, open(out, "w"), indent=1)
print("wrote", out)
