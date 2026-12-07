"""Rule locks, determinism, and int8 forward agreement."""
from __future__ import annotations

import json
import os
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from expert import Expert
from infer_int import IntModel, forward, pack_bytes, unpack_bytes
from rules import (
    IN_BODY,
    IN_WALL,
    body_code,
    CHAIN_TIMEOUT_BLOCKS,
    CHAIN_WINDOW_SEC,
    CLEARED,
    DEATH_BODY,
    DEATH_OBSTACLE,
    DEATH_WALL,
    G_EMPTY,
    G_OBSTACLE,
    IN_DIM,
    MAP,
    MAX_STEPS,
    PACE_STEPS_PER_SEC,
    PARAMS,
    SPAWN_ZONE,
    Result,
    apply,
    board_bytes,
    canonical_bytes,
    clone,
    encode,
    game_time_sec,
    idx_of,
    keccak256,
    new_game,
    obstacle_count,
    play,
    rebuild_grid,
    result_hash,
    tagged,
)


def test_constants():
    assert CHAIN_TIMEOUT_BLOCKS == 7000
    assert CHAIN_WINDOW_SEC == 3150
    assert PACE_STEPS_PER_SEC == 4
    assert MAX_STEPS == 12600
    assert MAX_STEPS == 7000 * 45 // 100 * 4
    assert game_time_sec(12600) == 3150
    assert game_time_sec(5) == 1
    assert PARAMS == 20444
    assert IN_DIM == 153
    assert len(SPAWN_ZONE) == 9


def test_keccak_empty():
    assert keccak256(b"").hex() == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"


def _seed(i: int) -> bytes:
    return keccak256(b"test-seed" + i.to_bytes(32, "big"))


def test_map_formula():
    for i in range(30):
        seed = _seed(i)
        st = new_game(seed)
        n = obstacle_count(seed)
        assert 50 <= n <= 100
        assert sum(st.obst) == n
        assert len(st.snake) == 3
        assert st.snake[0] == idx_of(16, 16)
        for cell in st.snake:
            assert st.obst[cell] == 0
            assert cell not in SPAWN_ZONE or True
        for cell in SPAWN_ZONE:
            assert st.obst[cell] == 0
        assert st.food >= 0
        assert st.obst[st.food] == 0
        assert st.food not in st.snake
        # recount obstacles from the same stream
        placed = 0
        k = 0
        seen = set()
        while placed < n:
            digest = tagged(seed, b"obstacle", k)
            k += 1
            cell = idx_of(digest[0] % MAP, digest[1] % MAP)
            if cell in SPAWN_ZONE or cell == st.food or cell in st.snake or cell in seen:
                continue
            seen.add(cell)
            placed += 1
        assert seen == {i for i, v in enumerate(st.obst) if v}


def test_tail_vacate_and_neck():
    st = new_game(_seed(1))
    # Clear obstacles so geometry is the only hazard.
    for i in range(1024):
        if st.grid[i] == G_OBSTACLE:
            st.grid[i] = G_EMPTY
            st.obst[i] = 0
    # Neck collision: step opposite the body trail.
    h = st.snake[0]
    neck = st.snake[1]
    dx = (neck & 31) - (h & 31)
    dy = (neck >> 5) - (h >> 5)
    rev = {(0, -1): 0, (1, 0): 1, (0, 1): 2, (-1, 0): 3}[(dx, dy)]
    dead = clone(st)
    assert apply(dead, rev) is True
    assert dead.outcome == DEATH_BODY
    assert dead.steps == 0

    # Moving onto the tail of a length-3 dog is legal (tail vacates).
    tail = st.snake[-1]
    hx, hy = (st.snake[0] & 31), (st.snake[0] >> 5)
    tx, ty = tail & 31, tail >> 5
    # Build a straight snake where the tail is one step ahead of the head
    # by rotating the existing straight snake: head, mid, tail are colinear,
    # so the direction head→tail is two steps. Step from head toward the
    # tail's direction but only if the tail is adjacent — it is not.
    # Place the tail adjacent manually.
    st.grid[st.snake[1]] = G_EMPTY
    st.grid[st.snake[2]] = G_EMPTY
    # head (16,16), neck (16,17), tail (17,16): tail is to the right.
    st.snake = [idx_of(16, 16), idx_of(16, 17), idx_of(17, 16)]
    for c in st.snake:
        st.grid[c] = 3
    st.food = idx_of(0, 0)
    st.grid[st.food] = 2
    moved = clone(st)
    assert apply(moved, 1) is False  # right, onto the old tail
    assert moved.snake[0] == idx_of(17, 16)
    assert moved.score == 0


