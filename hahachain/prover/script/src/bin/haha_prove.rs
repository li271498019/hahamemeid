//! HahaChain prover CLI (M1 prototype).
//!
//!   haha-prove chain   --to N                      native: play heights 1..N on the seed chain (v1.2), print steps/score
//!   haha-prove execute --from A --to B             SP1 execute (no proof) for heights A..B; cycles + PV check
//!   haha-prove prove   --height H --mode core|compressed|groth16|plonk
//!
//! Binding parameters (chainId, HahaChain address) are placeholders for the prototype; the real
//! HahaChain address is only known after D deploys. programVkey comes from the SP1 setup.
use alloy_sol_types::SolValue;
use clap::{Parser, Subcommand};
use hahachain_core::pv::{run_block, seed_chain, GuestInput, PublicValues};
use hahachain_core::WEIGHTS;
use serde_json::json;
use sp1_sdk::{
    blocking::{ProveRequest, Prover, ProverClient},
    include_elf, Elf, HashableKey, ProvingKey, SP1Stdin,
};
use std::time::Instant;

const ELF: Elf = include_elf!("hahachain-program");

#[derive(Parser)]
struct Cli {
    /// uint256 chain id bound into the proof (56 = BSC mainnet)
    #[arg(long, default_value_t = 56)]
    chain_id: u64,
    /// HahaChain contract address (placeholder until deployed)
    #[arg(long, default_value = "0x000000000000000000000000000000000000c0de")]
    chain: String,
    /// override program vkey (bytes32 hex) for native-only commands; default = real SP1 vkey
    #[arg(long)]
    vkey: Option<String>,
    #[command(subcommand)]
    cmd: Cmd,
}

