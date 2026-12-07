# hahachain/prover — SP1 v6.1.0 guest + host (B, milestone M1)

Proves one HahaChain block (spec v1.2): take the block's `seed_k` as a private input (the seed chain
`seed_1 = keccak256("haha.meme")`, `seed_k = keccak256(abi.encode(DOMAIN_SEED, seed_{k-1}, k))` depends on nothing else, spec §4.1),
play the canonical step-by-step HahaAgent v6 game (spec §3.1, no loop fast-forward) with the compiled-in weights
(keccak = modelHash `0xd7751bf5…6550`), and commit `abi.encode(PublicValues)` (spec §5.2, no `prevGameHash`).
HahaChain.prove checks `pv.seed == seed_k` of the sealed block; blocks can be proven in any order, any time.

## Build
```
curl -L https://sp1up.succinct.xyz | bash && sp1up -v v6.1.0      # needs rustup
apt-get install protobuf-compiler clang libclang-dev              # + Go for native-gnark
cargo build --release -p hahachain-script                         # builds guest ELF too
CARGO_TARGET_DIR=target-tools cargo build --release -p hahachain-tools   # native tools, no SP1
```
Cargo.lock pins every `sp1-*` / `slop-*` crate to 6.1.0 (must match the BSC v6.1.0 verifier).

## Use
```
./target-tools/release/equiv 1000            # native equivalence vs Python refs (equiv/*.json)
./target-tools/release/vectors equiv/test-vectors.json
./target-tools/release/dump-steps 0,84,230 20 > s.json && python equiv/onchain_check.py s.json out.json
SP1_PROVER=cpu ./target/release/haha-prove execute --from 1 --to 100 --out m.json
source lowmem.env.example && ./target/release/haha-prove prove --height 81 --mode core|compressed|groth16 --out p.json   # height -> seed via the seed chain; any height is independent
python equiv/verify_onchain.py p.json r.json  # read-only eth_call to SP1 Groth16 verifier on BSC
```
`--chain` / `--chain-id` are placeholders until D deploys HahaChain; `programVkey` is taken from SP1 setup and fed to
the guest as private input (a program cannot embed its own vkey); the contract recomputes `gameHash` with its
immutable `PROGRAM_VKEY`, so a wrong value cannot pass.

## Tags (spec §9.2)
- Rust: `lib/src/tags.rs` (`tags::compute`), table `lib/src/tag_table.rs` (generated from `web/js/hahachain-tags.js`); excluded from the guest (`cfg(not(target_os="zkvm"))`) so the programVkey is unaffected.
- JS: `equiv/tags.mjs` (standalone, own keccak). Vectors: `fixtures/tag-vectors.json` (`target-tools/release/tagvec out.json`).
- Weights/groups frozen on 20,000 games (spec v1.2 §9.2, L t210u): `measurements/tag_analysis_20000.json` → `web-tools/gen_tags_js.py` → `web/js/hahachain-tags.js` → `python tools/gen_tag_table.py ../web/js/hahachain-tags.js > lib/src/tag_table.rs`.
- Seed chain (v1.2): `python equiv/seed_chain_ref.py` (Python rules.py replay of heights 1–32 + seed chain 1–100) and `node equiv/seed_chain.mjs fixtures/game-vectors/seed-chain-1-100.json`.
- Checks: `node equiv/check_tags.mjs fixtures/tag-vectors.json [../web/js/hahachain-tags.js]`; `python equiv/check_tags.py fixtures/tag-vectors.json ../tools/tagdefs.py equiv/data/tagfacts1000.json`.

Native checks need `equiv/py_ref_1000.json` (generate with `python equiv/py_ref_dump.py`, which imports `HahaAgent/rules.py` + `infer_int.py` from the repo root `HahaAgent/`, or set `HAHAAGENT_DIR`).

Interface for the contracts: `../docs/prover-interface.md`. Measurements: `M1_NOTES.md`.
