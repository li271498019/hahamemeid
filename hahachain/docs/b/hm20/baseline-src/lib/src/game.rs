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
}

const RING: usize = 1024;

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
    };
    let facing = initial_direction(&seed);
    let (odx, ody) = DIRS[((facing + 2) % 4) as usize];
    // snake = [head, mid, tail] built by appending; push tail-first via ring indexes.
    for i in 0..3 {
        let c = idx_of(CENTER + odx * i, CENTER + ody * i);
        st.ring[i as usize] = c as u16;
        st.grid[c] = G_BODY;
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
    let mut actions: Vec<u8> = Vec::with_capacity(2048);
    let mut ex = Extra { first_food_step: u32::MAX, ..Default::default() };
    let mut last_food_step: u32 = 0;
    let mut run: u16 = 0;
    let mut dead = false;
    while st.steps < MAX_STEPS {
        encode(&st, &mut obs);
        let y = model.logits(&obs);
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
        if apply(&mut st, a) {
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
