//! Four-way equivalence game vectors for Foundry (§13.6).
//!
//! usage (from prover/):
//!   game-vectors --out-dir fixtures/game-vectors
//!   vectors games --out-dir fixtures/game-vectors
//!
//! Writes:
//!   meta.json                  placeholder bindings + file list
//!   testv2-000-499.json        test-v2 seeds 0..=499 (explicit seed, height=1)
//!   testv2-500-999.json        test-v2 seeds 500..=999
//!   chain-1-32.json            games at heights 1..=32 of the v1.2 seed chain (seed_1=keccak256("haha.meme"))
//!   seed-chain-1-100.json      seed_1..seed_100 (v1.2: seed_k = keccak256(abi.encode(DOMAIN_SEED, seed_{k-1}, k)))
//!   steps.json                 per-step checkpoints for 20 games (obs hash + raw obs, 4 logits, actions)
//!
//! No SP1 proving. Uses the exact guest crate natively.

use alloy_sol_types::SolValue;
use hahachain_core::game::play;
use hahachain_core::keccak256;
use hahachain_core::model::argmax;
use hahachain_core::pv::{
    game_hash, next_seed, run_block, seed_chain, GuestInput, PublicValues, DOMAIN_SEED_TAG, GENESIS_SEED,
};
use hahachain_core::{MODEL_HASH, WEIGHTS};
use serde_json::{json, Value};
use std::fs;
use std::path::Path;

/// Current SP1 guest programVkey (haha-prove vkey). Used only inside gameHash.
/// Must match HahaChain's immutable PROGRAM_VKEY when testing finalize-with-proof;
/// gameHash-only tests just need the same constant as this file.
const DEFAULT_VKEY: &str = "002bda8985ecbcab43e991a60c567a44e6eb85314ef49807268e6eed85d1d432";
const DEFAULT_CHAIN: &str = "000000000000000000000000000000000000c0de";
const TAG: &[u8] = b"haha-greedy-dog-test-v2";

fn h32(s: &str) -> [u8; 32] {
    let s = s.trim().trim_start_matches("0x");
    hex::decode(s).unwrap().try_into().expect("32 bytes")
}
fn h20(s: &str) -> [u8; 20] {
    let s = s.trim().trim_start_matches("0x");
    hex::decode(s).unwrap().try_into().expect("20 bytes")
}
fn hx(b: &[u8]) -> String {
    format!("0x{}", hex::encode(b))
}
fn cid(n: u64) -> [u8; 32] {
    let mut w = [0u8; 32];
    w[24..].copy_from_slice(&n.to_be_bytes());
    w
}
fn testv2_seed(i: u64) -> [u8; 32] {
    let mut b = TAG.to_vec();
    let mut w = [0u8; 32];
    w[24..].copy_from_slice(&i.to_be_bytes());
    b.extend_from_slice(&w);
    keccak256(&b)
}

fn inp(chain_id: u64, chain: [u8; 20], vkey: [u8; 32], height: u64, seed: [u8; 32]) -> GuestInput {
    GuestInput {
        chain_id: cid(chain_id),
        chain,
        height,
        seed,
        program_vkey: vkey,
    }
}

fn game_json(id: &str, corpus: &str, seed_mode: &str, seed_index: Value, _inp: &GuestInput, encoded: &[u8], pv: &PublicValues) -> Value {
    json!({
        "id": id,
        "corpus": corpus,
        "seedMode": seed_mode, // "explicit" | "chained"
        "seedIndex": seed_index,
        "height": pv.height,
        "seed": hx(pv.seed.as_slice()),
        "score": pv.score,
        "length": pv.length,
        "steps": pv.steps,
        "outcome": pv.outcome,
        "fatal": pv.fatal,
        "finalFood": pv.finalFood,
        "stateRoot": hx(pv.stateRoot.as_slice()),
        "actionsHash": hx(pv.actionsHash.as_slice()),
        "gameHash": hx(pv.gameHash.as_slice()),
        "stats": {
            "longestDry": pv.stats.longestDry,
            "longestStraight": pv.stats.longestStraight,
            "turns": pv.stats.turns,
            "firstFoodStep": pv.stats.firstFoodStep,
            "foodsIn100": pv.stats.foodsIn100
        },
        "finalBodyPacked": hx(&pv.finalBodyPacked),
        "actionsPacked": hx(&pv.actionsPacked),
        "publicValues": hx(encoded),
    })
}

