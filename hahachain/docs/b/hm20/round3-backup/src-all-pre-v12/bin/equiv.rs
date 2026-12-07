//! Native equivalence: run test-v2 seeds with the exact guest crate (hahachain-core) and compare
//! against the Python reference dumps (rules.py + infer_int.py, step-by-step, detect_loop=False).
//!
//! usage (from prover/): equiv [N]   — needs equiv/data/{literal1000,tagfacts1000}.json and equiv/py_ref_1000.json (equiv/py_ref_dump.py)
use hahachain_core::game::{pack_actions, pack_body, play};
use hahachain_core::model::Model;
use hahachain_core::{keccak256, keccak256_parts, WEIGHTS};
use rayon::prelude::*;
use serde_json::{json, Value};
use std::fs;

const TAG: &[u8] = b"haha-greedy-dog-test-v2";
/// run from the prover/ directory, or set HAHACHAIN_PROVER_DIR
fn base() -> String { std::env::var("HAHACHAIN_PROVER_DIR").unwrap_or_else(|_| ".".into()) }

fn seed_of(i: u64) -> [u8; 32] {
    let mut b = TAG.to_vec();
    let mut w = [0u8; 32];
    w[24..].copy_from_slice(&i.to_be_bytes());
    b.extend_from_slice(&w);
    keccak256(&b)
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let base_dir = base();
    let n: u64 = args.get(1).and_then(|s| s.parse().ok()).unwrap_or(1000);
    assert_eq!(hex::encode(keccak256(WEIGHTS)), "d7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550");
    let model = Model::from_blob(WEIGHTS);
    let t0 = std::time::Instant::now();
    let rows: Vec<Value> = (0..n)
        .into_par_iter()
        .map(|i| {
            let mut tr = [0u8; 32];
            let mut hook = |_s: u32, obs: &[i8; 153], y: &[i64; 4], _a: u8| {
                assert_eq!(*y, model.logits_ref(obs), "fast inference != reference inference");
                let ob: Vec<u8> = obs.iter().map(|&v| v as u8).collect();
                let mut lg = Vec::with_capacity(32);
                for v in y {
                    lg.extend_from_slice(&v.to_be_bytes());
                }
                tr = keccak256_parts(&[&tr, &ob, &lg]);
            };
            let g = play(seed_of(i), &model, Some(&mut hook));
            let st = &g.state;
            let ex = g.extra;
            json!({
                "i": i, "score": st.score, "length": st.len(), "steps": st.steps, "outcome": st.outcome,
                "fatal": st.fatal, "food": st.food,
                "stateRoot": hex::encode(g.state_root),
                "actionsHash": hex::encode(keccak256(&pack_actions(&g.actions))),
                "nActs": g.actions.len(), "traceHash": hex::encode(tr),
                "bodyHash": hex::encode(keccak256(&pack_body(st))),
                "longest_dry": ex.longest_dry, "longest_straight": ex.longest_straight, "turns": ex.turns,
                "first_food": if ex.first_food_step == u32::MAX { Value::Null } else { json!(ex.first_food_step) },
                "foods100": ex.foods_in_100,
            })
        })
        .collect();
    let el = t0.elapsed().as_secs_f64();
    let total_steps: u64 = rows.iter().map(|r| r["steps"].as_u64().unwrap()).sum();
    eprintln!("native: {} games, {} steps, {:.2}s ({:.1} us/step/thread-pool)", n, total_steps, el, el * 1e6 / total_steps as f64);
    fs::write(format!("{base_dir}/equiv/rust_native_{n}.json"), serde_json::to_string(&rows).unwrap()).unwrap();

    let mut report = serde_json::Map::new();
    // 1) literal1000.json : [i, score, steps, outcome]
    let lit: Value = serde_json::from_str(&fs::read_to_string(format!("{base_dir}/equiv/data/literal1000.json")).unwrap()).unwrap();
    let mut mism = vec![];
    let mut cmp = 0;
    for r in lit["rows"].as_array().unwrap() {
        let i = r[0].as_u64().unwrap();
        if i >= n { continue; }
        let me = &rows[i as usize];
        cmp += 1;
        if me["score"] != r[1] || me["steps"] != r[2] || me["outcome"] != r[3] {
            mism.push(json!({"i": i, "py": r, "rust": [me["score"], me["steps"], me["outcome"]]}));
        }
    }
    eprintln!("literal1000 (score,steps,outcome): compared {cmp}, mismatches {}", mism.len());
    report.insert("literal1000".into(), json!({"compared": cmp, "mismatches": mism}));
    // 2) tagfacts1000.json : extras
    if let Ok(s) = fs::read_to_string(format!("{base_dir}/equiv/data/tagfacts1000.json")) {
        let tf: Value = serde_json::from_str(&s).unwrap();
        let mut mism = vec![];
        let mut cmp = 0;
        for r in tf.as_array().unwrap() {
            let i = r["i"].as_u64().unwrap();
            if i >= n { continue; }
            let me = &rows[i as usize];
            cmp += 1;
            for k in ["score", "steps", "outcome", "fatal", "longest_dry", "longest_straight", "turns", "first_food", "foods100", "food"] {
                if me[k] != r[k] {
                    mism.push(json!({"i": i, "field": k, "py": r[k], "rust": me[k]}));
                }
            }
        }
        eprintln!("tagfacts1000 (ExtraStats etc): compared {cmp}, field mismatches {}", mism.len());
        report.insert("tagfacts1000".into(), json!({"compared": cmp, "mismatches": mism}));
    }
    // 3) py_ref_1000.json : stateRoot, actionsHash, traceHash (all 153 inputs + 4 logits of every step)
    if let Ok(s) = fs::read_to_string(format!("{base_dir}/equiv/py_ref_1000.json")) {
        let pr: Value = serde_json::from_str(&s).unwrap();
        let mut mism = vec![];
        let mut cmp = 0;
        for r in pr.as_array().unwrap() {
            let i = r["i"].as_u64().unwrap();
            if i >= n { continue; }
            let me = &rows[i as usize];
            cmp += 1;
            for k in ["score", "length", "steps", "outcome", "fatal", "food", "stateRoot", "actionsHash", "nActs", "traceHash", "bodyHash"] {
                if me[k] != r[k] {
                    mism.push(json!({"i": i, "field": k, "py": r[k], "rust": me[k]}));
                }
            }
        }
        eprintln!("py_ref (stateRoot/actionsHash/per-step trace): compared {cmp}, field mismatches {}", mism.len());
        report.insert("py_ref".into(), json!({"compared": cmp, "mismatches": mism}));
    } else {
        eprintln!("py_ref_1000.json not ready yet");
    }
    report.insert("n".into(), json!(n));
    report.insert("total_steps".into(), json!(total_steps));
    report.insert("native_seconds".into(), json!(el));
    fs::write(format!("{base_dir}/equiv/equiv_report_{n}.json"), serde_json::to_string_pretty(&report).unwrap()).unwrap();
}
