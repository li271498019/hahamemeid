"""Pixel tiles and SVG cards for HahaChain.

The card header reads HAHA CHAIN. The on-chain model is HahaAgentModel.
The protagonist is the gold pixel dog.

Tiles are 12×12. Body segments are a sausage that meets its neighbors
without a seam. The coat is gold only. Shade is rgb*3//4. The card is
ink and gold, matching web/site/css/site.css.
"""
from __future__ import annotations

# Palette is gold only. L locked the coat; fur index is not a trait.
GOLD_FUR = "#f4b928"
GOLD_MARK = "#fff0b3"

TILE = 12
INK = "#17131c"
WHITE = "#fbf7ee"
PINK = "#f08da0"
GOLD = "#f5c542"
GOLD2 = "#ffd56a"
MEAT = "#c43b3a"
CREAM = "#f6f1e7"
STONE = "#2c2833"
STONE2 = "#3d3848"
BRICK = "#24180f"
BRICK2 = "#3a2a18"
MORTAR = "#8a6a28"
CHECK_A = "#100e0c"
CHECK_B = "#1c1814"
OK = "#9ddeaf"
BAD = "#ffb4a8"
MUTED = "#c4b5a0"

FONT = "WenQuanYi Micro Hei, Droid Sans Fallback, DejaVu Sans, sans-serif"
MONO = "DejaVu Sans Mono, ui-monospace, monospace"


def shade(h: str) -> str:
    r = int(h[1:3], 16) * 3 // 4
    g = int(h[3:5], 16) * 3 // 4
    b = int(h[5:7], 16) * 3 // 4
    return f"#{r:02x}{g:02x}{b:02x}"


def _blank():
    return [[None] * TILE for _ in range(TILE)]


def _parse(rows: list[str], table: dict):
    grid = _blank()
    for r, line in enumerate(rows):
        if len(line) != TILE:
            raise ValueError(f"row {r} len {len(line)}")
        for c, ch in enumerate(line):
            grid[r][c] = table.get(ch)
    return grid


def _neck(grid, facing: int, table: dict) -> None:
    """Overwrite a 3px sausage stub on the neck side so segments connect."""
    neck = (facing + 2) % 4
    cross = {3: "#", 4: "F", 5: "F", 6: "F", 7: "S", 8: "#"}
    for dist in range(3):
        for t, ch in cross.items():
            if neck == 3:
                grid[t][dist] = table[ch]
            elif neck == 1:
                grid[t][11 - dist] = table[ch]
            elif neck == 0:
                grid[dist][t] = table[ch]
            else:
                grid[11 - dist][t] = table[ch]


def _mirror(grid):
    return [row[::-1] for row in grid]


# Profile facing right. Columns 0–2 are replaced by the neck stub.
_RIGHT = [
    "............",
    ".....###....",
    "....##FF##..",
    "...#FFFFFF#.",
    "...#FWPPF##.",
    "...#FFFMNN#.",
    "...#FFFMM#..",
    "....#FF##...",
    ".....##.....",
    "............",
    "............",
    "............",
]
# Facing up: ears and eyes in the top, neck overwrites the bottom 3 rows.
_UP = [
    "..#......#..",
    ".#F#....#F#.",
    ".#F######F#.",
    "..#FFFFFF#..",
    "..#FPFFPF#..",
    "..##FFFF##..",
    "...#FMMF#...",
    "....#NN#....",
    "............",
    "............",
    "............",
    "............",
]
# Facing down: snout toward the bottom, neck overwrites the top 3 rows.
_DOWN = [
    "............",
    "............",
    "............",
    "..########..",
    ".#FFFFFFFF#.",
    ".#FFPFFPFF#.",
    ".#FFFFFFFF#.",
    ".###FFFF###.",
    "...#FMMF#...",
    "....#NN#....",
    "............",
    "............",
]


