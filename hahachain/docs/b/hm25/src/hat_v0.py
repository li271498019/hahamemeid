#!/usr/bin/env python3
"""HAT visual spec v0 — compact on-chain-style SVG generator.

Renders a HahaChain NFT card from stored game data (seed, final body,
food, score, steps, outcome, optional actionsPacked). Target SVG size
is under 24 KB, suitable for a Solidity tokenURI.

The gold pixel-dog head is inlined as a 12×12 symbol (RLE rects). The
body is a single rounded stroke (the "sausage"), not per-pixel tiles.
Obstacles and the trajectory heatmap are compound paths. Empty cells
are omitted (a checker pattern fills the board).
"""
from __future__ import annotations

import json
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------------------
# Palette — ink & gold, aligned with site.css and explorer hahachain.css
# ---------------------------------------------------------------------------
INK = "#17131c"
BG = "#000000"
PANEL = "#0c0c0c"
CREAM = "#f6f1e7"
GOLD = "#f5c542"
GOLD2 = "#ffd56a"
FUR = "#f4b928"
MARK = "#fff0b3"
FUR_SH = "#b78b1e"  # rgb*3//4 of FUR
PINK = "#f08da0"
MEAT = "#c43b3a"
STONE = "#2c2833"
STONE2 = "#3d3848"
BRICK = "#24180f"
MORTAR = "#8a6a28"
CHECK_A = "#100e0c"
CHECK_B = "#1c1814"
MUTED = "#c4b5a0"
FAINT = "#8f8170"
OK = "#9ddeaf"
BAD = "#ffb4a8"
WHITE = "#fbf7ee"

# Score Tier colors — same as #hahachain-page .st0–.st4
SCORE_TIER = [
    ("Bronze", "#a8784a", "#3a2a18"),
    ("Silver", "#c3cad3", "#2a2e33"),
    ("Gold", "#f5c542", "#2a2208"),
    ("Platinum", "#7fe0e6", "#0c2a2c"),
    ("Diamond", "#d8f3ff", "#142028"),
]
# Trait Tier
TRAIT_TIER = [
    ("Common", "#8f8170"),
    ("Uncommon", "#9ddeaf"),
    ("Rare", "#ff8a3d"),
    ("Epic", "#b48cff"),
    ("Legendary", "#ffd56a"),
    ("Mythic", "#fbf7ee"),
]
TRAIT_EDGES = (8, 15, 24, 34, 50)
MODEL_HASH = "0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550"

FONT = "ui-sans-serif, system-ui, 'Segoe UI', 'PingFang SC', 'Noto Sans SC', sans-serif"
MONO = "ui-monospace, 'SF Mono', Menlo, Consolas, monospace"

DIRS = ((0, -1), (1, 0), (0, 1), (-1, 0))  # up right down left
MEME = {69, 420, 520, 666, 888, 1024, 1314, 1337, 2048, 4096, 8888, 9999}
FIB = set()
a, b = 1, 1
while a <= 20000:
    FIB.add(a)
    a, b = b, a + b


def score_tier(score: int) -> int:
    return 4 if score >= 90 else 3 if score >= 70 else 2 if score >= 50 else 1 if score >= 30 else 0


def trait_tier(points: int) -> int:
    t = 0
    for e in TRAIT_EDGES:
        if points >= e:
            t += 1
    return t


def abbr(h: str) -> str:
    s = h[2:] if h.startswith("0x") else h
    if len(s) <= 16:
        return "0x" + s
    return "0x" + s[:8] + "…" + s[-6:]


def fmt_clock(steps: int) -> str:
    t = steps // 4
    return f"{t // 60}:{t % 60:02d}"


