/**
 * 32×32 board renderer. Tiles match hahachain/art.py:
 * gold coat #f4b928 / #fff0b3, bone, rocks, golden brick wall.
 * Null tile pixels leave the checker (or whatever was already drawn).
 */

const TILE = 12;
const GOLD_FUR = "#f4b928";
const GOLD_MARK = "#fff0b3";
const INK = "#17131c";
const WHITE = "#fbf7ee";
const PINK = "#f08da0";
const GOLD = "#f5c542";
const CHECK_A = "#100e0c";
const CHECK_B = "#1c1814";
const STONE = "#2c2833";
const BRICK = "#24180f";
const BRICK2 = "#3a2a18";
const MORTAR = "#8a6a28";

function shade(hex) {
  const r = Math.floor(parseInt(hex.slice(1, 3), 16) * 3 / 4);
  const g = Math.floor(parseInt(hex.slice(3, 5), 16) * 3 / 4);
  const b = Math.floor(parseInt(hex.slice(5, 7), 16) * 3 / 4);
  return "#" + [r, g, b].map((v) => v.toString(16).padStart(2, "0")).join("");
}

const FUR_SHADE = shade(GOLD_FUR);

function blank() {
  return Array.from({ length: TILE }, () => Array(TILE).fill(null));
}

function parse(rows, table) {
  const grid = blank();
  for (let r = 0; r < rows.length; r++) {
    const line = rows[r];
    for (let c = 0; c < TILE; c++) grid[r][c] = table[line[c]] ?? null;
  }
  return grid;
}

function neck(grid, facing, table) {
  const side = (facing + 2) % 4;
  const cross = { 3: "#", 4: "F", 5: "F", 6: "F", 7: "S", 8: "#" };
  for (let dist = 0; dist < 3; dist++) {
    for (const t of [3, 4, 5, 6, 7, 8]) {
      const ch = table[cross[t]];
      if (side === 3) grid[t][dist] = ch;
      else if (side === 1) grid[t][11 - dist] = ch;
      else if (side === 0) grid[dist][t] = ch;
      else grid[11 - dist][t] = ch;
    }
  }
}

function mirror(grid) {
  return grid.map((row) => row.slice().reverse());
}

const RIGHT = [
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
];
const UP = [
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
];
const DOWN = [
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
];

function table() {
  return {
    ".": null,
    "#": INK,
    F: GOLD_FUR,
    S: FUR_SHADE,
    M: GOLD_MARK,
    W: WHITE,
    P: INK,
    N: PINK,
    T: "#c43b3a",
  };
}

function headTile(facing) {
  const tab = table();
  let grid;
  if (facing === 1) grid = parse(RIGHT, tab);
  else if (facing === 3) grid = mirror(parse(RIGHT, tab));
  else if (facing === 0) grid = parse(UP, tab);
  else grid = parse(DOWN, tab);
  neck(grid, facing, tab);
  return grid;
}

function maskOf(exits) {
  const mask = Array.from({ length: TILE }, () => Array(TILE).fill(false));
  const lo = 3;
  const hi = 8;
  for (let r = lo; r <= hi; r++) {
    for (let c = lo; c <= hi; c++) mask[r][c] = true;
  }
  if (exits.has(3)) for (let r = lo; r <= hi; r++) for (let c = 0; c < lo; c++) mask[r][c] = true;
  if (exits.has(1)) for (let r = lo; r <= hi; r++) for (let c = hi + 1; c < TILE; c++) mask[r][c] = true;
  if (exits.has(0)) for (let c = lo; c <= hi; c++) for (let r = 0; r < lo; r++) mask[r][c] = true;
  if (exits.has(2)) for (let c = lo; c <= hi; c++) for (let r = hi + 1; r < TILE; r++) mask[r][c] = true;
  return mask;
}

function isBorder(r, c, mask, exits) {
  const neigh = [[-1, 0, 0], [0, 1, 1], [1, 0, 2], [0, -1, 3]];
  for (const [dr, dc, d] of neigh) {
    const rr = r + dr;
    const cc = c + dc;
    if (rr >= 0 && rr < TILE && cc >= 0 && cc < TILE) {
      if (!mask[rr][cc]) return true;
    } else if (!exits.has(d)) return true;
  }
  return false;
}

function paintTile(mask, exits, tip) {
  const grid = blank();
  const horiz = exits.has(1) || exits.has(3);
  const vert = exits.has(0) || exits.has(2);
  for (let r = 0; r < TILE; r++) {
    for (let c = 0; c < TILE; c++) {
      if (!mask[r][c]) continue;
      if (isBorder(r, c, mask, exits)) grid[r][c] = INK;
      else if (horiz && !vert && r === 7) grid[r][c] = FUR_SHADE;
      else if (vert && !horiz && c === 7) grid[r][c] = FUR_SHADE;
      else if (horiz && vert && r >= 6 && c >= 6) grid[r][c] = FUR_SHADE;
      else grid[r][c] = GOLD_FUR;
    }
  }
  if (tip && grid[tip[0]][tip[1]] != null) grid[tip[0]][tip[1]] = GOLD_MARK;
  return grid;
}

function bodyTile(exits) {
  return paintTile(maskOf(exits), exits, null);
}