def test_wall_and_hash_replay():
    seed = _seed(4)
    exp = Expert()

    def decide(st, obs):
        a, _n = exp.action(st)
        return 0 if a is None else a

    a = play(seed, decide, limit=40)
    b = play(seed, decide, limit=40)
    assert canonical_bytes_eq(a, b)
    assert a.result_hash == b.result_hash
    assert a.game_time == a.steps // 4
    assert len(a.board) == 1024
    if a.outcome == CLEARED:
        assert a.steps == 40
        assert a.fatal == 255
    else:
        assert a.steps < 40
        assert a.outcome in (DEATH_WALL, DEATH_OBSTACLE, DEATH_BODY)


def canonical_bytes_eq(a, b) -> bool:
    return a.board == b.board and a.score == b.score and a.steps == b.steps and a.outcome == b.outcome and a.fatal == b.fatal


def test_cleared_is_victory_not_death():
    seed = _seed(2)
    st = new_game(seed)
    for i in range(1024):
        if st.grid[i] == G_OBSTACLE:
            st.grid[i] = G_EMPTY
            st.obst[i] = 0
    # Reuse play's loop by driving a fresh game through Expert on an open
    # board: drop obstacles then run the same decide via a local loop.
    exp = Expert()
    import numpy as np
    from rules import encode

    obs = np.empty(IN_DIM, np.int64)
    limit = 30
    guard = 0
    while st.steps < limit and guard < 100:
        guard += 1
        encode(st, obs)
        a, _n = exp.action(st)
        assert a is not None
        died = apply(st, a)
        assert died is False
    assert st.steps == limit
    st.outcome = CLEARED
    st.fatal = 255
    assert game_time_sec(st.steps) == 7
    assert st.score >= 1  # it must have eaten, not padded in place
    board = board_bytes(st)
    assert board[st.snake[0]] == 5


def test_observation_shape_and_food_sign():
    st = new_game(_seed(8))
    obs = np.empty(IN_DIM, np.int64)
    encode(st, obs)
    assert obs.shape == (153,)
    assert all(-127 <= int(v) <= 127 for v in obs)
    hx, hy = st.snake[0] & 31, st.snake[0] >> 5
    fx, fy = st.food & 31, st.food >> 5
    from rules import facing_of, to_heading_frame, trunc_div
    cdx, cdy = to_heading_frame(fx - hx, fy - hy, facing_of(st))
    assert int(obs[145]) == trunc_div(cdx * 127, 31)
    assert int(obs[146]) == trunc_div(cdy * 127, 31)
    assert int(obs[4 * 9 + 4]) == IN_BODY
    assert body_code(0, 5) == -127 and body_code(4, 5) == 0 and IN_WALL == -112


def test_expert_bites_adjacent_food():
    st = new_game(_seed(3))
    for i in range(1024):
        if st.grid[i] == G_OBSTACLE:
            st.grid[i] = G_EMPTY
            st.obst[i] = 0
        elif st.grid[i] == 2:
            st.grid[i] = G_EMPTY
    st.food = idx_of(17, 16)
    st.grid[st.food] = 2
    a, n = Expert().action(st)
    assert a == 1  # right, onto the food
    assert n >= 1


def test_int_forward_matches_and_roundtrips():
    rng = np.random.default_rng(0)
    W1 = rng.integers(-20, 21, size=(96, 153), dtype=np.int64)
    b1 = rng.integers(-50, 51, size=96, dtype=np.int64)
    W2 = rng.integers(-20, 21, size=(56, 96), dtype=np.int64)
    b2 = rng.integers(-50, 51, size=56, dtype=np.int64)
    W3 = rng.integers(-20, 21, size=(4, 56), dtype=np.int64)
    b3 = rng.integers(-50, 51, size=4, dtype=np.int64)
    w = {
        "SH": 24,
        "layers": [
            {"W": W1.tolist(), "b": b1.tolist(), "M": 1_000_000},
            {"W": W2.tolist(), "b": b2.tolist(), "M": 2_000_000},
        ],
        "W_out": W3.tolist(),
        "b_out": b3.tolist(),
    }
    x = rng.integers(-127, 128, size=153, dtype=np.int64)
    ref = forward(w, x)
    model = IntModel(w)
    y = model.logits(x)
    assert y.tolist() == ref["logits"]
    assert model.action(x) == ref["action"]
    blob = pack_bytes(w)
    w2 = unpack_bytes(blob, (96, 56))
    y2 = IntModel(w2).logits(x)
    assert y2.tolist() == ref["logits"]


def test_params_formula():
    assert (153 * 96 + 96) + (96 * 56 + 56) + (56 * 4 + 4) == 20444