def xml(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def hx(b: bytes | str | None) -> str:
    if b is None:
        return ""
    if isinstance(b, bytes):
        return "0x" + b.hex()
    return b if b.startswith("0x") else "0x" + b


def unhex(s: str) -> bytes:
    s = s[2:] if s.startswith("0x") else s
    return bytes.fromhex(s)


def unpack_body(packed: str) -> list[int]:
    """Head-first (x, y) bytes; cell = y * 32 + x."""
    raw = unhex(packed)
    out = []
    for i in range(0, len(raw), 2):
        x, y = raw[i], raw[i + 1]
        if not (0 <= x < 32 and 0 <= y < 32):
            raise ValueError(f"body coord out of range: {(x, y)}")
        out.append((y << 5) | x)
    return out


def unpack_actions(packed: str, n: int) -> list[int]:
    raw = unhex(packed)
    out = []
    for i in range(n):
        byte = raw[i // 4] if i // 4 < len(raw) else 0
        out.append((byte >> (6 - 2 * (i % 4))) & 3)
    return out


def palindrome(n: int) -> bool:
    s = str(n)
    return n >= 10 and s == s[::-1]


def repdigit(n: int) -> bool:
    s = str(n)
    return n >= 11 and len(set(s)) == 1


def is_prime(n: int) -> bool:
    if n < 2:
        return False
    return all(n % k for k in range(2, int(n**0.5) + 1))


def seq_asc(n: int) -> bool:
    s = str(n)
    return len(s) >= 3 and all(int(s[i + 1]) == int(s[i]) + 1 for i in range(len(s) - 1))


def seq_desc(n: int) -> bool:
    s = str(n)
    return len(s) >= 3 and all(int(s[i + 1]) == int(s[i]) - 1 for i in range(len(s) - 1))


def xy(cell: int) -> tuple[int, int]:
    return cell & 31, cell >> 5


# ---------------------------------------------------------------------------
# Tags computable from the game itself (no window / miner / record state)
# ---------------------------------------------------------------------------
@dataclass
class Tag:
    bit: int
    name: str
    group: str  # SI | SC
    weight: int
    label: str


# Loaded from hahachain-tags.js so weights stay in sync with the freeze.
def load_tag_catalog(path: Path | None = None) -> list[tuple]:
    if path is None:
        candidates = [
            Path("/workspace/haha-chain/web/js/hahachain-tags.js"),
            Path("/workspace/haha-chain/web-preview/js/hahachain-tags.js"),
        ]
        path = next((p for p in candidates if p.exists()), None)
    if path is None:
        raise FileNotFoundError("hahachain-tags.js not found")
    text = path.read_text()
    m = re.search(r"export const TAGS = (\[.*\]);", text)
    # The array uses JSON-ish with null
    raw = m.group(1).replace("null", "null")
    return json.loads(raw)


def compute_local_tags(game: dict, obst, heading: int, food0: int, actions: list[int]) -> list[Tag]:
    catalog = compute_local_tags._cat  # type: ignore[attr-defined]
    score = game["score"]
    steps = game["steps"]
    outcome = game["outcome"]
    fatal = game.get("fatal", 255)
    height = int(game.get("height") or 0)
    # test-v2 vectors use placeholder height=1; do not award height tags
    if game.get("seedMode") == "explicit":
        height = 0
    food = game["finalFood"]
    body = unpack_body(game["finalBodyPacked"])
    hx0, hy0 = xy(body[0])
    tx, ty = xy(body[-1])
    xs = [xy(c)[0] for c in body]
    ys = [xy(c)[1] for c in body]
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    nobs = sum(1 for b in obst if b)
    fooddist = -1
    if 0 <= food < 1024:
        fx, fy = xy(food)
        fooddist = abs(fx - hx0) + abs(fy - hy0)
    food0dist = 99
    if 0 <= food0 < 1024:
        fx, fy = xy(food0)
        food0dist = abs(fx - 16) + abs(fy - 16)
    stats = game.get("stats") or {}
    dry = stats.get("longestDry", 0)
    straight = stats.get("longestStraight", 0)
    turns = stats.get("turns", 0)
    first_food = stats.get("firstFoodStep", 10**9)
    foods_in_100 = stats.get("foodsIn100", 0)
    gh = (game.get("gameHash") or game.get("game_hash") or "")[:]
    bh = (game.get("blockHash") or game.get("block_hash") or "")[:]

    def pred(name: str) -> bool | None:
        # None = cannot evaluate (needs chain / miner / window)
        if name == "S_ZERO":
            return score == 0
        if name == "S_1_9":
            return 1 <= score <= 9
        if name == "S_10_29":
            return 10 <= score <= 29
        if name == "S_30_49":
            return 30 <= score <= 49
        if name == "S_50_69":
            return 50 <= score <= 69
        if name == "S_70_89":
            return 70 <= score <= 89
        if name == "S_90_99":
            return 90 <= score <= 99
        if name == "S_100_PLUS":
            return score >= 100
        if name == "S_PAR":
            return score == 44
        if name == "S_PALINDROME":
            return palindrome(score)
        if name == "S_REPDIGIT":
            return repdigit(score)
        if name == "S_POW2":
            return score in (1, 2, 4, 8, 16, 32, 64)
        if name == "S_PRIME":
            return is_prime(score)
        if name == "S_TEN_MULT":
            return score > 0 and score % 10 == 0
        if name in ("S_RECORD", "S_RECORD_TIE", "T_RECORD_STEPS"):
            return None
        if name == "T_STILLBORN":
            return steps == 0
        if name == "T_SPRINT":
            return 1 <= steps < 100
        if name == "T_MARATHON":
            return steps >= 3000
        if name == "T_ULTRA":
            return steps >= 6000
        if name == "T_HUNGRY":
            return score > 0 and steps <= 20 * score
        if name == "T_GLUTTON":
            return score > 0 and steps <= 16 * score
        if name == "T_SLOW":
            return score > 0 and steps >= 100 * score
        if name == "T_STEPS_PALINDROME":
            return palindrome(steps)
        if name == "T_STEPS_REPDIGIT":
            return repdigit(steps)
        if name == "T_STEPS_ROUND":
            return steps > 0 and steps % 100 == 0
        if name == "T_STEPS_POW2":
            return steps in (64, 128, 256, 512, 1024, 2048, 4096, 8192)
        if name == "T_WHOLE_MINUTE":
            return steps > 0 and steps % 240 == 0
        if name == "T_STEPS_EQ_HEIGHT":
            return height > 0 and steps == height
        if name == "D_WALL":
            return outcome == 1
        if name == "D_OBSTACLE":
            return outcome == 2
        if name == "D_SELF":
            return outcome == 3
        if name == "D_CLEARED":
            return outcome == 4
        if name.startswith("D_FATAL_"):
            d = {"UP": 0, "RIGHT": 1, "DOWN": 2, "LEFT": 3}[name.split("_")[-1]]
            return outcome != 4 and fatal == d
        if name == "D_ORBITER":
            return outcome == 4 and score <= 20
        if name == "D_CONQUEROR":
            return outcome == 4 and score >= 50
        if name == "D_PERFECT":
            return food == 0xFFFF
        if name == "D_FOOD_ADJ":
            return fooddist == 1
        if name == "D_CORNER":
            return hx0 in (0, 31) and hy0 in (0, 31)
        if name == "D_BORDER":
            return hx0 in (0, 31) or hy0 in (0, 31)
        if name == "D_CENTER":
            return 15 <= hx0 <= 17 and 15 <= hy0 <= 17
        if name == "D_OUROBOROS":
            return abs(hx0 - tx) + abs(hy0 - ty) == 1
        if name == "G_WIDE":
            return xmax - xmin + 1 >= 28
        if name == "G_TALL":
            return ymax - ymin + 1 >= 28
        if name == "G_GIANT":
            return xmax - xmin + 1 >= 28 and ymax - ymin + 1 >= 28
        if name == "G_FOUR_WALLS":
            return xmin == 0 and xmax == 31 and ymin == 0 and ymax == 31
        if name == "G_COMPACT":
            return score >= 27 and xmax - xmin < 12 and ymax - ymin < 12
        if name == "G_STRAIGHT":
            return score >= 1 and (xmax == xmin or ymax == ymin)
        if name == "W_OBS_50":
            return nobs == 50
        if name == "W_OBS_100":
            return nobs == 100
        if name == "W_FEW_OBS":
            return nobs <= 55
        if name == "W_MANY_OBS":
            return nobs >= 95
        if name.startswith("W_START_"):
            d = {"UP": 0, "RIGHT": 1, "DOWN": 2, "LEFT": 3}[name.split("_")[-1]]
            return heading == d
        if name == "W_LUCKY_START":
            return food0dist <= 2
        if name == "W_FAR_START":
            return food0dist >= 25
        if name == "H_GENESIS":
            return height == 1
        if name == "H_FOUNDER":
            return 1 <= height <= 10
        if name == "H_EARLY_100":
            return 1 <= height <= 100
        if name == "H_EARLY_1000":
            return 1 <= height <= 1000
        if name == "H_ROUND_10":
            return height > 0 and height % 10 == 0
        if name == "H_ROUND_100":
            return height > 0 and height % 100 == 0
        if name == "H_ROUND_1000":
            return height > 0 and height % 1000 == 0
        if name == "H_POW2":
            return height > 0 and height & (height - 1) == 0
        if name == "H_REPDIGIT":
            return repdigit(height)
        if name == "H_PALINDROME":
            return palindrome(height)
        if name == "H_SEQ_ASC":
            return seq_asc(height)
        if name == "H_SEQ_DESC":
            return seq_desc(height)
        if name == "H_FIBONACCI":
            return height in FIB
        if name == "H_SQUARE":
            r = int(math.isqrt(height)) if height > 0 else 0
            return height > 0 and r * r == height
        if name == "H_CUBE":
            r = int(round(height ** (1 / 3))) if height > 0 else 0
            return height > 0 and r * r * r == height
        if name == "H_MEME":
            return height in MEME
        if name == "R_SCORE_EQ_HEIGHT":
            return height > 0 and score == height
        if name == "R_SCORE_EQ_H_SUFFIX":
            return height >= 100 and score == height % 100
        if name == "R_DIGITSUM":
            return score > 0 and height > 0 and score == sum(int(c) for c in str(height))
        if name == "R_COMPLEMENT":
            return height > 0 and score + (height % 100) == 100
        if name == "R_STEPS_SUFFIX":
            if height <= 0:
                return False
            k = len(str(height))
            return steps % (10**k) == height
        if name.startswith("P_"):
            return None
        if name == "V_BLOCK_0X00":
            return bool(bh) and unhex(bh)[:1] == b"\x00" if len(unhex(bh) or b"") >= 1 else None
        if name == "V_BLOCK_0X0000":
            return bool(bh) and unhex(bh)[:2] == b"\x00\x00" if len(unhex(bh) or b"") >= 2 else None
        if name == "V_BLOCK_TAIL_00":
            return bool(bh) and unhex(bh)[-1:] == b"\x00" if bh else None
        if name == "V_BLOCK_TAIL_8888":
            return bool(bh) and unhex(bh).hex().endswith("8888") if bh else None
        if name == "V_GAME_0X00":
            return bool(gh) and unhex(gh)[:1] == b"\x00"
        if name == "M_STRAIGHT8":
            return len(actions) >= 8 and len(set(actions[:8])) == 1
        if name == "M_SPIRAL4":
            if len(actions) < 4:
                return False
            a = actions[:4]
            cw = all(((a[i + 1] - a[i]) % 4) == 1 for i in range(3))
            ccw = all(((a[i] - a[i + 1]) % 4) == 1 for i in range(3))
            return cw or ccw
        if name == "M_ZIGZAG6":
            if len(actions) < 6:
                return False
            a = actions[:6]
            return len(set(a)) == 2 and all(a[i] != a[i + 1] for i in range(5))
        if name == "X_DROUGHT_100":
            return dry >= 100
        if name == "X_DROUGHT_200":
            return dry >= 200
        if name == "X_ORBIT_1000":
            return dry >= 1000
        if name == "X_ORBIT_5000":
            return dry >= 5000
        if name == "X_NEVER_HUNGRY":
            return dry <= 40 and score >= 40
        if name == "X_LONG_RUN_25":
            return straight >= 25
        if name == "X_LONG_RUN_30":
            return straight >= 30
        if name == "X_FEW_TURNS":
            return steps >= 200 and turns <= 0.30 * steps
        if name == "X_MANY_TURNS":
            return steps >= 200 and turns >= 0.50 * steps
        if name == "X_FAST_FIRST_FOOD":
            return first_food <= 3
        if name == "X_FAST_100":
            return foods_in_100 >= 8
        if name == "X_SLOW_START":
            return first_food >= 30
        return None

    hit: list[Tag] = []
    for row in catalog:
        bit, name, group, _cls, weight, _prov, _p, zh, en = row[:9]
        v = pred(name)
        if v is True:
            hit.append(Tag(bit, name, group, weight, en or zh or name))
    return hit


compute_local_tags._cat = load_tag_catalog()  # type: ignore[attr-defined]


def featured_badges(tags: list[Tag], limit: int = 6) -> list[Tag]:
    """Pick a short badge row: skip the obvious score-band tag, prefer rare SI."""
    skip = {f"S_{a}" for a in ("ZERO", "1_9", "10_29", "30_49", "50_69", "70_89", "90_99", "100_PLUS")}
    skip |= {f"D_FATAL_{d}" for d in ("UP", "RIGHT", "DOWN", "LEFT")}
    skip |= {f"W_START_{d}" for d in ("UP", "RIGHT", "DOWN", "LEFT")}
    skip |= {"D_SELF", "D_OBSTACLE", "D_BORDER"}  # very common
    prefer = []
    rest = []
    for t in tags:
        if t.name in skip:
            continue
        (prefer if (t.group == "SI" and t.weight >= 6) or t.weight >= 7 or t.name in {
            "H_GENESIS", "H_FOUNDER", "H_MEME", "D_CLEARED", "D_PERFECT",
            "S_PAR", "S_REPDIGIT", "G_FOUR_WALLS", "G_GIANT",
        } else rest).append(t)
    prefer.sort(key=lambda t: (-t.weight, t.bit))
    rest.sort(key=lambda t: (-t.weight, t.bit))
    out = (prefer + rest)[:limit]
    return out


# ---------------------------------------------------------------------------
# Trajectory
# ---------------------------------------------------------------------------
def trajectory(seed_heading: int, actions: list[int], died: bool) -> list[list[int]]:
    visits = [[0] * 32 for _ in range(32)]
    # initial head at (16,16); walk every recorded action except a fatal
    # step that leaves the board (still count in-board fatalities).
    x, y = 16, 16
    visits[y][x] += 1
    walk = actions[:-1] if died and actions else actions
    for a in walk:
        dx, dy = DIRS[a]
        nx, ny = x + dx, y + dy
        if 0 <= nx < 32 and 0 <= ny < 32:
            visits[ny][nx] += 1
            x, y = nx, ny
        else:
            break
    return visits


def facing_of(snake: list[int]) -> int:
    if len(snake) < 2:
        return 1
    ax, ay = xy(snake[1])
    bx, by = xy(snake[0])
    return {(0, -1): 0, (1, 0): 1, (0, 1): 2, (-1, 0): 3}[(bx - ax, by - ay)]


# ---------------------------------------------------------------------------
# Compact SVG
# ---------------------------------------------------------------------------
def _rle_tile_symbol(name: str, grid, scale: float = 1.0) -> str:
    """12×12 pixel tile as RLE <rect>s, for <symbol>."""
    parts = [f'<symbol id="{name}" viewBox="0 0 12 12" width="12" height="12">']
    for r, row in enumerate(grid):
        c = 0
        while c < 12:
            color = row[c]
            c2 = c + 1
            while c2 < 12 and row[c2] == color:
                c2 += 1
            if color:
                parts.append(f'<rect x="{c}" y="{r}" width="{c2 - c}" height="1" fill="{color}"/>')
            c = c2
    parts.append("</symbol>")
    return "".join(parts)


def _head_symbols(facing: int, with_food: bool) -> str:
    sys.path.insert(0, "/workspace/hm25/src")
    import art  # official 12×12 gold dog

    names = ("head-u", "head-r", "head-d", "head-l")
    out = [_rle_tile_symbol(names[facing], art.head_tile(facing, 0))]
    if with_food:
        out.append(_rle_tile_symbol("food", art.food_tile()))
    return "".join(out)


def _path_cells(cells: list[tuple[int, int]], ox: float, oy: float, s: float, inset: float = 0.15) -> str:
    """Compound path of axis-aligned squares. Integer coords when possible."""
    d = []
    # snap inset to 1px when cell size is 12
    m = 1 if s >= 8 else 0
    side = s - 2 * m
    for x, y in cells:
        X = int(ox + x * s + m)
        Y = int(oy + y * s + m)
        d.append(f"M{X} {Y}h{int(side)}v{int(side)}h{-int(side)}z")
    return "".join(d)


def _snake_path(body: list[int], ox: float, oy: float, s: float) -> str:
    pts = []
    for cell in reversed(body):  # tail → head
        x, y = xy(cell)
        pts.append((int(ox + x * s + s / 2), int(oy + y * s + s / 2)))
    if not pts:
        return ""
    d = [f"M{pts[0][0]} {pts[0][1]}"]
    for px, py in pts[1:]:
        d.append(f"L{px} {py}")
    return "".join(d)


def _trail_path(actions: list[int], died: bool, ox: float, oy: float, s: float) -> str:
    """Head trajectory, vertices only at direction changes (compact)."""
    x, y = 16, 16
    walk = actions[:-1] if died and actions else actions
    pts = [(int(ox + 16 * s + s / 2), int(oy + 16 * s + s / 2))]
    prev = None
    cx, cy = 16, 16
    for a in walk:
        dx, dy = DIRS[a]
        nx, ny = cx + dx, cy + dy
        if not (0 <= nx < 32 and 0 <= ny < 32):
            break
        if prev is not None and a != prev:
            pts.append((int(ox + cx * s + s / 2), int(oy + cy * s + s / 2)))
        prev, cx, cy = a, nx, ny
    pts.append((int(ox + cx * s + s / 2), int(oy + cy * s + s / 2)))
    # dedup consecutive
    out = [pts[0]]
    for p in pts[1:]:
        if p != out[-1]:
            out.append(p)
    d = [f"M{out[0][0]} {out[0][1]}"]
    for px, py in out[1:]:
        d.append(f"L{px} {py}")
    return "".join(d)


def render_svg(game: dict, *, miner: str = "—", work: str = "—",
               parent: str = "", block_hash: str = "", vaulted: bool = False) -> str:
    sys.path.insert(0, "/workspace/haha-chain/ref")
    from rules import new_game, initial_direction  # type: ignore

    seed = unhex(game["seed"])
    st = new_game(seed)
    heading = initial_direction(seed)
    obst = list(st.obst)
    food0 = st.food
    body = unpack_body(game["finalBodyPacked"])
    food = game["finalFood"]
    score = game["score"]
    steps = game["steps"]
    outcome = game["outcome"]
    height = int(game.get("height") or 0)
    n_act = steps + (0 if outcome == 4 else 1)
    actions = unpack_actions(game["actionsPacked"], n_act) if game.get("actionsPacked") else []
    visits = trajectory(heading, actions, died=(outcome != 4)) if actions else None

    tags = compute_local_tags(game, obst, heading, food0, actions)
    points = sum(t.weight for t in tags if t.group == "SI")
    st_i = score_tier(score)
    tt_i = trait_tier(points)
    st_name, st_color, st_shadow = SCORE_TIER[st_i]
    tt_name, tt_color = TRAIT_TIER[tt_i]
    badges = featured_badges(tags)
    face = facing_of(body)

    # layout (logical px). scale=2 in the width/height attributes.
    W, H = 600, 880
    CELL = 12
    WALL = 12
    board = 32 * CELL
    ox = (W - board) // 2
    oy = 86
    # wall origin
    wx, wy = ox - WALL, oy - WALL
    ww = board + 2 * WALL

    outcome_en = {1: "HIT WALL", 2: "HIT ROCK", 3: "HIT SELF", 4: "CLEARED"}.get(outcome, f"OUTCOME {outcome}")
    outcome_color = OK if outcome == 4 else BAD

    left = "GENESIS" if height <= 1 else f"PREV #{height - 1:05d}"
    mid = f"BLOCK #{height:05d}"
    right = f"NEXT #{height + 1:05d}"

    # defs
    defs = [
        "<defs>",
        "<style>text{font-family:ui-sans-serif,system-ui,sans-serif}text.m{font-family:ui-monospace,Menlo,Consolas,monospace}</style>",
        f'<pattern id="chk" width="2" height="2" patternUnits="userSpaceOnUse" patternTransform="scale({CELL})">',
        f'<rect width="1" height="1" fill="{CHECK_A}"/>',
        f'<rect x="1" y="1" width="1" height="1" fill="{CHECK_A}"/>',
        f'<rect x="1" y="0" width="1" height="1" fill="{CHECK_B}"/>',
        f'<rect x="0" y="1" width="1" height="1" fill="{CHECK_B}"/>',
        "</pattern>",
        _head_symbols(face, with_food=(0 <= food < 1024)),
        "</defs>",
    ]

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W * 2}" height="{H * 2}" '
        f'viewBox="0 0 {W} {H}" shape-rendering="geometricPrecision">',
        *defs,
        f'<rect width="{W}" height="{H}" fill="{BG}"/>',
        # score-tier frame
        f'<rect x="8" y="8" width="{W - 16}" height="{H - 16}" rx="10" fill="{PANEL}" '
        f'stroke="{st_color}" stroke-width="3"/>',
        f'<rect x="14" y="14" width="{W - 28}" height="{H - 28}" rx="6" fill="none" '
        f'stroke="{st_shadow}" stroke-width="1"/>',
        # header
        f'<text x="28" y="42" fill="{GOLD2}" font-size="20" font-weight="700">HAHA CHAIN</text>',
        f'<text x="188" y="42" fill="{GOLD}" font-size="13" font-weight="700">HAT · HahaAgent v6</text>',
        f'<text x="{W - 28}" y="42" fill="{CREAM}" font-size="18" font-weight="700" text-anchor="end">{xml(mid)}</text>',
        f'<text x="28" y="66" fill="{MUTED}" font-size="13" font-weight="700">{xml(left)}</text>',
        f'<text x="168" y="66" fill="{GOLD}" font-size="13" font-weight="700">──▶</text>',
        f'<text x="210" y="66" fill="{GOLD2}" font-size="13" font-weight="700">{xml(mid)}</text>',
        f'<text x="360" y="66" fill="{GOLD}" font-size="13" font-weight="700">──▶</text>',
        f'<text x="402" y="66" fill="{MUTED}" font-size="13" font-weight="700">{xml(right)}</text>',
        # brick wall as a simple frame (not 12×12 pixel bricks)
        f'<rect x="{wx}" y="{wy}" width="{ww}" height="{ww}" fill="{BRICK}" stroke="{MORTAR}" stroke-width="2"/>',
        f'<rect x="{ox}" y="{oy}" width="{board}" height="{board}" fill="url(#chk)"/>',
    ]

    # trajectory (corner-simplified polyline) under the snake
    if actions:
        td = _trail_path(actions, died=(outcome != 4), ox=ox, oy=oy, s=CELL)
        if td:
            parts.append(
                f'<path d="{td}" fill="none" stroke="{GOLD}" stroke-width="2.2" '
                f'stroke-linecap="round" stroke-linejoin="round" opacity="0.28"/>'
            )

    # obstacles
    rocks = [xy(i) for i, b in enumerate(obst) if b]
    if rocks:
        parts.append(
            f'<path d="{_path_cells(rocks, ox, oy, CELL, inset=0.12)}" fill="{STONE}" stroke="{STONE2}" stroke-width="0.6"/>'
        )

    # snake sausage
    d = _snake_path(body, ox, oy, CELL)
    if d:
        sw = CELL * 0.62
        parts.append(
            f'<path d="{d}" fill="none" stroke="{INK}" stroke-width="{sw + 2:.2f}" '
            f'stroke-linecap="round" stroke-linejoin="round"/>'
        )
        parts.append(
            f'<path d="{d}" fill="none" stroke="{FUR}" stroke-width="{sw:.2f}" '
            f'stroke-linecap="round" stroke-linejoin="round"/>'
        )
        # belly highlight
        parts.append(
            f'<path d="{d}" fill="none" stroke="{FUR_SH}" stroke-width="{sw * 0.35:.2f}" '
            f'stroke-linecap="round" stroke-linejoin="round" opacity="0.85"/>'
        )

    # food
    if 0 <= food < 1024:
        fx, fy = xy(food)
        parts.append(
            f'<use href="#food" x="{ox + fx * CELL}" y="{oy + fy * CELL}" width="{CELL}" height="{CELL}"/>'
        )

    # head sprite on top
    hx_, hy_ = xy(body[0])
    head_id = ("head-u", "head-r", "head-d", "head-l")[face]
    parts.append(
        f'<use href="#head-{ "u" if face==0 else "r" if face==1 else "d" if face==2 else "l" }" '
        f'x="{ox + hx_ * CELL}" y="{oy + hy_ * CELL}" width="{CELL}" height="{CELL}"/>'
    )

    # under-board line: coat + outcome + tiers
    by = oy + board + 22
    parts.append(f'<text x="28" y="{by}" fill="{GOLD2}" font-size="13" font-weight="700">GOLD COAT</text>')
    parts.append(
        f'<text x="{W - 28}" y="{by}" fill="{outcome_color}" font-size="15" font-weight="700" '
        f'font-family="{FONT}" text-anchor="end">{xml(outcome_en)}</text>'
    )

    # score + tier chips
    cy = by + 28
    # score chip
    parts.append(f'<rect x="28" y="{cy - 16}" width="86" height="22" rx="4" fill="{st_color}"/>')
    parts.append(
        f'<text x="71" y="{cy}" fill="{INK if st_i >= 1 else CREAM}" font-size="13" font-weight="800" '
        f'font-family="{FONT}" text-anchor="middle">SCORE {score}</text>'
    )
    parts.append(f'<rect x="122" y="{cy - 16}" width="88" height="22" rx="4" fill="{st_shadow}" stroke="{st_color}" stroke-width="1.4"/>')
    parts.append(
        f'<text x="166" y="{cy}" fill="{st_color}" font-size="12" font-weight="700" '
        f'font-family="{FONT}" text-anchor="middle">{st_name.upper()}</text>'
    )
    parts.append(f'<rect x="218" y="{cy - 16}" width="130" height="22" rx="4" fill="#141414" stroke="{tt_color}" stroke-width="1.4"/>')
    parts.append(
        f'<text x="283" y="{cy}" fill="{tt_color}" font-size="12" font-weight="700" '
        f'font-family="{FONT}" text-anchor="middle">{tt_name.upper()} · {points}pt</text>'
    )
    if vaulted:
        parts.append(f'<rect x="356" y="{cy - 16}" width="70" height="22" rx="4" fill="#1a1220" stroke="#b48cff" stroke-width="1.2"/>')
        parts.append(f'<text x="391" y="{cy}" fill="#b48cff" font-size="11" font-weight="700" text-anchor="middle">VAULTED</text>')

    # badges
    bx, by2 = 28, cy + 28
    for i, t in enumerate(badges):
        label = t.name
        tw = 7.2 * len(label) + 16
        if bx + tw > W - 28:
            bx = 28
            by2 += 22
        fill = "#1a1714"
        stroke = tt_color if t.group == "SI" else GOLD
        parts.append(f'<rect x="{bx}" y="{by2 - 13}" width="{tw:.1f}" height="18" rx="9" fill="{fill}" stroke="{stroke}" stroke-width="1"/>')
        parts.append(
            f'<text x="{bx + tw / 2:.1f}" y="{by2}" fill="{CREAM}" font-size="10" font-weight="700" '
            f'font-family="{MONO}" text-anchor="middle">{xml(label)}</text>'
        )
        bx += tw + 6
    ntags = len(tags)
    if ntags:
        more = f"{ntags} tags"
        parts.append(
            f'<text x="{W - 28}" y="{by2}" fill="{FAINT}" font-size="11" font-weight="600" '
            f'font-family="{FONT}" text-anchor="end">{xml(more)}</text>'
        )

    # footer rows
    rows = [
        ("HEIGHT", f"{height:05d}" if height else "—"),
        ("SEED", abbr(hx(game.get("seed") or ""))),
        ("PREV HASH", abbr(parent) if parent else ("0x" + "00" * 4 + "…" + "00" * 3 if height <= 1 else "—")),
        ("BLOCK HASH", abbr(block_hash) if block_hash else "—"),
        ("GAME HASH", abbr(hx(game.get("gameHash") or game.get("game_hash") or ""))),
        ("STATE ROOT", abbr(hx(game.get("stateRoot") or game.get("state_root") or ""))),
        ("MODEL HASH", abbr(MODEL_HASH)),
        ("MINER", miner),
        ("WORK", work),
        ("STEPS", f"{steps}  ·  {fmt_clock(steps)}  ·  4/s"),
        ("LENGTH", str(game.get("length") or (3 + score))),
        ("RESULT", outcome_en),
    ]
    y = max(by2 + 28, oy + board + 120)
    for key, val in rows:
        parts.append(f'<text x="28" y="{y}" fill="{GOLD}" font-size="11" font-weight="700">{xml(key)}</text>')
        parts.append(
            f'<text x="160" y="{y}" fill="{CREAM}" font-size="13" font-weight="600" class="m">{xml(str(val))}</text>'
        )
        y += 18

    parts.append("</svg>")
    svg = "".join(parts)
    # stash metadata on the object via a comment for the runner
    meta = {
        "score": score,
        "scoreTier": st_name,
        "traitPoints": points,
        "traitTier": tt_name,
        "tags": [t.name for t in tags],
        "badges": [t.name for t in badges],
        "bytes": len(svg.encode()),
    }
    svg = svg.replace("<svg ", f"<!-- hat-v0 {json.dumps(meta, separators=(',', ':'))} -->\n<svg ", 1)
    render_svg.last_meta = meta  # type: ignore[attr-defined]
    return svg


