-- HahaChain indexer schema (Postgres 16). Separate database
-- `haha_chain_indexer` — NEVER the production `haha_indexer` database.
-- Same conventions as the V1 indexer (repo indexer/schema.sql):
-- raw logs + checkpoint; derived tables only ever reflect blocks <=
-- safe_block; all uint256 values are NUMERIC; addresses/hashes BYTEA;
-- JSON uses lowercase hex. Reorg handling is the same as V1: on a
-- checkpoint-hash mismatch, delete raw_logs/blocks above the last
-- on-chain block and rebuild every derived table from raw_logs.
--
-- Sole data source: HahaChain events (spec 6.1) + Vault events
-- (spec 10.2) + ERC-721 Transfer (HAT) + ERC-20 Transfer (HAHA, for
-- the 10.6 accounting identities only). No other contract is read.

CREATE TABLE IF NOT EXISTS raw_logs (
    chain_id     SMALLINT NOT NULL,
    block_number BIGINT NOT NULL,
    block_hash   BYTEA NOT NULL,
    block_time   TIMESTAMPTZ NOT NULL,
    tx_hash      BYTEA NOT NULL,
    tx_index     INT NOT NULL,
    log_index    INT NOT NULL,
    address      BYTEA NOT NULL,
    topic0       BYTEA NOT NULL,
    topics       JSONB NOT NULL,
    data         BYTEA NOT NULL,
    PRIMARY KEY (chain_id, block_number, tx_index, log_index)
);
CREATE INDEX IF NOT EXISTS raw_logs_addr_block ON raw_logs (address, block_number);

CREATE TABLE IF NOT EXISTS blocks (
    block_number BIGINT PRIMARY KEY,
    hash         BYTEA NOT NULL,
    parent_hash  BYTEA NOT NULL
);

-- Single row (id = 1). Only updated in the same transaction as the
-- derived tables it covers. Restart resumes from safe_block + 1.
CREATE TABLE IF NOT EXISTS hc_checkpoint (
    id         SMALLINT PRIMARY KEY,
    safe_block BIGINT NOT NULL,
    safe_hash  BYTEA NOT NULL
);