fn file_doc(placeholder: &Value, games: Vec<Value>) -> Value {
    json!({
        "version": 1,
        "spec": "HAHA_CHAIN_SPEC v1.2 §13.6",
        "placeholder": placeholder,
        "count": games.len(),
        "games": games,
    })
}

fn verify_game(inp: &GuestInput, encoded: &[u8], pv: &PublicValues) {
    let dec = PublicValues::abi_decode(encoded).expect("abi decode publicValues");
    assert_eq!(dec.gameHash, pv.gameHash, "roundtrip gameHash");
    assert_eq!(dec.score, pv.score);
    assert_eq!(dec.steps, pv.steps);
    let gh = game_hash(
        inp,
        pv.seed.as_slice().try_into().unwrap(),
        pv.stateRoot.as_slice().try_into().unwrap(),
        pv.actionsHash.as_slice().try_into().unwrap(),
        pv.score as u64,
        pv.length as u64,
        pv.steps as u64,
        pv.outcome as u64,
        pv.fatal as u64,
    );
    assert_eq!(gh, pv.gameHash.0, "recomputed gameHash");
    assert_eq!(keccak256(&pv.actionsPacked), pv.actionsHash.0);
    assert_eq!(pv.length as usize, 3 + pv.score as usize);
    assert_eq!(pv.modelHash.0, MODEL_HASH);
}

