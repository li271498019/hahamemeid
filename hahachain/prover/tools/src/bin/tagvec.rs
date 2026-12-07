//! Emit tag test vectors (inputs + expected 256-bit bitmap) computed by the Rust reference.
//! usage: tagvec <out.json> ; 1000 real test-v2 games (names game-<i>) + 600 synthetic edge cases.
use hahachain_core::game::{pack_actions, pack_body, play, Extra};
use hahachain_core::keccak256;
use hahachain_core::model::Model;
use hahachain_core::tags::{compute_bytes, score_tier, trait_points, trait_tier, TagInput, TAGS};
use hahachain_core::WEIGHTS;
use serde_json::{json, Value};

struct Rng([u8; 32], u64);
impl Rng {
    fn new(tag: &str, i: u64) -> Rng {
        let mut b = tag.as_bytes().to_vec();
        b.extend_from_slice(&i.to_be_bytes());
        Rng(keccak256(&b), 0)
    }
    fn next(&mut self) -> u64 {
        self.1 += 1;
        let mut b = self.0.to_vec();
        b.extend_from_slice(&self.1.to_be_bytes());
        let d = keccak256(&b);
        u64::from_be_bytes(d[..8].try_into().unwrap())
    }
    fn below(&mut self, n: u64) -> u64 { self.next() % n }
    fn bytes32(&mut self) -> [u8; 32] {
        let mut o = [0u8; 32];
        for k in 0..4 { o[8 * k..8 * k + 8].copy_from_slice(&self.next().to_be_bytes()); }
        o
    }
}

fn seed_of(i: u64) -> [u8; 32] {
    let mut b = b"haha-greedy-dog-test-v2".to_vec();
    let mut w = [0u8; 32];
    w[24..].copy_from_slice(&i.to_be_bytes());
    b.extend_from_slice(&w);
    keccak256(&b)
}

const SPECIAL_H: [u64; 29] = [1, 2, 3, 5, 8, 10, 11, 13, 21, 64, 69, 100, 111, 121, 123, 210, 321, 420, 1000, 1024, 1111, 1234, 4096, 8888, 9999, 10000, 12321, 65536, 100000];
const HANDLES: [&str; 13] = ["hahameme", "a", "ab", "abc", "12345", "7", "aba", "level", "1221", "ai", "x1x", "12", "abcd"];

fn digitsum(mut n: u64) -> u64 { let mut s = 0; while n > 0 { s += n % 10; n /= 10; } s }

/// chain context pseudo-randomly derived from (tag, i); `score`/`steps` bias some height tags to fire.
fn chain_ctx(r: &mut Rng, i: u64, score: u32, steps: u32) -> (u64, [u8; 32], [u8; 32], [u8; 32], [u8; 32], u32, bool, String, [u8; 32], u64, u32, u32) {
    let mut h = if i % 5 == 0 { SPECIAL_H[r.below(29) as usize] } else { 1 + r.below(100000) };
    match i % 31 {
        1 if score > 0 => h = score as u64,
        2 => h = 100 * (1 + r.below(900)) + score as u64 % 100,
        3 if score < 100 => h = 100 * (1 + r.below(900)) + (100 - score as u64),
        4 if steps > 0 => h = steps as u64,
        5 if score > 0 => { let mut c = 1 + r.below(100000); for _ in 0..200000 { if digitsum(c) == score as u64 { break; } c = 1 + (c % 100000); } h = c; }
        6 if steps > 0 => h = (steps as u64 % 1000).max(1),
        _ => {}
    }
    let mut bh = r.bytes32();
    let mut gh = r.bytes32();
    match i % 13 { 0 => bh[0] = 0, 1 => { bh[0] = 0; bh[1] = 0 } 2 => bh[31] = 0, 3 => { bh[30] = 0x88; bh[31] = 0x88 } _ => {} }
    if i % 11 == 0 { gh[0] = 0; }
    // target / winning hash: target has lz leading zero bits, winning hash = target >> e (so luck ~ 2^e)
    let lz = 10 + r.below(40) as usize;
    let mut t = r.bytes32();
    for b in 0..lz { t[b / 8] &= !(0x80 >> (b % 8)); }
    let e = r.below(30) as usize;
    let tv = alloy_primitives::U256::from_be_bytes(t);
    let wv = (tv >> e) & alloy_primitives::U256::from_be_bytes(r.bytes32());
    let wv = if i % 37 == 0 { alloy_primitives::U256::ZERO } else { wv };
    let share_count = [1u32, 2, 5, 63, 64, 65, 200][r.below(7) as usize];
    let late = r.below(5) == 0;
    let handle = HANDLES[r.below(13) as usize].to_string();
    let prev = if i % 9 == 0 { keccak256(handle.as_bytes()) } else { r.bytes32() };
    let wins = if i % 4 == 0 { 0 } else { 1 + r.below(50) };
    let rs = if i % 6 == 0 { score } else { r.below(110) as u32 };
    let rst = if i % 7 == 0 { steps } else { r.below(3000) as u32 };
    (h, bh, gh, wv.to_be_bytes::<32>(), tv.to_be_bytes::<32>(), share_count, late, handle, prev, wins, rs, rst)
}

