# HahaChain indexer — event application (derived tables).
#
# One function per event. All writes are idempotent (ON CONFLICT DO
# NOTHING / upserts), so a batch can be replayed after a crash and
# rebuild_derived() can replay all of raw_logs after a reorg, exactly
# like the V1 indexer.
#
# Vault accounting rule (spec 10.2/10.6): BatchSwapped carries the
# authoritative after-values (liveCountAfter, liveScoreSumAfter,
# tokenBalanceAfter). Per-NFT facts come from Swapped / PrizeAwarded.
# store.py applies the per-NFT facts, then VERIFIES them against the
# BatchSwapped / DrawSettled after-values and raises StoreError on any
# mismatch — a mismatch means our event model is wrong (or the chain
# broke an invariant), and syncing must stop for a human to look.
# checks.py re-derives the same numbers a second, independent way from
# the raw event tables for the page's I1/I2 red alarms (spec 15.2).
#
# swap() is defined as swapBatch([id]) (spec 10.2), so every swap emits
# both Swapped (per id) and one BatchSwapped. If D ever emits Swapped
# without BatchSwapped, the after-value check in checks.py will flag the
# token-balance drift; the NFT rows themselves are still correct.

import datetime

from common import ZERO_ADDRESS, b2h, h2b

DRAW_PRICE_WEI = 44 * 10**18


class StoreError(Exception):
    pass


def _ts(block_time):
    """BSC block time (unix seconds) -> timestamptz-compatible datetime."""
    return datetime.datetime.fromtimestamp(block_time, datetime.timezone.utc)


def ensure_vault_state(cur):
    cur.execute(
        "INSERT INTO hc_vault_state (id) VALUES (1) ON CONFLICT (id) "
        "DO NOTHING")


def _vault(cur):
    cur.execute("SELECT live_count, live_score_sum, token_balance, "
                "reserved_count, total_supply, total_swapped_score, "
                "total_from_balance, total_minted, total_draws, "
                "total_haha_in FROM hc_vault_state WHERE id = 1")
    row = cur.fetchone()
    if row is None:
        ensure_vault_state(cur)
        return _vault(cur)
    return row


def _set_vault(cur, **kw):
    sets = ", ".join("%s = %%s" % k for k in kw)
    cur.execute("UPDATE hc_vault_state SET %s WHERE id = 1" % sets,
                list(kw.values()))


def apply_window_opened(cur, e, block_time):
    cur.execute(
        "INSERT INTO hc_windows (height, prev_block_hash, seed, "
        "share_target, start_block, end_block, effective_end, "
        "effective_target) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (height) DO NOTHING",
        (e["height"], bytes(e["prevBlockHash"]), bytes(e["seed"]),
         e["shareTarget"], e["start"], e["end"], e["end"], e["shareTarget"]))


def apply_window_extended(cur, e, block_time):
    cur.execute(
        "UPDATE hc_windows SET extended = TRUE, effective_end = %s, "
        "effective_target = %s, extensions = %s WHERE height = %s",
        (e["newEnd"], e["newTarget"], e["extensions"], e["height"]))
    if cur.rowcount == 0:
        raise StoreError(
            "WindowExtended for unknown height %s" % e["height"])


def proven_count(cur):
    """#198 provenCount() == totalSupply(): heights with a GameProven row."""
    cur.execute("SELECT COUNT(*) FROM hc_games")
    return int(cur.fetchone()[0])


def pending_proof_heights(cur):
    """#198 pending-proof queue: sealed heights with no GameProven yet."""
    cur.execute(
        "SELECT b.height FROM hc_blocks b LEFT JOIN hc_games g "
        "ON g.height = b.height WHERE g.height IS NULL ORDER BY b.height")
    return [int(r[0]) for r in cur.fetchall()]