fn arg(args: &[String], name: &str, default: &str) -> String {
    args.windows(2)
        .find(|w| w[0] == name)
        .map(|w| w[1].clone())
        .unwrap_or_else(|| default.to_string())
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    // allow being invoked as `vectors games ...`
    let args: Vec<String> = if args.get(1).map(|s| s.as_str()) == Some("games") {
        let mut v = vec![args[0].clone()];
        v.extend(args.iter().skip(2).cloned());
        v
    } else {
        args
    };
    let out_dir = arg(&args, "--out-dir", "fixtures/game-vectors");
    let vkey = h32(&arg(&args, "--vkey", DEFAULT_VKEY));
    let chain = h20(&arg(&args, "--chain", DEFAULT_CHAIN));
    let chain_id: u64 = arg(&args, "--chain-id", "56").parse().unwrap();
    let chain_to: u64 = arg(&args, "--chain-to", "32").parse().unwrap();
    let every: u32 = arg(&args, "--every", "20").parse().unwrap();
    fs::create_dir_all(&out_dir).unwrap();

    let placeholder = json!({
        "chainId": chain_id,
        "chain": hx(&chain),
        "programVkey": hx(&vkey),
        "note": "PLACEHOLDER bindings used for gameHash (not a deployed HahaChain). v1.2 (no prevGameHash). For test-v2 games seedMode=explicit: height=1 but seed is the test-v2 seed, NOT seed_1=GENESIS_SEED. For the genesis chain seedMode=chained: seed_1=keccak256(\"haha.meme\"), seed_k=keccak256(abi.encode(DOMAIN_SEED, seed_{k-1}, k)) (independent of every game). Recompute gameHash in Solidity with the same programVkey."
    });

    // ---- test-v2 0..=999 ----
    let mut t0 = std::time::Instant::now();
    let mut all_testv2 = Vec::with_capacity(1000);
    for i in 0..1000u64 {
        let ginp = inp(chain_id, chain, vkey, 1, testv2_seed(i));
        let o = run_block(&ginp, WEIGHTS);
        verify_game(&ginp, &o.encoded, &o.pv);
        all_testv2.push(game_json(&format!("testv2-{i}"), "testv2", "explicit", json!(i), &ginp, &o.encoded, &o.pv));
    }
    eprintln!("testv2 0..=999: {:.2}s", t0.elapsed().as_secs_f64());

    let (a, b) = all_testv2.split_at(500);
    fs::write(Path::new(&out_dir).join("testv2-000-499.json"), serde_json::to_string(&file_doc(&placeholder, a.to_vec())).unwrap()).unwrap();
    fs::write(Path::new(&out_dir).join("testv2-500-999.json"), serde_json::to_string(&file_doc(&placeholder, b.to_vec())).unwrap()).unwrap();

    // ---- genesis chain 1..=chain_to ----
    t0 = std::time::Instant::now();
    let seeds = seed_chain(chain_to.max(100));
    let mut chain_games = vec![];
    for h in 1..=chain_to {
        let ginp = inp(chain_id, chain, vkey, h, seeds[(h - 1) as usize]);
        let o = run_block(&ginp, WEIGHTS);
        verify_game(&ginp, &o.encoded, &o.pv);
        if h == 1 {
            assert_eq!(o.pv.seed.0, GENESIS_SEED, "height 1 seed is GENESIS_SEED");
        }
        chain_games.push(game_json(&format!("chain-{h}"), "genesis-chain", "chained", Value::Null, &ginp, &o.encoded, &o.pv));
    }
    eprintln!("chain 1..={chain_to}: {:.2}s", t0.elapsed().as_secs_f64());
    fs::write(Path::new(&out_dir).join(format!("chain-1-{chain_to}.json")), serde_json::to_string(&file_doc(&placeholder, chain_games.clone())).unwrap()).unwrap();

    // ---- seed chain vectors (heights 1..=100): independent of any game ----
    {
        let mut rows = vec![];
        for (i, sd) in seeds.iter().take(100).enumerate() {
            let k = i as u64 + 1;
            if k >= 2 {
                assert_eq!(*sd, next_seed(&seeds[i - 1], k));
            }
            rows.push(json!({"height": k, "seed": hx(sd)}));
        }
        assert_eq!(seeds[0], GENESIS_SEED);
        let doc = json!({
            "version": 1,
            "spec": "HAHA_CHAIN_SPEC v1.2 §4.1 / §13.6",
            "genesisSeed": hx(&GENESIS_SEED),
            "domainSeed": hx(&hahachain_core::pv::domain(DOMAIN_SEED_TAG)),
            "domainSeedPreimage": DOMAIN_SEED_TAG,
            "formula": "seed_1 = GENESIS_SEED = keccak256(\"haha.meme\"); seed_k = keccak256(abi.encode(DOMAIN_SEED, seed_{k-1}, k)) for k >= 2 (abi.encode(bytes32,bytes32,uint256) = 96 bytes)",
            "count": rows.len(),
            "seeds": rows,
        });
        fs::write(Path::new(&out_dir).join("seed-chain-1-100.json"), serde_json::to_string_pretty(&doc).unwrap()).unwrap();
    }

    // ---- per-step checkpoints (20 games) ----
    let model = hahachain_core::model::Model::from_blob(WEIGHTS);
    // 18 test-v2 (includes all 10 loop-fast-forward disagreement seeds) + chain heights 1 and 3.
    let mut step_docs = vec![];
    for (id, seed, height, _unused) in {
        let tv: [u64; 18] = [0, 3, 6, 9, 15, 42, 50, 84, 99, 230, 402, 498, 604, 638, 682, 713, 899, 925];
        let mut v: Vec<(String, [u8; 32], u64, [u8; 32])> = tv
            .into_iter()
            .map(|i| (format!("testv2-{i}"), testv2_seed(i), 1u64, [0u8; 32]))
            .collect();
        for &h in &[1u64, 3] {
            let g = chain_games.iter().find(|g| g["height"] == h).unwrap();
            v.push((format!("chain-{h}"), h32(g["seed"].as_str().unwrap()), h, [0u8; 32]));
        }
        v
    } {
        let mut cap_rows: Vec<Value> = vec![];
        let mut cap_last: Option<(u32, Vec<u8>, [i64; 4], u8, u8)> = None;
        let ev = every;
        let mut hook = |s: u32, obs: &[i8; 153], y: &[i64; 4], world: u8| {
            let ob: Vec<u8> = obs.iter().map(|&x| x as u8).collect();
            let rel = argmax(y);
            cap_last = Some((s, ob.clone(), *y, rel, world));
            if s % ev == 0 {
                cap_rows.push(json!({
                    "step": s,
                    "obs": hx(&ob),
                    "obsHash": hx(&keccak256(&ob)),
                    "logits": [y[0].to_string(), y[1].to_string(), y[2].to_string(), y[3].to_string()],
                    "rel": rel,
                    "world": world,
                }));
            }
        };
        let g = play(seed, &model, Some(&mut hook));
        if let Some((s, ob, y, rel, world)) = cap_last {
            if s % ev != 0 {
                cap_rows.push(json!({
                    "step": s,
                    "obs": hx(&ob),
                    "obsHash": hx(&keccak256(&ob)),
                    "logits": [y[0].to_string(), y[1].to_string(), y[2].to_string(), y[3].to_string()],
                    "rel": rel,
                    "world": world,
                }));
            }
        }
        step_docs.push(json!({
            "id": id,
            "corpus": if id.starts_with("chain") { "genesis-chain" } else { "testv2" },
            "seedMode": if id.starts_with("chain") { "chained" } else { "explicit" },
            "height": height,
            "seed": hx(&seed),
            "steps": g.state.steps,
            "score": g.state.score,
            "outcome": g.state.outcome,
            "nCheckpoints": cap_rows.len(),
            "checkpoints": cap_rows,
        }));
        eprintln!("steps {id}: {} checkpoints, {} game steps", step_docs.last().unwrap()["nCheckpoints"], g.state.steps);
    }

    let steps_doc = json!({
        "version": 1,
        "spec": "HAHA_CHAIN_SPEC v1.2 §13.6",
        "placeholder": placeholder,
        "every": every,
        "obsEncoding": "153 signed int8 packed as raw bytes (two's complement); obsHash = keccak256(obs). Feed obs to HahaAgent.infer(bytes) (ABI: 153-byte payload). rel = argmax of logits (tie = lowest index); world = (facing + rel) & 3.",
        "count": step_docs.len(),
        "games": step_docs,
    });
    fs::write(Path::new(&out_dir).join("steps.json"), serde_json::to_string(&steps_doc).unwrap()).unwrap();

    let meta = json!({
        "version": 1,
        "spec": "HAHA_CHAIN_SPEC v1.2 §13.6",
        "placeholder": placeholder,
        "regenerate": "from prover/:  cargo run --release -p hahachain-tools --bin vectors -- games --out-dir fixtures/game-vectors",
        "files": [
            {"path": "testv2-000-499.json", "corpus": "testv2", "games": 500, "seedMode": "explicit"},
            {"path": "testv2-500-999.json", "corpus": "testv2", "games": 500, "seedMode": "explicit"},
            {"path": format!("chain-1-{chain_to}.json"), "corpus": "genesis-chain", "games": chain_to, "seedMode": "chained"},
            {"path": "seed-chain-1-100.json", "corpus": "seed-chain", "games": 0, "seedMode": "chained"},
            {"path": "steps.json", "corpus": "checkpoints", "games": 20, "every": every}
        ],
        "modelHash": hx(&MODEL_HASH),
        "genesisSeed": hx(&GENESIS_SEED),
        "testv2Tag": "haha-greedy-dog-test-v2",
        "loopDisagreeSeeds": [84, 230, 402, 498, 604, 638, 682, 713, 899, 925],
    });
    fs::write(Path::new(&out_dir).join("meta.json"), serde_json::to_string_pretty(&meta).unwrap()).unwrap();
    eprintln!("wrote {out_dir}");
}

