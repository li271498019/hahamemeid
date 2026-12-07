//! HahaChain rarity tags — pre-premium reference (120 tags, bit i = tag i).
//! The 2026-12-06 premium cut lives in `HahaTags.sol`. This file and
//! `fixtures/tag-vectors.json` were not regenerated: the guest does not
//! compute tags, so the vkey is unchanged. Do not treat these bitmaps as
//! the current on-chain rules.
//!
//! HahaChain rarity tags — Rust reference implementation of spec §9.2 (bit i = tag i, 120 tags).
//! Pure function of `TagInput`; the contract's `HahaTags.compute` must match bit-for-bit.
//! Python (`equiv/tags_ref.py`) and JS (`equiv/tags.mjs`) are independent re-implementations.
//!
//! Decisions made where the spec text leaves room (D: please confirm, see docs/prover-interface.md §7):
//!  * P_LUCK_n  : (target >> (n-1)) >= max(h,1)   i.e. bitlen(floor(target/h)) >= n  (no 256-bit division, no overflow)
//!  * P_LZ_n    : leading zero BITS of winningShareHash >= n
//!  * S_RECORD  : score >  recordScoreBefore ; S_RECORD_TIE: height>1 && score == recordScoreBefore ; T_RECORD_STEPS: steps > recordStepsBefore
//!    (records start at 0 before block 1)
//!  * P_BACK_TO_BACK: height>1 && prevAiId == aiId ; P_DEBUT: totalWinsBefore == 0
//!  * P_SHORT_NAME: 1 <= len(handle) <= 3 ; P_NUMERIC_NAME: len>=1 and all ASCII digits ; P_PALINDROME_NAME: len>=2 and palindrome
//!    (handle = ".ai" label, lowercase ASCII, without the ".ai" suffix; aiId = keccak256(handle))
//!  * M_* use only the first min(8,n) world-direction actions, n = steps + (outcome!=4 ? 1 : 0) (fatal action included)
//!  * H_SEQ_ASC: >=3 digits, each digit = previous+1 ; H_SEQ_DESC: >=3 digits, each = previous-1 (may end in 0, e.g. 210)
//!  * R_STEPS_SUFFIX: steps % 10^digits(height) == height
//!  * X_FEW_TURNS / X_MANY_TURNS use integer arithmetic: turns*10 <= 3*steps ; turns*2 >= steps
//!  * V_BLOCK_TAIL_8888: last two bytes of blockHash == 0x8888

use crate::game::{new_game, Extra};
use crate::keccak256;
use alloy_primitives::U256;

include!("tag_table.rs");

pub const TRAIT_EDGES: [u32; 5] = [8, 15, 24, 34, 50];

#[derive(Clone, Debug)]
pub struct TagInput {
    pub height: u64,
    pub score: u32,
    pub steps: u32,
    pub outcome: u8,
    pub fatal: u8,
    pub final_food: u16,
    pub seed: [u8; 32],
    /// finalBodyPacked: head-first (x,y) byte pairs.
    pub body: Vec<u8>,
    /// first bytes of actionsPacked (>= 2 bytes when n >= 5 actions); only the first 8 actions are used.
    pub actions_head: Vec<u8>,
    pub stats: Extra,
    pub block_hash: [u8; 32],
    pub game_hash: [u8; 32],
    pub winning_share_hash: [u8; 32],
    /// effective admission target of the window (after any extension).
    pub target: [u8; 32],
    pub share_count: u32,
    pub late: bool,
    pub handle: String,
    pub prev_ai_id: [u8; 32],
    pub total_wins_before: u64,
    pub record_score_before: u32,
    pub record_steps_before: u32,
}