def _table(_fur: int = 0) -> dict:
    return {
        ".": None,
        "#": INK,
        "F": GOLD_FUR,
        "S": shade(GOLD_FUR),
        "M": GOLD_MARK,
        "W": WHITE,
        "P": INK,
        "N": PINK,
        "T": MEAT,
    }


def head_tile(facing: int, fur: int):
    table = _table(fur)
    if facing == 1:
        grid = _parse(_RIGHT, table)
    elif facing == 3:
        grid = _mirror(_parse(_RIGHT, table))
    elif facing == 0:
        grid = _parse(_UP, table)
    else:
        grid = _parse(_DOWN, table)
    _neck(grid, facing, table)
    return grid


def _mask(exits: set[int]):
    mask = [[False] * TILE for _ in range(TILE)]
    lo, hi = 3, 8
    for r in range(lo, hi + 1):
        for c in range(lo, hi + 1):
            mask[r][c] = True
    if 3 in exits:
        for r in range(lo, hi + 1):
            for c in range(0, lo):
                mask[r][c] = True
    if 1 in exits:
        for r in range(lo, hi + 1):
            for c in range(hi + 1, TILE):
                mask[r][c] = True
    if 0 in exits:
        for c in range(lo, hi + 1):
            for r in range(0, lo):
                mask[r][c] = True
    if 2 in exits:
        for c in range(lo, hi + 1):
            for r in range(hi + 1, TILE):
                mask[r][c] = True
    return mask


def _border(r, c, mask, exits) -> bool:
    for dr, dc, d in ((-1, 0, 0), (0, 1, 1), (1, 0, 2), (0, -1, 3)):
        rr, cc = r + dr, c + dc
        if 0 <= rr < TILE and 0 <= cc < TILE:
            if not mask[rr][cc]:
                return True
        elif d not in exits:
            return True
    return False


def _paint(mask, exits, fur: int = 0, tip=None):
    base, mark = GOLD_FUR, GOLD_MARK
    sh = shade(base)
    grid = _blank()
    horiz = (1 in exits) or (3 in exits)
    vert = (0 in exits) or (2 in exits)
    for r in range(TILE):
        for c in range(TILE):
            if not mask[r][c]:
                continue
            if _border(r, c, mask, exits):
                grid[r][c] = INK
            elif horiz and not vert and r == 7:
                grid[r][c] = sh
            elif vert and not horiz and c == 7:
                grid[r][c] = sh
            elif horiz and vert and r >= 6 and c >= 6:
                grid[r][c] = sh
            else:
                grid[r][c] = base
    if tip is not None:
        tr, tc = tip
        if grid[tr][tc] is not None:
            grid[tr][tc] = mark
    return grid


def body_tile(exits: set[int], fur: int):
    return _paint(_mask(exits), exits, fur)


def tail_tile(pointing: int, fur: int):
    toward = (pointing + 2) % 4
    exits = {toward}
    mask = _mask(exits)
    # Taper the free end.
    if pointing == 1:
        kill = [(r, c) for r in range(TILE) for c in range(9, 12) if r <= 3 or r >= 8]
        tip = (5, 10)
    elif pointing == 3:
        kill = [(r, c) for r in range(TILE) for c in range(0, 3) if r <= 3 or r >= 8]
        tip = (5, 1)
    elif pointing == 0:
        kill = [(r, c) for c in range(TILE) for r in range(0, 3) if c <= 3 or c >= 8]
        tip = (1, 5)
    else:
        kill = [(r, c) for c in range(TILE) for r in range(9, 12) if c <= 3 or c >= 8]
        tip = (10, 5)
    for r, c in kill:
        mask[r][c] = False
    # Soften the last column/row of the tip.
    if pointing == 1:
        mask[4][11] = False
        mask[7][11] = False
    elif pointing == 3:
        mask[4][0] = False
        mask[7][0] = False
    elif pointing == 0:
        mask[0][4] = False
        mask[0][7] = False
    else:
        mask[11][4] = False
        mask[11][7] = False
    return _paint(mask, exits, fur, tip=tip)


