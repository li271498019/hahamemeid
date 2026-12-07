# HahaChain M1 prover prototype — working notes (B)

Checkpointed as work progresses. Times in Asia/Shanghai (UTC+8).

## Toolchain (2026-12-05)
- SP1 `cargo-prove` v6.1.0 (sp1up -v v6.1.0), rustup stable 1.100.1 + `succinct` toolchain (rustc 1.93.0-dev), target riscv64im-succinct-zkvm-elf.
- All `sp1-*` and `slop-*` crates pinned to **6.1.0** in Cargo.lock (cargo otherwise resolves internals to 6.10.0 → different recursion/Groth16 circuit, incompatible with the BSC v6.1.0 verifier). Do not `cargo update` blindly.
- tiny-keccak patched with `sp1-patches/tiny-keccak` tag `patch-2.0.2-sp1-6.0.0` (keccak precompile).
- Box deps installed: protobuf-compiler, clang/libclang-dev (gnark FFI bindgen). Go 1.27 present (native-gnark).

## Layout
- `lib/` hahachain-core: rules port (`game.rs`), inference (`model.rs`), PublicValues + seed/gameHash (`pv.rs`). Shared by guest and host.
- `program/` SP1 guest. Input: 124-byte fixed layout chainId[32]|chain[20]|height u64|prevGameHash[32]|programVkey[32].
- `script/` host `haha-prove` (chain / execute / prove --mode core|compressed|groth16|plonk).
- `tools/` native tools without SP1 deps: `equiv`, `dump-steps`, `vectors`.
- `equiv/` python refs: `py_ref_dump.py`, `onchain_check.py` (eth_call infer), `verify_onchain.py` (eth_call SP1 verifier).