fn digits(n: u64) -> Vec<u8> {
    n.to_string().bytes().map(|b| b - b'0').collect()
}
fn is_pal_str(s: &[u8]) -> bool {
    s.iter().eq(s.iter().rev())
}
fn pal(n: u64) -> bool {
    n >= 10 && is_pal_str(&digits(n))
}
fn rep(n: u64) -> bool {
    let d = digits(n);
    n >= 11 && d.iter().all(|&x| x == d[0])
}
fn prime(n: u64) -> bool {
    if n < 2 {
        return false;
    }
    let mut k = 2;
    while k * k <= n {
        if n % k == 0 {
            return false;
        }
        k += 1;
    }
    true
}
fn is_pow2(n: u64) -> bool {
    n != 0 && n & (n - 1) == 0
}
fn is_square(n: u64) -> bool {
    let r = (n as f64).sqrt() as u64;
    (r.saturating_sub(1)..=r + 1).any(|x| x * x == n)
}
fn is_cube(n: u64) -> bool {
    let r = (n as f64).cbrt() as u64;
    (r.saturating_sub(1)..=r + 1).any(|x| x * x * x == n)
}
fn is_fib(n: u64) -> bool {
    let (mut a, mut b) = (1u64, 2u64);
    if n == 1 {
        return true;
    }
    while b < n {
        let c = a + b;
        a = b;
        b = c;
    }
    b == n
}
fn seq_asc(n: u64) -> bool {
    let d = digits(n);
    d.len() >= 3 && d.windows(2).all(|w| w[1] == w[0] + 1)
}
fn seq_desc(n: u64) -> bool {
    let d = digits(n);
    d.len() >= 3 && d.windows(2).all(|w| w[0] == w[1] + 1)
}
const MEMES: [u64; 12] = [69, 420, 520, 666, 888, 1024, 1314, 1337, 2048, 4096, 8888, 9999];
fn leading_zero_bits(h: &[u8; 32]) -> u32 {
    let mut z = 0;
    for &b in h {
        if b == 0 {
            z += 8;
        } else {
            z += b.leading_zeros();
            break;
        }
    }
    z
}