fn to_json(name: &str, x: &TagInput) -> Value {
    let bm = compute_bytes(x);
    let tp = trait_points(alloy_primitives::U256::from_be_bytes(bm));
    json!({"name": name, "input": {
        "height": x.height, "score": x.score, "steps": x.steps, "outcome": x.outcome, "fatal": x.fatal, "finalFood": x.final_food,
        "seed": format!("0x{}", hex::encode(x.seed)), "body": format!("0x{}", hex::encode(&x.body)),
        "actionsHead": format!("0x{}", hex::encode(&x.actions_head)),
        "stats": {"longestDry": x.stats.longest_dry, "longestStraight": x.stats.longest_straight, "turns": x.stats.turns,
                  "firstFoodStep": x.stats.first_food_step, "foodsIn100": x.stats.foods_in_100},
        "blockHash": format!("0x{}", hex::encode(x.block_hash)), "gameHash": format!("0x{}", hex::encode(x.game_hash)),
        "winningShareHash": format!("0x{}", hex::encode(x.winning_share_hash)), "target": format!("0x{}", hex::encode(x.target)),
        "shareCount": x.share_count, "late": x.late, "handle": x.handle, "prevAiId": format!("0x{}", hex::encode(x.prev_ai_id)),
        "totalWinsBefore": x.total_wins_before, "recordScoreBefore": x.record_score_before, "recordStepsBefore": x.record_steps_before},
        "expected": format!("0x{}", hex::encode(bm)), "traitPoints": tp, "traitTier": trait_tier(tp), "scoreTier": score_tier(x.score)})
}