def pick_games() -> list[tuple[str, dict]]:
    """A few real fixtures spanning Score Tiers."""
    out: list[tuple[str, dict]] = []
    h81 = json.loads(Path("/workspace/haha-chain/prover/fixtures/h81.decoded.json").read_text())
    if not h81.get("actionsPacked"):
        pv_path = Path("/workspace/haha-chain/prover/fixtures/h81.publicValues.hex")
        if pv_path.exists():
            try:
                from eth_abi import decode
                raw = pv_path.read_text().strip()
                b = unhex(raw)
                typ = ["(uint32,uint256,address,uint64,bytes32,bytes32,uint32,uint16,uint16,uint32,uint8,uint8,uint16,bytes,bytes,bytes32,bytes32,bytes32,(uint32,uint16,uint32,uint32,uint16))"]
                pv = decode(typ, b)[0]
                h81["actionsPacked"] = "0x" + pv[14].hex()
            except Exception as e:
                print("h81 actions decode failed:", e)
    out.append(("h81-score45-silver", h81))

    chain = json.loads(Path("/workspace/haha-chain/prover/fixtures/game-vectors/chain-1-32.json").read_text())
    want = {
        "chain-1-score66-gold": 0,      # genesis, gold
        "chain-4-score19-bronze": 3,    # bronze
        "chain-31-score80-platinum": 30,
        "chain-7-score2-bronze": 6,
    }
    for name, idx in want.items():
        out.append((name, chain["games"][idx]))

    # diamond from testv2
    t = json.loads(Path("/workspace/haha-chain/prover/fixtures/game-vectors/testv2-000-499.json").read_text())
    dia = next(g for g in t["games"] if g["score"] >= 90)
    out.append((f"testv2-{dia['score']}-diamond", dia))
    # a palindrome / interesting silver
    par = next((g for g in t["games"] if g["score"] == 44), None)
    if par:
        out.append(("testv2-score44-par", par))
    return out


def main() -> None:
    outdir = Path("/workspace/hm25/out")
    outdir.mkdir(parents=True, exist_ok=True)
    summary = []
    for name, game in pick_games():
        # h81 may lack actionsPacked
        if name.startswith("h81") and not game.get("actionsPacked"):
            # packed length is in the decoded file as actionsPackedLen only
            print("NOTE", name, "no actionsPacked; heatmap skipped")
        svg = render_svg(game)
        dest = outdir / f"{name}.svg"
        dest.write_text(svg, encoding="utf-8")
        meta = render_svg.last_meta  # type: ignore[attr-defined]
        summary.append({"file": str(dest), **meta})
        print(f"wrote {dest}  {meta['bytes']} B  {meta['scoreTier']}/{meta['traitTier']}  badges={meta['badges']}")
    (outdir / "manifest.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("manifest", outdir / "manifest.json")


if __name__ == "__main__":
    main()
