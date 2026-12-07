//! HahaChain core: HahaAgent v6 snake rules (port of `HahaAgent/rules.py`, step-by-step
//! semantics, NO loop fast-forward — spec §3.1) and the integer inference used by
//! `HahaAgent.infer(bytes)` (port of `infer_int.py`, spec §3.3). No floats anywhere.
//!
//! The same crate is compiled into the SP1 guest (riscv64im-succinct-zkvm-elf) and the
//! native host, so native equivalence tests exercise exactly the guest code.

/// SP1 cycle-tracker markers (feature `profile` only; compiled out otherwise).
#[macro_export]
macro_rules! prof {
    (start, $n:literal) => {
        #[cfg(feature = "profile")]
        println!(concat!("cycle-tracker-report-start: ", $n));
    };
    (end, $n:literal) => {
        #[cfg(feature = "profile")]
        println!(concat!("cycle-tracker-report-end: ", $n));
    };
}

pub mod game;
pub mod model;
pub mod pv;
#[cfg(not(target_os = "zkvm"))]
pub mod tags;

use tiny_keccak::{Hasher, Keccak};

pub fn keccak256(data: &[u8]) -> [u8; 32] {
    let mut k = Keccak::v256();
    k.update(data);
    let mut out = [0u8; 32];
    k.finalize(&mut out);
    out
}

pub fn keccak256_parts(parts: &[&[u8]]) -> [u8; 32] {
    let mut k = Keccak::v256();
    for p in parts {
        k.update(p);
    }
    let mut out = [0u8; 32];
    k.finalize(&mut out);
    out
}

/// The packed v6 weights (20,936 bytes). keccak256 == modelHash on chain.
pub static WEIGHTS: &[u8] = include_bytes!("../../weights-int8.bin");

pub const MODEL_HASH: [u8; 32] = [0xd7, 0x75, 0x1b, 0xf5, 0xd8, 0xdb, 0xa1, 0x93, 0xf4, 0xc1, 0x3b, 0xd6, 0x74, 0x0d, 0x05, 0xcf, 0xb1, 0x19, 0x87, 0xef, 0x60, 0x55, 0x0b, 0xe6, 0x7c, 0xc6, 0x75, 0x6c, 0x21, 0x27, 0x65, 0x50];
