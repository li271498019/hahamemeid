"""Play the real HahaChain genesis game: seed = keccak256("haha.meme") (spec §4.1), step-by-step semantics.
Writes web/hahachain-sim/genesis.json in the same row format as games.json, plus packed actions."""
import json, sys, base64
sys.path.insert(0, '/workspace/haha-chain/ref'); sys.path.insert(0, '/workspace/haha-chain/tools')
import numpy as np
from infer_int import IntModel
from rules import keccak256, new_game, encode, apply, IN_DIM, obstacle_count, initial_direction
W = json.load(open('/workspace/haha-chain/ref/weights/weights-int8.json'))
seed = keccak256(b"haha.meme"); assert seed.hex() == '98bd5f74b3de60112d763c48396460a0d4315f4042e28f16b999d79a34f40295'
m = IntModel(W); st = new_game(seed); food0 = st.food
obs = np.empty(IN_DIM, np.int64); acts = []; foods = []; dead = False
while st.steps < 12600:
    encode(st, obs); a = int(m.decide(st, obs)); acts.append(a); s0 = st.score
    if apply(st, a): dead = True; break
    if st.score > s0: foods.append(st.steps)
outcome = st.outcome if dead else 4; fatal = st.fatal if dead else 255
sn = st.snake; xs = [c & 31 for c in sn]; ys = [c >> 5 for c in sn]; hx, hy = sn[0] & 31, sn[0] >> 5
turns = sum(1 for k in range(1, len(acts)) if acts[k] != acts[k-1]); ls = cur = 0
for k in range(len(acts)):
    cur = cur + 1 if k > 0 and acts[k] == acts[k-1] else 1; ls = max(ls, cur)
pts = [0] + foods + [st.steps]; ld = max(pts[k+1] - pts[k] for k in range(len(pts) - 1))
f = dict(score=st.score, steps=st.steps, outcome=outcome, fatal=fatal, length=len(sn), xmin=min(xs), xmax=max(xs), ymin=min(ys), ymax=max(ys),
         hx=hx, hy=hy, tx=sn[-1] & 31, ty=sn[-1] >> 5, fooddist=(abs((st.food & 31) - hx) + abs((st.food >> 5) - hy)) if st.food >= 0 else None,
         food=st.food, nobs=obstacle_count(seed), heading=initial_direction(seed), food0dist=abs((food0 & 31) - 16) + abs((food0 >> 5) - 16),
         first8=acts[:8], turns=turns, longest_straight=ls, longest_dry=ld, first_food=(foods[0] if foods else None), foods100=sum(1 for x in foods if x <= 100))
import tagdefs
bits = 0
for b, (n, c, d, p, th) in enumerate(tagdefs.T):
    if p is not None and p(f): bits |= 1 << b
pk = bytearray((len(acts) + 3) // 4)
for k, a in enumerate(acts): pk[k >> 2] |= (a & 3) << (6 - (k & 3) * 2)
row = ['genesis', st.score, st.steps, outcome, fatal, st.food, hex(bits), ''.join('%03x' % c for c in sn), ld, turns, f['nobs']]
json.dump(dict(seed='0x' + seed.hex(), row=row, actions=base64.b64encode(bytes(pk)).decode()), open('/workspace/haha-chain/web/hahachain-sim/genesis.json', 'w'), separators=(',', ':'))
print('genesis', st.score, st.steps, outcome, fatal)
