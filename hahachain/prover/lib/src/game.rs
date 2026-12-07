//! Port of `HahaAgent/rules.py` (v6), canonical step-by-step semantics (spec §3.1):
//! `play` has NO loop detection / fast-forward. Byte-for-byte same seed derivation,
//! 153-dim encoding, flood fills, food stream and final-state hash.

use crate::keccak256_parts;
use crate::model::{argmax, Model, IN_DIM};

pub const MAP: i32 = 32;
pub const CENTER: i32 = 16;
pub const SPAWN_LO: i32 = 15;
pub const SPAWN_HI: i32 = 17;
pub const MAX_STEPS: u32 = 12600;
pub const FOOD_DIV: i32 = 31;

pub const IN_WALL: i32 = -112;
pub const IN_HEAD: i32 = -127;
pub const IN_NEAR_TAIL: i32 = -48;
pub const IN_EMPTY: i32 = 0;
pub const IN_TAIL: i32 = 0;
pub const IN_FOOD: i32 = 127;

pub const G_EMPTY: u8 = 0;
pub const G_OBSTACLE: u8 = 1;
pub const G_FOOD: u8 = 2;
pub const G_BODY: u8 = 3;

pub const CELL_OBSTACLE: u8 = 2;
pub const CELL_FOOD: u8 = 3;
pub const CELL_BODY: u8 = 4;
pub const CELL_HEAD: u8 = 5;

pub const DEATH_WALL: u8 = 1;
pub const DEATH_OBSTACLE: u8 = 2;
pub const DEATH_BODY: u8 = 3;
pub const CLEARED: u8 = 4;

/// 0 up, 1 right, 2 down, 3 left; y grows downward.
pub const DIRS: [(i32, i32); 4] = [(0, -1), (1, 0), (0, 1), (-1, 0)];

#[inline(always)]
pub fn idx_of(x: i32, y: i32) -> usize {
    ((y << 5) | x) as usize
}

/// keccak256(seed ‖ tag ‖ uint256(i)?) — abi.encodePacked.
pub fn tagged(seed: &[u8; 32], tag: &[u8], i: Option<u64>) -> [u8; 32] {
    match i {
        None => keccak256_parts(&[seed, tag]),
        Some(i) => {
            let mut b = [0u8; 32];
            b[24..].copy_from_slice(&i.to_be_bytes());
            keccak256_parts(&[seed, tag, &b])
        }
    }
}

/// big-endian uint256 digest mod small m.
fn u256_mod(d: &[u8; 32], m: u64) -> u64 {
    let mut r: u128 = 0;
    for &b in d.iter() {
        r = ((r << 8) | b as u128) % m as u128;
    }
    r as u64
}

pub fn obstacle_count(seed: &[u8; 32]) -> u32 {
    50 + u256_mod(&tagged(seed, b"nobs", None), 51) as u32
}
pub fn initial_direction(seed: &[u8; 32]) -> u8 {
    u256_mod(&tagged(seed, b"dir", None), 4) as u8
}
pub fn fur_index(seed: &[u8; 32]) -> u8 {
    u256_mod(&tagged(seed, b"fur", None), 7) as u8
}

#[inline(always)]
fn body_code(index: usize, length: usize) -> i32 {
    if index == length - 1 {
        return IN_TAIL;
    }
    if length <= 3 || index <= 1 {
        return IN_HEAD;
    }
    IN_HEAD + ((index as i32 - 1) * (IN_NEAR_TAIL - IN_HEAD)) / (length as i32 - 3)
}

/// heading frame -> world offset (inverse of to_heading_frame).
#[inline(always)]
fn from_heading_frame(cx: i32, cy: i32, heading: u8) -> (i32, i32) {
    match heading & 3 {
        0 => (cx, cy),
        1 => (-cy, cx),
        2 => (-cx, -cy),
        _ => (cy, -cx),
    }
}
/// world offset -> heading frame. One turn is (ox, oy) -> (oy, -ox).
#[inline(always)]
fn to_heading_frame(ox: i32, oy: i32, heading: u8) -> (i32, i32) {
    match heading & 3 {
        0 => (ox, oy),
        1 => (oy, -ox),
        2 => (-ox, -oy),
        _ => (-oy, ox),
    }
}

