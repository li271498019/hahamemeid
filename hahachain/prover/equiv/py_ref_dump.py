"""Python reference (rules.py + infer_int.py, step-by-step, detect_loop=False) dump for test-v2 seeds.
Outputs per seed: score, steps, outcome, fatal, stateRoot (rules.result_hash), actionsHash, finalFood, finalBody hash."""
import json, os, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
# HahaAgent/ directory of the private repo (rules.py, infer_int.py, weights/weights-int8.json)
HA = os.environ.get('HAHAAGENT_DIR', os.path.join(os.path.dirname(__file__), '..', '..', '..', 'HahaAgent'))
sys.path.insert(0, HA)
from infer_int import IntModel
from rules import keccak256, new_game, encode, apply, facing_of, IN_DIM, board_bytes, result_hash, CLEARED, MAX_STEPS
TAG = b"haha-greedy-dog-test-v2"
W = json.load(open(os.path.join(HA, 'weights', 'weights-int8.json')))
def pack_actions(acts):
    out = bytearray((len(acts) + 3) // 4)
    for k, a in enumerate(acts):
        out[k >> 2] |= (a & 3) << (6 - 2 * (k & 3))
    return bytes(out)
def job(i):
    m = IntModel(W); seed = keccak256(TAG + i.to_bytes(32, 'big')); st = new_game(seed)
    obs = np.empty(IN_DIM, np.int64); acts = []; tr = b'\x00' * 32
    dead = False
    while st.steps < MAX_STEPS:
        encode(st, obs); lg = m.logits(obs)
        tr = keccak256(tr + bytes(int(v) & 0xff for v in obs) + b''.join(int(v).to_bytes(8, 'big', signed=True) for v in lg))
        a = m.decide(st, obs); acts.append(a)
        if apply(st, a): dead = True; break
    if not dead: st.outcome = CLEARED; st.fatal = 255
    body = b''.join(bytes((c & 31, c >> 5)) for c in st.snake)
    return dict(i=i, score=st.score, length=len(st.snake), steps=st.steps, outcome=st.outcome, fatal=st.fatal,
                food=st.food, stateRoot=result_hash(st, board_bytes(st)).hex(),
                actionsHash=keccak256(pack_actions(acts)).hex(), nActs=len(acts), traceHash=tr.hex(), bodyHash=keccak256(body).hex())
if __name__ == '__main__':
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    with ProcessPoolExecutor(max_workers=8) as ex: rows = list(ex.map(job, range(n), chunksize=2))
    json.dump(rows, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'py_ref_1000.json'), 'w'))
    print('done', len(rows))