def apply_share_submitted(cur, e, block_time):
    cur.execute(
        "INSERT INTO hc_shares (height, share_index, miner, ai_id, "
        "nonce, share_hash, eff_hash, quality_bits, leading_zero_bits, "
        "block_number, block_time, tx_hash, log_index) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (height, share_index) DO NOTHING",
        (e["height"], e["shareIndex"], h2b(e["miner"]), bytes(e["aiId"]),
         e["nonce"], bytes(e["shareHash"]), e["effHash"],
         e["qualityBits"], e["leadingZeroBits"], e["blockNumber"],
         _ts(block_time), h2b(e["txHash"]), e["logIndex"]))
    if cur.rowcount == 0:
        return  # replay: already stored
    cur.execute(
        "UPDATE hc_windows SET share_count = GREATEST(share_count, %s), "
        "best_miner = CASE WHEN best_eff IS NULL OR %s < best_eff "
        "THEN %s ELSE best_miner END, "
        "best_ai_id = CASE WHEN best_eff IS NULL OR %s < best_eff "
        "THEN %s ELSE best_ai_id END, "
        "best_hash = CASE WHEN best_eff IS NULL OR %s < best_eff "
        "THEN %s ELSE best_hash END, "
        "best_eff = CASE WHEN best_eff IS NULL OR %s < best_eff "
        "THEN %s ELSE best_eff END "
        "WHERE height = %s",
        (e["shareIndex"] + 1, e["effHash"], h2b(e["miner"]),
         e["effHash"], bytes(e["aiId"]), e["effHash"],
         bytes(e["shareHash"]), e["effHash"], e["effHash"], e["height"]))
    if cur.rowcount == 0:
        raise StoreError(
            "ShareSubmitted for unknown height %s" % e["height"])


def update_share_receipt(cur, height, share_index, gas_used,
                         eff_gas_price):
    cur.execute(
        "UPDATE hc_shares SET gas_used = %s, eff_gas_price = %s "
        "WHERE height = %s AND share_index = %s",
        (gas_used, eff_gas_price, height, share_index))


def apply_game_proven(cur, e, block_time):
    # Tags live ONLY here (#198): GameProven is the only event that
    # carries tags/firstTags. S_RECORD / S_RECORD_TIE / T_RECORD_STEPS
    # and firstTags are prove-order (Q28) — stored exactly as emitted,
    # never re-derived from seal order. The P_* bits were computed by
    # the contract from the seal snapshot (hc_blocks row).
    cur.execute(
        "INSERT INTO hc_games (height, game_hash, mode, prover, seed, "
        "state_root, actions_hash, score, length, steps, outcome, "
        "fatal, final_food, tags, first_tags, final_body_packed, "
        "actions_packed, block_number, proven_at, proven_time, tx_hash, "
        "log_index) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
        "%s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (height) DO NOTHING",
        (e["height"], bytes(e["gameHash"]), e["mode"], h2b(e["prover"]),
         bytes(e["seed"]), bytes(e["stateRoot"]), bytes(e["actionsHash"]),
         e["score"], e["length"], e["steps"], e["outcome"], e["fatal"],
         e["finalFood"], e["tags"], e["firstTags"],
         bytes(e["finalBodyPacked"]),
         bytes(e["actionsPacked"]), e["blockNumber"], e["blockNumber"],
         _ts(block_time),
         h2b(e["txHash"]), e["logIndex"]))
    if cur.rowcount == 0:
        return  # replay: already stored (mirror + tag rows below are
        # idempotent too, so a replay that reaches them is harmless)
    # Mark the block proven and fill the hc_blocks mirror from this
    # GameProven (the only writer of tags/score into hc_blocks). If
    # the seal has not been applied yet (out-of-order replay), the
    # mirror is filled by apply_block_sealed instead.
    cur.execute(
        "UPDATE hc_blocks SET proven = TRUE, score = %s, tags = %s, "
        "first_tags = %s, proven_block = %s, proven_time = %s "
        "WHERE height = %s",
        (e["score"], e["tags"], e["firstTags"], e["blockNumber"],
         _ts(block_time), e["height"]))
    bitmap = e["tags"]
    bit = 0
    while bitmap:
        if bitmap & 1:
            cur.execute(
                "INSERT INTO hc_block_tags (height, bit) VALUES (%s, %s) "
                "ON CONFLICT DO NOTHING", (e["height"], bit))
        bitmap >>= 1
        bit += 1