#[inline(always)]
fn trunc_div(n: i32, d: i32) -> i32 {
    n / d // Rust `/` truncates toward zero, like Solidity.
}

#[derive(Clone)]
pub struct State {
    pub seed: [u8; 32],
    pub obst: [u8; 1024],
    /// index 0 = head. Stored as a ring buffer for O(1) push-front/pop-back.
    ring: Vec<u16>,
    head_pos: usize,
    len: usize,
    pub grid: [u8; 1024],
    pub food: i32,
    pub food_k: u64,
    pub score: u32,
    pub steps: u32,
    pub outcome: u8,
    pub fatal: u8,
    pub fur: u8,
    pub dry_steps: u32,
    pub last_rel: i32,
    // ---- derived acceleration structures (not hashed; maintained by new_game/apply) ----
    /// row bitmasks of obstacle|body cells: bit x of occ[y].
    occ: [u32; 32],
    /// padded 34x34 BFS stamps: BLOCKED (= u32::MAX) for border/obstacle/body cells,
    /// otherwise the generation of the last BFS that reached the cell.
    vis: [u32; PADN],
    gen: u32,
    /// push id of the segment currently on each cell (valid iff grid == G_BODY).
    pid: [u32; 1024],
    pushes: u32,
}

const RING: usize = 1024;
const PW: usize = 34;
const PADN: usize = PW * PW;
const BLOCKED: u32 = u32::MAX;
#[inline(always)]
fn pidx(cell: usize) -> usize {
    ((cell >> 5) + 1) * PW + (cell & 31) + 1
}
#[inline(always)]
fn set_occ(st: &mut State, cell: usize, on: bool) {
    let bit = 1u32 << (cell & 31);
    if on {
        st.occ[cell >> 5] |= bit;
        st.vis[pidx(cell)] = BLOCKED;
    } else {
        st.occ[cell >> 5] &= !bit;
        st.vis[pidx(cell)] = 0;
    }
}

impl State {
    #[inline(always)]
    pub fn len(&self) -> usize {
        self.len
    }
    /// segment i (0 = head).
    #[inline(always)]
    pub fn seg(&self, i: usize) -> usize {
        self.ring[(self.head_pos + i) & (RING - 1)] as usize
    }
    #[inline(always)]
    fn push_front(&mut self, c: usize) {
        self.head_pos = (self.head_pos + RING - 1) & (RING - 1);
        self.ring[self.head_pos] = c as u16;
        self.len += 1;
        self.pid[c] = self.pushes;
        self.pushes += 1;
    }
    #[inline(always)]
    fn pop_back(&mut self) -> usize {
        self.len -= 1;
        self.ring[(self.head_pos + self.len) & (RING - 1)] as usize
    }
    pub fn snake(&self) -> Vec<usize> {
        (0..self.len).map(|i| self.seg(i)).collect()
    }
    pub fn facing(&self) -> u8 {
        let h = self.seg(0) as i32;
        let n = self.seg(1) as i32;
        let dx = (h & 31) - (n & 31);
        let dy = (h >> 5) - (n >> 5);
        if dx == 1 {
            1
        } else if dx == -1 {
            3
        } else if dy == 1 {
            2
        } else {
            0
        }
    }
}

fn spawn_food(seed: &[u8; 32], grid: &[u8; 1024], mut k: u64) -> (i32, u64) {
    for _ in 0..8192 {
        let d = tagged(seed, b"food", Some(k));
        k += 1;
        let x = (d[0] % 32) as i32;
        let y = (d[1] % 32) as i32;
        let i = idx_of(x, y);
        if grid[i] == G_EMPTY {
            return (i as i32, k);
        }
    }
    (-1, k)
}

#[inline(always)]
fn in_spawn(cell: usize) -> bool {
    let x = (cell & 31) as i32;
    let y = (cell >> 5) as i32;
    (SPAWN_LO..=SPAWN_HI).contains(&x) && (SPAWN_LO..=SPAWN_HI).contains(&y)
}