-- One row per HahaChain window (= one height). Windows open in
-- BlockSealed of the previous height, or in the constructor for h=1.
CREATE TABLE IF NOT EXISTS hc_windows (
    height         NUMERIC PRIMARY KEY,
    prev_block_hash BYTEA NOT NULL,
    seed           BYTEA NOT NULL,
    share_target   NUMERIC NOT NULL,
    start_block    BIGINT NOT NULL,
    end_block      BIGINT NOT NULL,
    -- extension state (spec 6.3): LAZY, computed at READ time, not
    -- stored as truth. The contract DOES emit WindowExtended (since
    -- #184; #198 adds the extensions count): the first successful
    -- submitShare in an extended window writes (end, shareTarget,
    -- extended, extensions) to storage and emits the event. These
    -- stored effective_* columns are only the last event-written
    -- snapshot and the API MUST NOT serve them: api.window()
    -- recomputes them from end_block/share_target + safe_block via
    -- abis.effective_window(), which mirrors
    -- HahaChain._effectiveWindow(). end_block/share_target stay the
    -- as-opened values; `extended` records whether a WindowExtended
    -- event was ever seen for this window.
    extended       BOOLEAN NOT NULL DEFAULT FALSE,
    effective_end  BIGINT NOT NULL,
    effective_target NUMERIC NOT NULL,
    -- extensions recorded by the WindowExtended event (#198: the
    -- event now carries the count; submitShare writes it to storage
    -- when the first share lands in an extended window).
    extensions     INT NOT NULL DEFAULT 0,
    share_count    INT NOT NULL DEFAULT 0,
    best_miner     BYTEA,
    best_ai_id     BYTEA,
    best_hash      BYTEA,
    best_eff       NUMERIC,
    sealed         BOOLEAN NOT NULL DEFAULT FALSE,
    sealed_block   BIGINT,
    sealed_time    TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS hc_windows_open ON hc_windows (sealed, height);

-- One row per accepted ShareSubmitted. share squares (spec 15.2) read
-- gas_used / eff_gas_price from the tx receipt; quality_bits is
-- log2(2^256/h), computed at decode time.
CREATE TABLE IF NOT EXISTS hc_shares (
    height          NUMERIC NOT NULL,
    share_index     INT NOT NULL,
    miner           BYTEA NOT NULL,
    ai_id           BYTEA NOT NULL,
    nonce           NUMERIC NOT NULL,
    share_hash      BYTEA NOT NULL,
    eff_hash        NUMERIC NOT NULL,
    quality_bits    DOUBLE PRECISION NOT NULL,
    leading_zero_bits INT NOT NULL,
    block_number    BIGINT NOT NULL,
    block_time      TIMESTAMPTZ NOT NULL,
    tx_hash         BYTEA NOT NULL,
    log_index       INT NOT NULL,
    gas_used        BIGINT,          -- from receipt; NULL until fetched
    eff_gas_price   NUMERIC,         -- wei; NULL until fetched
    PRIMARY KEY (height, share_index),
    UNIQUE (share_hash)
);
CREATE INDEX IF NOT EXISTS hc_shares_miner ON hc_shares (miner, height);
CREATE INDEX IF NOT EXISTS hc_shares_ai ON hc_shares (ai_id, height);
CREATE INDEX IF NOT EXISTS hc_shares_block ON hc_shares (block_number DESC);

-- One row per GameProven (at most one per sealed height, in prove
-- order — never seal order for the record tags, Q28). Tags live HERE:
-- GameProven is the only event that carries tags/firstTags (#198).
-- A height with a hc_blocks row but no hc_games row is
-- sealed-without-proof: it has no score and no tags yet, and its HAT
-- does not exist (ownerOf/tokenURI/bodyOf revert on-chain).
CREATE TABLE IF NOT EXISTS hc_games (
    height             NUMERIC PRIMARY KEY,
    game_hash          BYTEA NOT NULL,
    mode               SMALLINT NOT NULL,  -- 1 = zk, 2 = runner
    prover             BYTEA NOT NULL,
    seed               BYTEA NOT NULL,
    state_root         BYTEA NOT NULL,
    actions_hash       BYTEA NOT NULL,
    score              SMALLINT NOT NULL,
    length             SMALLINT NOT NULL,  -- == 3 + score (spec 5.3)
    steps              INT NOT NULL,
    outcome            SMALLINT NOT NULL,  -- 1 wall, 2 obstacle, 3 self, 4 cleared
    fatal              SMALLINT NOT NULL,  -- 255 when cleared
    final_food         INT NOT NULL,       -- 0xFFFF when board eaten full
    tags               NUMERIC NOT NULL,   -- uint256 bitmap, spec 9.2.1
    first_tags         NUMERIC NOT NULL,   -- uint256 bitmap, prove-order
    final_body_packed  BYTEA NOT NULL,     -- 2*length bytes
    actions_packed     BYTEA NOT NULL,     -- ceil((steps + (outcome!=4)) / 4) bytes
    block_number       BIGINT NOT NULL,    -- prove tx BSC block
    proven_at          BIGINT NOT NULL,    -- == block_number (prove tx)
    proven_time        TIMESTAMPTZ,        -- prove tx BSC block time;
                                            -- NULL only for rows proven
                                            -- before this column existed
                                            -- that the backfill below
                                            -- could not recover
    tx_hash            BYTEA NOT NULL,
    log_index          INT NOT NULL
);

-- One row per BlockSealed (exactly one per height, tokenId = height).
-- #198: the seal carries NO score and NO tags — those arrive only with
-- GameProven. hc_blocks therefore stores the SEAL SNAPSHOT (the
-- sealed-header fields: seed, window start/end, shareTarget,
-- extensions, work, winning share) plus a MIRROR of the prove-time
-- facts (proven, score, tags, first_tags) that GameProven fills in;
-- the mirror is NULL / FALSE while the block is sealed-without-proof.
-- The authoritative tags/score live in hc_games; never read them from
-- a BlockSealed log.
CREATE TABLE IF NOT EXISTS hc_blocks (
    height             NUMERIC PRIMARY KEY,
    block_hash         BYTEA NOT NULL,
    prev_block_hash    BYTEA NOT NULL,
    seed               BYTEA NOT NULL,     -- seal snapshot (SealedHeader)
    draw_entropy       BYTEA NOT NULL,
    tags               NUMERIC,            -- mirror of hc_games.tags, NULL until proven
    first_tags         NUMERIC,            -- mirror of hc_games.first_tags, NULL until proven
    miner              BYTEA NOT NULL,
    ai_id              BYTEA NOT NULL,
    winning_share_hash BYTEA NOT NULL,
    work               NUMERIC NOT NULL,   -- floor(2^256 / (winningShareHash+1))
    share_count        INT NOT NULL,
    window_start       BIGINT NOT NULL,    -- seal snapshot
    window_end         BIGINT NOT NULL,    -- seal snapshot (effective end incl. extensions)
    share_target       NUMERIC NOT NULL,   -- seal snapshot (target actually used)
    extensions         INT NOT NULL DEFAULT 0,  -- seal snapshot
    score              SMALLINT,           -- mirror of hc_games.score, NULL until proven
    proven             BOOLEAN NOT NULL DEFAULT FALSE,
    sealed_block       BIGINT NOT NULL,
    sealed_time        TIMESTAMPTZ NOT NULL,
    proven_block       BIGINT,             -- prove tx BSC block, NULL until proven
    proven_time        TIMESTAMPTZ,        -- NULL until proven
    tx_hash            BYTEA NOT NULL,
    log_index          INT NOT NULL
);
CREATE INDEX IF NOT EXISTS hc_blocks_miner ON hc_blocks (miner, height DESC);
CREATE INDEX IF NOT EXISTS hc_blocks_ai ON hc_blocks (ai_id, height DESC);
CREATE INDEX IF NOT EXISTS hc_blocks_sealed ON hc_blocks (sealed_block DESC);

-- Expanded tag rows: one row per set bit per block, for per-tag counts
-- and the vault tag distribution (spec 15.2). Derived from
-- hc_games.tags — populated ONLY when GameProven lands (#198), never
-- at seal: a sealed-without-proof block has no tag rows.
CREATE TABLE IF NOT EXISTS hc_block_tags (
    height NUMERIC NOT NULL,
    bit    SMALLINT NOT NULL,
    PRIMARY KEY (height, bit)
);
CREATE INDEX IF NOT EXISTS hc_block_tags_bit ON hc_block_tags (bit, height);

-- HAT ownership, from ERC-721 Transfer (tokenId = height). Mint is
-- Transfer(0x0 -> winner) in the prove tx (#198: HAT mints only on
-- successful prove, to the sealed winner, never at seal); vault moves
-- are Transfer(owner -> vault) on swap and Transfer(vault -> winner)
-- on settle.
CREATE TABLE IF NOT EXISTS hc_owners (
    token_id     NUMERIC PRIMARY KEY,
    owner        BYTEA NOT NULL,
    updated_block BIGINT NOT NULL,
    tx_hash      BYTEA NOT NULL,
    log_index    INT NOT NULL
);
CREATE INDEX IF NOT EXISTS hc_owners_owner ON hc_owners (owner);

-- Difficulty retargets (spec 6.4), one row per sealed block.
CREATE TABLE IF NOT EXISTS hc_retargets (
    next_height     NUMERIC PRIMARY KEY,
    old_target      NUMERIC NOT NULL,
    new_target      NUMERIC NOT NULL,
    observed_shares INT NOT NULL,
    block_number    BIGINT NOT NULL
);

-- .ai handle cache, same shape/purpose as the V1 handle_cache:
-- handleOf(miner) resolved on demand, 1h TTL, verified by
-- keccak256(handle) == aiId. NULL handle means "no .ai found" (the
-- miner won before... in practice impossible: submitShare requires .ai;
-- NULL is stored so a failed lookup is not retried every loop).
CREATE TABLE IF NOT EXISTS hc_handle_cache (
    address    BYTEA PRIMARY KEY,
    ai_id      BYTEA,
    handle     TEXT,
    fetched_at TIMESTAMPTZ NOT NULL
);

-- Vault state, single row (id = 1), maintained incrementally by store.py
-- from Swapped/BatchSwapped/DrawCommitted/PrizeAwarded/DrawSettled and
-- HAHA Transfer events. checks.py recomputes every one of these from
-- the event tables independently; any mismatch is a red alarm (15.2).
CREATE TABLE IF NOT EXISTS hc_vault_state (
    id                  SMALLINT PRIMARY KEY,
    live_count          BIGINT NOT NULL DEFAULT 0,
    live_score_sum      NUMERIC NOT NULL DEFAULT 0,
    token_balance       NUMERIC NOT NULL DEFAULT 0,  -- HAHA wei in vault
    reserved_count      BIGINT NOT NULL DEFAULT 0,
    total_supply        NUMERIC NOT NULL DEFAULT 0,  -- HAHA totalSupply (T)
    total_swapped_score NUMERIC NOT NULL DEFAULT 0,  -- S_all, spec 10.6
    total_from_balance  NUMERIC NOT NULL DEFAULT 0,  -- B, spec 10.6
    total_minted        NUMERIC NOT NULL DEFAULT 0,  -- Mn, spec 10.6
    total_draws         BIGINT NOT NULL DEFAULT 0,   -- D, spec 10.6
    total_haha_in       NUMERIC NOT NULL DEFAULT 0,  -- all HAHA into vault
    updated_block       BIGINT NOT NULL DEFAULT 0
);

-- Vaulted NFTs: one row per tokenId ever swapped in. slot_index is the
-- append-only slot (spec 10.4); slots are never reused. vaulted=false
-- means drawn out by settle (or the row predates a reorg rebuild).
CREATE TABLE IF NOT EXISTS hc_vault_nfts (
    token_id     NUMERIC PRIMARY KEY,
    score        SMALLINT NOT NULL,
    vaulted      BOOLEAN NOT NULL DEFAULT TRUE,
    slot_index   BIGINT NOT NULL,
    swapped_in_block BIGINT NOT NULL,
    drawn_out_block BIGINT,
    drawn_ticket NUMERIC,
    UNIQUE (slot_index)
);
CREATE INDEX IF NOT EXISTS hc_vault_nfts_vaulted ON hc_vault_nfts (vaulted, score DESC);

-- Draw tickets (spec 10.4). status: open | settling | settled.
CREATE TABLE IF NOT EXISTS hc_tickets (
    ticket_id          NUMERIC PRIMARY KEY,
    owner              BYTEA NOT NULL,
    to_addr            BYTEA NOT NULL,
    n                  INT NOT NULL,
    resolve_height     NUMERIC NOT NULL,
    available_at_commit BIGINT NOT NULL,
    paid               NUMERIC NOT NULL,  -- HAHA wei (n * 44e18)
    settled_draws      INT NOT NULL DEFAULT 0,
    status             TEXT NOT NULL DEFAULT 'open',
    entropy            BYTEA,
    created_block      BIGINT NOT NULL,
    settled_block      BIGINT
);
CREATE INDEX IF NOT EXISTS hc_tickets_resolve ON hc_tickets (resolve_height, ticket_id);
CREATE INDEX IF NOT EXISTS hc_tickets_status ON hc_tickets (status, ticket_id);

-- One row per awarded draw (spec 10.4: exactly n per ticket, no repeats).
CREATE TABLE IF NOT EXISTS hc_draws (
    ticket_id  NUMERIC NOT NULL,
    draw_index INT NOT NULL,
    token_id   NUMERIC NOT NULL,
    to_addr    BYTEA NOT NULL,
    block_number BIGINT NOT NULL,
    PRIMARY KEY (ticket_id, draw_index),
    UNIQUE (token_id, ticket_id)
);

-- HAHA ERC-20 Transfers, for the 10.6 accounting identities only.
-- Mint = Transfer(0x0 -> to); vault receipts/donations are rows with
-- to_addr = vault. (Burns cannot exist: HAHA has no burn, spec 10.1.)
CREATE TABLE IF NOT EXISTS hc_haha_transfers (
    tx_hash      BYTEA NOT NULL,
    log_index    INT NOT NULL,
    from_addr    BYTEA NOT NULL,
    to_addr      BYTEA NOT NULL,
    amount       NUMERIC NOT NULL,
    block_number BIGINT NOT NULL,
    PRIMARY KEY (tx_hash, log_index)
);
CREATE INDEX IF NOT EXISTS hc_haha_to ON hc_haha_transfers (to_addr, block_number);

-- Replay guard for BatchSwapped (its fromBalance/minted accumulators
-- must move exactly once per log). See store.apply_batch_swapped.
CREATE TABLE IF NOT EXISTS hc_applied_batches (
    tx_hash   BYTEA NOT NULL,
    log_index INT NOT NULL,
    PRIMARY KEY (tx_hash, log_index)
);

-- Swap ledger: one row per Swapped event (each swap of the same NFT
-- counts again toward S_all, spec 10.6 — hc_vault_nfts alone cannot
-- give S_all because a re-swap overwrites its single row).
CREATE TABLE IF NOT EXISTS hc_swaps (
    tx_hash      BYTEA NOT NULL,
    log_index    INT NOT NULL,
    token_id     NUMERIC NOT NULL,
    score        SMALLINT NOT NULL,
    block_number BIGINT NOT NULL,
    PRIMARY KEY (tx_hash, log_index)
);
CREATE INDEX IF NOT EXISTS hc_swaps_token ON hc_swaps (token_id, block_number);

-- Swap-batch ledger: one row per BatchSwapped (B and Mn in spec 10.6,
-- and the I4 after-value checks). Re-derived independently in checks.py.
CREATE TABLE IF NOT EXISTS hc_swap_batches (
    tx_hash           BYTEA NOT NULL,
    log_index         INT NOT NULL,
    count             INT NOT NULL,
    payout            NUMERIC NOT NULL,
    from_balance      NUMERIC NOT NULL,
    minted            NUMERIC NOT NULL,
    live_count_after  BIGINT NOT NULL,
    live_score_sum_after NUMERIC NOT NULL,
    token_balance_after NUMERIC NOT NULL,
    block_number      BIGINT NOT NULL,
    PRIMARY KEY (tx_hash, log_index)
);

-- ======================= views (spec 15.2 page data) =======================

-- Chain tip + latest sealed block. tip is the SEALED height
-- (HahaChain.tip(), #198); provenCount is the proven height and lives
-- in v_hc_proven_count below — the two differ while a block is
-- sealed-without-proof.
CREATE OR REPLACE VIEW v_hc_tip AS
SELECT COALESCE(MAX(height), 0) AS tip,
       COALESCE(MAX(sealed_block), 0) AS tip_bsc_block
FROM hc_blocks;

-- Proven height (HahaChain.provenCount() == totalSupply(), #198):
-- the number of heights with a GameProven row. A HAT exists only
-- once its height is proven, so this is also the HAT supply.
CREATE OR REPLACE VIEW v_hc_proven_count AS
SELECT COUNT(*) AS proven_count FROM hc_games;

-- Pending-proof queue (#198): sealed heights with no GameProven yet,
-- oldest first. Empty when every sealed block is proven.
CREATE OR REPLACE VIEW v_hc_pending_proof AS
SELECT b.height, b.sealed_block, b.miner, b.ai_id
FROM hc_blocks b LEFT JOIN hc_games g ON g.height = b.height
WHERE g.height IS NULL ORDER BY b.height;

-- Current (open) window: the one window with sealed = false, if any.
-- NOTE: effective_end/effective_target here are the STORED snapshot
-- (see hc_windows comment); api.window() recomputes them at read time.
CREATE OR REPLACE VIEW v_hc_current_window AS
SELECT height, prev_block_hash, seed, share_target, start_block,
       end_block, extended, effective_end, effective_target,
       share_count, best_miner, best_ai_id, best_hash, best_eff
FROM hc_windows WHERE NOT sealed ORDER BY height DESC LIMIT 1;

-- Block strip (spec 15.2): latest sealed blocks with winner handle
-- resolved from hc_handle_cache when available. Score comes from
-- hc_games (NULL while sealed-without-proof, #198) — hc_blocks.score
-- is only a mirror of it.
CREATE OR REPLACE VIEW v_hc_block_strip AS
SELECT b.height, g.score, b.share_count, b.work, b.miner, b.ai_id,
       h.handle AS winner_handle, b.sealed_block, b.sealed_time,
       b.block_hash, g.game_hash, b.proven
FROM hc_blocks b
LEFT JOIN hc_games g ON g.height = b.height
LEFT JOIN hc_handle_cache h ON h.address = b.miner;

-- Vault summary (spec 15.2): liveCount, mu_vault, expected value
-- mu_vault - 44 (red alert when > 0), tokenBalance, total vs circulating.
CREATE OR REPLACE VIEW v_hc_vault_summary AS
SELECT live_count, live_score_sum, token_balance, reserved_count,
       total_supply, total_swapped_score, total_from_balance,
       total_minted, total_draws,
       CASE WHEN live_count > 0
            THEN live_score_sum::NUMERIC / live_count ELSE NULL END AS mu_vault,
       CASE WHEN live_count > 0
            THEN live_score_sum::NUMERIC / live_count - 44 ELSE NULL END
            AS expected_value_per_draw,
       (live_count - reserved_count) AS available,
       (total_supply - token_balance) AS circulating,
       (total_haha_in - total_draws * 44000000000000000000) AS donations
FROM hc_vault_state WHERE id = 1;

-- Score histogram of vaulted NFTs (spec 15.2).
CREATE OR REPLACE VIEW v_hc_score_histogram AS
SELECT CASE WHEN score = 0 THEN '0'
            WHEN score BETWEEN 1 AND 9 THEN '1-9'
            WHEN score BETWEEN 10 AND 29 THEN '10-29'
            WHEN score BETWEEN 30 AND 49 THEN '30-49'
            WHEN score BETWEEN 50 AND 69 THEN '50-69'
            WHEN score BETWEEN 70 AND 89 THEN '70-89'
            WHEN score >= 90 THEN '90+' END AS bucket,
       COUNT(*) AS count
FROM hc_vault_nfts WHERE vaulted GROUP BY 1 ORDER BY 1;

-- Per-tag counts inside the vault (spec 15.2). Tags are authoritative
-- in hc_games (#198); hc_block_tags rows are written from GameProven.
CREATE OR REPLACE VIEW v_hc_vault_tag_counts AS
SELECT t.bit, COUNT(*) AS count
FROM hc_block_tags t JOIN hc_vault_nfts v ON v.token_id = t.height
WHERE v.vaulted GROUP BY t.bit ORDER BY count DESC;

-- Top-score vaulted NFTs (spec 15.2).
CREATE OR REPLACE VIEW v_hc_top_score_vault AS
SELECT token_id, score FROM hc_vault_nfts
WHERE vaulted ORDER BY score DESC, token_id ASC LIMIT 20;

-- Open (unsettled) tickets (spec 15.2).
CREATE OR REPLACE VIEW v_hc_tickets_open AS
SELECT ticket_id, owner, to_addr, n, resolve_height,
       available_at_commit, paid, settled_draws, created_block
FROM hc_tickets WHERE status <> 'settled' ORDER BY ticket_id;

-- Migration: hc_games.proven_time (2026-12-07). Fresh installs get the
-- column from the CREATE TABLE above; existing databases get it here.
-- The backfill recovers the prove block's time from raw_logs, the
-- ingestion ledger (every applied GameProven has its log row there).
-- Rows the backfill cannot recover keep NULL proven_time; new proves
-- always store it (see apply_game_proven).
ALTER TABLE hc_games ADD COLUMN IF NOT EXISTS proven_time TIMESTAMPTZ;
UPDATE hc_games g SET proven_time = r.block_time
FROM raw_logs r
WHERE g.proven_time IS NULL
  AND r.block_number = g.proven_at
  AND r.tx_hash = g.tx_hash;