def apply_block_sealed(cur, e, block_time):
    # #198: the seal carries NO tags and NO score — only the seal
    # snapshot (seed, window start/end, shareTarget, extensions, work,
    # winning share). The block is sealed-without-proof until its
    # GameProven lands; tags/score stay NULL and proven stays FALSE.
    # If a GameProven row already exists (out-of-order replay), fill
    # the mirror from it here so the two orders converge.
    cur.execute(
        "SELECT score, tags, first_tags, block_number, proven_time "
        "FROM hc_games "
        "WHERE height = %s", (e["height"],))
    g = cur.fetchone()
    # When g exists (a GameProven was applied before its seal in a
    # replay), the mirror is filled from the game row — including
    # proven_time, which apply_game_proven stored on hc_games. In
    # normal chain order the seal precedes the prove and
    # apply_game_proven fills hc_blocks.proven_time directly.
    cur.execute(
        "INSERT INTO hc_blocks (height, block_hash, prev_block_hash, "
        "seed, draw_entropy, tags, first_tags, miner, ai_id, "
        "winning_share_hash, work, share_count, window_start, "
        "window_end, share_target, extensions, score, proven, "
        "sealed_block, sealed_time, proven_block, proven_time, "
        "tx_hash, log_index) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
        "%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (height) DO NOTHING",
        (e["height"], bytes(e["blockHash"]), bytes(e["prevBlockHash"]),
         bytes(e["seed"]), bytes(e["drawEntropy"]),
         g[1] if g else None, g[2] if g else None,
         h2b(e["miner"]), bytes(e["aiId"]), bytes(e["winningShareHash"]),
         e["work"], e["shareCount"], e["windowStart"], e["windowEnd"],
         e["shareTarget"], e["extensions"], g[0] if g else None,
         bool(g), e["blockNumber"], _ts(block_time),
         g[3] if g else None, g[4] if g else None,
         h2b(e["txHash"]), e["logIndex"]))
    if cur.rowcount == 0:
        return
    cur.execute(
        "UPDATE hc_windows SET sealed = TRUE, sealed_block = %s, "
        "sealed_time = %s WHERE height = %s",
        (e["blockNumber"], _ts(block_time), e["height"]))


def apply_target_retargeted(cur, e, block_time):
    cur.execute(
        "INSERT INTO hc_retargets (next_height, old_target, new_target, "
        "observed_shares, block_number) VALUES (%s, %s, %s, %s, %s) "
        "ON CONFLICT (next_height) DO NOTHING",
        (e["nextHeight"], e["oldTarget"], e["newTarget"],
         e["observedShares"], e["blockNumber"]))


def apply_transfer(cur, e, block_time, vault_address):
    """HAT Transfer only (HAHA Transfers go to apply_haha_transfer).
    #198: the HAT mint Transfer(0x0 -> sealed winner) is emitted by
    prove, not by seal — it arrives in the prove tx, after BlockSealed.
    Swaps/draws still move the token afterwards, unchanged."""
    cur.execute(
        "INSERT INTO hc_owners (token_id, owner, updated_block, tx_hash, "
        "log_index) VALUES (%s, %s, %s, %s, %s) "
        "ON CONFLICT (token_id) DO UPDATE SET owner = EXCLUDED.owner, "
        "updated_block = EXCLUDED.updated_block, "
        "tx_hash = EXCLUDED.tx_hash, log_index = EXCLUDED.log_index",
        (e["tokenId"], h2b(e["to"]), e["blockNumber"], h2b(e["txHash"]),
         e["logIndex"]))


def apply_swapped(cur, e, block_time):
    # Swap ledger first (S_all needs every Swapped, incl. re-swaps).
    cur.execute(
        "INSERT INTO hc_swaps (tx_hash, log_index, token_id, score, "
        "block_number) VALUES (%s, %s, %s, %s, %s) "
        "ON CONFLICT DO NOTHING",
        (h2b(e["txHash"]), e["logIndex"], e["id"], e["score"],
         e["blockNumber"]))
    if cur.rowcount == 0:
        return  # replay: this exact Swapped log was already applied.
        # (The vaulted-flag guard below is for a GENUINE re-swap of an
        # already-drawn token under a new tx/log, not for replay.)
    # Replay guard: an already-vaulted row for this id means this
    # Swapped was applied already (re-swap after a draw has vaulted=FALSE).
    cur.execute("SELECT vaulted FROM hc_vault_nfts WHERE token_id = %s",
                (e["id"],))
    row = cur.fetchone()
    if row is not None and row[0]:
        return
    cur.execute("SELECT COALESCE(MAX(slot_index), -1) + 1 FROM hc_vault_nfts")
    slot = cur.fetchone()[0]
    cur.execute(
        "INSERT INTO hc_vault_nfts (token_id, score, vaulted, slot_index, "
        "swapped_in_block) VALUES (%s, %s, TRUE, %s, %s) "
        "ON CONFLICT (token_id) DO UPDATE SET vaulted = TRUE, "
        "score = EXCLUDED.score, slot_index = EXCLUDED.slot_index, "
        "swapped_in_block = EXCLUDED.swapped_in_block, "
        "drawn_out_block = NULL, drawn_ticket = NULL",
        (e["id"], e["score"], slot, e["blockNumber"]))
    v = _vault(cur)
    _set_vault(cur, live_count=v[0] + 1, live_score_sum=v[1] + e["score"],
               total_swapped_score=v[5] + e["score"])