pub fn new_game(seed: [u8; 32]) -> State {
    let mut st = State {
        seed,
        obst: [0; 1024],
        ring: vec![0u16; RING],
        head_pos: 0,
        len: 0,
        grid: [0; 1024],
        food: -1,
        food_k: 0,
        score: 0,
        steps: 0,
        outcome: 0,
        fatal: 255,
        fur: fur_index(&seed),
        dry_steps: 0,
        last_rel: 0,
        occ: [0; 32],
        vis: [0; PADN],
        gen: 0,
        pid: [0; 1024],
        pushes: 3,
    };
    for i in 0..PW {
        st.vis[i] = BLOCKED;
        st.vis[PADN - PW + i] = BLOCKED;
        st.vis[i * PW] = BLOCKED;
        st.vis[i * PW + PW - 1] = BLOCKED;
    }
    let facing = initial_direction(&seed);
    let (odx, ody) = DIRS[((facing + 2) % 4) as usize];
    // snake = [head, mid, tail] built by appending; push tail-first via ring indexes.
    for i in 0..3 {
        let c = idx_of(CENTER + odx * i, CENTER + ody * i);
        st.ring[i as usize] = c as u16;
        st.grid[c] = G_BODY;
        st.pid[c] = (2 - i) as u32;
        set_occ(&mut st, c, true);
    }
    st.len = 3;
    let (food, k) = spawn_food(&seed, &st.grid, 0);
    st.food = food;
    st.food_k = k;
    if food >= 0 {
        st.grid[food as usize] = G_FOOD;
    }
    let n = obstacle_count(&seed);
    let mut placed = 0;
    let mut i: u64 = 0;
    while placed < n {
        let d = tagged(&seed, b"obstacle", Some(i));
        i += 1;
        let cell = idx_of((d[0] % 32) as i32, (d[1] % 32) as i32);
        if in_spawn(cell) || cell as i32 == food || st.grid[cell] != G_EMPTY {
            assert!(i <= 200000, "obstacle placement did not converge");
            continue;
        }
        st.grid[cell] = G_OBSTACLE;
        st.obst[cell] = 1;
        set_occ(&mut st, cell, true);
        placed += 1;
    }
    st
}

/// Apply one step (world direction). Returns true if the dog died (state unchanged).
pub fn apply(st: &mut State, action: u8) -> bool {
    let a = if action > 3 { 0 } else { action };
    let h = st.seg(0) as i32;
    let (hx, hy) = (h & 31, h >> 5);
    let (dx, dy) = DIRS[a as usize];
    let (nx, ny) = (hx + dx, hy + dy);
    if nx < 0 || ny < 0 || nx >= MAP || ny >= MAP {
        st.outcome = DEATH_WALL;
        st.fatal = a;
        return true;
    }
    let nidx = idx_of(nx, ny);
    let eating = nidx as i32 == st.food;
    let g = st.grid[nidx];
    let tail = st.seg(st.len - 1);
    if g == G_OBSTACLE || (g == G_BODY && !(!eating && nidx == tail)) {
        st.outcome = if g == G_OBSTACLE { DEATH_OBSTACLE } else { DEATH_BODY };
        st.fatal = a;
        return true;
    }
    let rel = (a.wrapping_sub(st.facing())) & 3;
    st.last_rel = match rel {
        1 => 127,
        3 => -127,
        _ => 0,
    };
    st.push_front(nidx);
    st.grid[nidx] = G_BODY;
    set_occ(st, nidx, true);
    if eating {
        st.dry_steps = 0;
        st.score += 1;
        let (nf, nk) = spawn_food(&st.seed, &st.grid, st.food_k);
        st.food_k = nk;
        st.food = nf;
        if nf >= 0 {
            st.grid[nf as usize] = G_FOOD;
        }
    } else {
        st.dry_steps += 1;
        let old = st.pop_back();
        if old != nidx {
            st.grid[old] = G_EMPTY;
            set_occ(st, old, false);
        }
    }
    st.steps += 1;
    false
}

const DIRS_LSR: [u8; 3] = [3, 0, 1];

