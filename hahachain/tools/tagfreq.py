"""Replay test-v2 seeds step-by-step (no loop fast-forward) and record per-game facts for rarity tags.

Requires the existing HahaAgent/ tree at the private-repo root (sibling of hahachain/):
  rules.py, infer_int.py, weights/weights-int8.json

Usage (from hahachain/):
  PYTHONPATH=../HahaAgent python3 tools/tagfreq.py [start end] [out.json]
Default: seeds 0..999 -> docs/measurements/tagfacts.json
"""
import json, os, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPO = ROOT.parent
AGENT = Path(os.environ.get("HAHA_AGENT_DIR", REPO / "HahaAgent"))
sys.path.insert(0, str(AGENT))
from infer_int import IntModel
from rules import keccak256, new_game, encode, apply, facing_of, absolute_action, IN_DIM, obstacle_count, initial_direction

TAG = b"haha-greedy-dog-test-v2"
W = json.load(open(AGENT / "weights" / "weights-int8.json"))


def job(i):
    m = IntModel(W)
    seed = keccak256(TAG + i.to_bytes(32, "big"))
    st = new_game(seed)
    food0 = st.food
    obs = np.empty(IN_DIM, np.int64)
    acts = []
    foods = []
    dead = False
    while st.steps < 12600:
        encode(st, obs)
        a = m.decide(st, obs)
        acts.append(a)
        s0 = st.score
        if apply(st, a):
            dead = True
            break
        if st.score > s0:
            foods.append(st.steps)
    outcome = st.outcome if dead else 4
    fatal = st.fatal if dead else 255
    sn = st.snake
    xs = [c & 31 for c in sn]
    ys = [c >> 5 for c in sn]
    hx, hy = sn[0] & 31, sn[0] >> 5
    fd = None
    if st.food >= 0:
        fd = abs((st.food & 31) - hx) + abs((st.food >> 5) - hy)
    turns = sum(1 for k in range(1, len(acts)) if acts[k] != acts[k - 1])
    ls = cur = 0
    for k in range(len(acts)):
        cur = cur + 1 if k > 0 and acts[k] == acts[k - 1] else 1
        ls = max(ls, cur)
    pts = [0] + foods + [st.steps]
    ld = max(pts[k + 1] - pts[k] for k in range(len(pts) - 1))
    fx0 = food0 & 31
    fy0 = food0 >> 5
    return dict(
        i=i, score=st.score, steps=st.steps, outcome=outcome, fatal=fatal, length=len(sn),
        xmin=min(xs), xmax=max(xs), ymin=min(ys), ymax=max(ys),
        hx=hx, hy=hy, tx=sn[-1] & 31, ty=sn[-1] >> 5, fooddist=fd, food=st.food,
        nobs=obstacle_count(seed), heading=initial_direction(seed),
        food0dist=abs(fx0 - 16) + abs(fy0 - 16),
        first8=acts[:8], turns=turns, longest_straight=ls, longest_dry=ld,
        first_food=(foods[0] if foods else None),
        foods100=sum(1 for f in foods if f <= 100),
    )


if __name__ == "__main__":
    start, end = 0, 1000
    out = ROOT / "docs" / "measurements" / "tagfacts.json"
    if len(sys.argv) >= 3:
        start, end = int(sys.argv[1]), int(sys.argv[2])
    if len(sys.argv) >= 4:
        out = Path(sys.argv[3])
    with ProcessPoolExecutor(max_workers=8) as ex:
        rows = list(ex.map(job, range(start, end), chunksize=4))
    out.parent.mkdir(parents=True, exist_ok=True)
    json.dump(rows, open(out, "w"))
    print("done", len(rows), "->", out)