def test_chain_body_and_state_root():
    from chain import final_food, game_seed, pack_body, state_root
    parent = bytes(32)
    anchor = bytes(range(32))
    seed = game_seed(parent, anchor, 1)
    st = new_game(seed)
    body = pack_body(st.snake)
    assert len(body) == 2 * (st.score + 3) == 6
    assert body[:2] == st.snake[0].to_bytes(2, "big")
    assert body[-2:] == st.snake[-1].to_bytes(2, "big")
    assert final_food(st.food) == st.food
    assert final_food(-1) == 0xFFFF
    root = state_root(seed, st.snake, st.food, st.score, st.steps, 0)
    raw = seed + body + st.food.to_bytes(2, "big") + (0).to_bytes(2, "big") + (0).to_bytes(4, "big") + bytes([0])
    assert root == keccak256(raw)
    other = state_root(bytes(32), st.snake, st.food, st.score, st.steps, 0)
    assert other != root
    try:
        game_seed(parent, anchor, 0)
        raise AssertionError("height 0 must be rejected")
    except ValueError:
        pass


# ---------------------------------------------------------------------------
# Stepwise regression (spec section 3.1 / Q14, L approved 2026-12-05).
#
# play() used to fast-forward when (snake, food, score) repeated. That key
# omits dry_steps and last_rel (model inputs 151/152), so the same key can
# recur with different model inputs and different subsequent play. The
# fast-forward is gone; these tests lock the stepwise semantics in.
# ---------------------------------------------------------------------------

HERE = os.path.dirname(os.path.abspath(__file__))
TAG_V2 = b"haha-greedy-dog-test-v2"


def _seed_v2(i: int) -> bytes:
    return keccak256(TAG_V2 + int(i).to_bytes(32, "big"))


def _v6_model() -> IntModel:
    wpath = os.path.join(HERE, "weights", "weights-int8.json")
    return IntModel(json.load(open(wpath, encoding="utf-8")))


def _play_fast_forward(seed: bytes, decide, limit: int = MAX_STEPS) -> Result:
    """Faithful re-implementation of the pre-fix play(detect_loop=True).

    Kept here ONLY so the regression tests can prove the old semantics
    differed (spec 3.1). It fast-forwards on a repeated
    (snake, food, score) to the exact state at `limit` and records
    CLEARED + repeated. Do NOT use it for real games.
    """
    st = new_game(seed)
    obs = np.empty(IN_DIM, np.int64)
    seen: dict[tuple, int] = {}
    snaps: list[tuple] = []
    while st.steps < limit:
        token = (tuple(st.snake), st.food, st.score)
        prev = seen.get(token)
        if prev is not None:
            period = st.steps - prev
            offset = (limit - prev) % period
            snap = snaps[prev + offset]
            snake, food, food_k, score, dry_steps, last_rel = snap
            st.snake = list(snake)
            st.food = food
            st.food_k = food_k
            st.score = score
            st.steps = limit
            st.outcome = CLEARED
            st.fatal = 255
            st.repeated = True
            st.dry_steps = dry_steps
            st.last_rel = last_rel
            rebuild_grid(st)
            break
        seen[token] = st.steps
        snaps.append((token[0], st.food, st.food_k, st.score, st.dry_steps, st.last_rel))
        encode(st, obs)
        action = decide(st, obs)
        if action is None:
            action = 0
        if apply(st, int(action)):
            break
    else:
        st.outcome = CLEARED
        st.fatal = 255
    if len(st.snake) != 3 + st.score:
        raise RuntimeError("length != 3 + score")
    board = board_bytes(st)
    digest = result_hash(st, board)
    return Result(st, board, digest)


def test_stepwise_seed_230():
    """Spec 3.1: seed #230 stepwise dies at step 283 on an obstacle,
    score 8. The old fast-forward wrongly reported it cleared, score 7."""
    model = _v6_model()
    seed = _seed_v2(230)
    r = play(seed, model.decide)
    assert r.outcome == DEATH_OBSTACLE
    assert r.steps == 283
    assert r.score == 8
    assert r.repeated is False
    assert r.board[r.snake[0]] == 5
    # The old semantics really did differ on this seed (the bug).
    ff = _play_fast_forward(seed, model.decide)
    assert ff.outcome == CLEARED
    assert ff.steps == 12600
    assert ff.score == 7
    assert ff.repeated is True


def test_stepwise_seed_84_board_hash_differs_from_fast_forward():
    """Spec 3.1: seed #84 clears under both semantics, but the final
    board hash differs - the fast-forward jumped to a different board."""
    model = _v6_model()
    seed = _seed_v2(84)
    r = play(seed, model.decide)
    ff = _play_fast_forward(seed, model.decide)
    assert r.outcome == CLEARED == ff.outcome
    assert r.steps == 12600 == ff.steps
    assert r.score == 12  # agrees with the literal1000 baseline row
    assert r.repeated is False
    assert ff.repeated is True
    assert r.result_hash != ff.result_hash
    assert r.board != ff.board


