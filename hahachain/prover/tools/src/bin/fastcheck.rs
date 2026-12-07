//! Asserts the guest fast paths (encode_fast, logits_swar) equal the reference paths at every
//! step. usage: fastcheck [N=5000] — test-v2 seeds 0..N plus GENESIS_SEED.
use hahachain_core::game::check_fast_paths;
use hahachain_core::model::Model;
use hahachain_core::{keccak256, WEIGHTS};
use rayon::prelude::*;

fn seed_of(i: u64) -> [u8; 32] {
    let mut b = b"haha-greedy-dog-test-v2".to_vec();
    let mut w = [0u8; 32];
    w[24..].copy_from_slice(&i.to_be_bytes());
    b.extend_from_slice(&w);
    keccak256(&b)
}

fn main() {
    let n: u64 = std::env::args().nth(1).and_then(|s| s.parse().ok()).unwrap_or(5000);
    let model = Model::from_blob(WEIGHTS);
    let t = std::time::Instant::now();
    let mut steps: u64 = (0..n).into_par_iter().map(|i| check_fast_paths(seed_of(i), &model) as u64).sum();
    steps += check_fast_paths(keccak256(b"haha.meme"), &model) as u64;
    println!("fastcheck OK: {} games, {} steps, 0 mismatches ({:.1}s)", n + 1, steps, t.elapsed().as_secs_f64());
}
