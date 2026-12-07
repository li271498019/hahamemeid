//! HahaChain public values (spec v1.2 §5.2) and the seed chain / gameHash (spec §4.1).
//!
//! v1.2: seeds no longer depend on gameHash. seed_1 = GENESIS_SEED, seed_k = keccak256(abi.encode(
//! DOMAIN_SEED, seed_{k-1}, k)). The guest takes `seed` as a private input and echoes it in the
//! public values; the contract checks it equals the sealed block's seed_k. PublicValues has no
//! prevGameHash.

use crate::game::{pack_actions, pack_body, play, GameResult, MAX_STEPS};
use crate::model::Model;
use crate::{keccak256, MODEL_HASH};
use alloy_sol_types::{sol, SolValue};

sol! {
    struct ExtraStats {
        uint32 longestDry;
        uint16 longestStraight;
        uint32 turns;
        uint32 firstFoodStep;
        uint16 foodsIn100;
    }

    struct PublicValues {
        uint32  version;
        uint256 chainId;
        address chain;
        uint64  height;
        bytes32 seed;
        bytes32 modelHash;
        uint32  maxSteps;
        uint16  score;
        uint16  length;
        uint32  steps;
        uint8   outcome;
        uint8   fatal;
        uint16  finalFood;
        bytes   finalBodyPacked;
        bytes   actionsPacked;
        bytes32 stateRoot;
        bytes32 actionsHash;
        bytes32 gameHash;
        ExtraStats stats;
    }
}

pub const GENESIS_SEED: [u8; 32] = [
    0x98, 0xbd, 0x5f, 0x74, 0xb3, 0xde, 0x60, 0x11, 0x2d, 0x76, 0x3c, 0x48, 0x39, 0x64, 0x60, 0xa0,
    0xd4, 0x31, 0x5f, 0x40, 0x42, 0xe2, 0x8f, 0x16, 0xb9, 0x99, 0xd7, 0x9a, 0x34, 0xf4, 0x02, 0x95,
];

pub const DOMAIN_SEED_TAG: &str = "HAHA_CHAIN_SEED_V1";

pub fn domain(tag: &str) -> [u8; 32] {
    keccak256(tag.as_bytes())
}

fn word_u64(v: u64) -> [u8; 32] {
    let mut w = [0u8; 32];
    w[24..].copy_from_slice(&v.to_be_bytes());
    w
}
fn word_addr(a: &[u8; 20]) -> [u8; 32] {
    let mut w = [0u8; 32];
    w[12..].copy_from_slice(a);
    w
}

/// Next link of the seed chain (spec §4.1): seed_k = keccak256(abi.encode(DOMAIN_SEED, seed_{k-1}, k)), k >= 2.
pub fn next_seed(prev_seed: &[u8; 32], height: u64) -> [u8; 32] {
    let mut b = Vec::with_capacity(96);
    b.extend_from_slice(&domain(DOMAIN_SEED_TAG));
    b.extend_from_slice(prev_seed);
    b.extend_from_slice(&word_u64(height));
    keccak256(&b)
}

/// seed_1 .. seed_to (index 0 is height 1). Depends on nothing but GENESIS_SEED and the height.
pub fn seed_chain(to: u64) -> Vec<[u8; 32]> {
    let mut v = Vec::with_capacity(to as usize);
    let mut s = GENESIS_SEED;
    for k in 1..=to {
        if k >= 2 {
            s = next_seed(&s, k);
        }
        v.push(s);
    }
    v
}

/// seed_k by iterating from genesis (O(k) keccaks; tools only, never run in the guest).
pub fn seed_at(height: u64) -> [u8; 32] {
    assert!(height >= 1, "height >= 1");
    *seed_chain(height).last().unwrap()
}

/// Private guest input (fixed 124-byte layout, big-endian):
/// chainId[32] | chain[20] | height u64 | seed[32] | programVkey[32]
#[derive(Clone, Copy, Debug)]
pub struct GuestInput {
    pub chain_id: [u8; 32],
    pub chain: [u8; 20],
    pub height: u64,
    pub seed: [u8; 32],
    pub program_vkey: [u8; 32],
}