_FOOD = [
    "............",
    ".###....###.",
    "#GWW#..#WWG#",
    "#GWW####WWG#",
    ".#WWMMMMWW#.",
    "..#WMMMMW#..",
    "..#WMMMMW#..",
    ".#WWMMMMWW#.",
    "#GWW####WWG#",
    "#GWW#..#WWG#",
    ".###....###.",
    "............",
]
_ROCK = [
    "............",
    "....####....",
    "..##DDDD##..",
    ".#DDGDDDDD#.",
    "#DDDDDDGDDD#",
    "#DDGGDDDDDD#",
    "#DDDDDDDDDD#",
    ".#DDDDDDDD#.",
    "..#DDDDDD#..",
    "...######...",
    "............",
    "............",
]
_BRICK = [
    "MMMMMMMMMMMM",
    "MBBBMMBBBBBM",
    "MBBBMMBBBBBM",
    "MBBBMMBBBBBM",
    "MMMMMMMMMMMM",
    "MBBBBMMBBBMM",
    "MBBBBMMBBBMM",
    "MBBBBMMBBBMM",
    "MMMMMMMMMMMM",
    "MBBBMMBBBBBM",
    "MBBBMMBBBBBM",
    "MMMMMMMMMMMM",
]


def food_tile():
    return _parse(_FOOD, {".": None, "#": INK, "G": GOLD, "W": WHITE, "M": PINK})


def rock_tile():
    return _parse(_ROCK, {".": None, "#": INK, "D": STONE, "G": GOLD})


def brick_tile():
    return _parse(_BRICK, {"M": MORTAR, "B": BRICK, ".": BRICK2})


def _step_dir(a: int, b: int) -> int:
    dx = (b & 31) - (a & 31)
    dy = (b >> 5) - (a >> 5)
    return {(0, -1): 0, (1, 0): 1, (0, 1): 2, (-1, 0): 3}[(dx, dy)]


class Canvas:
    def __init__(self, w: int, h: int, fill: str = "#000000"):
        self.w = w
        self.h = h
        self.px = [fill] * (w * h)
        self.texts: list[dict] = []

    def set(self, x: int, y: int, color: str | None) -> None:
        if color and 0 <= x < self.w and 0 <= y < self.h:
            self.px[y * self.w + x] = color

    def blit(self, tile, x: int, y: int) -> None:
        for r in range(TILE):
            row = tile[r]
            for c in range(TILE):
                self.set(x + c, y + r, row[c])

    def rect(self, x, y, w, h, color) -> None:
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.set(xx, yy, color)

    def text(self, x, y, s, size, fill, weight=700, anchor="start", font=FONT) -> None:
        self.texts.append(dict(x=x, y=y, s=s, size=size, fill=fill, weight=weight, anchor=anchor, font=font))

    def svg(self, scale: int = 3) -> str:
        parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w * scale}" height="{self.h * scale}" '
            f'viewBox="0 0 {self.w} {self.h}" shape-rendering="crispEdges">'
        ]
        for y in range(self.h):
            x = 0
            row = y * self.w
            while x < self.w:
                color = self.px[row + x]
                x2 = x + 1
                while x2 < self.w and self.px[row + x2] == color:
                    x2 += 1
                parts.append(f'<rect x="{x}" y="{y}" width="{x2 - x}" height="1" fill="{color}"/>')
                x = x2
        for t in self.texts:
            s = (t["s"].replace("&", "&amp;").replace("<", "&lt;"))
            parts.append(
                f'<text x="{t["x"]}" y="{t["y"]}" fill="{t["fill"]}" font-size="{t["size"]}" '
                f'font-weight="{t["weight"]}" font-family="{t["font"]}" text-anchor="{t["anchor"]}">{s}</text>'
            )
        parts.append("</svg>")
        return "".join(parts)