/// Returns the 256-bit bitmap as a big-endian U256 (bit i = tag i).
pub fn compute(i: &TagInput) -> U256 {
    let mut bits = [false; 120];
    let mut set = |name: &str, v: bool| {
        let idx = TAGS.iter().position(|t| t.0 == name).expect("tag name");
        bits[idx] = v;
    };
    let sc = i.score as u64;
    let st = i.steps as u64;
    let h = i.height;
    let o = i.outcome;
    // ---- derived from body ----
    let n_seg = i.body.len() / 2;
    let xs: Vec<i32> = (0..n_seg).map(|k| i.body[2 * k] as i32).collect();
    let ys: Vec<i32> = (0..n_seg).map(|k| i.body[2 * k + 1] as i32).collect();
    let (xmin, xmax) = (*xs.iter().min().unwrap(), *xs.iter().max().unwrap());
    let (ymin, ymax) = (*ys.iter().min().unwrap(), *ys.iter().max().unwrap());
    let (hx, hy) = (xs[0], ys[0]);
    let (tx, ty) = (xs[n_seg - 1], ys[n_seg - 1]);
    // ---- derived from seed (rules.py new_game) ----
    let g0 = new_game(i.seed);
    let nobs = crate::game::obstacle_count(&i.seed);
    let heading = crate::game::initial_direction(&i.seed);
    let food0 = g0.food;
    let food0dist = (food0 % 32 - 16).abs() + (food0 / 32 - 16).abs();
    // ---- score ----
    set("S_ZERO", sc == 0);
    set("S_1_9", (1..=9).contains(&sc));
    set("S_10_29", (10..=29).contains(&sc));
    set("S_30_49", (30..=49).contains(&sc));
    set("S_50_69", (50..=69).contains(&sc));
    set("S_70_89", (70..=89).contains(&sc));
    set("S_90_99", (90..=99).contains(&sc));
    set("S_100_PLUS", sc >= 100);
    set("S_PAR", sc == 44);
    set("S_PALINDROME", pal(sc));
    set("S_REPDIGIT", rep(sc));
    set("S_POW2", matches!(sc, 1 | 2 | 4 | 8 | 16 | 32 | 64));
    set("S_PRIME", prime(sc));
    set("S_TEN_MULT", sc > 0 && sc % 10 == 0);
    set("S_RECORD", i.score > i.record_score_before);
    set("S_RECORD_TIE", h > 1 && i.score == i.record_score_before);
    // ---- steps ----
    set("T_STILLBORN", st == 0);
    set("T_SPRINT", (1..100).contains(&st));
    set("T_MARATHON", st >= 3000);
    set("T_ULTRA", st >= 6000);
    set("T_HUNGRY", sc > 0 && st <= 20 * sc);
    set("T_GLUTTON", sc > 0 && st <= 16 * sc);
    set("T_SLOW", sc > 0 && st >= 100 * sc);
    set("T_STEPS_PALINDROME", pal(st));
    set("T_STEPS_REPDIGIT", rep(st));
    set("T_STEPS_ROUND", st > 0 && st % 100 == 0);
    set("T_STEPS_POW2", matches!(st, 64 | 128 | 256 | 512 | 1024 | 2048 | 4096 | 8192));
    set("T_WHOLE_MINUTE", st > 0 && st % 240 == 0);
    set("T_STEPS_EQ_HEIGHT", st == h);
    set("T_RECORD_STEPS", i.steps > i.record_steps_before);
    // ---- death ----
    set("D_WALL", o == 1);
    set("D_OBSTACLE", o == 2);
    set("D_SELF", o == 3);
    set("D_CLEARED", o == 4);
    set("D_FATAL_UP", i.fatal == 0);
    set("D_FATAL_RIGHT", i.fatal == 1);
    set("D_FATAL_DOWN", i.fatal == 2);
    set("D_FATAL_LEFT", i.fatal == 3);
    set("D_ORBITER", o == 4 && sc <= 20);
    set("D_CONQUEROR", o == 4 && sc >= 50);
    set("D_PERFECT", i.final_food == 0xFFFF);
    let fooddist = if i.final_food == 0xFFFF {
        -1
    } else {
        (i.final_food as i32 % 32 - hx).abs() + (i.final_food as i32 / 32 - hy).abs()
    };
    set("D_FOOD_ADJ", fooddist == 1);
    set("D_CORNER", (hx == 0 || hx == 31) && (hy == 0 || hy == 31));
    set("D_BORDER", hx == 0 || hx == 31 || hy == 0 || hy == 31);
    set("D_CENTER", (15..=17).contains(&hx) && (15..=17).contains(&hy));
    set("D_OUROBOROS", (hx - tx).abs() + (hy - ty).abs() == 1);
    // ---- geometry ----
    let (w, hh) = (xmax - xmin + 1, ymax - ymin + 1);
    set("G_WIDE", w >= 28);
    set("G_TALL", hh >= 28);
    set("G_GIANT", w >= 28 && hh >= 28);
    set("G_FOUR_WALLS", xmin == 0 && xmax == 31 && ymin == 0 && ymax == 31);
    set("G_COMPACT", sc >= 27 && xmax - xmin < 12 && ymax - ymin < 12);
    set("G_STRAIGHT", sc >= 1 && (xmax == xmin || ymax == ymin));
    // ---- world ----
    set("W_OBS_50", nobs == 50);
    set("W_OBS_100", nobs == 100);
    set("W_FEW_OBS", nobs <= 55);
    set("W_MANY_OBS", nobs >= 95);
    for (k, n) in ["UP", "RIGHT", "DOWN", "LEFT"].iter().enumerate() {
        set(&format!("W_START_{n}"), heading as usize == k);
    }
    set("W_LUCKY_START", food0dist <= 2);
    set("W_FAR_START", food0dist >= 25);
    // ---- height ----
    set("H_GENESIS", h == 1);
    set("H_FOUNDER", h <= 10);
    set("H_EARLY_100", h <= 100);
    set("H_EARLY_1000", h <= 1000);
    set("H_ROUND_10", h % 10 == 0);
    set("H_ROUND_100", h % 100 == 0);
    set("H_ROUND_1000", h % 1000 == 0);
    set("H_POW2", is_pow2(h));
    set("H_REPDIGIT", rep(h));
    set("H_PALINDROME", pal(h));
    set("H_SEQ_ASC", seq_asc(h));
    set("H_SEQ_DESC", seq_desc(h));
    set("H_FIBONACCI", is_fib(h));
    set("H_SQUARE", is_square(h));
    set("H_CUBE", is_cube(h));
    set("H_MEME", MEMES.contains(&h));
    set("R_SCORE_EQ_HEIGHT", sc == h);
    set("R_SCORE_EQ_H_SUFFIX", h >= 100 && sc == h % 100);
    set("R_DIGITSUM", sc > 0 && sc == digits(h).iter().map(|&d| d as u64).sum::<u64>());
    set("R_COMPLEMENT", sc + h % 100 == 100);
    let p10 = 10u64.pow(digits(h).len() as u32);
    set("R_STEPS_SUFFIX", st % p10 == h);
    // ---- PoW / miner ----
    let t = U256::from_be_bytes(i.target);
    let wh = U256::from_be_bytes(i.winning_share_hash);
    let wh1 = if wh.is_zero() { U256::from(1u8) } else { wh };
    for (n, name) in [(10u32, "P_LUCK_10"), (14, "P_LUCK_14"), (18, "P_LUCK_18"), (24, "P_LUCK_24")] {
        set(name, (t >> (n as usize - 1)) >= wh1);
    }
    let lz = leading_zero_bits(&i.winning_share_hash);
    for (n, name) in [(32u32, "P_LZ_32"), (40, "P_LZ_40"), (48, "P_LZ_48"), (56, "P_LZ_56"), (64, "P_LZ_64")] {
        set(name, lz >= n);
    }
    set("P_SOLO", i.share_count == 1);
    set("P_CROWDED", i.share_count >= 64);
    set("P_LATE", i.late);
    set("P_DEBUT", i.total_wins_before == 0);
    let ai_id = keccak256(i.handle.as_bytes());
    set("P_BACK_TO_BACK", h > 1 && i.prev_ai_id == ai_id);
    let hb = i.handle.as_bytes();
    set("P_SHORT_NAME", (1..=3).contains(&hb.len()));
    set("P_NUMERIC_NAME", !hb.is_empty() && hb.iter().all(|b| b.is_ascii_digit()));
    set("P_PALINDROME_NAME", hb.len() >= 2 && is_pal_str(hb));
    // ---- hash shapes ----
    set("V_BLOCK_0X00", i.block_hash[0] == 0);
    set("V_BLOCK_0X0000", i.block_hash[0] == 0 && i.block_hash[1] == 0);
    set("V_BLOCK_TAIL_00", i.block_hash[31] == 0);
    set("V_BLOCK_TAIL_8888", i.block_hash[30] == 0x88 && i.block_hash[31] == 0x88);
    set("V_GAME_0X00", i.game_hash[0] == 0);
    // ---- first actions ----
    let n_act = (i.steps as usize) + if o != 4 { 1 } else { 0 };
    let k8 = n_act.min(8);
    let first8: Vec<u8> = (0..k8).map(|k| (i.actions_head[k >> 2] >> (6 - 2 * (k & 3))) & 3).collect();
    set("M_STRAIGHT8", first8.len() == 8 && first8.iter().all(|&a| a == first8[0]));
    let cw = first8.len() >= 4 && (0..3).all(|k| (first8[k + 1] + 4 - first8[k]) % 4 == 1);
    let ccw = first8.len() >= 4 && (0..3).all(|k| (first8[k] + 4 - first8[k + 1]) % 4 == 1);
    set("M_SPIRAL4", cw || ccw);
    let zz = first8.len() >= 6 && {
        let f = &first8[..6];
        let mut u: Vec<u8> = f.to_vec();
        u.sort();
        u.dedup();
        u.len() == 2 && (0..5).all(|k| f[k] != f[k + 1])
    };
    set("M_ZIGZAG6", zz);
    // ---- ExtraStats ----
    let e = &i.stats;
    set("X_DROUGHT_100", e.longest_dry >= 100);
    set("X_DROUGHT_200", e.longest_dry >= 200);
    set("X_ORBIT_1000", e.longest_dry >= 1000);
    set("X_ORBIT_5000", e.longest_dry >= 5000);
    set("X_NEVER_HUNGRY", e.longest_dry <= 40 && sc >= 40);
    set("X_LONG_RUN_25", e.longest_straight >= 25);
    set("X_LONG_RUN_30", e.longest_straight >= 30);
    set("X_FEW_TURNS", st >= 200 && (e.turns as u64) * 10 <= 3 * st);
    set("X_MANY_TURNS", st >= 200 && (e.turns as u64) * 2 >= st);
    let ff = e.first_food_step != u32::MAX;
    set("X_FAST_FIRST_FOOD", ff && e.first_food_step <= 3);
    set("X_FAST_100", e.foods_in_100 >= 8);
    set("X_SLOW_START", ff && e.first_food_step >= 30);

    let mut r = U256::ZERO;
    for (k, &b) in bits.iter().enumerate() {
        if b {
            r |= U256::from(1u8) << k;
        }
    }
    r
}

/// Σ weight over the SI tags set in `bits`.
pub fn trait_points(bits: U256) -> u32 {
    TAGS.iter()
        .enumerate()
        .filter(|(k, t)| t.1 && bits.bit(*k))
        .map(|(_, t)| t.2 as u32)
        .sum()
}
pub fn trait_tier(points: u32) -> u32 {
    TRAIT_EDGES.iter().filter(|&&e| points >= e).count() as u32
}
pub fn score_tier(score: u32) -> u32 {
    if score >= 90 { 4 } else if score >= 70 { 3 } else if score >= 50 { 2 } else if score >= 30 { 1 } else { 0 }
}

pub fn compute_bytes(i: &TagInput) -> [u8; 32] {
    compute(i).to_be_bytes::<32>()
}