impl GuestInput {
    pub const LEN: usize = 124;
    pub fn to_bytes(&self) -> Vec<u8> {
        let mut b = Vec::with_capacity(Self::LEN);
        b.extend_from_slice(&self.chain_id);
        b.extend_from_slice(&self.chain);
        b.extend_from_slice(&self.height.to_be_bytes());
        b.extend_from_slice(&self.seed);
        b.extend_from_slice(&self.program_vkey);
        b
    }
    pub fn from_bytes(b: &[u8]) -> Self {
        assert_eq!(b.len(), Self::LEN, "input length");
        GuestInput {
            chain_id: b[0..32].try_into().unwrap(),
            chain: b[32..52].try_into().unwrap(),
            height: u64::from_be_bytes(b[52..60].try_into().unwrap()),
            seed: b[60..92].try_into().unwrap(),
            program_vkey: b[92..124].try_into().unwrap(),
        }
    }
}

#[allow(clippy::too_many_arguments)]
pub fn game_hash(
    inp: &GuestInput,
    seed: &[u8; 32],
    state_root: &[u8; 32],
    actions_hash: &[u8; 32],
    score: u64,
    length: u64,
    steps: u64,
    outcome: u64,
    fatal: u64,
) -> [u8; 32] {
    let mut b = Vec::with_capacity(32 * 14);
    b.extend_from_slice(&domain("HAHA_CHAIN_GAME_V1"));
    b.extend_from_slice(&inp.chain_id);
    b.extend_from_slice(&word_addr(&inp.chain));
    b.extend_from_slice(&word_u64(inp.height));
    b.extend_from_slice(seed);
    b.extend_from_slice(&MODEL_HASH);
    b.extend_from_slice(&inp.program_vkey);
    b.extend_from_slice(state_root);
    b.extend_from_slice(actions_hash);
    for v in [score, length, steps, outcome, fatal] {
        b.extend_from_slice(&word_u64(v));
    }
    keccak256(&b)
}

pub struct BlockOutput {
    pub pv: PublicValues,
    pub encoded: Vec<u8>,
    pub game: GameResult,
}

/// The whole guest computation (spec §5.2): play the game for the given `inp.seed` and build
/// PublicValues / gameHash. The seed is NOT derived or checked here (a zkVM program cannot know
/// the chain state); HahaChain.prove checks pv.seed == seed_k of the sealed block. chainId, chain,
/// height and programVkey are bound into gameHash; the contract recomputes gameHash from the
/// decoded fields.
pub fn run_block(inp: &GuestInput, weights: &[u8]) -> BlockOutput {
    assert!(inp.height >= 1, "height >= 1");
    let model_hash = keccak256(weights);
    assert!(model_hash == MODEL_HASH, "weights do not match HahaAgent.modelHash");
    let model = Model::from_blob(weights);
    let game = play(inp.seed, &model, None);
    finish_block(inp, inp.seed, model_hash, game)
}

fn finish_block(inp: &GuestInput, seed: [u8; 32], model_hash: [u8; 32], game: GameResult) -> BlockOutput {
    let st = &game.state;
    let actions_packed = pack_actions(&game.actions);
    let actions_hash = keccak256(&actions_packed);
    let length = st.len() as u64;
    let gh = game_hash(
        inp,
        &seed,
        &game.state_root,
        &actions_hash,
        st.score as u64,
        length,
        st.steps as u64,
        st.outcome as u64,
        st.fatal as u64,
    );
    let ex = game.extra;
    let pv = PublicValues {
        version: 1,
        chainId: alloy_primitives::U256::from_be_bytes(inp.chain_id),
        chain: alloy_primitives::Address::from(inp.chain),
        height: inp.height,
        seed: seed.into(),
        modelHash: model_hash.into(),
        maxSteps: MAX_STEPS,
        score: st.score as u16,
        length: length as u16,
        steps: st.steps,
        outcome: st.outcome,
        fatal: st.fatal,
        finalFood: if st.food < 0 { 0xFFFF } else { st.food as u16 },
        finalBodyPacked: pack_body(st).into(),
        actionsPacked: actions_packed.into(),
        stateRoot: game.state_root.into(),
        actionsHash: actions_hash.into(),
        gameHash: gh.into(),
        stats: ExtraStats {
            longestDry: ex.longest_dry,
            longestStraight: ex.longest_straight,
            turns: ex.turns,
            firstFoodStep: ex.first_food_step,
            foodsIn100: ex.foods_in_100,
        },
    };
    let encoded = pv.abi_encode();
    BlockOutput { pv, encoded, game }
}