def _checker(x, y) -> str:
    return CHECK_A if ((x + y) & 1) == 0 else CHECK_B


def draw_board(cv: Canvas, ox: int, oy: int, snake: list[int], food: int, obst: bytes, fur: int) -> None:
    # Wall frame, one tile thick, around the 32×32.
    for gy in range(34):
        for gx in range(34):
            cv.blit(brick_tile(), ox + gx * TILE, oy + gy * TILE)
    index = {cell: i for i, cell in enumerate(snake)}
    n = len(snake)
    for y in range(32):
        for x in range(32):
            cell = (y << 5) | x
            px = ox + (x + 1) * TILE
            py = oy + (y + 1) * TILE
            cv.rect(px, py, TILE, TILE, _checker(x, y))
            if cell in index:
                k = index[cell]
                if k == 0:
                    tile = head_tile(facing_of_snake(snake), fur)
                elif k == n - 1:
                    pointing = (_step_dir(snake[k - 1], cell) )
                    tile = tail_tile(pointing, fur)
                else:
                    exits = {_step_dir(cell, snake[k - 1]), _step_dir(cell, snake[k + 1])}
                    tile = body_tile(exits, fur)
                cv.blit(tile, px, py)
            elif obst[cell]:
                cv.blit(rock_tile(), px, py)
            elif cell == food:
                cv.blit(food_tile(), px, py)


def facing_of_snake(snake: list[int]) -> int:
    return _step_dir(snake[1], snake[0])


def abbr(hex_no_0x: str) -> str:
    h = hex_no_0x[2:] if hex_no_0x.startswith("0x") else hex_no_0x
    return "0x" + h[:8] + "…" + h[-6:]


def fmt_clock(game_time: int) -> str:
    m, s = divmod(int(game_time), 60)
    return f"{m}:{s:02d}"


def _link_label(height: int) -> tuple[str, str, str]:
    # Genesis is block 1, not 0. Its parent hash is 32 zero bytes.
    if height <= 1:
        left = "GENESIS"
    else:
        left = f"PREV #{height - 1:05d}"
    return left, f"BLOCK #{height:05d}", f"NEXT #{height + 1:05d}"


def card_svg(blk: dict) -> str:
    """Blockchain-block NFT card. `blk` is a chain.build_block dict plus names."""
    r = blk["result"]
    W, H = 600, 860
    cv = Canvas(W, H, "#000000")
    cv.rect(8, 8, W - 16, H - 16, "#0c0c0c")
    cv.rect(14, 14, W - 28, 2, GOLD)
    cv.rect(14, H - 16, W - 28, 2, GOLD)
    cv.rect(14, 14, 2, H - 28, GOLD)
    cv.rect(W - 16, 14, 2, H - 28, GOLD)
    cv.text(28, 42, "HAHA CHAIN", 20, GOLD2, 700)
    cv.text(188, 42, "HahaAgentModel", 13, GOLD, 700)
    cv.text(W - 28, 42, f"BLOCK #{blk['height']:05d}", 18, CREAM, 700, anchor="end")
    left, mid, right = _link_label(blk["height"])
    cv.text(28, 66, left, 13, MUTED, 700)
    cv.text(168, 66, "──▶", 13, GOLD, 700)
    cv.text(210, 66, mid, 13, GOLD2, 700)
    cv.text(360, 66, "──▶", 13, GOLD, 700)
    cv.text(402, 66, right, 13, MUTED, 700)

    board = 34 * TILE
    ox = (W - board) // 2
    oy = 80
    draw_board(cv, ox, oy, r.snake, r.food, r.obst, 0)
    if r.outcome == 4:
        badge, bf = "通关胜利", OK
    else:
        zh = {1: "碰墙", 2: "碰障碍", 3: "碰自身"}.get(r.outcome, str(r.outcome))
        badge, bf = "阵亡 · " + zh, BAD
    cv.text(W - 28, oy + board + 22, badge, 15, bf, 700, anchor="end")
    cv.text(28, oy + board + 22, "GOLD", 14, GOLD2, 700)

    rows = [
        ("HEIGHT", f"{blk['height']:05d}", False),
        ("PREV HASH", abbr(blk["parent"].hex()), True),
        ("BLOCK HASH", abbr(blk["block_hash"].hex()), True),
        ("STATE ROOT", abbr(blk["state_root"].hex()), True),
        ("MODEL HASH", abbr(blk["model_hash"].hex()), True),
        ("BSC ANCHOR", f"{blk['start_l1']:,} → {blk['end_l1']:,}", False),
        ("SCORE", str(r.score), False),
        ("LENGTH", str(r.length), False),
        ("STEPS", f"{r.steps} @ 4/s", False),
        ("TIME", fmt_clock(r.game_time), False),
        ("RESULT", badge, False),
    ]
    y = oy + board + 52
    for key, val, mono in rows:
        cv.text(28, y, key, 12, GOLD, 700)
        cv.text(160, y, val, 15, CREAM, 700, font=MONO if mono else FONT)
        y += 22
    return cv.svg(scale=2)


