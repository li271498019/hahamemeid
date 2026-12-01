"""1000-seed comprehensive test (test-v2 tag), real int8 inference.

Run from the version directory whose rules.py / infer_int.py should be used
(v5: dry_steps=min(127,steps); v6: dry_steps=min(127,steps//2)), so each
model is played with its own input encoding. Same 1000 seeds for both
versions -> fair head-to-head comparison.

Usage: venv/bin/python test1000.py <weights-int8.json path> [out.json]
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from infer_int import IntModel
from rules import keccak256, play

HERE = os.path.dirname(os.path.abspath(__file__))
TAG = b"haha-greedy-dog-test-v2"
N = 1000


def seed(i: int) -> bytes:
    return keccak256(TAG + int(i).to_bytes(32, "big"))


def job(payload):
    s, wdict = payload
    model = IntModel(wdict)
    r = play(s, model.decide)
    return (r.score, r.steps, r.outcome, bool(r.repeated))


def main():
    wpath = sys.argv[1]
    outpath = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
        HERE, "reports", "test1000.json"
    )
    wdict = json.load(open(wpath, encoding="utf-8"))
    seeds = [seed(i) for i in range(N)]
    with ProcessPoolExecutor(max_workers=4) as ex:
        rows = list(ex.map(job, [(s, wdict) for s in seeds], chunksize=1))
    scores = [r[0] for r in rows]
    steps = [r[1] for r in rows]
    caps = sum(1 for r in rows if r[2] == 4 or r[3])
    early = sum(1 for s in steps if s < 50)
    zero = sum(1 for s in scores if s == 0)
    ys = sorted(scores)
    ss = sorted(steps)
    outcomes = Counter(r[2] for r in rows)
    h = Counter()
    for s in scores:
        if s == 0:
            h["0"] += 1
        elif s <= 5:
            h["1-5"] += 1
        elif s <= 14:
            h["6-14"] += 1
        elif s <= 29:
            h["15-29"] += 1
        elif s <= 59:
            h["30-59"] += 1
        else:
            h["60+"] += 1
    spf = [st / sc for sc, st, _o, rep in rows if sc > 0 and not rep]
    summary = {
        "tag": TAG.decode(),
        "n": N,
        "weights": wpath,
        "mean_score": float(np.mean(scores)),
        "median_score": int(ys[N // 2]),
        "max_score": int(max(scores)),
        "min_score": int(min(scores)),
        "mean_steps": float(np.mean(steps)),
        "median_steps": int(ss[N // 2]),
        "view_minutes_mean": float(np.mean(steps) / 4 / 60),
        "cap_count": int(caps),
        "cap_rate": caps / N,
        "early_rate": early / N,
        "zero_rate": zero / N,
        "spf": float(np.mean(spf)) if spf else 999.0,
        "outcomes": {str(k): int(v) for k, v in outcomes.items()},
        "score_hist": dict(h),
    }
    print(json.dumps(summary, indent=1))
    json.dump({"summary": summary, "rows": rows}, open(outpath, "w"), indent=1)
    print("saved", outpath)


if __name__ == "__main__":
    main()
