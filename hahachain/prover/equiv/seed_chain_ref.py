"""v1.2 seed-chain + chain-game cross-check: Python reference vs the Rust vectors.

Independent of Rust: re-derives seed_k = keccak256(abi.encode(DOMAIN_SEED, seed_{k-1}, k)) with
GENESIS_SEED = keccak256("haha.meme") for heights 1..100, compares with
fixtures/game-vectors/seed-chain-1-100.json and chain-1-32.json, then PLAYS the games of heights
1..N (default 32) with the Python rules.py + infer_int.py (step-by-step, no loop fast-forward) and
recomputes gameHash (spec §4.1) from the placeholder bindings in the vectors.

usage (from prover/): HAHAAGENT_DIR=../ref python equiv/seed_chain_ref.py [N=32]
(needs numpy + pycryptodome; ../venv has numpy, ../hm20/venv has pycryptodome)"""
import json, os, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
HA = os.environ.get('HAHAAGENT_DIR', os.path.join(HERE, '..', '..', 'ref'))
sys.path.insert(0, HA)
from infer_int import IntModel
from rules import keccak256, new_game, encode, apply, IN_DIM, board_bytes, result_hash, CLEARED, MAX_STEPS

GV = os.path.join(HERE, '..', 'fixtures', 'game-vectors')
W = json.load(open(os.path.join(HA, 'weights', 'weights-int8.json')))
u256 = lambda n: n.to_bytes(32, 'big')
GENESIS_SEED = keccak256(b'haha.meme')
DOMAIN_SEED = keccak256(b'HAHA_CHAIN_SEED_V1')
DOMAIN_GAME = keccak256(b'HAHA_CHAIN_GAME_V1')

def seed_chain(n):
    out, s = [], GENESIS_SEED
    for k in range(1, n + 1):
        if k >= 2: s = keccak256(DOMAIN_SEED + s + u256(k))   # abi.encode(bytes32, bytes32, uint256)
        out.append(s)
    return out

def pack_actions(acts):
    out = bytearray((len(acts) + 3) // 4)
    for k, a in enumerate(acts): out[k >> 2] |= (a & 3) << (6 - 2 * (k & 3))
    return bytes(out)

def play(seed):
    m = IntModel(W); st = new_game(seed); obs = np.empty(IN_DIM, np.int64); acts = []; dead = False
    while st.steps < MAX_STEPS:
        encode(st, obs); lg = m.logits(obs)
        a = m.decide(st, obs); acts.append(a)
        if apply(st, a): dead = True; break
    if not dead: st.outcome = CLEARED; st.fatal = 255
    return st, acts

def job(args):
    h, seed, ph = args
    st, acts = play(seed)
    ah = keccak256(pack_actions(acts)); sr = result_hash(st, board_bytes(st))
    gh = keccak256(DOMAIN_GAME + u256(ph['chainId']) + b'\0' * 12 + bytes.fromhex(ph['chain'][2:]) + u256(h) + seed
                   + bytes.fromhex(MODEL_HASH) + bytes.fromhex(ph['programVkey'][2:]) + sr + ah
                   + b''.join(u256(v) for v in (st.score, len(st.snake), st.steps, st.outcome, st.fatal)))
    return dict(height=h, seed='0x' + seed.hex(), score=st.score, length=len(st.snake), steps=st.steps, outcome=st.outcome,
                fatal=st.fatal, stateRoot='0x' + sr.hex(), actionsHash='0x' + ah.hex(), gameHash='0x' + gh.hex())

MODEL_HASH = 'd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550'

if __name__ == '__main__':
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 32
    sc = json.load(open(os.path.join(GV, 'seed-chain-1-100.json')))
    assert sc['genesisSeed'] == '0x' + GENESIS_SEED.hex(), 'genesis seed'
    assert sc['domainSeed'] == '0x' + DOMAIN_SEED.hex(), 'DOMAIN_SEED'
    seeds = seed_chain(100)
    bad = [r['height'] for r in sc['seeds'] if r['seed'] != '0x' + seeds[r['height'] - 1].hex()]
    print(f'seed chain: {len(sc["seeds"])} heights compared (Python vs Rust), {len(bad)} mismatches', bad)
    chain = json.load(open(os.path.join(GV, 'chain-1-32.json')))
    ph = chain['placeholder']
    with ProcessPoolExecutor(max_workers=8) as ex:
        rows = list(ex.map(job, [(h, seeds[h - 1], ph) for h in range(1, n + 1)], chunksize=1))
    bad2 = []
    for r in rows:
        g = chain['games'][r['height'] - 1]
        for k in ('seed', 'score', 'length', 'steps', 'outcome', 'fatal', 'stateRoot', 'actionsHash', 'gameHash'):
            if g[k] != r[k]: bad2.append((r['height'], k, g[k], r[k]))
    print(f'chain games: {len(rows)} heights played in Python, {len(bad2)} field mismatches', bad2[:5])
    json.dump(dict(seedChainCompared=len(sc['seeds']), seedChainMismatches=bad, chainGamesCompared=len(rows), chainGameMismatches=bad2),
              open(os.path.join(HERE, 'seed_chain_report.json'), 'w'), indent=1)
    sys.exit(1 if bad or bad2 else 0)