/// Small fixed-capacity BFS helpers. Order of exploration is identical to rules.py
/// (matters for `can_reach_tail`, whose cap can truncate the search).
fn flood_count(st: &State, sx: i32, sy: i32, max_cells: usize, tail: usize) -> usize {
    if sx < 0 || sy < 0 || sx >= MAP || sy >= MAP {
        return 0;
    }
    let start = idx_of(sx, sy);
    let g = &st.grid;
    if g[start] == G_OBSTACLE {
        return 0;
    }
    if g[start] == G_BODY && start != tail {
        return 0;
    }
    let mut seen = [false; 1024];
    let mut q = [0u16; 160];
    seen[start] = true;
    q[0] = start as u16;
    let mut nseen = 1usize;
    let (mut fs, mut fe) = (0usize, 1usize); // current frontier q[fs..fe]
    while fs < fe && nseen < max_cells {
        let ne_start = fe;
        let mut ne = fe;
        'outer: for qi in fs..fe {
            let cell = q[qi] as i32;
            let (x, y) = (cell & 31, cell >> 5);
            for &(dx, dy) in DIRS.iter() {
                let (nx, ny) = (x + dx, y + dy);
                if nx < 0 || ny < 0 || nx >= MAP || ny >= MAP {
                    continue;
                }
                let nc = idx_of(nx, ny);
                if seen[nc] {
                    continue;
                }
                let v = g[nc];
                if v == G_OBSTACLE || (v == G_BODY && nc != tail) {
                    continue;
                }
                seen[nc] = true;
                nseen += 1;
                q[ne] = nc as u16;
                ne += 1;
                if nseen >= max_cells {
                    break 'outer;
                }
            }
        }
        fs = ne_start;
        fe = ne;
    }
    nseen.min(max_cells)
}

fn can_reach_tail(st: &State, cap: usize) -> i32 {
    let h = st.seg(0);
    let tail = st.seg(st.len - 1);
    let g = &st.grid;
    let mut seen = [false; 1024];
    let mut q = [0u16; 256];
    seen[h] = true;
    q[0] = h as u16;
    let mut nseen = 1usize;
    let (mut fs, mut fe) = (0usize, 1usize);
    while fs < fe && nseen < cap {
        let ne_start = fe;
        let mut ne = fe;
        'outer: for qi in fs..fe {
            let cell = q[qi] as usize;
            if cell == tail {
                return 127;
            }
            let (x, y) = ((cell & 31) as i32, (cell >> 5) as i32);
            for &(dx, dy) in DIRS.iter() {
                let (nx, ny) = (x + dx, y + dy);
                if nx < 0 || ny < 0 || nx >= MAP || ny >= MAP {
                    continue;
                }
                let nc = idx_of(nx, ny);
                if seen[nc] {
                    continue;
                }
                let v = g[nc];
                if v == G_OBSTACLE || (v == G_BODY && nc != tail) {
                    continue;
                }
                seen[nc] = true;
                nseen += 1;
                q[ne] = nc as u16;
                ne += 1;
                if nseen >= cap {
                    break 'outer;
                }
            }
        }
        fs = ne_start;
        fe = ne;
    }
    if seen[tail] {
        127
    } else {
        0
    }
}