fn main() {
    let out = std::env::args().nth(1).expect("out path");
    let model = Model::from_blob(WEIGHTS);
    let mut vecs = vec![];
    for i in 0..1000u64 {
        let g = play(seed_of(i), &model, None);
        let st = &g.state;
        let ap = pack_actions(&g.actions);
        let mut r = Rng::new("tagvec-real", i);
        let (height, bh, gh, wh, tg, sc, late, handle, prev, wins, rs, rst) = chain_ctx(&mut r, i, st.score, st.steps);
        let x = TagInput { height, score: st.score, steps: st.steps, outcome: st.outcome, fatal: st.fatal,
            final_food: if st.food < 0 { 0xFFFF } else { st.food as u16 }, seed: seed_of(i), body: pack_body(st),
            actions_head: ap[..ap.len().min(2)].to_vec(), stats: g.extra, block_hash: bh, game_hash: gh,
            winning_share_hash: wh, target: tg, share_count: sc, late, handle, prev_ai_id: prev, total_wins_before: wins,
            record_score_before: rs, record_steps_before: rst };
        vecs.push(to_json(&format!("game-{i}"), &x));
    }
    // synthetic edge cases: arbitrary scalars/body/stats, no game consistency required (pure function test)
    for i in 0..600u64 {
        let mut r = Rng::new("tagvec-syn", i);
        let seed = keccak256(&r.bytes32());
        let scores = [0u32, 1, 2, 4, 7, 10, 11, 20, 22, 27, 30, 40, 44, 49, 50, 64, 70, 89, 90, 99, 100, 101, 103, 111];
        let score = if r.below(3) == 0 { scores[r.below(24) as usize] } else { r.below(110) as u32 };
        let stepsv = [0u32, 1, 63, 64, 99, 100, 128, 200, 240, 480, 1000, 1111, 3000, 4096, 6000, 8192, 12600];
        let steps = if r.below(3) == 0 { stepsv[r.below(17) as usize] } else { r.below(5000) as u32 };
        let outcome = (1 + r.below(4)) as u8;
        let fatal = if outcome == 4 { 255 } else { r.below(4) as u8 };
        let len = 3 + r.below(60) as usize;
        let mut body = vec![];
        let mode = r.below(8);
        for k in 0..len {
            let (mut x, mut y) = (r.below(32) as u8, r.below(32) as u8);
            match mode {
                0 => { x = 5; y = (k % 32) as u8 }                       // straight column
                1 => { y = 9; x = (k % 32) as u8 }                       // straight row
                2 => { x = 16 + (k % 3) as u8 % 2; y = 16 + (k % 2) as u8 } // compact centre
                3 => { x = if k % 2 == 0 { 0 } else { 31 }; y = if k % 3 == 0 { 0 } else { 31 } } // four walls
                _ => {}
            }
            body.push(x); body.push(y);
        }
        match r.below(6) { 0 => { body[0] = 0; body[1] = 31 } 1 => { body[0] = 16; body[1] = 17 } 2 => { let n = body.len(); body[n - 2] = body[0] + 1; body[n - 1] = body[1]; } _ => {} }
        let ah = [[0x00u8, 0x00], [0x55, 0x55], [0xAA, 0xAA], [0xFF, 0xFF], [0x1B, 0x1B], [0xE4, 0x00], [0x11, 0x11], [0x44, 0x44], [0x11, 0x10]];
        let actions_head = if r.below(2) == 0 { ah[r.below(9) as usize].to_vec() } else { vec![r.below(256) as u8, r.below(256) as u8] };
        let dryv = [0u32, 40, 41, 99, 100, 199, 200, 999, 1000, 4999, 5000, 12600];
        let stats = Extra {
            longest_dry: if r.below(2) == 0 { dryv[r.below(12) as usize] } else { r.below(300) as u32 },
            longest_straight: [0u16, 24, 25, 29, 30, 31, 100][r.below(7) as usize],
            turns: if r.below(2) == 0 { (steps as u64 * [30u64, 31, 29, 50, 49, 51][r.below(6) as usize] / 100) as u32 } else { r.below(2000) as u32 },
            first_food_step: [0xFFFF_FFFFu32, 1, 3, 4, 29, 30, 31][r.below(7) as usize],
            foods_in_100: [0u16, 7, 8, 9][r.below(4) as usize],
        };
        let (height, bh, gh, wh, tg, sc, late, handle, prev, wins, rs, rst) = chain_ctx(&mut r, i, score, steps);
        let final_food = if r.below(10) == 0 { 0xFFFF } else { r.below(1024) as u16 };
        let x = TagInput { height, score, steps, outcome, fatal, final_food, seed, body, actions_head, stats, block_hash: bh, game_hash: gh,
            winning_share_hash: wh, target: tg, share_count: sc, late, handle, prev_ai_id: prev, total_wins_before: wins,
            record_score_before: rs, record_steps_before: rst };
        vecs.push(to_json(&format!("syn-{i}"), &x));
    }
    let names: Vec<&str> = TAGS.iter().map(|t| t.0).collect();
    let doc = json!({"version": 1, "spec": "HAHA_CHAIN_SPEC v1.2 §9.2 (tag table frozen on 20,000 games, L t210u)", "bitOrder": "bit i = tag i; expected is a big-endian uint256 hex",
        "tags": names, "vectors": vecs});
    std::fs::write(&out, serde_json::to_string(&doc).unwrap()).unwrap();
    eprintln!("wrote {} vectors", doc["vectors"].as_array().unwrap().len());
}