## PublicValues (spec §5.2) — field order checked
version, chainId, chain, height, prevGameHash, seed, modelHash, maxSteps, score, length, steps, outcome, fatal, finalFood, finalBodyPacked, actionsPacked, stateRoot, actionsHash, gameHash, stats(ExtraStats: longestDry u32, longestStraight u16, turns u32, firstFoodStep u32, foodsIn100 u16). Encoded with `abi.encode(struct)` (alloy `SolValue::abi_encode`), so `abi.decode(pv,(PublicValues))` works.
SP1 verifier `verifyProof` returns nothing and reverts on failure (matches D's finding) — verify_onchain.py treats "no revert" as pass and does a tampered-input negative test.

## Results so far
- Native equivalence (exact guest crate): 1000/1000 test-v2 seeds, 1,100,730 steps — score/steps/outcome vs literal1000.json 0 mismatches; ExtraStats + fatal + final food vs tagfacts1000.json 0 mismatches; stateRoot, actionsHash, final body, and a per-step rolling hash of all 153 inputs + 4 logits vs Python rules.py/infer_int.py 0 mismatches. Fast (zero-skipping, i32) inference asserted equal to literal reference inference at every step.
- HahaAgent test-vectors.json: 8/8 (encode(new_game) input, logits, action).
- On-chain: BSC mainnet block 137485539, eth_call HahaAgent.infer for 1381 sampled steps (seeds 0,6,15,84,230,402,925 every 20 steps): 0 mismatches. SSTORE2 weights code == weights-int8.bin (20,936 B), modelHash d7751bf5…6550.
- SP1 execute, heights 1–100 (placeholder chain 0x…c0de, chainId 56): guest public values byte-identical to native for all 99 measured; ~150k cycles/step (144k–155k), fit 151,138·steps − 0.99M. Mean game (1,100.73 steps) ≈ 165M cycles, median ≈ 153M, P99 ≈ 396M, cleared 12,600 ≈ 1.90B (extrapolated). Height 76 (12,600-step cleared game) could not be executed: SP1 minimal executor's trace in /dev/shm exceeded 7.9 GB.
- Inference optimisation (input-major, zero skip) took 196k → 151k cycles/step.

## Proving
- Hardware: 8 vCPU Intel Xeon (AVX-512), 15 GB RAM, no GPU, /dev/shm 7.9 GB.
- Default CPU prover settings: OOM-killed (exit 137, 12.9 GB RSS) 8 s into core proving of a 143-step game.
- Retrying with all SP1_WORKER_* parallelism = 1 (`lowmem.env.example`).
- 10:31 enabled 48 GB swapfile hahachain-prover.swap (48 GB, outside the repo) (sudo swapoff + rm to undo). Lowmem + SHARD_SIZE=2^21 also OOM (12.7 GB).
- 10:45 CORE proof height 3 (143 steps, 21,517,993 cycles): prove 407 s, verify 0.42 s, peak RSS 14.9 GB (+~8 GB swap), lowmem.env.example. ≈53k cycles/s on this box.

## FINAL M1 REPORT (2026-12-05 11:20 Asia/Shanghai)

### Groth16 (height 3: 143 steps, score 7, 21,517,993 cycles) — SUCCESS on this box
- Wall time 1209 s (20.2 min) end to end (core+compress+shrink+wrap+gnark Groth16), local verify 0.31 s, peak RSS 14.9 GB with swap in use (box RAM 15 GB, 48 GB swapfile) — only fits because of swap + all SP1_WORKER_* = 1 (`lowmem.env.example`).
- First run downloaded the Groth16 circuit artifacts (~7.9 GB, ~/.sp1/circuits); not included in the timing breakdown above beyond the 03:12→03:16 window.
- Proof 356 bytes, publicValues 960 bytes, vkey 0x008dc8e8…24d2 (current program; changes whenever guest/lib/weights change).
- **On-chain (read-only eth_call, BSC mainnet)**: SP1 Groth16 verifier 0xb69f2584…f4e2 (VERSION v6.1.0, VERIFIER_HASH 0x4388a21c…, proof prefix matches) `verifyProof(vkey, publicValues, proof)` → returns `0x` (no revert = valid). Tampered publicValues (1 bit flipped) → reverts 0x7fcdd1f4. eth_estimateGas = 260,209 (spec estimate 220–280k OK). Evidence: measurements/onchain_verify_h3.json, proofs/h3_groth16.json.
- Core-only proof same game: 407 s, 14.9 GB. Default settings and SHARD_SIZE=2^21 without swap: OOM-killed at ~12.7–13.5 GB.

### Cycles
~151k RISC-V cycles/step (144k–155k, 99 games, heights 1–100 minus 76). Fit 151,138·steps − 0.99M. Mean game 1,100.73 steps ≈ 165M; median ≈ 153M; P99 ≈ 396M; cleared (12,600 steps) ≈ 1.9B (extrapolated; execution of it failed: minimal-executor trace > /dev/shm 7.9 GB). Spec §5.4 estimate was 150–300k/step → we are at the low end.

### Throughput / extrapolation (labelled ESTIMATES)
- This box (8 vCPU, swap-bound): ≈ 53k cycles/s core, ≈ 18k cycles/s end-to-end Groth16 for a tiny game (fixed wrap/Groth16 cost ~ 10 min dominates). Mean game ≈ 165M cycles → core ~52 min + ~10 min wrap ≈ 1 h; cleared game ≈ 10 h; likely impractical without more RAM (est. ≥ 64 GB for long games).
- GPU / network prover (NOT measured; published-order-of-magnitude only): a single modern GPU is commonly quoted at several-to-tens of MHz-equivalent for SP1 → mean game minutes, plus Groth16 wrap ~tens of seconds–2 min; cost per block plausibly cents to ~$1 on a network prover. Needs GPU with ≥24 GB VRAM and ≥64 GB RAM. Must be measured before committing economics.

### Equivalence (summary; details above)
Native 1000/1000 seeds, 1,100,730 steps: 0 mismatches vs literal1000.json, tagfacts1000.json (ExtraStats), Python stateRoot/actionsHash/final body/per-step (153 inputs + 4 logits) hash. SP1-executed guest PV == native PV byte-for-byte on 99 heights. HahaAgent test-vectors 8/8. On-chain infer eth_call 1381 sampled steps, 0 mismatches; weights code == local bin. All 10 fast-forward-differing seeds are covered by the 1000 set (e.g. 84, 230, 402, 925 in onchain sample).

### Public values layout vs spec §5.2 / §9.2.2
Exactly as spec: field order identical, ExtraStats = (longestDry u32, longestStraight u16, turns u32, firstFoodStep u32, foodsIn100 u16), abi.encode of the whole struct (dynamic-tuple encoding, decodable by `abi.decode(pv,(PublicValues))`). finalFood = cell index y*32+x, 0xFFFF if none. NOTE: this makes finalBodyPacked bytes (x,y) head-first — D/C must use same convention. Verifier returns nothing and reverts on failure (matches D's review).

### Gaps vs spec
1. Guest does not output tags; ExtraStats only (as spec). Rust tag reference impl (§9.2) not done.
2. gameHash uses programVkey passed as private input (a program cannot know its own vkey): contract recomputes with immutable PROGRAM_VKEY so mismatches fail; but `chain`/`chainId` also private inputs, checked by contract. Guest does not check that programVkey is "right" — by design.
3. 12,600-step cleared game not executed/proved (executor memory); needs ≥ 64 GB or SP1 checkpointing options.
4. Only 1 proof fixture (h3, placeholder chain 0x…c0de, chainId 56). Spec M1 wants 3 fixtures (short/median/long) — median needs GPU/larger RAM; not feasible here.
5. Solidity Runner four-end equivalence (D) and JS engine not covered; JS fast-forward bug fix is C's.
6. sp1-* crates pinned to 6.1.0 via Cargo.lock; `sp1up` default toolchain pulls 6.10.x — document.
7. Memory: 48 GB swapfile hahachain-prover.swap (48 GB, outside the repo) left enabled (swapoff + rm to undo).

### Next steps
1. Rent/borrow a GPU (or Succinct network with L's approval) to measure median/long-game proving time and cost; produce 3 fixtures.
2. Hand D: PublicValues Solidity struct + proof fixture (h3_groth16.json, vkey) for finalize tests; confirm body byte convention.
3. Rust+JS tag reference implementations from ExtraStats; fixtures for D's §13.6.
4. Commit prover/ to hahachain/prover/ via cloud agent (exclude target*, proofs bin, logs).
5. Consider guest optimizations (cycles/step 151k → lower: keccak per food/obstacle is small; flood-fill/encode dominate) to cut proving cost.

## Tags reference implementations (2026-12-05 11:35)
- Rust `lib/src/tags.rs` (+ generated `tag_table.rs` from web/js/hahachain-tags.js: name, SI/SC, weight), JS `equiv/tags.mjs` (standalone, own keccak, independent seed→world derivation), Python check vs `tools/tagdefs.py` (`equiv/check_tags.py`).
- Vectors: `fixtures/tag-vectors.json` — 1000 real test-v2 games (game-i, chain ctx pseudo-random but biased so height/hash/PoW/name tags fire) + 600 synthetic edge cases. Every one of the 120 tags is set in ≥1 vector.
- Results: Rust vs JS 1600/1600 bitmaps identical; tagdefs.py predicates (73 tags × 1000 games = 73,000 comparisons) 0 mismatches; web hahachain-tags.js table (bit==index, names) aligned, traitPoints/traitTier/scoreTier 0 mismatches; height-tag frequencies over 1..100000 match spec §9.2.4 (pal 1089, rep 36, asc 18, desc 21, fib 24, square 316, cube 46, pow2 17).
- Spec ambiguities resolved (listed in tags.rs header, to confirm with D): P_LUCK as `(target>>(n-1)) >= max(h,1)`, P_LZ leading zero bits, records start at 0, S_RECORD_TIE needs height>1, name tags rules, H_SEQ ≥3 digits (desc may end in 0), M_* use first min(8,n) actions incl. fatal, integer X_*_TURNS.

## Bundle (2026-12-05)
`hahachain-prover-bundle.tgz` (~0.95 MB) = hahachain/{prover/, docs/prover-interface.md}. Source-only; builds and reproduces the native equivalence + tag vectors from a clean extract (checked). Secret/IP/abs-path scan clean. Guest vkey unchanged after adding tags (tags.rs excluded from zkvm): 0x008dc8e8…24d2.

## HM-19 equivalence vectors (2026-12-05 13:20)
- CLI: `vectors games --out-dir fixtures/game-vectors` (also `game-vectors`). `run_with_seed` added to lib/src/pv.rs for explicit test-v2 seeds.
- Files under fixtures/game-vectors/: testv2 0-999 split in two (~2.0 MB each), genesis chain heights 1-32 (128 KB), steps.json for 20 games every 20 steps (1.82 MB). Total 5.93 MB.
- Checks: literal1000 1000/1000; gameHash recomputed on every game; chain links 32/32; chain-3 matches h3.decoded.json; no SP1 proving.

## HM-20 (2026-12-05 14:40) — proof pipeline check (spec v1.1 on main 0bcdc9d = local copy; D contracts @0bcdc9d, PR #179)
- FINDING 1 (blocking for home PCs): sealing == proving. HahaChain.sol `finalize` (L341-388) / `finalizeFromRunner` (L390-416) both require the proof, then `_seal` (L420-573) computes blockHash, mints, and only then `_openWindow(height+1, blockHash, …)` (L572). There is a single `_window` (tip = _window.height-1, L233-235). So window k+1 cannot open until a proof for k lands → block interval = max(10 min, proof latency). Spec §2.4 / §6.3 ("封块 k 时，在同一笔交易里打开窗口 k+1") prescribes exactly this; D implemented the spec faithfully.
- FINDING 2 (liveness bug, spec + impl): lazy extension formula `effectiveEnd = end + floor((bn-end)/W)*W` is always ≤ bn once bn ≥ end, so `submitShare` (L271-272) reverts WindowClosed forever on an empty window → permanent halt. Should be `+ (floor((bn-end)/W)+1)*W` and only when shareCount==0. `w.extended` never set, `WindowExtended` never emitted (L99, L159, L590). No test covers extension (HahaChain.t.sol).
- Confirmed OK: finalize permissionless (no msg.sender check), NFT minted to w.bestMiner regardless of prover (L567); seed_{k+1} only needs gameHash_k (L631-634), computable natively in ms by anyone → proofs can be produced in parallel/off-chain ahead of time. No proof deadline/timeout exists (good: no orphaning) — but with the coupling, a late proof stalls mining.
- Proposed fix: split seal (PoW winner fixed at window end, permissionless/lazy, next window binds sealHash_k, start = end_k) from prove (in-order proof submission, mints to sealed winner; no deadline). Spec text drafted in hm20/proof-pipeline-spec.md.

### HM-20 guest optimization (in progress, 14:45)
- Baseline source backed up: /workspace/haha-chain/hm20/baseline-src (lib, program, script). Cargo.lock backup hm20/Cargo.lock.bak (sp1-*/slop-* still 6.1.0 after adding the optional sp1-sdk `profiling` feature; only new non-sp1 deps were added to the lock).
- New (bit-exact) fast paths in lib: `encode_fast` (incremental occ row bitmasks + padded 34x34 blocked map + push-id body ages, world-aligned 4x4 popcount for the coarse grid, generation-stamped BFS without memsets) and `Model::logits_swar` (2×32-bit lanes per i64, exact). Reference `encode` / `logits_ref` kept; `check_fast_paths` asserts equality per step.
- Native checks: fastcheck 20,001 games / 22,763,190 steps 0 mismatches; equiv 1000: literal/tagfacts/py_ref (stateRoot, actionsHash, per-step obs+logits trace) 0 mismatches.
- Features: lib/program `profile` (cycle-tracker markers via `prof!`), `oldpath` (baseline paths for before/after profiling). build.rs env HAHA_PROFILE=1 / HAHA_OLDPATH=1. script feature `profiling` (sp1-sdk/profiling) needed for report.cycle_tracker; profiling builds use CARGO_TARGET_DIR=target-prof.
- SP1 cycle-tracker profile (height 1 of the default chain, 1821 steps; per-step cycles incl. marker overhead):
  | section | before (oldpath) | after |
  |---|---|---|
  | logits | 101,836 | 24,022 |
  | encode | 49,766 | 18,843 (vision 2.4k, coarse 3.8k, flood 4.2k, reach 6.9k) |
  | apply | 526 | 528 |
  | total/step (with markers) | 153,478 | 44,844 |
  Optimizations: 3-lane SWAR (21-bit lanes, worst-case |Σ|<2^20 asserted from weights: L1 245,872, L2 455,930) + register blocking + nonzero lists in logits; incremental row bitmasks + nibble popcount for coarse grid; generation-stamped BFS with blocked=u32::MAX stamps; flood reuse (flood_count(start,64)=min(|component|,64) is order-independent, so a start reached by an earlier flood reuses its result).
- New provisional vkey (non-profile build 14:51): 0x002bda8985ecbcab43e991a60c567a44e6eb85314ef49807268e6eed85d1d432 (was 0x008dc8e8…24d2).
- CUDA: SP1 v6 CUDA prover (`sp1-sdk` feature `cuda`, sp1-gpu-server binary auto-downloaded) requires CC>=8.0 and >=24 GB VRAM (local_gpu_opts panics below 24 GB) → RTX 3090/4090/5090 only; 16 GB cards unsupported. Docs: ~2M PGU/s per 4090/5090 node.