/// 153 inputs in the dog's heading frame (rules.encode, mirror=False).
pub fn encode(st: &State, out: &mut [i8; IN_DIM]) {
    let h = st.seg(0) as i32;
    let (hx, hy) = (h & 31, h >> 5);
    let heading = st.facing();
    let length = st.len;
    let mut age = [-1i16; 1024];
    for seg in 0..length {
        age[st.seg(seg)] = seg as i16;
    }
    let g = &st.grid;
    let classify = |x: i32, y: i32| -> i32 {
        if x < 0 || y < 0 || x >= MAP || y >= MAP {
            return IN_WALL;
        }
        let cell = idx_of(x, y);
        let seg = age[cell];
        if seg >= 0 {
            return body_code(seg as usize, length);
        }
        match g[cell] {
            G_OBSTACLE => IN_WALL,
            G_FOOD => IN_FOOD,
            _ => IN_EMPTY,
        }
    };
    let mut k = 0;
    for cy in -4..5 {
        for cx in -4..5 {
            let (ox, oy) = from_heading_frame(cx, cy, heading);
            out[k] = classify(hx + ox, hy + oy) as i8;
            k += 1;
        }
    }
    for gy in -4..4i32 {
        for gx in -4..4i32 {
            let mut blocked = 0i32;
            let mut has_food = false;
            for ly in 0..4 {
                for lx in 0..4 {
                    let (ox, oy) = from_heading_frame(gx * 4 + lx, gy * 4 + ly, heading);
                    let (x, y) = (hx + ox, hy + oy);
                    if x < 0 || y < 0 || x >= MAP || y >= MAP {
                        blocked += 1;
                        continue;
                    }
                    let v = g[idx_of(x, y)];
                    if v == G_FOOD {
                        has_food = true;
                    } else if v == G_OBSTACLE || v == G_BODY {
                        blocked += 1;
                    }
                }
            }
            out[k] = if has_food { IN_FOOD } else { -(blocked * 127 / 16) } as i8;
            k += 1;
        }
    }
    if st.food < 0 {
        out[145] = 0;
        out[146] = 0;
    } else {
        let (fx, fy) = (st.food & 31, st.food >> 5);
        let (cdx, cdy) = to_heading_frame(fx - hx, fy - hy, heading);
        out[145] = trunc_div(cdx * 127, FOOD_DIV) as i8;
        out[146] = trunc_div(cdy * 127, FOOD_DIV) as i8;
    }
    let tail = st.seg(length - 1);
    for (j, &rel) in DIRS_LSR.iter().enumerate() {
        let a = (heading + rel) & 3;
        let (dx, dy) = DIRS[a as usize];
        let n = flood_count(st, hx + dx, hy + dy, 64, tail) as i32;
        out[147 + j] = (n * 127 / 64) as i8;
    }
    out[150] = can_reach_tail(st, 128) as i8;
    out[151] = core::cmp::min(127, st.dry_steps / 2) as i8;
    out[152] = st.last_rel as i8;
}

/// BFS queue scratch (stamps live in `State::vis`, so no per-call memset).
pub struct Scratch {
    q: [u16; 256],
}
impl Scratch {
    pub fn new() -> Self {
        Scratch { q: [0; 256] }
    }
}
impl Default for Scratch {
    fn default() -> Self {
        Self::new()
    }
}

/// padded-board neighbour offsets in DIRS order (up, right, down, left).
const PD: [isize; 4] = [-(PW as isize), 1, PW as isize, -1];

/// Same exploration order and truncation as `flood_count` / `can_reach_tail`
/// (queue length == number of seen cells). The tail cell is temporarily unblocked; the start
/// and tail stamps are restored afterwards. `stop_at_tail`: can_reach_tail semantics (127/0).
#[inline(always)]
fn bfs_fast(st: &mut State, sc: &mut Scratch, start: usize, cap: usize, tail: usize, stop_at_tail: bool) -> usize {
    st.gen += 1;
    let gen = st.gen;
    let start_old = st.vis[start];
    let vis = &mut st.vis;
    let q = &mut sc.q;
    vis[tail] = 0; // tail is passable (it moves away this step)
    vis[start] = gen;
    q[0] = start as u16;
    let (mut fs, mut fe) = (0usize, 1usize);
    let mut found = false;
    'bfs: while fs < fe && fe < cap {
        let mut ne = fe;
        for qi in fs..fe {
            let cell = q[qi] as usize;
            if stop_at_tail && cell == tail {
                found = true;
                break 'bfs;
            }
            for &d in PD.iter() {
                let nc = (cell as isize + d) as usize;
                if vis[nc] >= gen {
                    continue; // blocked (u32::MAX) or already seen this generation
                }
                vis[nc] = gen;
                q[ne] = nc as u16;
                ne += 1;
                if ne >= cap {
                    fs = fe;
                    fe = ne;
                    break 'bfs;
                }
            }
        }
        fs = fe;
        fe = ne;
    }
    let _ = fs;
    let tail_seen = vis[tail] == gen;
    vis[tail] = BLOCKED;
    if start != tail {
        vis[start] = if start_old == BLOCKED { BLOCKED } else { gen };
    }
    if stop_at_tail {
        if found || tail_seen { 127 } else { 0 }
    } else {
        fe.min(cap)
    }
}