def _blit_big(cv: Canvas, tile, x, y, scale=3) -> None:
    for r in range(TILE):
        for c in range(TILE):
            col = tile[r][c]
            if col is None:
                col = CHECK_A if ((r + c) & 1) == 0 else CHECK_B
            cv.rect(x + c * scale, y + r * scale, scale, scale, col)


def sheet_svg() -> str:
    labels = ["hd U", "hd R", "hd D", "hd L", "bd H", "bd V",
              "c NE", "c SE", "c SW",
              "c NW", "tl U", "tl R", "tl D", "tl L", "food", "rock", "wall"]
    tiles = [
        head_tile(0, 0), head_tile(1, 0), head_tile(2, 0), head_tile(3, 0),
        body_tile({1, 3}, 0), body_tile({0, 2}, 0),
        body_tile({0, 1}, 0), body_tile({1, 2}, 0), body_tile({2, 3}, 0), body_tile({3, 0}, 0),
        tail_tile(0, 0), tail_tile(1, 0), tail_tile(2, 0), tail_tile(3, 0),
        food_tile(), rock_tile(), brick_tile(),
    ]
    scale = 3
    cell = TILE * scale
    margin = 36
    cols = 9
    rows = 2
    col_pitch = cell + 56
    row_pitch = cell + 48
    width = margin * 2 + cols * col_pitch - 56
    height = 86 + rows * row_pitch + 36
    cv = Canvas(width, height, "#000000")
    cv.rect(10, 10, width - 20, height - 20, "#0c0c0c")
    cv.text(margin, 40, "HAHA CHAIN", 22, GOLD2, 700)
    cv.text(margin + 168, 40, "HahaAgentModel", 14, GOLD, 700)
    for i, (tile, label) in enumerate(zip(tiles, labels)):
        col, row = i % cols, i // cols
        x = margin + col * col_pitch
        y = 70 + row * row_pitch
        _blit_big(cv, tile, x, y, scale)
        cv.text(x + cell // 2, y + cell + 18, label, 11, MUTED, 600, anchor="middle")
    cv.text(margin, height - 16, "毛色锁定 gold（#f4b928 / #fff0b3，阴影 rgb×3/4）。", 13, MUTED, 600)
    return cv.svg(scale=2)


def connected_demo_ok() -> bool:
    """A straight horizontal snake's adjacent body edges both reach the tile border."""
    exits = {1, 3}
    tile = body_tile(exits, 0)
    # Left edge of the band is painted (not empty), right edge too.
    assert any(tile[r][0] is not None for r in range(TILE))
    assert any(tile[r][11] is not None for r in range(TILE))
    return True
