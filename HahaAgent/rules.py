"""Deterministic 32×32 rules for HahaChain.

The on-chain model is HahaChainModel. Each block is an NFT. The
protagonist on the card is the gold pixel dog.

Integer formulas are the Phase 2 contract. Same seed → same bytes.

Pace and clear cap (L, 2026-11-30):
  BLOCK_TIME = 45/100 s (BSC 0.45s)
  CHAIN_TIMEOUT_BLOCKS = 7000
  CHAIN_WINDOW_SEC = 7000 * 45 // 100 = 3150
  PACE = 4 steps/s
  MAX_STEPS = 3150 * 4 = 12600
  gameTime = steps // 4 seconds (Solidity truncating division)

Reaching MAX_STEPS still alive is CLEARED (通关胜利), a valid final
state that can be submitted and minted. It is not a death and not an
expiry. The cap is a safety net against a dead loop, not a target.

Stepwise semantics (spec section 3.1, Q14, approved by L 2026-12-05):
one game is the stepwise execution of these rules, with NO loop
detection and NO fast-forward. An earlier play() fast-forwarded when
(snake, food, score) repeated, but that key omits dry_steps and
last_rel (model inputs 151/152, added in v5/v6), so the same key can
recur with different model inputs and different subsequent play. On
1,000 test-v2 seeds the 10 fast-forwarded games ALL differed from
stepwise play (e.g. seed #230: fast-forward cleared, score 7;
stepwise dies step 283 on an obstacle, score 8). The fast-forward
was removed. `repeated` is kept (always False) only so existing
callers that read it (eval.py, train.py, test1000.py) keep working.
"""
from __future__ import annotations

import numpy as np
from Crypto.Hash import keccak

MAP = 32
CENTER = 16
SPAWN_LO = 15
SPAWN_HI = 17  # inclusive

BLOCK_TIME_NUM = 45
BLOCK_TIME_DEN = 100
CHAIN_TIMEOUT_BLOCKS = 7000
PACE_STEPS_PER_SEC = 4
CHAIN_WINDOW_SEC = CHAIN_TIMEOUT_BLOCKS * BLOCK_TIME_NUM // BLOCK_TIME_DEN  # 3150
MAX_STEPS = CHAIN_WINDOW_SEC * PACE_STEPS_PER_SEC  # 12600

