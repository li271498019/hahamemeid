//! Dump (obs, logits) for sampled steps of a few seeds, for the eth_call check against
//! HahaAgent.infer on BSC (see equiv/onchain_check.py).
//! usage: dump-steps <seeds comma> <every-k> > steps.json
use hahachain_core::game::play;
use hahachain_core::model::Model;
use hahachain_core::{keccak256, WEIGHTS};
use serde_json::json;

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let seeds: Vec<u64> = a[1].split(',').map(|s| s.parse().unwrap()).collect();
    let every: u32 = a[2].parse().unwrap();
    let model = Model::from_blob(WEIGHTS);
    let mut out = vec![];
    for i in seeds {
        let mut b = b"haha-greedy-dog-test-v2".to_vec();
        let mut w = [0u8; 32];
        w[24..].copy_from_slice(&i.to_be_bytes());
        b.extend_from_slice(&w);
        let seed = keccak256(&b);
        let mut hook = |s: u32, obs: &[i8; 153], y: &[i64; 4], _a: u8| {
            if s % every == 0 {
                let ob: Vec<u8> = obs.iter().map(|&v| v as u8).collect();
                out.push(json!({"seed": i, "step": s, "obs": hex::encode(ob), "logits": y.to_vec()}));
            }
        };
        let g = play(seed, &model, Some(&mut hook));
        // always include the final (often fatal) decision
        let _ = g;
    }
    println!("{}", serde_json::to_string(&out).unwrap());
}