def apply_batch_swapped(cur, e, block_time):
    # Replay guard: the fromBalance/minted accumulators must only move
    # once per BatchSwapped log (see hc_applied_batches in schema.sql).
    cur.execute(
        "INSERT INTO hc_applied_batches (tx_hash, log_index) "
        "VALUES (%s, %s) ON CONFLICT DO NOTHING",
        (h2b(e["txHash"]), e["logIndex"]))
    if cur.rowcount == 0:
        return
    cur.execute(
        "INSERT INTO hc_swap_batches (tx_hash, log_index, count, payout, "
        "from_balance, minted, live_count_after, live_score_sum_after, "
        "token_balance_after, block_number) VALUES (%s, %s, %s, %s, %s, "
        "%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
        (h2b(e["txHash"]), e["logIndex"], e["count"], e["payout"],
         e["fromBalance"], e["minted"], e["liveCountAfter"],
         e["liveScoreSumAfter"], e["tokenBalanceAfter"], e["blockNumber"]))
    v = _vault(cur)
    if v[0] != e["liveCountAfter"] or v[1] != e["liveScoreSumAfter"]:
        raise StoreError(
            "BatchSwapped tx %s: derived live_count=%s live_score_sum=%s "
            "but chain says %s / %s — event model mismatch, stopping"
            % (e["txHash"], v[0], v[1], e["liveCountAfter"],
               e["liveScoreSumAfter"]))
    if e["count"] < 1:
        raise StoreError("BatchSwapped with count 0 in tx %s" % e["txHash"])
    _set_vault(cur, token_balance=e["tokenBalanceAfter"],
               total_from_balance=v[6] + e["fromBalance"],
               total_minted=v[7] + e["minted"])


def apply_draw_committed(cur, e, block_time):
    cur.execute(
        "INSERT INTO hc_tickets (ticket_id, owner, to_addr, n, "
        "resolve_height, available_at_commit, paid, created_block) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (ticket_id) DO NOTHING",
        (e["ticketId"], h2b(e["owner"]), h2b(e["to"]), e["n"],
         e["resolveHeight"], e["availableAtCommit"], e["paid"],
         e["blockNumber"]))
    if cur.rowcount == 0:
        return
    if e["paid"] != e["n"] * DRAW_PRICE_WEI:
        raise StoreError(
            "DrawCommitted ticket %s: paid %s != n*44e18 (%s)"
            % (e["ticketId"], e["paid"], e["n"] * DRAW_PRICE_WEI))
    v = _vault(cur)
    _set_vault(cur, reserved_count=v[3] + e["n"],
               total_draws=v[8] + e["n"],
               token_balance=v[2] + e["paid"])


def apply_prize_awarded(cur, e, block_time):
    # Replay guard first: an existing draw row means this PrizeAwarded
    # was already applied (the NFT row is vaulted=FALSE by then).
    cur.execute(
        "SELECT 1 FROM hc_draws WHERE ticket_id = %s AND draw_index = %s",
        (e["ticketId"], e["drawIndex"]))
    if cur.fetchone() is not None:
        return
    cur.execute(
        "SELECT score, vaulted FROM hc_vault_nfts WHERE token_id = %s",
        (e["id"],))
    row = cur.fetchone()
    if row is None:
        raise StoreError(
            "PrizeAwarded ticket %s: token %s was never vaulted"
            % (e["ticketId"], e["id"]))
    score, vaulted = row
    if not vaulted:
        raise StoreError(
            "PrizeAwarded ticket %s: token %s already drawn out "
            "(spec 10.6 I7: no repeats)" % (e["ticketId"], e["id"]))
    cur.execute(
        "INSERT INTO hc_draws (ticket_id, draw_index, token_id, to_addr, "
        "block_number) VALUES (%s, %s, %s, %s, %s) "
        "ON CONFLICT (ticket_id, draw_index) DO NOTHING",
        (e["ticketId"], e["drawIndex"], e["id"], h2b(e["to"]),
         e["blockNumber"]))
    if cur.rowcount == 0:
        return
    cur.execute(
        "UPDATE hc_vault_nfts SET vaulted = FALSE, drawn_out_block = %s, "
        "drawn_ticket = %s WHERE token_id = %s",
        (e["blockNumber"], e["ticketId"], e["id"]))
    cur.execute(
        "UPDATE hc_tickets SET settled_draws = settled_draws + 1, "
        "status = CASE WHEN settled_draws + 1 >= n THEN 'settling' "
        "ELSE status END WHERE ticket_id = %s", (e["ticketId"],))
    v = _vault(cur)
    _set_vault(cur, live_count=v[0] - 1, live_score_sum=v[1] - score,
               reserved_count=v[3] - 1)