# If a keeper ever paced the sim on the wall clock, reserve ~200 blocks
# (~90s, 360 steps) so submitResult still lands inside the 7000-block
# window. Phase 1 does NOT subtract this: the keeper runs the sim offline
# in milliseconds and submits immediately, so the window is only eaten by
# submission delay. See SPEC.md.
REALTIME_SUBMIT_RESERVE_STEPS = (200 * BLOCK_TIME_NUM // BLOCK_TIME_DEN) * PACE_STEPS_PER_SEC  # 360

IN_DIM = 153
FOOD_DIV = 31
# Signed body-age codes. Head/neck -127, the segment beside the tail -48,
# the vacating tail 0, wall/obstacle -112, empty 0, food +127.
IN_WALL = -112
IN_HEAD = -127
IN_NEAR_TAIL = -48
IN_EMPTY = 0
IN_TAIL = 0
IN_FOOD = 127
IN_BODY = IN_HEAD


def body_code(index: int, length: int) -> int:
    """index 0 is the head, index length-1 is the tail."""
    if index == length - 1:
        return IN_TAIL
    if length <= 3 or index <= 1:
        return IN_HEAD
    return IN_HEAD + (index - 1) * (IN_NEAR_TAIL - IN_HEAD) // (length - 3)


def rotate_offset(ox: int, oy: int, quarter_turns: int) -> tuple[int, int]:
    """One turn is (ox, oy) -> (oy, -ox). y is positive downward."""
    for _ in range(quarter_turns & 3):
        ox, oy = oy, -ox
    return ox, oy


def to_heading_frame(ox: int, oy: int, heading: int) -> tuple[int, int]:
    """World offset -> dog frame. Straight ahead becomes (0, -1)."""
    return rotate_offset(ox, oy, heading)


def from_heading_frame(cx: int, cy: int, heading: int) -> tuple[int, int]:
    """Inverse of to_heading_frame."""
    ox, oy = cx, cy
    for _ in range(heading & 3):
        ox, oy = -oy, ox
    return ox, oy


def absolute_action(heading: int, relative: int) -> int:
    """0 straight, 1 right, 2 back, 3 left -> world direction."""
    return (int(heading) + int(relative)) & 3


def relative_action(heading: int, absolute: int) -> int:
    return (int(absolute) - int(heading)) & 3

# Internal grid.
G_EMPTY = 0
G_OBSTACLE = 1
G_FOOD = 2
G_BODY = 3

# Public final-board codes: 空/墙/障碍/食物/狗身/狗头.
CELL_EMPTY = 0
CELL_WALL = 1
CELL_OBSTACLE = 2
CELL_FOOD = 3
CELL_BODY = 4
CELL_HEAD = 5

DEATH_WALL = 1
DEATH_OBSTACLE = 2
DEATH_BODY = 3
CLEARED = 4

OUTCOME_NAME = {
    DEATH_WALL: "wall",
    DEATH_OBSTACLE: "obstacle",
    DEATH_BODY: "body",
    CLEARED: "cleared",
}
OUTCOME_ZH = {
    DEATH_WALL: "碰墙",
    DEATH_OBSTACLE: "碰障碍",
    DEATH_BODY: "碰自身",
    CLEARED: "通关胜利",
}

# 0 up, 1 right, 2 down, 3 left. y grows downward (SVG).
DIRS = ((0, -1), (1, 0), (0, 1), (-1, 0))
DIR_NAME = ("up", "right", "down", "left")

# Network: 153 → 96 → 56 → 4.
HIDDEN = (96, 56)
N_ACTIONS = 4
PARAMS = (153 * 96 + 96) + (96 * 56 + 56) + (56 * 4 + 4)  # 20444

FURS = (
    ("classic tan", "#e3954a", "#fbecd2"),
    ("red", "#c9602d", "#f8e3c6"),
    ("black & tan", "#3b3443", "#efd7b0"),
    ("cream", "#f1d9ad", "#fffaf0"),
    ("cyborg", "#a7b0bb", "#e1e6ec"),
    ("hologram", "#7fe3e0", "#d6fbf8"),
    ("gold", "#f4b928", "#fff0b3"),
)


def keccak256(data: bytes) -> bytes:
    h = keccak.new(digest_bits=256)
    h.update(data)
    return h.digest()


def tagged(seed: bytes, tag: bytes, i: int | None = None) -> bytes:
    """keccak256(abi.encodePacked(bytes32 seed, tag, uint256 i?))."""
    if i is None:
        return keccak256(seed + tag)
    return keccak256(seed + tag + int(i).to_bytes(32, "big"))


def u256(digest: bytes) -> int:
    return int.from_bytes(digest, "big")


def game_time_sec(steps: int) -> int:
    """On-chain seconds: steps / 4, truncating toward zero."""
    return int(steps) // PACE_STEPS_PER_SEC


def trunc_div(n: int, d: int) -> int:
    """Signed division toward zero, matching Solidity."""
    if n >= 0:
        return n // d
    return -((-n) // d)


def idx_of(x: int, y: int) -> int:
    return (y << 5) | x


def xy_of(i: int) -> tuple[int, int]:
    return i & 31, i >> 5


SPAWN_ZONE = frozenset(idx_of(x, y) for y in range(SPAWN_LO, SPAWN_HI + 1) for x in range(SPAWN_LO, SPAWN_HI + 1))


class State:
    __slots__ = (
        "seed", "obst", "snake", "grid", "food", "food_k",
        "score", "steps", "outcome", "fatal", "fur", "repeated",
        "dry_steps", "last_rel",
    )

    def __init__(self) -> None:
        self.seed = b""
        self.obst = bytearray(1024)
        self.snake: list[int] = []
        self.grid = bytearray(1024)
        self.food = -1
        self.food_k = 0
        self.score = 0
        self.steps = 0
        self.outcome = 0
        self.fatal = 255
        self.fur = 0
        # No loop detection any more (spec 3.1): always False. Kept so
        # Result and callers that read `.repeated` keep working.
        self.repeated = False
        # v5: steps since last food (0 at game start, reset to 0 on eat),
        # and the previous step's relative action (-127 left / 0 straight /
        # +127 right, 0 at game start). Both break short-body symmetric
        # oscillation: dry_steps strictly increases while the dog hesitates.
        self.dry_steps = 0
        self.last_rel = 0


def obstacle_count(seed: bytes) -> int:
    """Exact count in 50..100 inclusive. N = 50 + keccak(seed‖\"nobs\") % 51."""
    return 50 + (u256(tagged(seed, b"nobs")) % 51)


def initial_direction(seed: bytes) -> int:
    return u256(tagged(seed, b"dir")) % 4


def fur_index(seed: bytes) -> int:
    return u256(tagged(seed, b"fur")) % 7


def _spawn_food(seed: bytes, grid: bytearray, k: int) -> tuple[int, int]:
    for _ in range(8192):
        digest = tagged(seed, b"food", k)
        k += 1
        x = digest[0] % MAP
        y = digest[1] % MAP
        i = idx_of(x, y)
        if grid[i] == G_EMPTY:
            return i, k
    return -1, k


def rebuild_grid(st: State) -> None:
    g = st.grid
    obst = st.obst
    for i in range(1024):
        g[i] = G_OBSTACLE if obst[i] else G_EMPTY
    if st.food >= 0 and not obst[st.food]:
        g[st.food] = G_FOOD
    for i in st.snake:
        g[i] = G_BODY


def new_game(seed: bytes) -> State:
    if len(seed) != 32:
        raise ValueError("seed must be 32 bytes")
    st = State()
    st.seed = seed
    st.fur = fur_index(seed)
    facing = initial_direction(seed)
    odx, ody = DIRS[(facing + 2) % 4]
    for i in range(3):
        x = CENTER + odx * i
        y = CENTER + ody * i
        st.snake.append(idx_of(x, y))
        st.grid[st.snake[-1]] = G_BODY
    food, k = _spawn_food(seed, st.grid, 0)
    st.food = food
    st.food_k = k
    if food >= 0:
        st.grid[food] = G_FOOD
    n = obstacle_count(seed)
    placed = 0
    i = 0
    while placed < n:
        digest = tagged(seed, b"obstacle", i)
        i += 1
        x = digest[0] % MAP
        y = digest[1] % MAP
        cell = idx_of(x, y)
        if cell in SPAWN_ZONE or cell == food or st.grid[cell] != G_EMPTY:
            if i > 200000:
                raise RuntimeError("obstacle placement did not converge")
            continue
        st.grid[cell] = G_OBSTACLE
        st.obst[cell] = 1
        placed += 1
    return st


def clone(st: State) -> State:
    n = State.__new__(State)
    n.seed = st.seed
    n.obst = st.obst  # immutable after new_game
    n.snake = st.snake[:]
    n.grid = bytearray(st.grid)
    n.food = st.food
    n.food_k = st.food_k
    n.score = st.score
    n.steps = st.steps
    n.outcome = 0
    n.fatal = 255
    n.fur = st.fur
    n.repeated = False
    n.dry_steps = st.dry_steps
    n.last_rel = st.last_rel
    return n


def apply(st: State, action: int) -> bool:
    """Apply one step in place. Return True if the dog died (state unchanged)."""
    a = int(action)
    if a < 0 or a > 3:
        a = 0
    h = st.snake[0]
    hx, hy = h & 31, h >> 5
    dx, dy = DIRS[a]
    nx, ny = hx + dx, hy + dy
    if nx < 0 or ny < 0 or nx >= MAP or ny >= MAP:
        st.outcome = DEATH_WALL
        st.fatal = a
        return True
    nidx = idx_of(nx, ny)
    eating = nidx == st.food
    g = st.grid[nidx]
    tail = st.snake[-1]
    if g == G_OBSTACLE or (g == G_BODY and not ((not eating) and nidx == tail)):
        st.outcome = DEATH_OBSTACLE if g == G_OBSTACLE else DEATH_BODY
        st.fatal = a
        return True
    # v5: record the relative action just taken, using the heading BEFORE
    # the move (the snake still points the old way here). last_rel is
    # -127 (left) / 0 (straight) / +127 (right) in the heading frame.
    st.last_rel = {0: 0, 1: 127, 2: 0, 3: -127}[relative_action(facing_of(st), a)]
    st.snake.insert(0, nidx)
    st.grid[nidx] = G_BODY
    # v5: eating resets dry_steps to 0 immediately; otherwise +1 per step.
    if eating:
        st.dry_steps = 0
        st.score += 1
        nf, nk = _spawn_food(st.seed, st.grid, st.food_k)
        st.food_k = nk
        st.food = nf
        if nf >= 0:
            st.grid[nf] = G_FOOD
    else:
        st.dry_steps += 1
        old = st.snake.pop()
        if old != nidx:
            st.grid[old] = G_EMPTY
    st.steps += 1
    return False


def board_bytes(st: State) -> bytes:
    out = bytearray(1024)
    g = st.grid
    for i in range(1024):
        v = g[i]
        if v == G_OBSTACLE:
            out[i] = CELL_OBSTACLE
        elif v == G_FOOD:
            out[i] = CELL_FOOD
    for n, cell in enumerate(st.snake):
        out[cell] = CELL_HEAD if n == 0 else CELL_BODY
    return bytes(out)


def canonical_bytes(st: State, board: bytes | None = None) -> bytes:
    if board is None:
        board = board_bytes(st)
    length = len(st.snake)
    return b"".join((
        st.seed,
        int(st.score).to_bytes(4, "big"),
        int(length).to_bytes(4, "big"),
        int(st.steps).to_bytes(4, "big"),
        game_time_sec(st.steps).to_bytes(4, "big"),
        bytes((int(st.outcome) & 0xFF, int(st.fatal) & 0xFF)),
        board,
    ))


def result_hash(st: State, board: bytes | None = None) -> bytes:
    return keccak256(canonical_bytes(st, board))



def _flood_count(st, sx: int, sy: int, max_cells: int = 64) -> int:
    """BFS reachable free cells from (sx, sy), capped at max_cells.
    Blocked: out-of-board, obstacle, body (tail treated as free: it vacates).
    Returns 0 if the start cell itself is blocked (wall/obstacle/non-tail body).
    """
    if sx < 0 or sy < 0 or sx >= MAP or sy >= MAP:
        return 0
    start = idx_of(sx, sy)
    g = st.grid
    tail = st.snake[-1]
    if g[start] == G_OBSTACLE:
        return 0
    if g[start] == G_BODY and start != tail:
        return 0
    seen = {start}
    frontier = [start]
    while frontier and len(seen) < max_cells:
        nxt = []
        for cell in frontier:
            x, y = cell & 31, cell >> 5
            for dx, dy in DIRS:
                nx, ny = x + dx, y + dy
                if nx < 0 or ny < 0 or nx >= MAP or ny >= MAP:
                    continue
                ncell = idx_of(nx, ny)
                if ncell in seen:
                    continue
                v = g[ncell]
                if v == G_OBSTACLE:
                    continue
                if v == G_BODY and ncell != tail:
                    continue
                seen.add(ncell)
                nxt.append(ncell)
                if len(seen) >= max_cells:
                    break
            if len(seen) >= max_cells:
                break
        frontier = nxt
    return min(len(seen), max_cells)


def _flood_dirs(st, hx: int, hy: int, heading: int) -> tuple[int, int, int]:
    """Flood-fill reachable counts (0..127) for relative left/straight/right.
    Each starts from the head position after one step in that direction.
    """
    out = []
    for rel in (3, 0, 1):  # left, straight, right
        a = absolute_action(heading, rel)
        dx, dy = DIRS[a]
        n = _flood_count(st, hx + dx, hy + dy, 64)
        out.append(n * 127 // 64)
    return out[0], out[1], out[2]


def _can_reach_tail(st, cap: int = 128) -> int:
    """127 if the tail is reachable from the head via flood fill, else 0.
    Tail treated as free (it vacates); other body segments block.
    """
    h = st.snake[0]
    tail = st.snake[-1]
    g = st.grid
    seen = {h}
    frontier = [h]
    while frontier and len(seen) < cap:
        nxt = []
        for cell in frontier:
            if cell == tail:
                return 127
            x, y = cell & 31, cell >> 5
            for dx, dy in DIRS:
                nx, ny = x + dx, y + dy
                if nx < 0 or ny < 0 or nx >= MAP or ny >= MAP:
                    continue
                ncell = idx_of(nx, ny)
                if ncell in seen:
                    continue
                v = g[ncell]
                if v == G_OBSTACLE:
                    continue
                if v == G_BODY and ncell != tail:
                    continue
                seen.add(ncell)
                nxt.append(ncell)
                if len(seen) >= cap:
                    break
            if len(seen) >= cap:
                break
        frontier = nxt
    return 127 if tail in seen else 0


def encode(st: State, out, mirror: bool = False) -> None:
    """153 ints in the dog's heading frame. See SPEC.md.

    Negative canonical y is straight ahead. mirror=True flips left and right.
    Global cells use gx, gy in -4..3, each a 4×4 patch in that same frame.
    Out-of-board cells count as blocked. Food in a patch is +127, otherwise
    -int(blocked * 127 // 16).
    Indices 147..149 are flood-fill reachable cells (left/straight/right,
    cap 64, count*127//64); 150 is can-reach-tail (127/0).
    v6: 151 is dry_steps_q = min(127, steps_since_last_food // 2) — 0 at game
    start, reset to 0 immediately on eating, +1 every other step (covers
    254 dry steps before saturating at 127); 152 is
    last_rel_action (-127 left / 0 straight / +127 right, 0 at game start).
    mirror negates 152 (left <-> right); 151 is unaffected.
    """
    h = st.snake[0]
    hx, hy = h & 31, h >> 5
    heading = facing_of(st)
    length = len(st.snake)
    age = [-1] * 1024
    for seg, cell in enumerate(st.snake):
        age[cell] = seg
    g = st.grid

    def classify(x: int, y: int) -> int:
        if x < 0 or y < 0 or x >= MAP or y >= MAP:
            return IN_WALL
        cell = idx_of(x, y)
        seg = age[cell]
        if seg >= 0:
            return body_code(seg, length)
        v = g[cell]
        if v == G_OBSTACLE:
            return IN_WALL
        if v == G_FOOD:
            return IN_FOOD
        return IN_EMPTY

    k = 0
    for cy in range(-4, 5):
        for cx in range(-4, 5):
            ccx = -cx if mirror else cx
            ox, oy = from_heading_frame(ccx, cy, heading)
            out[k] = classify(hx + ox, hy + oy)
            k += 1
    for gy in range(-4, 4):
        for gx in range(-4, 4):
            blocked = 0
            has_food = False
            for ly in range(4):
                for lx in range(4):
                    ccx = gx * 4 + lx
                    if mirror:
                        ccx = -ccx
                    ox, oy = from_heading_frame(ccx, gy * 4 + ly, heading)
                    x, y = hx + ox, hy + oy
                    if x < 0 or y < 0 or x >= MAP or y >= MAP:
                        blocked += 1
                        continue
                    v = g[idx_of(x, y)]
                    if v == G_FOOD:
                        has_food = True
                    elif v == G_OBSTACLE or v == G_BODY:
                        blocked += 1
            out[k] = IN_FOOD if has_food else -(blocked * 127 // 16)
            k += 1
    if st.food < 0:
        out[145] = 0
        out[146] = 0
    else:
        fx, fy = st.food & 31, st.food >> 5
        cdx, cdy = to_heading_frame(fx - hx, fy - hy, heading)
        if mirror:
            cdx = -cdx
        out[145] = trunc_div(cdx * 127, FOOD_DIV)
        out[146] = trunc_div(cdy * 127, FOOD_DIV)
    # Scheme A (v3, v4 cap 64): dead-end vision. Flood-fill reachable cells from the
    # head after one step in each relative direction (left/straight/right),
    # capped at 64 cells, normalized to 0..127; plus can-reach-tail.
    flood_l, flood_s, flood_r = _flood_dirs(st, hx, hy, heading)
    if mirror:
        flood_l, flood_r = flood_r, flood_l
    out[147] = flood_l
    out[148] = flood_s
    out[149] = flood_r
    out[150] = _can_reach_tail(st)
    # v6: symmetry-breaking memory. dry_steps_q = min(127, steps//2) so it
    # does not saturate until 254 dry steps; it strictly increases while
    # the dog hesitates without eating, so a 2-/4-step oscillation can no
    # longer reproduce the same observation; last_rel gives one frame of
    # inertia.
    out[151] = min(127, st.dry_steps // 2)
    out[152] = -st.last_rel if mirror else st.last_rel


def facing_of(st: State) -> int:
    """Direction from neck to head."""
    h = st.snake[0]
    n = st.snake[1]
    dx = (h & 31) - (n & 31)
    dy = (h >> 5) - (n >> 5)
    if dx == 1:
        return 1
    if dx == -1:
        return 3
    if dy == 1:
        return 2
    return 0


class Result:
    __slots__ = (
        "seed", "score", "length", "steps", "game_time", "outcome", "fatal",
        "board", "result_hash", "repeated", "fur", "snake", "food", "obst",
    )

    def __init__(self, st: State, board: bytes, digest: bytes) -> None:
        self.seed = st.seed
        self.score = st.score
        self.length = len(st.snake)
        self.steps = st.steps
        self.game_time = game_time_sec(st.steps)
        self.outcome = st.outcome
        self.fatal = st.fatal
        self.board = board
        self.result_hash = digest
        self.repeated = st.repeated
        self.fur = st.fur
        self.snake = st.snake[:]
        self.food = st.food
        self.obst = bytes(st.obst)


def play(seed: bytes, decide, limit: int = MAX_STEPS) -> Result:
    """Play until death or `limit` living steps, stepwise only.

    Spec section 3.1 / Q14: one game is the stepwise execution of these
    rules - encode, integer inference, argmax, apply - with NO loop
    detection and NO fast-forward. A repeated (snake, food, score) is
    just a state like any other: the dog keeps playing step by step
    until it dies or reaches `limit` alive (CLEARED).

    `decide(state, obs) -> action`. Official games pass limit=MAX_STEPS.
    """
    st = new_game(seed)
    obs = np.empty(IN_DIM, np.int64)
    while st.steps < limit:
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
