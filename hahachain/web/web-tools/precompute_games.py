"""Precompute the simulated data set for the HahaChain explorer page.

Replays test-v2 seeds 0..999 with the real int8 v6 model, step-by-step
semantics (no loop fast-forward, spec §3.1), and writes:
  web/hahachain-sim/games.json   per-game facts, game-derived tag bits, final body
  web/hahachain-sim/actions.json packed world actions (2 bits/step), lazy-loaded for replay
Scores/steps are cross-checked against measurements/literal1000.json.
"""
import json, sys, base64
from concurrent.futures import ProcessPoolExecutor
import numpy as np
sys.path.insert(0, '/workspace/haha-chain/ref'); sys.path.insert(0, '/workspace/haha-chain/tools')
from infer_int import IntModel
from rules import keccak256, new_game, encode, apply, IN_DIM
TAG = b"haha-greedy-dog-test-v2"
W = json.load(open('/workspace/haha-chain/ref/weights/weights-int8.json'))

def job(i):
    m = IntModel(W); seed = keccak256(TAG + i.to_bytes(32, 'big')); st = new_game(seed)
    obs = np.empty(IN_DIM, np.int64); acts = []; dead = False
    while st.steps < 12600:
        encode(st, obs); a = int(m.decide(st, obs)); acts.append(a)
        if apply(st, a): dead = True; break
    return dict(i=i, seed=seed.hex(), score=st.score, steps=st.steps,
                outcome=st.outcome if dead else 4, fatal=st.fatal if dead else 255,
                food=st.food, body=list(st.snake), acts=acts)

def pack(acts):
    b = bytearray((len(acts) + 3) // 4)
    for k, a in enumerate(acts): b[k >> 2] |= (a & 3) << (6 - (k & 3) * 2)
    return base64.b64encode(bytes(b)).decode()

if __name__ == '__main__':
    with ProcessPoolExecutor(max_workers=8) as ex: rows = list(ex.map(job, range(1000), chunksize=2))
    lit = {r[0]: r for r in json.load(open('/workspace/haha-chain/measurements/literal1000.json'))['rows']}
    import tagdefs
    facts = {r['i']: r for r in tagdefs.rows}
    bad = 0; games = []; actions = []
    for r in rows:
        L = lit[r['i']]
        if (L[1], L[2], L[3]) != (r['score'], r['steps'], r['outcome']): bad += 1
        f = facts[r['i']]
        bits = 0
        for b, (n, c, d, p, th) in enumerate(tagdefs.T):
            if p is not None and p(f): bits |= 1 << b
        games.append([r['i'], r['score'], r['steps'], r['outcome'], r['fatal'], r['food'],
                      hex(bits), ''.join('%03x' % c for c in r['body']),
                      f['longest_dry'], f['turns'], f['nobs']])
        actions.append(pack(r['acts']))
    meta = dict(source='HahaAgent v6 int8, test-v2 seeds keccak256("haha-greedy-dog-test-v2"||uint256(i)), i=0..999, step-by-step (no loop fast-forward)',
                fields=['i','score','steps','outcome','fatal','finalFood','gameTagBitsHex','bodyCells3hex','longestDry','turns','nObstacles'],
                mean=sum(g[1] for g in games)/len(games), mismatch_vs_literal1000=bad)
    json.dump(dict(meta=meta, games=games), open('/workspace/haha-chain/web/hahachain-sim/games.json', 'w'), separators=(',', ':'))
    json.dump(dict(meta=dict(encoding='base64, 2 bits per step, big-endian as spec §4.1, world dir 0=up 1=right 2=down 3=left'), actions=actions),
              open('/workspace/haha-chain/web/hahachain-sim/actions.json', 'w'), separators=(',', ':'))
    print('done', len(games), 'mismatch', bad, 'mean', meta['mean'])