#[derive(Subcommand)]
enum Cmd {
    Chain { #[arg(long)] to: u64 },
    Execute { #[arg(long, default_value_t = 1)] from: u64, #[arg(long)] to: u64, #[arg(long, default_value = "")] out: String },
    Prove { #[arg(long)] height: u64, #[arg(long, default_value = "core")] mode: String, #[arg(long, default_value = "")] out: String },
    Vkey,
}

fn h32(s: &str) -> [u8; 32] {
    hex::decode(s.trim_start_matches("0x")).unwrap().try_into().unwrap()
}

fn input(cli: &Cli, vkey: [u8; 32], height: u64, seed: [u8; 32]) -> GuestInput {
    let mut cid = [0u8; 32];
    cid[24..].copy_from_slice(&cli.chain_id.to_be_bytes());
    GuestInput {
        chain_id: cid,
        chain: hex::decode(cli.chain.trim_start_matches("0x")).unwrap().try_into().unwrap(),
        height,
        seed,
        program_vkey: vkey,
    }
}

/// Native walk over heights from..=to on the v1.2 seed chain (seed_k depends only on GENESIS_SEED
/// and k, so every height is independent of the others' games).
fn walk(cli: &Cli, vkey: [u8; 32], from: u64, to: u64) -> Vec<(GuestInput, PublicValues, Vec<u8>)> {
    let seeds = seed_chain(to);
    let mut v = vec![];
    for h in from..=to {
        let inp = input(cli, vkey, h, seeds[(h - 1) as usize]);
        let o = run_block(&inp, WEIGHTS);
        v.push((inp, o.pv, o.encoded));
    }
    v
}

fn main() {
    sp1_sdk::utils::setup_logger();
    let cli = Cli::parse();
    let client = ProverClient::from_env();
    let t = Instant::now();
    let pk = client.setup(ELF).expect("setup");
    let vk = pk.verifying_key().clone();
    let real_vkey = h32(&vk.bytes32());
    eprintln!("setup {:.1}s, programVkey {}", t.elapsed().as_secs_f64(), vk.bytes32());
    let vkey = cli.vkey.as_deref().map(h32).unwrap_or(real_vkey);
    match &cli.cmd {
        Cmd::Vkey => println!("{}", vk.bytes32()),
        Cmd::Chain { to } => {
            for (inp, pv, _) in walk(&cli, vkey, 1, *to) {
                println!("{} steps={} score={} outcome={} gameHash=0x{}", inp.height, pv.steps, pv.score, pv.outcome, hex::encode(pv.gameHash));
            }
        }
        Cmd::Execute { from, to, out } => {
            let blocks = walk(&cli, vkey, *from, *to);
            let mut rows = vec![];
            for (inp, pv, enc) in blocks.into_iter() {
                let mut stdin = SP1Stdin::new();
                stdin.write_vec(inp.to_bytes());
                let t = Instant::now();
                let (output, report) = client.execute(ELF, stdin).run().expect("execute");
                let secs = t.elapsed().as_secs_f64();
                let cycles = report.total_instruction_count();
                let same = output.as_slice() == enc.as_slice();
                let dec = PublicValues::abi_decode(output.as_slice()).expect("decode");
                assert_eq!(dec.gameHash, pv.gameHash);
                let row = json!({"height": inp.height, "seed": format!("0x{}", hex::encode(inp.seed)), "steps": pv.steps, "score": pv.score, "outcome": pv.outcome,
                    "cycles": cycles, "cycles_per_step": cycles as f64 / (pv.steps.max(1) as f64),
                    "exec_seconds": secs, "pv_bytes": output.as_slice().len(), "pv_equal_native": same,
                    "gameHash": format!("0x{}", hex::encode(pv.gameHash))});
                println!("{row}");
                if !report.cycle_tracker.is_empty() {
                    let mut ct: Vec<_> = report.cycle_tracker.iter().collect();
                    ct.sort();
                    let per: Vec<_> = ct.iter().map(|(k, v)| json!({"name": k, "cycles": v, "per_step": **v as f64 / pv.steps.max(1) as f64})).collect();
                    println!("{}", json!({"height": inp.height, "cycle_tracker": per}));
                }
                rows.push(row);
                assert!(same, "guest output != native output");
            }
            if !out.is_empty() {
                std::fs::write(out, serde_json::to_string_pretty(&rows).unwrap()).unwrap();
            }
        }
        Cmd::Prove { height, mode, out } => {
            let blocks = walk(&cli, vkey, *height, *height);
            let (inp, pv, enc) = blocks.last().unwrap().clone();
            eprintln!("height {} steps {} score {} outcome {}", inp.height, pv.steps, pv.score, pv.outcome);
            let mut stdin = SP1Stdin::new();
            stdin.write_vec(inp.to_bytes());
            let (_, report) = client.execute(ELF, stdin.clone()).run().expect("execute");
            let cycles = report.total_instruction_count();
            let t = Instant::now();
            let req = client.prove(&pk, stdin);
            let proof = match mode.as_str() {
                "core" => req.core().run(),
                "compressed" => req.compressed().run(),
                "groth16" => req.groth16().run(),
                "plonk" => req.plonk().run(),
                _ => panic!("mode"),
            }
            .expect("prove");
            let prove_s = t.elapsed().as_secs_f64();
            let t2 = Instant::now();
            client.verify(&proof, &vk, None).expect("verify");
            let verify_s = t2.elapsed().as_secs_f64();
            assert_eq!(proof.public_values.as_slice(), enc.as_slice());
            let bytes = if mode == "groth16" || mode == "plonk" { format!("0x{}", hex::encode(proof.bytes())) } else { String::new() };
            let row = json!({"height": inp.height, "steps": pv.steps, "score": pv.score, "cycles": cycles, "mode": mode,
                "prove_seconds": prove_s, "verify_seconds": verify_s, "vkey": vk.bytes32(),
                "publicValues": format!("0x{}", hex::encode(&enc)), "proof": bytes});
            println!("{}", json!({"height": inp.height, "steps": pv.steps, "cycles": cycles, "mode": mode, "prove_seconds": prove_s, "verify_seconds": verify_s}));
            if !out.is_empty() {
                std::fs::write(out, serde_json::to_string_pretty(&row).unwrap()).unwrap();
                if mode == "core" || mode == "compressed" {
                    proof.save(format!("{out}.bin")).ok();
                }
            }
        }
    }
}
