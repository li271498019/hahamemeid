# Measured and simulated data (2026-12-05, Beijing time)

> English version of `README.md`. Keep the two files in sync.

This directory holds small files only. The per-game raw facts for the 7,000 games can be reproduced with `hahachain/tools/tagfreq.py` in this repo (needs the existing `HahaAgent/`); they are not committed.

| File | Contents |
|---|---|
| `onchain.out` | BSC mainnet `eth_gasPrice` 0.05 gwei; HahaAgent `modelHash` matches the weights contract keccak; 3 seeds, 45 steps total, on-chain logits match local ones with 0 mismatches; `infer` estimateGas about 12.09M |
| `loopcheck.out` | `rules.play(detect_loop=True)` vs step-by-step execution. All 10 fast-forwarded games differ (spec §3.1) |
| `literal1000.json` / `literal1000-summary.json` | test-v2 seeds 0–999, step-by-step execution, mean score 42.133, median 42, mean 1,100.73 steps |
| `tag_analysis.json` / `tier_analysis.json` | Tag frequencies over 7,000 games, Pearson correlation with score, SI/SC grouping, weights, and Trait Tier thresholds |
| `bsc_blocktime.json` | BSC block interval: mean of the latest 2,000 blocks is exactly 0.450 s, used for `WINDOW_BLOCKS = 1333` |
| `retarget_sim.json` | Simulation results for difficulty that moves both up and down, about one block per 10 minutes (spec §6.4.1) |

None of these files contain private keys, RPC keys, server IPs, or other secrets.