/// Fast `encode`: identical output (asserted against `encode` natively over 1000 games).
pub fn encode_fast(st: &mut State, sc: &mut Scratch, out: &mut [i8; IN_DIM]) {
    let h = st.seg(0);
    let (hx, hy) = ((h & 31) as i32, (h >> 5) as i32);
    let heading = st.facing();
    let length = st.len;
    let head_id = st.pid[h];
    let g = &st.grid;
    // heading frame basis: world = cx*ex + cy*ey
    let (exx, exy) = from_heading_frame(1, 0, heading);
    let (eyx, eyy) = from_heading_frame(0, 1, heading);
    crate::prof!(start, "enc_vision");
    let mut k = 0;
    for cy in -4..5i32 {
        for cx in -4..5i32 {
            let x = hx + cx * exx + cy * eyx;
            let y = hy + cx * exy + cy * eyy;
            out[k] = if x < 0 || y < 0 || x >= MAP || y >= MAP {
                IN_WALL
            } else {
                let cell = idx_of(x, y);
                match g[cell] {
                    G_BODY => body_code((head_id - st.pid[cell]) as usize, length),
                    G_OBSTACLE => IN_WALL,
                    G_FOOD => IN_FOOD,
                    _ => IN_EMPTY,
                }
            } as i8;
            k += 1;
        }
    }
    crate::prof!(end, "enc_vision");
    crate::prof!(start, "enc_coarse");
    let (fx, fy) = if st.food >= 0 { (st.food & 31, st.food >> 5) } else { (-100, -100) };
    // Each heading-frame 4x4 block maps to a world-aligned 4x4 square; the 64 squares tile a
    // world-aligned 32x32 window [X0, X0+31] x [Y0, Y0+31]. Count blocked (wall/obstacle/body)
    // cells per square with nibble popcounts over 32-bit row windows (counts are order-free).
    let corner = |gx: i32, gy: i32| -> (i32, i32) {
        let ax = 4 * gx * exx + 4 * gy * eyx;
        let ay = 4 * gx * exy + 4 * gy * eyy;
        let bx = ax + 3 * exx + 3 * eyx;
        let by = ay + 3 * exy + 3 * eyy;
        (hx + ax.min(bx), hy + ay.min(by))
    };
    let mut x0w = i32::MAX;
    let mut y0w = i32::MAX;
    for &(gx, gy) in [(-4, -4), (-4, 3), (3, -4), (3, 3)].iter() {
        let (x, y) = corner(gx, gy);
        x0w = x0w.min(x);
        y0w = y0w.min(y);
    }
    // cnt[band_row] = two u32 words of per-band byte counts: even bands, odd bands.
    let mut cnt_e = [0u32; 8];
    let mut cnt_o = [0u32; 8];
    let sh = (x0w + 16) as u32; // 0..=32
    for r in 0..32i32 {
        let y = y0w + r;
        let w: u32 = if y < 0 || y >= MAP {
            u32::MAX
        } else {
            let e = ((st.occ[y as usize] as u64) << 16) | 0xFFFF | (0xFFFFu64 << 48);
            (e >> sh) as u32
        };
        let v = w - ((w >> 1) & 0x5555_5555);
        let v = (v & 0x3333_3333) + ((v >> 2) & 0x3333_3333); // per-nibble counts 0..4
        cnt_e[(r >> 2) as usize] += v & 0x0F0F_0F0F;
        cnt_o[(r >> 2) as usize] += (v >> 4) & 0x0F0F_0F0F;
    }
    for gy in -4..4i32 {
        for gx in -4..4i32 {
            let (x0, y0) = corner(gx, gy);
            let has_food = fx >= x0 && fx < x0 + 4 && fy >= y0 && fy < y0 + 4;
            out[k] = if has_food {
                IN_FOOD as i8
            } else {
                let bx = ((x0 - x0w) >> 2) as u32;
                let by = ((y0 - y0w) >> 2) as usize;
                let word = if bx & 1 == 0 { cnt_e[by] } else { cnt_o[by] };
                let blocked = ((word >> (8 * (bx >> 1))) & 0xFF) as i32;
                -(blocked * 127 / 16) as i8
            };
            k += 1;
        }
    }
    crate::prof!(end, "enc_coarse");
    if st.food < 0 {
        out[145] = 0;
        out[146] = 0;
    } else {
        let (cdx, cdy) = to_heading_frame(fx - hx, fy - hy, heading);
        out[145] = trunc_div(cdx * 127, FOOD_DIV) as i8;
        out[146] = trunc_div(cdy * 127, FOOD_DIV) as i8;
    }
    crate::prof!(start, "enc_flood");
    let tail = pidx(st.seg(length - 1));
    let hp = pidx(h) as isize;
    // flood_count(start, 64) == min(|component(start)|, 64) whatever the visiting order, so a
    // start already reached by an earlier flood of this step has the same answer.
    let gen0 = st.gen + 1;
    let mut res = [0i32; 3];
    for (j, &rel) in DIRS_LSR.iter().enumerate() {
        let a = ((heading + rel) & 3) as usize;
        let start = (hp + PD[a]) as usize;
        let v = st.vis[start];
        let n = if v == BLOCKED && start != tail {
            0
        } else if v != BLOCKED && v >= gen0 {
            res[(v - gen0) as usize]
        } else {
            bfs_fast(st, sc, start, 64, tail, false) as i32
        };
        // stamp index for reuse: generation gen0 + j belongs to flood j
        if st.gen < gen0 + j as u32 {
            st.gen = gen0 + j as u32; // keep gen0 + j <-> res[j] aligned when a flood is skipped
        }
        res[j] = n;
        out[147 + j] = (n * 127 / 64) as i8;
    }
    crate::prof!(end, "enc_flood");
    crate::prof!(start, "enc_reach");
    out[150] = bfs_fast(st, sc, hp as usize, 128, tail, true) as i8;
    crate::prof!(end, "enc_reach");
    out[151] = core::cmp::min(127, st.dry_steps / 2) as i8;
    out[152] = st.last_rel as i8;
}