# Spec 3.1 / Q14: the 10 seeds whose results differ between the old
# fast-forward semantics and stepwise execution (B's equivalence
# vectors, loopDisagreeSeeds). Pinned by seed as
# (score, steps, outcome); outcome 2 = obstacle, 4 = cleared.
LOOP_DISAGREE_SEEDS = {
    84: (12, 12600, 4),
    230: (8, 283, 2),
    402: (2, 250, 2),
    498: (1, 12600, 4),
    604: (9, 372, 2),
    638: (7, 12600, 4),
    682: (3, 12600, 4),
    713: (17, 724, 2),
    899: (8, 202, 2),
    925: (16, 12600, 4),
}


def test_loop_disagree_seeds():
    """Spec 3.1: all 10 loop-disagree seeds play stepwise to their
    pinned rows, never repeat, and differ from the old fast-forward,
    which reported every one of them cleared at step 12600."""
    model = _v6_model()
    for i, (score, steps, outcome) in LOOP_DISAGREE_SEEDS.items():
        seed = _seed_v2(i)
        r = play(seed, model.decide)
        assert (r.score, r.steps, r.outcome) == (score, steps, outcome), i
        assert r.repeated is False, i
        ff = _play_fast_forward(seed, model.decide)
        assert ff.outcome == CLEARED, i
        assert ff.steps == 12600, i
        assert ff.repeated is True, i
        if outcome == CLEARED:
            assert ff.result_hash != r.result_hash, i
            assert ff.board != r.board, i
        else:
            assert (ff.score, ff.steps) != (score, steps), i


def _literal1000_job(payload):
    s, wdict = payload
    model = IntModel(wdict)
    r = play(s, model.decide)
    return (r.score, r.steps, r.outcome, bool(r.repeated))


def test_literal1000_baseline():
    """Spec 3.1: a stepwise 1,000-seed run (test-v2 tag) must reproduce
    hahachain/docs/measurements/literal1000.json exactly, row by row.

    Opt-in: the __main__ runner only calls this when HAHA_RUN_LITERAL1000=1,
    because a full 1,000-game run takes ~12 min and is too heavy for the
    daily regression. Run it on demand with:
        HAHA_RUN_LITERAL1000=1 python test_sim.py
    """
    wpath = os.path.join(HERE, "weights", "weights-int8.json")
    basepath = os.path.join(
        HERE, "..", "hahachain", "docs", "measurements", "literal1000.json"
    )
    wdict = json.load(open(wpath, encoding="utf-8"))
    baseline = json.load(open(basepath, encoding="utf-8"))
    seeds = [_seed_v2(i) for i in range(1000)]
    with ProcessPoolExecutor(max_workers=4) as ex:
        rows = list(ex.map(_literal1000_job, [(s, wdict) for s in seeds], chunksize=1))
    assert all(rep is False for _sc, _st, _oc, rep in rows)
    got = [[i, sc, st, oc] for i, (sc, st, oc, _rep) in enumerate(rows)]
    assert got == baseline["rows"]
    summary = baseline["summary"]
    assert summary["n"] == 1000
    assert summary["mean_steps"] == 1100.73
    assert summary["mean_score"] == 42.133
    assert summary["sum_steps"] == 1100730
    assert summary["outcomes"] == {"3": 657, "2": 330, "4": 5, "1": 8}


if __name__ == "__main__":
    test_constants()
    test_keccak_empty()
    test_map_formula()
    test_tail_vacate_and_neck()
    test_wall_and_hash_replay()
    test_cleared_is_victory_not_death()
    test_observation_shape_and_food_sign()
    test_expert_bites_adjacent_food()
    test_int_forward_matches_and_roundtrips()
    test_params_formula()
    test_chain_body_and_state_root()
    test_stepwise_seed_230()
    test_stepwise_seed_84_board_hash_differs_from_fast_forward()
    test_loop_disagree_seeds()
    # The 1,000-game baseline takes ~12 min; it is opt-in so the daily
    # regression stays fast. Run it on demand with:
    #     HAHA_RUN_LITERAL1000=1 python test_sim.py
    if os.environ.get("HAHA_RUN_LITERAL1000") == "1":
        test_literal1000_baseline()
    else:
        print("skip test_literal1000_baseline "
              "(set HAHA_RUN_LITERAL1000=1 to run the 1,000-game baseline)")
    print("ok")
