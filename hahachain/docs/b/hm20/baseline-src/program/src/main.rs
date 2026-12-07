//! HahaChain SP1 guest (spec §5.2). Private input: chainId, chain, height, prevGameHash,
//! programVkey. Plays the canonical step-by-step game of HahaAgent v6 with the compiled-in
//! weights and commits abi.encode(PublicValues).
#![no_main]
sp1_zkvm::entrypoint!(main);

use hahachain_core::pv::{run_block, GuestInput};

pub fn main() {
    let raw = sp1_zkvm::io::read_vec();
    let inp = GuestInput::from_bytes(&raw);
    let out = run_block(&inp, hahachain_core::WEIGHTS);
    sp1_zkvm::io::commit_slice(&out.encoded);
}