pub fn board_bytes(st: &State) -> [u8; 1024] {
    let mut out = [0u8; 1024];
    for i in 0..1024 {
        out[i] = match st.grid[i] {
            G_OBSTACLE => CELL_OBSTACLE,
            G_FOOD => CELL_FOOD,
            _ => 0,
        };
    }
    for n in 0..st.len {
        out[st.seg(n)] = if n == 0 { CELL_HEAD } else { CELL_BODY };
    }
    out
}

/// stateRoot = rules.result_hash = keccak(seed|score u32|length u32|steps u32|steps/4 u32|outcome|fatal|board[1024]).
pub fn state_root(st: &State) -> [u8; 32] {
    let board = board_bytes(st);
    let mut b = Vec::with_capacity(32 + 18 + 1024);
    b.extend_from_slice(&st.seed);
    b.extend_from_slice(&st.score.to_be_bytes());
    b.extend_from_slice(&(st.len as u32).to_be_bytes());
    b.extend_from_slice(&st.steps.to_be_bytes());
    b.extend_from_slice(&(st.steps / 4).to_be_bytes());
    b.push(st.outcome);
    b.push(st.fatal);
    b.extend_from_slice(&board);
    crate::keccak256(&b)
}

/// ExtraStats (spec §9.2.2), definitions identical to tools/tagfreq.py.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Extra {
    pub longest_dry: u32,
    pub longest_straight: u16,
    pub turns: u32,
    pub first_food_step: u32,
    pub foods_in_100: u16,
}

pub struct GameResult {
    pub state: State,
    /// world directions of every decision, incl. the fatal one.
    pub actions: Vec<u8>,
    pub extra: Extra,
    pub state_root: [u8; 32],
}

/// Optional per-step hook: (step index, obs, logits, world action).
pub type StepHook<'a> = &'a mut dyn FnMut(u32, &[i8; IN_DIM], &[i64; 4], u8);

