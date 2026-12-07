# HahaChain indexer

Indexes the HahaChain hash chain (BSC) for the page B builds. Spec:
`hahachain/docs/HAHA_CHAIN_SPEC.md` v1.2 (2026-12-05, L定稿；
索引器 v1.2 跟进 2026-12-06，见下文 v1.2 小节）。
This indexer implements **§6.1** (HahaChain events + views),
**§10.2** (vault swap/draw interface + events) and **§15.2** (page data).
It is a NEW system under `hahachain/indexer/` — it does not touch the
production V1 indexer (`indexer/`) or its database (`haha_indexer`).

## What it indexes (sole data source: events)

| Source | Events |
|---|---|
| HahaChain (§6.1) | `WindowOpened`, `ShareSubmitted`, `WindowExtended`, `GameProven`, `BlockSealed`, `TargetRetargeted`, ERC-721 `Transfer` |
| Vault (§10.2) | `Swapped`, `BatchSwapped`, `DrawCommitted`, `PrizeAwarded`, `DrawSettled` |
| HAHA ERC-20 | `Transfer` — only for the §10.6 accounting identities (mint = Transfer from 0x0) |

Views (§6.1/§10.2) are served from the indexed tables, not by
re-calling the chain per request, except `quoteSwap` preview (computed
from indexed scores + vault balance) and `.ai` handle resolution
(`handleOf`, cached 1h, verified by `keccak256(handle) == aiId`).

## Layout

| File | Role |
|---|---|
| `common.py` | env loading, BSC JSON-RPC client (rotation/backoff), keccak256 |
| `abis.py` | spec constants + event signatures; topic0 computed from signatures |
| `decoders.py` | log → typed fields; enforces §5.3 `length == 3+score` and actionsPacked length |
| `tags.py` | premium tags (§9.2: 41 SI / 17 SC kept, 62 removed bits never rendered; L 2026-12-06) + Score/Trait Tier (§9.2.6) |
| `store.py` | decoded event → derived tables; verifies BatchSwapped/DrawSettled after-values |
| `syncer.py` | sync loop: ranges ≤2000 blocks, checkpoint + reorg rebuild (V1 pattern) |
| `api.py` | read-only HTTP API on 127.0.0.1:8788 (§15.2 page data) |
| `checks.py` | independent I1–I8 re-derivation (§10.6) + seed/tag checks; exit 1 on FAIL |
| `backfill.py` | fill a missed range without moving the checkpoint; `--receipts` refills share gas fields |
| `schema.sql` | Postgres 16 schema, database `haha_chain_indexer` |
| `setup_db.sh` | fresh-install DB setup (never drops) |
| `haha-chain-indexer.service` / `haha-chain-api.service` | systemd units |
| `env.example` | env template (no secrets; real file lives at `/etc/haha/haha-chain-indexer.env`, 0600) |
| `tests/` | fixtures (synthetic spec-exact logs) + `test_decoders.py`, `test_tags.py`, `test_derived.py`, `test_store.py` |
| `examples/` | 样例输出：lifecycle 场景 26 条日志的解码结果 + 生成说明 |

Conventions follow the V1 indexer where they fit: `raw_logs` + `blocks`
+ single-row checkpoint, uint256 as NUMERIC, addresses/hashes as BYTEA,
`limit` default 24 / max 50 with cursor pagination, `--once` sync mode,
reorg recovery by truncating above the last on-chain block and replaying
`raw_logs`. Python + psycopg2, systemd-friendly, no secrets in code.

## Deploy (M2; L 2026-12-05: no testnet — mainnet directly once audit + tests pass)

```bash
cp env.example /etc/haha/haha-chain-indexer.env   # 0600, fill in addresses + HAHA_CHAIN_START_BLOCK
chmod 600 /etc/haha/haha-chain-indexer.env
./setup_db.sh                                     # creates haha_chain_indexer, loads schema.sql
python3 syncer.py --once                          # first sync to safe height, then check logs
python3 checks.py                                 # must print no FAIL
systemctl enable --now haha-chain-indexer haha-chain-api
```

The indexer refuses to start until `HAHA_CHAIN`, `HAHA_CHAIN_VAULT`
and `HAHA_CHAIN_START_BLOCK` are set. `HAHA_TOKEN` may stay empty
until the Vault exists; without it the I1/I2/I3 checks report missing
data instead of passing silently.

## API (all GET, JSON; nginx strips `/api` like V1)

- `GET /health`
- `GET /v1/chain/tip` — HahaChain tip (SEALED height) + safe BSC block + `provenCount` (== HAT `totalSupply`) + `pendingProof` (sealed-without-proof heights, oldest first)
- `GET /v1/chain/blocks?limit&cursor` — block strip (§15.2); `score` is null and `proven` false while a block is sealed-without-proof
- `GET /v1/chain/blocks/{height}` — block + game + tags + tiers + owner + windowStart/windowEnd/windowExtension (extension evaluated at seal time, plus windowEffectiveEnd/windowEffectiveTarget) + `proven` / `provenBlock` / `provenTime` + seal snapshot (`seed`, `sealShareTarget`, `sealExtensions`). Score/tags come from the GameProven row, never from the seal.
- `GET /v1/chain/blocks/{height}/shares` — share squares: gasUsed, effectiveGasPrice, qualityBits, isBest
- `GET /v1/chain/window` — current window: remaining BSC blocks + minutes, shareCount/64, shareTarget + effectiveTarget, difficulty direction, leader, extended flag + extension count + windowEnded + `awaitingSeal` (shares present and the chain has reached the EFFECTIVE end — the WindowExtended event's end when one was recorded, else the as-opened end). Effective end/target: 有顺延事件时用事件的值，否则读取时计算 — when a `WindowExtended` event was recorded for the window the API serves the event's `effective_end`/`effective_target`; otherwise it recomputes them at READ time from the as-opened window + safe block (spec 6.3 / `HahaChain._effectiveWindow()`; see re-check findings). Note for the page: `windowEnded` is judged against the as-opened end, so after an empty window rolls over it can be true while `remaining` is still > 0 — whether a share can still be submitted must be judged from `remaining` or `effectiveEnd`, never from `windowEnded` alone; whether the window is ready to seal must be judged from `awaitingSeal`, never from `windowEnded` alone (an extended window can have `windowEnded` true while `awaitingSeal` is still false).
- `GET /v1/vault` — liveCount, μ_vault, expected value (μ−44) + red-alert flag, tokenBalance, total vs circulating, score histogram, top-score list, top-Trait-Tier list, per-tag counts, open tickets, draw-pause flag (available ≤ 10), resolveHeight for a new draw (tip+2)
- `GET /v1/vault/nfts?sort=score|trait` — vaulted NFTs with tiers
- `GET /v1/vault/quote?ids=1,2,3` — swapBatch preview (payout / fromBalance / minted) + 0-score + draw-pool warnings

## Checks (run on a schedule; page shows red on FAIL)

`python3 checks.py` re-derives §10.6 I1–I8 from the raw event ledgers
(`hc_swaps`, `hc_swap_batches`, `hc_tickets`, `hc_draws`,
`hc_haha_transfers`), independently of the incrementally maintained
`hc_vault_state` row, plus: seed chain (§4.1), unknown/reserved tag
bits (§9.2.1), and overdue tickets (warning — settle is permissionless
and may lag). Block-hash recomputation (§4.1) is implemented as a
documented gap (see OQ-3/OQ-4): it needs the deployed chain address.

## What cannot be verified until D's contracts land (M2)

1. **Event ABIs vs deployed bytecode.** Every signature here is copied
   from the spec. If D's implementation differs (extra field, different
   order, different indexed set), the decoder will raise or silently
   miss logs — the topic0 test pins the spec strings, but nothing here
   can prove the deployed contract matches them. First M2 step: run
   `syncer.py --once` against the deploy block and confirm every
   expected event decodes.
2. **No live sync or receipt run has happened.** The store tests HAVE
   now run (2026-12-05, embedded Postgres 16, isolated
   `haha_chain_indexer_test` DB created/used/dropped for the run; never
   the production `haha_indexer`): all 5 pass, full suite 44/44. The
   first run exposed three latent bugs (all fixed in this PR, see the
   fix note below): the HAHA Transfer decoder emitted `tokenId`
   (`KeyError: 'amount'` in the store), `apply_swapped` had no
   per-log replay guard, and `total_minted` was double-counted.
3. **Receipt fields.** Share-square `gasUsed`/`effectiveGasPrice` need
   `eth_getTransactionReceipt` per share tx at sync time; the code does
   this, but gas costs / RPC load are unmeasured.
4. **Handle resolution.** `handleOf` decoding follows the V1 pattern;
   it has never been called against the registry from this code.
5. **Retarget/extension edge cases** (empty-window ×4, MAX_SHARE_SUBMISSIONS
   cap behaviour) are implemented from the spec text, not observed.
6. **Tag weights for chain-dependent tags** (P_LZ_*, P_SOLO, name tags,
   S_* record tags, T_STEPS_EQ_HEIGHT, T_RECORD_STEPS, R_STEPS_SUFFIX)
   are `None` until mainnet data fixes them (spec §9.2.6/§16.2; L 2026-12-05: no testnet); trait
   points currently count them as 0 and list them as pending.

## Open questions for B / L

- **OQ-1 (D):** ✅ 已核对（2026-12-05，main `0bcdc9dc`）：12 个事件签名
  与 §6.1/§10.2 逐字一致，包括哪些参数是 `indexed`；样例输出见
  `examples/`。行为配对亦已按 main 源码核对（2026-12-05 复核，含
  #178/#179）：`swap()` 调 `_swapBatch([id])`，`_swapBatch` 每 id 发
  一个 `Swapped`、每调用发一个 `BatchSwapped`，金库对账假定成立、无
  重复计数。仍待 M2 对照已部署字节码确认。
- **OQ-2 (D):** Runner events (§6.2: `RunStarted`/`RunStepped`/`RunDone`)
  — exact signatures now published in `HahaChainRunner.sol` on main
  （2026-12-05 复核）：`RunStarted(uint256 height)`、
  `RunStepped(uint256 height, uint256 step, uint256 action, int256[4] logits)`、
  `RunDone(uint256 height, bytes32 gameHash)`。They are still deliberately
  NOT indexed here: `RunStepped` fires once per step (up to 12,600 logs
  per game) and §6.2 does not require indexing them. If the page needs
  runner progress, add them with these exact signatures plus a runner
  table in the syncer/store first.
- **OQ-3 (D):** `MAX_TARGET` is written in the spec as `2^255`. The
  indexer now uses exactly `2^255` (`abis.py`, 2026-12-05 复核改）：
  `HahaConstants.MAX_TARGET = 1 << 255` on main. The deployed
  `HahaChain` value is a constructor immutable, so confirm it reads
  `2^255` at M2 deploy.
- **OQ-4 (B/D):** `PROGRAM_VKEY` (needed to recompute `gameHash` in
  checks) and the deployed `HahaChain` address are not known until M2.
  Until then the C3 block-hash/game-hash recomputation check is unwired.
- **OQ-5 (B):** I8 (`Σ all balances == T`) cannot be checked from events
  alone — it needs a full HAHA balance scan (or an `eth_call` to
  `totalSupply` + a balance snapshot). The page should say I8 is
  "mint-side only" until B decides how to source it.
- **OQ-6 (B):** Share-square "queued" (unconfirmed mempool) display
  (§15.2) needs mempool access the indexer does not have; the API
  serves confirmed shares only. B to confirm whether the page shows
  "queued" as best-effort/omitted.
- **OQ-8 (RESOLVED by D's PR #183, 2026-12-05):** `_effectiveWindow()`
  as written could never reopen a window for shares (see the original
  report in the PR history). #183 fixed the formula: the extension is
  now `(block.number - end) / WINDOW_BLOCKS + 1` (extension 1 already
  at `block.number == end`), and a window that already has shares
  never extends (`shareCount > 0` returns the stored end/target). The
  indexer matches #183 literally (`abis.effective_window`, plus the
  share_count guard) and the API serves the event's values once a
  `WindowExtended` event is recorded (#184). The empty-window
  chain-halt is gone: an empty window reopens and the countdown stays
  positive (remaining in (0, 1333]).
- **OQ-9 (closed, 2026-12-05; merged with #198):** `_effectiveWindow()` used to multiply
  `target = target * 4` per extension in Solidity 0.8 checked
  arithmetic, so it REVERTED instead of capping when `shareTarget >=
  2**254` (from `INITIAL_TARGET` 2**232, extension 12 overflows:
  2**232 * 4**12 = 2**256). #184 fixed it with the
  same pre-multiply guard `_retarget` already uses: `if (target >
  MAX_TARGET / 4) target = MAX_TARGET` before `target *= 4`, so the
  contract saturates instead of reverting. The indexer implements the
  spec formula `min(target * 4**extension, MAX_TARGET)` with
  unbounded ints, which now matches the contract for every input.
- **OQ-7 (L/B):** Trait Tier thresholds/weights freeze at deploy
  (§9.2.6). If M0's ≥20k-game re-measurement moves them, the spec
  revision — not a code edit — must carry the new table.

## v1.2 follow-up (2026-12-06, this PR)

- **Seed chain (spec 4.1, v1.2).** `abis.next_seed(prev_seed, height)` now
  computes `seed_k = keccak256(abi.encode(DOMAIN_SEED, seed_{k-1}, k))`
  (`seed_1 == GENESIS_SEED`); the v1.1 formula from `gameHash_{k-1}` is
  gone. `checks.py` C1 re-derives the chain from the genesis seed
  alone, so a sealed-but-unproven height (no `hc_games` row) cannot
  break it. Verified against the prover's 100-seed vectors
  (`hahachain/prover/fixtures/game-vectors/seed-chain-1-100.json`,
  vendored at `tests/fixtures/seed-chain-1-100.json`):
  all 100 seeds match. The fixture's height-2 seed in
  `tests/fixtures.py` / `examples/` is updated to the new value.
- **Tag freeze (spec 9.2 / Q30, L t210u, 20,000 games).** `S_70_89`
  4 -> 3, `S_REPDIGIT` 3 -> 4, `T_STILLBORN` / `D_PERFECT` /
  `D_FOOD_ADJ` / `G_FOUR_WALLS` 11 -> 13 (never observed in 20,000
  games), `W_FEW_OBS` SI -> SC (weight still 3, no longer counts
  toward `traitPoints`); SI 75 / SC 45. The full 120-row table is
  cross-checked against `hahachain/prover/lib/src/tag_table.rs`
  (`tests/test_tags.py::TestTagsV12`); the 18 weights the Rust table
  marks provisional (or 0 for the S_* record tags) stay `None` (TBD
  at deploy) in `tags.py` on purpose and are pinned as such by the
  same test. `tests/test_tag_vectors.py` additionally validates
  `hahachain/prover/fixtures/tag-vectors.json` (tag order, no
  unknown bits, trait points — top-11 capped, as the contract caps
  them — over the real bitmaps) whenever the
  checkout contains it; it skips explicitly otherwise.
- **Not in this PR — blocked on D's split PR.** The v1.2 event split
  (`BlockSealed` at seal time, `GameProven` + HAT mint at prove time,
  "sealed, awaiting proof" state, pending-proof queue, `provenCount`)
  needs D's contract PR, which has not appeared yet. Nothing here
  assumes it: `GameProven`/`BlockSealed` stay in separate tables with
  a LEFT JOIN and the game may be empty, exactly as before.

## #198 follow-up (2026-12-06, this PR)

D's split PR #198 has merged (private repo main `aca0d89`) and the
indexer now follows it — the paragraph above is done, not pending:

- **Seal/prove split.** `seal(height)` seals (PoW only, mints nothing,
  opens window height+1); `prove(height, publicValues, proof)` proves
  (empty proof = Runner, non-empty = SP1 Groth16) and mints the HAT to
  the sealed winner, never to `msg.sender`. `finalize` /
  `finalizeFromRunner` are deleted; `BadPrevGame` never existed
  (confirmed by grep over the #198 contract). New errors
  `NotSealed(uint256)` / `AlreadyProven(uint256)`; `WrongHeight` /
  `NoShares` / `WindowNotEnded` / `AlreadySealed` belong to seal now.
  New views in `abis.py` (`WRITE_FUNCTIONS`, `VIEWS`,
  `HEADER_FIELDS`, `CURRENT_WINDOW_FIELDS`, `ERRORS` — selectors
  computed from the signatures, never hand-typed): `tip()` is the
  sealed height, `provenCount() == totalSupply()` is the proven
  height, `headerOf` returns the 15 sealed fields + 15 prove fields +
  `proven` (zero prove fields while unproven), `currentWindow()`
  appends `extended` / `extensions` / `awaitingSeal`.
- **Events.** `BlockSealed` no longer carries tags/firstTags/score —
  it carries the seal snapshot (`seed`, `windowStart`, `windowEnd`,
  `shareTarget`, `extensions`); `GameProven` now carries
  `tags`/`firstTags` (+ `finalBodyPacked`/`actionsPacked`);
  `WindowExtended` gains `extensions` (uint16). All three signatures
  were re-checked verbatim against `HahaChain.sol` at `aca0d89`.
- **Sealed-without-proof.** `hc_blocks` stores the seal snapshot with
  `proven = FALSE` and NULL score/tags until its GameProven lands;
  `hc_games` holds the prove-time row (tags/firstTags authoritative);
  `hc_blocks.tags/first_tags/score` are only a mirror filled in by
  GameProven. `hc_block_tags` rows are written from GameProven only.
  `provenCount` is `COUNT(hc_games)` (`store.proven_count`,
  view `v_hc_proven_count`); the pending-proof queue is
  `v_hc_pending_proof` (`store.pending_proof_heights`) and is served
  by `GET /v1/chain/tip` as `pendingProof`. `checks.py` gains
  `C5-proven-count` (proven <= sealed, no proven-without-seal rows)
  and C2 now reads tags from `hc_games`. The HAT mint `Transfer`
  arrives in the prove tx, after BlockSealed.
- **Tags (Q28).** S_RECORD / S_RECORD_TIE / T_RECORD_STEPS and
  `firstTags` are prove-order (the contract passes the pre-prove
  recordScore/recordSteps; `firstTags = tags & ~seenTags` at prove
  time) — stored exactly as emitted, never re-derived from seal
  order (`tags.prove_order_bits`). Every other bit, in particular
  the P_* window bits, is computed from the seal snapshot stored in
  `hc_blocks`. The API reads score/tags from the game row
  (`block_detail` proves this by zeroing the block mirror in tests);
  vault tag counts / trait ranking join `hc_games`, and `quote`
  reads scores from `hc_games` (only proven tokens exist as HATs).
- **Window API.** `GET /v1/chain/window` now returns `awaitingSeal`
  (`abis.awaiting_seal`: shares present and safe block >= EFFECTIVE
  end — the WindowExtended event's end when one was recorded, else
  the as-opened end) and `extensions` (= `extension`). `windowEnded`
  alone must never be used to judge seal-readiness.
- **Fixtures.** `tests/fixtures.py` now encodes the #198 ABIs and
  orders each block seal-before-prove in the same block (seal tx,
  then prove tx with the mint Transfer). Log count stays 26.
- **`programVkey` is still a constructor parameter, not frozen** —
  the fixture `0x00ac48dc…0826` stays a test oracle only; nothing
  here touches fixtures / `PROGRAM_VKEY` / the Season 1 cron, and
  nothing here runs against mainnet.

## Boutique tag trim follow-up (2026-12-07, this PR)

#202 landed the trim in the indexer (58 kept tags, removed bits as
group `RM`, C2 alarms on removed bits) but left the fixture on
pre-trim bitmaps, so `test_checks_all_pass` failed on main (C2-tags
saw removed bits 3/32/83 on block 1 and 1/30/66 on block 2). This PR
completes it:

- **Fixture is post-trim data now.** `tests/fixtures.py` TAGS_1 is
  S_RECORD + H_GENESIS and TAGS_2 is H_FOUNDER + P_SOLO (only kept
  bits). The tags are representative for the scenario, not a
  `HahaTags.compute` output — the fixture carries no handleBits /
  ExtraStats and its body bytes are not a legal 32x32 board, so full
  compute is not possible here. Block 1 scores 16 trait points
  (Epic), block 2 scores 21 (Legendary). The removed-bit rendering
  path is still covered by hardcoded bitmaps in `test_tags.py` /
  `test_window_api.py` (which keep the old bitmaps on purpose).
- **C2 alarm coverage kept.** `tests/test_store.py` gains
  `test_c2_alarms_on_removed_bits`: a synthetic height-3 prove with
  a removed bit trips C2-tags (rolled back afterwards).
- **Examples regenerated** from the fixture (decoded events via the
  documented snippet; `sample-output.json` via a replay through the
  store + API). This also corrects pre-existing staleness in the old
  sample, which no longer matched current main: block owner is the
  vault (token 1 was swapped in), `tokenBalance` 44e18 (the store
  asserts it), `circulating` 8e18, histogram bucket `30-49`, and no
  `settledTickets` / window `retarget` keys (current `vault()` /
  `window()` do not return them).

## Re-check findings (2026-12-05, against main incl. #178/#179)

- **#178** (Fenwick fix) touches only vault internals (`_appendSlot` /
  `_removeSlot` / `_fenwickAdd` + `_slotIndexPlusOne`); no event
  signature changed. **#179** (§13.6/§13.5) touches only
  `foundry.toml` + new fork/equivalence tests; no contract source
  changed.
- **All 12 event signatures + all 120 tag bits** match the contracts on
  main field for field (names, indexed-ness, types, order, bit
  positions). `MAX_TARGET` corrected to exactly `2^255` in this PR
  (was `2^255 - 1`).
- **`WindowExtended` is emitted by #198** (in `submitShare`, only when the first
  share lands in a lazily-extended empty-past-end window) and sets
  `w.extended` / `w.extensions` in storage; the event now carries the
  `extensions` count. The decoder keeps the event and
  `store.apply_window_extended` records its `newEnd`/`newTarget`/
  `extensions` into `hc_windows.effective_end`/`effective_target`/
  `extensions`; the API serves those stored values for a window with
  shares once the event is recorded, instead of recomputing. Consequence: **`P_LATE` (tag bit 94, "window was
  extended") can only fire once #198 is live** — `computeForBlock`
  receives `windowExtended == false` until then. B/D to confirm the
  flag/event behaviour is as intended once #198 lands.
- **Fix (2026-12-05, L review on this PR):** `GET /v1/chain/window`
  used to serve the stored `effective_end`/`effective_target`, which
  never move because the contract never emits `WindowExtended` — after
  an empty/expired window the countdown went negative and the target
  never relaxed. The API now recomputes them at read time via
  `abis.effective_window()` (spec 6.3, literal match of
  `HahaChain._effectiveWindow()` as fixed by PR #183: extension is
  `(safe - end) // 1333 + 1` for an empty window past end, 0 before
  end or once the window has shares), and also returns
  `effectiveTarget`, `extension`, `windowEnded`, and `shareCount`;
  `GET /v1/chain/blocks/{height}` gains `windowStart`/`windowEnd`/
  `windowExtension` (+ effective end/target and `windowShareCount` at
  seal). `remaining <= 0` is legitimate, not an error, for a window
  with shares: the window has ended and the page should show
  "awaiting seal". For an empty expired window the countdown is
  positive again (remaining in (0, 1333]) because extension 1 already
  applies at `safe == end`. Once a `WindowExtended` event is recorded
  (#184), the API serves the event's effective end/target for that
  window instead of recomputing.
  Pure-function tests in `tests/test_derived.py` cover extension 0/1/2,
  the shareCount guard, a multi-extension case capped at `MAX_TARGET`,
  and the `safe == end` boundary; `tests/test_window_api.py` proves
  the API serves the computed values (not the stale stored ones) with
  a fake DB, and that a recorded event's values win over
  recomputation. `GameProven`/`BlockSealed`
  stay in separate tables with a LEFT JOIN; the game may be empty.
  `sample-output.json` also gains `game.finalBodyPacked` /
  `game.actionsPacked` (exact fixture bytes) and the new window fields.
- **Store-test findings (2026-12-05, first-ever run of the 5 skipped
  store tests, same fix commit):** (1) HAHA Transfer decoded the
  ERC-20 value as `tokenId` (and the fixture encoded it as a 3rd
  topic, which is not the ERC-20 ABI) -- `decoders.py` now decodes
  `amount` from the data word, `fixtures.py` encodes it there, and
  `sample-decoded-events.json` was regenerated (only the 3 `tokenId`
  -> `amount` renames). (2) `apply_swapped` had no per-log replay
  guard: replaying re-vaulted an already-drawn token and tripped the
  `DrawSettled` after-value check -- it now returns when the
  `hc_swaps` ledger insert is a no-op (genuine re-swaps under a new
  tx/log still work). (3) `total_minted` was counted twice
  (`apply_haha_transfer` mint + `apply_batch_swapped` minted = 104e18
  vs ledger 52e18); it is now owned only by `apply_batch_swapped`
  (`checks.py` I3 derives ledger Mn as `SUM(BatchSwapped.minted)`),
  the HAHA path keeps `total_supply` only. Full suite 44/44 green
  incl. all 5 store tests; see `tests/test_store.py`.

## Tests

```bash
./tests/run_tests.sh            # pure-Python suites (always run)
HAHA_CHAIN_TEST_DATABASE_URL=postgresql://.../haha_chain_indexer_test \
  ./tests/run_tests.sh          # + Postgres store/checks suite
```

Fixture: a full window lifecycle (2 sealed blocks, 4 shares, retarget)
plus a vault swap+draw+settle sequence, hand-encoded from the spec
ABIs. Final fixture vault state: live=1, sum=42, T=52e18, D=1, V=44e18,
I1/I2 both exact. Note the fixture's draw has `available=2`, so on a
real chain it would revert `VaultTooSmall` — it is kept to exercise
decode/store/settle shape, and the API correctly reports
`drawPaused=true` for it.