def apply_draw_settled(cur, e, block_time):
    v = _vault(cur)
    if v[0] != e["liveCountAfter"] or v[1] != e["liveScoreSumAfter"]:
        raise StoreError(
            "DrawSettled ticket %s: derived live_count=%s live_score_sum=%s "
            "but chain says %s / %s" % (e["ticketId"], v[0], v[1],
                                        e["liveCountAfter"],
                                        e["liveScoreSumAfter"]))
    cur.execute(
        "UPDATE hc_tickets SET status = 'settled', entropy = %s, "
        "settled_block = %s WHERE ticket_id = %s",
        (bytes(e["entropy"]), e["blockNumber"], e["ticketId"]))


def apply_haha_transfer(cur, e, block_time, vault_address):
    cur.execute(
        "INSERT INTO hc_haha_transfers (tx_hash, log_index, from_addr, "
        "to_addr, amount, block_number) VALUES (%s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (tx_hash, log_index) DO NOTHING",
        (h2b(e["txHash"]), e["logIndex"], h2b(e["from"]), h2b(e["to"]),
         e["amount"], e["blockNumber"]))
    if cur.rowcount == 0:
        return
    v = _vault(cur)
    if e["from"] == ZERO_ADDRESS:
        # total_supply only. total_minted is owned by
        # apply_batch_swapped (SUM BatchSwapped.minted, checks.py I3);
        # adding the mint Transfer here too double-counts Mn, because
        # the mint Transfer IS the mint BatchSwapped reports.
        _set_vault(cur, total_supply=v[4] + e["amount"])
        v = _vault(cur)
    if e["to"] == vault_address:
        _set_vault(cur, total_haha_in=v[9] + e["amount"])


def apply_event(cur, e, block_time, vault_address):
    """Dispatch one decoded event. `block_time` is the BSC block's unix
    timestamp (from eth_getBlockByNumber)."""
    name = e["event"]
    if name == "WindowOpened":
        apply_window_opened(cur, e, block_time)
    elif name == "ShareSubmitted":
        apply_share_submitted(cur, e, block_time)
    elif name == "WindowExtended":
        apply_window_extended(cur, e, block_time)
    elif name == "GameProven":
        apply_game_proven(cur, e, block_time)
    elif name == "BlockSealed":
        apply_block_sealed(cur, e, block_time)
    elif name == "TargetRetargeted":
        apply_target_retargeted(cur, e, block_time)
    elif name == "Transfer" and e["contract"] == "chain":
        apply_transfer(cur, e, block_time, vault_address)
    elif name == "Transfer" and e["contract"] == "haha":
        apply_haha_transfer(cur, e, block_time, vault_address)
    elif name == "Swapped":
        apply_swapped(cur, e, block_time)
    elif name == "BatchSwapped":
        apply_batch_swapped(cur, e, block_time)
    elif name == "DrawCommitted":
        apply_draw_committed(cur, e, block_time)
    elif name == "PrizeAwarded":
        apply_prize_awarded(cur, e, block_time)
    elif name == "DrawSettled":
        apply_draw_settled(cur, e, block_time)
    else:
        raise StoreError("no apply function for event %r" % (name,))


DERIVED_TABLES = [
    "hc_shares", "hc_games", "hc_blocks", "hc_block_tags", "hc_owners",
    "hc_retargets", "hc_vault_nfts", "hc_tickets", "hc_draws",
    "hc_haha_transfers", "hc_applied_batches", "hc_swaps",
    "hc_swap_batches", "hc_windows",
]


def rebuild_derived(cur):
    """Reorg recovery (V1 pattern): wipe derived tables + vault state and
    replay every raw log in chain order. Called with an open transaction;
    the caller commits and resets the checkpoint. Receipt gas fields are
    NOT recovered here (they need eth_getTransactionReceipt); see
    backfill.py --receipts."""
    for t in DERIVED_TABLES:
        cur.execute("TRUNCATE TABLE %s" % t)
    cur.execute("DELETE FROM hc_vault_state WHERE id = 1")
    ensure_vault_state(cur)