/// Canonical game: step-by-step until death or MAX_STEPS living steps. No fast-forward.
pub fn play(seed: [u8; 32], model: &Model, mut hook: Option<StepHook>) -> GameResult {
    let mut st = new_game(seed);
    let mut obs = [0i8; IN_DIM];
    let mut scratch = Scratch::new();
    let mut actions: Vec<u8> = Vec::with_capacity(2048);
    let mut ex = Extra { first_food_step: u32::MAX, ..Default::default() };
    let mut last_food_step: u32 = 0;
    let mut run: u16 = 0;
    let mut dead = false;
    while st.steps < MAX_STEPS {
        crate::prof!(start, "encode");
        #[cfg(not(feature = "oldpath"))]
        encode_fast(&mut st, &mut scratch, &mut obs);
        #[cfg(feature = "oldpath")]
        encode(&st, &mut obs);
        crate::prof!(end, "encode");
        crate::prof!(start, "logits");
        #[cfg(not(feature = "oldpath"))]
        let y = model.logits_swar(&obs);
        #[cfg(feature = "oldpath")]
        let y = model.logits(&obs);
        crate::prof!(end, "logits");
        let rel = argmax(&y);
        let a = (st.facing() + rel) & 3;
        if let Some(h) = hook.as_mut() {
            h(st.steps, &obs, &y, a);
        }
        // ExtraStats over the action list (incl. fatal action), like tagfreq.py
        if let Some(&prev) = actions.last() {
            if prev != a {
                ex.turns += 1;
                run = 1;
            } else {
                run += 1;
            }
        } else {
            run = 1;
        }
        if run > ex.longest_straight {
            ex.longest_straight = run;
        }
        actions.push(a);
        let s0 = st.score;
        crate::prof!(start, "apply");
        let died = apply(&mut st, a);
        crate::prof!(end, "apply");
        if died {
            dead = true;
            break;
        }
        if st.score > s0 {
            let f = st.steps;
            if ex.first_food_step == u32::MAX {
                ex.first_food_step = f;
            }
            if f <= 100 {
                ex.foods_in_100 += 1;
            }
            ex.longest_dry = ex.longest_dry.max(f - last_food_step);
            last_food_step = f;
        }
    }
    ex.longest_dry = ex.longest_dry.max(st.steps - last_food_step);
    if !dead {
        st.outcome = CLEARED;
        st.fatal = 255;
    }
    assert_eq!(st.len, 3 + st.score as usize, "length != 3 + score");
    let state_root = state_root(&st);
    GameResult { state: st, actions, extra: ex, state_root }
}

/// 2 bits per action (world direction), big-endian bit order, ceil(n/4) bytes.
pub fn pack_actions(acts: &[u8]) -> Vec<u8> {
    let mut out = vec![0u8; acts.len().div_ceil(4)];
    for (k, &a) in acts.iter().enumerate() {
        out[k >> 2] |= (a & 3) << (6 - 2 * (k & 3));
    }
    out
}

/// Final body as (x, y) byte pairs, head first: 2*length bytes.
pub fn pack_body(st: &State) -> Vec<u8> {
    let mut out = Vec::with_capacity(2 * st.len);
    for i in 0..st.len {
        let c = st.seg(i);
        out.push((c & 31) as u8);
        out.push((c >> 5) as u8);
    }
    out
}

/// Native-only self-check: plays with the fast paths and asserts at every step that
/// encode_fast == encode and logits_swar == logits_ref. Returns the number of steps checked.
#[cfg(not(target_os = "zkvm"))]
pub fn check_fast_paths(seed: [u8; 32], model: &Model) -> u32 {
    let mut st = new_game(seed);
    let mut sc = Scratch::new();
    let (mut a, mut b) = ([0i8; IN_DIM], [0i8; IN_DIM]);
    let mut n = 0;
    while st.steps < MAX_STEPS {
        encode(&st, &mut a);
        encode_fast(&mut st, &mut sc, &mut b);
        assert_eq!(a, b, "encode mismatch at step {}", st.steps);
        let y = model.logits_ref(&a);
        assert_eq!(y, model.logits_swar(&a), "logits mismatch at step {}", st.steps);
        assert_eq!(y, model.logits(&a), "logits(fast) mismatch at step {}", st.steps);
        n += 1;
        let act = (st.facing() + argmax(&y)) & 3;
        if apply(&mut st, act) {
            break;
        }
    }
    n
}