function tailTile(pointing) {
  const toward = (pointing + 2) % 4;
  const exits = new Set([toward]);
  const mask = maskOf(exits);
  let kill;
  let tip;
  if (pointing === 1) {
    kill = [];
    for (let r = 0; r < TILE; r++) for (let c = 9; c < 12; c++) if (r <= 3 || r >= 8) kill.push([r, c]);
    tip = [5, 10];
  } else if (pointing === 3) {
    kill = [];
    for (let r = 0; r < TILE; r++) for (let c = 0; c < 3; c++) if (r <= 3 || r >= 8) kill.push([r, c]);
    tip = [5, 1];
  } else if (pointing === 0) {
    kill = [];
    for (let c = 0; c < TILE; c++) for (let r = 0; r < 3; r++) if (c <= 3 || c >= 8) kill.push([r, c]);
    tip = [1, 5];
  } else {
    kill = [];
    for (let c = 0; c < TILE; c++) for (let r = 9; r < 12; r++) if (c <= 3 || c >= 8) kill.push([r, c]);
    tip = [10, 5];
  }
  for (const [r, c] of kill) mask[r][c] = false;
  if (pointing === 1) { mask[4][11] = false; mask[7][11] = false; }
  else if (pointing === 3) { mask[4][0] = false; mask[7][0] = false; }
  else if (pointing === 0) { mask[0][4] = false; mask[0][7] = false; }
  else { mask[11][4] = false; mask[11][7] = false; }
  return paintTile(mask, exits, tip);
}

const FOOD = parse([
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
], { ".": null, "#": INK, G: GOLD, W: WHITE, M: PINK });

const ROCK = parse([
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
], { ".": null, "#": INK, D: STONE, G: GOLD });

const BRICK_TILE = parse([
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
], { M: MORTAR, B: BRICK, ".": BRICK2 });

const HEADS = [0, 1, 2, 3].map(headTile);
const TAILS = [0, 1, 2, 3].map(tailTile);
const BODIES = new Map();
function bodyCached(exits) {
  const key = [...exits].sort().join(",");
  let tile = BODIES.get(key);
  if (!tile) {
    tile = bodyTile(exits);
    BODIES.set(key, tile);
  }
  return tile;
}

function stepDir(a, b) {
  const dx = (b & 31) - (a & 31);
  const dy = (b >> 5) - (a >> 5);
  if (dx === 0 && dy === -1) return 0;
  if (dx === 1 && dy === 0) return 1;
  if (dx === 0 && dy === 1) return 2;
  if (dx === -1 && dy === 0) return 3;
  return 0;
}

function blit(ctx, tile, ox, oy, scale) {
  for (let r = 0; r < TILE; r++) {
    const row = tile[r];
    for (let c = 0; c < TILE; c++) {
      const col = row[c];
      if (!col) continue;
      ctx.fillStyle = col;
      ctx.fillRect(ox + c * scale, oy + r * scale, scale, scale);
    }
  }
}

function drawStatic(obst, scale) {
  const px = TILE * scale;
  const c = document.createElement("canvas");
  c.width = 34 * px;
  c.height = 34 * px;
  const ctx = c.getContext("2d");
  ctx.imageSmoothingEnabled = false;
  for (let gy = 0; gy < 34; gy++) {
    for (let gx = 0; gx < 34; gx++) blit(ctx, BRICK_TILE, gx * px, gy * px, scale);
  }
  for (let y = 0; y < 32; y++) {
    for (let x = 0; x < 32; x++) {
      const cell = (y << 5) | x;
      const ox = (x + 1) * px;
      const oy = (y + 1) * px;
      ctx.fillStyle = ((x + y) & 1) === 0 ? CHECK_A : CHECK_B;
      ctx.fillRect(ox, oy, px, px);
      if (obst && obst[cell]) blit(ctx, ROCK, ox, oy, scale);
    }
  }
  return c;
}

function drawActors(ctx, view, scale) {
  const px = TILE * scale;
  const snake = view.snake;
  if (!snake || !snake.length) return;
  const n = snake.length;
  const index = new Map();
  for (let i = 0; i < n; i++) index.set(snake[i], i);
  const facing = n >= 2 ? stepDir(snake[1], snake[0]) : 1;
  for (let y = 0; y < 32; y++) {
    for (let x = 0; x < 32; x++) {
      const cell = (y << 5) | x;
      if (!index.has(cell) && cell !== view.food) continue;
      const ox = (x + 1) * px;
      const oy = (y + 1) * px;
      if (index.has(cell)) {
        const k = index.get(cell);
        let tile;
        if (k === 0) tile = HEADS[facing];
        else if (k === n - 1) tile = TAILS[stepDir(snake[k - 1], cell)];
        else tile = bodyCached(new Set([stepDir(cell, snake[k - 1]), stepDir(cell, snake[k + 1])]));
        blit(ctx, tile, ox, oy, scale);
      } else if (cell === view.food) {
        blit(ctx, FOOD, ox, oy, scale);
      }
    }
  }
}

/** Attach a painter to a canvas. `scale` is pixels per tile-pixel (2 = crisp). */
export function mountBoard(canvas, scale = 2) {
  const px = TILE * scale;
  canvas.width = 34 * px;
  canvas.height = 34 * px;
  const ctx = canvas.getContext("2d", { alpha: false });
  ctx.imageSmoothingEnabled = false;
  let obstRef = null;
  let staticCanvas = null;
  function paint(view) {
    if (!view || !view.obst) return;
    if (view.obst !== obstRef) {
      staticCanvas = drawStatic(view.obst, scale);
      obstRef = view.obst;
    }
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(staticCanvas, 0, 0);
    drawActors(ctx, view, scale);
  }
  return { paint };
}

export function paintMark(canvas) {
  const scale = 3;
  canvas.width = TILE * scale;
  canvas.height = TILE * scale;
  const ctx = canvas.getContext("2d");
  ctx.imageSmoothingEnabled = false;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  blit(ctx, HEADS[1], 0, 0, scale);
}
