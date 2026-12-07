# HahaChain indexer — sync loop.
#
# Same shape as the V1 production syncer (repo indexer/syncer.py):
# eth_getLogs in ranges up to 2000 BSC blocks (halved on "range too
# large" / 429, min 50), raw_logs + blocks + derived tables + checkpoint
# committed in ONE transaction per batch, checkpoint hash verified
# against the chain every iteration, reorg recovery by walking back
# along blocks.parent_hash, truncating above the last on-chain block and
# rebuilding derived tables from raw_logs.
#
# Differences from V1 (this is a NEW chain, not a V1 module):
# - own database (haha_chain_indexer), own env file, own checkpoint
#   table (hc_checkpoint), own systemd units;
# - start block comes from HAHA_CHAIN_START_BLOCK (the HahaChain deploy
#   block, set at deploy time — there is no block 1 to sync before it);
# - receipt fetching: every ShareSubmitted tx gets one
#   eth_getTransactionReceipt call for gasUsed/effectiveGasPrice
#   (spec 15.2 share squares). Receipts are cached per tx within a batch;
# - .ai handles are resolved lazily for newly sealed blocks only, via
#   handleOf(miner) on the SPACE ID registry, 1h cache (same idea as
#   V1's HandleResolver, verified by keccak256(handle) == aiId).
#
# The indexer never signs, never sends transactions, holds no keys.
#
# Usage: python3 syncer.py [--env PATH] [--once]
#   --once syncs to the current safe height and exits.

import argparse
import datetime
import os
import signal
import sys
import time

import psycopg2
import psycopg2.extras

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from abis import EVENT_BY_TOPIC0  # noqa: F401  (import validates signatures)
from common import (CHAIN_ID, CONFIRMATIONS, MAX_RANGE, MIN_RANGE,
                    RpcClient, RpcError, get_config, h2b, keccak256)
from decoders import DecodeError, decode_log
from store import (StoreError, apply_event, ensure_vault_state,
                   rebuild_derived, update_share_receipt)

SCHEMA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "schema.sql")
HANDLE_TTL = 3600
AI_REGISTRY = "0x60b9262456de011f7d15a54cdd8c48baaa8b022f"

STOP = False


def log(*args):
    print(datetime.datetime.now(datetime.timezone.utc).isoformat(),
          "[haha-chain-syncer]", *args, flush=True)


def handleof_selector():
    # keccak("handleOf(address)")[:4] — computed, never hand-typed.
    return keccak256(b"handleOf(address)")[:10]


def decode_handleof_return(data):
    """Decode handleOf(address) -> string (ABI: offset, length, bytes)."""
    raw = h2b(data)
    if len(raw) < 64:
        return None
    off = int.from_bytes(raw[0:32], "big")
    n = int.from_bytes(raw[off:off + 32], "big")
    try:
        return raw[off + 32:off + 32 + n].decode()
    except UnicodeDecodeError:
        return None


class HandleResolver:
    """Resolve .ai handles for miners, 1h in-process cache seeded from
    hc_handle_cache. Verifies keccak256(handle) == aiId; on RPC failure
    returns None (API shows null)."""

    def __init__(self, rpc):
        self.rpc = rpc
        self.cache = {}

    def load_cache(self, cur):
        cur.execute("SELECT address, ai_id, handle, fetched_at "
                    "FROM hc_handle_cache")
        now = time.time()
        for addr, ai_id, handle, fetched_at in cur.fetchall():
            age = now - fetched_at.timestamp()
            if age < HANDLE_TTL:
                self.cache[bytes(addr).hex()] = (handle, fetched_at)

    def resolve(self, cur, address_bytes, ai_id_bytes):
        key = bytes(address_bytes).hex()
        if key in self.cache:
            return self.cache[key][0]
        handle = None
        try:
            data = (handleof_selector()
                    + bytes(address_bytes).hex().rjust(64, "0"))
            out = self.rpc.eth_call(AI_REGISTRY, data)
            handle = decode_handleof_return(out) if out else None
            if handle and keccak256(handle.encode()) != (
                    "0x" + bytes(ai_id_bytes).hex()):
                log("handle mismatch for", "0x" + key,
                    "claimed", handle, "— storing NULL")
                handle = None
        except RpcError as e:
            log("handleOf failed for", "0x" + key, e)
            return None
        cur.execute(
            "INSERT INTO hc_handle_cache (address, ai_id, handle, "
            "fetched_at) VALUES (%s, %s, %s, NOW()) ON CONFLICT (address) "
            "DO UPDATE SET ai_id = EXCLUDED.ai_id, "
            "handle = EXCLUDED.handle, fetched_at = NOW()",
            (bytes(address_bytes), bytes(ai_id_bytes), handle))
        self.cache[key] = (handle, datetime.datetime.now(datetime.timezone.utc))
        return handle


def get_checkpoint(cur):
    cur.execute("SELECT safe_block, safe_hash FROM hc_checkpoint WHERE id = 1")
    row = cur.fetchone()
    return (row[0], bytes(row[1])) if row else (None, None)


def set_checkpoint(cur, block, block_hash):
    cur.execute(
        "INSERT INTO hc_checkpoint (id, safe_block, safe_hash) "
        "VALUES (1, %s, %s) ON CONFLICT (id) DO UPDATE SET "
        "safe_block = EXCLUDED.safe_block, safe_hash = EXCLUDED.safe_hash",
        (block, block_hash))


def load_schema(conn):
    with open(SCHEMA_PATH) as f:
        sql = f.read()
    with conn.cursor() as cur:
        cur.execute(sql)
    conn.commit()


def fetch_block_header(rpc, cache, number):
    if number in cache:
        return cache[number]
    blk = rpc.get_block(number)
    if blk is None:
        raise RpcError("eth_getBlockByNumber(%d) returned null" % number)
    header = {"hash": h2b(blk["hash"]),
              "parent": h2b(blk["parentHash"]),
              "time": int(blk["timestamp"], 16)}
    cache[number] = header
    return header


def verify_checkpoint(rpc, conn, safe_block, safe_hash):
    """Return True if the checkpoint block is still on-chain."""
    if safe_block is None:
        return True
    blk = rpc.get_block(safe_block)
    return blk is not None and h2b(blk["hash"]) == safe_hash


def reorg_recover(rpc, conn, safe_block, start_block, chain, vault, haha):
    """Walk back to the last on-chain block N, delete raw_logs/blocks
    above N, rebuild derived tables from the remaining raw logs, reset
    the checkpoint to N. Mirrors the V1 syncer's recovery."""
    log("checkpoint mismatch — possible reorg, walking back from",
        safe_block)
    with conn.cursor() as cur:
        cur.execute("SELECT block_number, hash FROM blocks "
                    "WHERE block_number <= %s ORDER BY block_number DESC",
                    (safe_block,))
        known = {int(n): bytes(h) for n, h in cur.fetchall()}
    n = safe_block
    while n > start_block:
        blk = rpc.get_block(n)
        if blk is not None and h2b(blk["hash"]) == known.get(n):
            break
        n -= 1
    else:
        n = start_block - 1
    blk = rpc.get_block(n) if n >= start_block else None
    n_hash = h2b(blk["hash"]) if blk else bytes(32)
    log("reorg: rewinding to BSC block", n)
    with conn.cursor() as cur:
        cur.execute("DELETE FROM raw_logs WHERE block_number > %s", (n,))
        cur.execute("DELETE FROM blocks WHERE block_number > %s", (n,))
        rebuild_derived(cur)
        # Replay surviving raw logs in chain order.
        cur.execute("SELECT block_number, block_hash, block_time, tx_hash, "
                    "tx_index, log_index, address, topic0, topics, data "
                    "FROM raw_logs ORDER BY block_number, tx_index, log_index")
        rows = cur.fetchall()
        headers = {}
        for (bn, _bh, bt, _tx, _ti, _li, addr, _t0, topics,
             data) in rows:
            if bn not in headers:
                headers[bn] = {"time": int(bt.timestamp())}
            raw = {"blockNumber": hex(bn),
                   "transactionHash": "0x" + bytes(_tx).hex(),
                   "transactionIndex": hex(_ti), "logIndex": hex(_li),
                   "address": "0x" + bytes(addr).hex(),
                   "topics": topics, "data": "0x" + bytes(data).hex()}
            e = decode_log(raw, chain=chain, vault=vault, haha=haha)
            if e["event"] is not None:
                apply_event(cur, e, headers[bn]["time"], vault)
        set_checkpoint(cur, n, n_hash)
    conn.commit()
    return n, n_hash


def sync_batch(rpc, conn, cfg, chain, vault, haha, from_block, to_block,
               resolver):
    """Sync one [from_block, to_block] range in a single transaction."""
    addresses = [a for a in (chain, vault, haha) if a]
    logs = rpc.get_logs(addresses, from_block, to_block)
    headers = {}
    receipts = {}
    with conn.cursor() as cur:
        for entry in logs:
            bn = int(entry["blockNumber"], 16)
            if bn not in headers:
                headers[bn] = fetch_block_header(rpc, headers, bn)
            hdr = headers[bn]
            cur.execute(
                "INSERT INTO blocks (block_number, hash, parent_hash) "
                "VALUES (%s, %s, %s) ON CONFLICT (block_number) DO NOTHING",
                (bn, hdr["hash"], hdr["parent"]))
            topics = entry.get("topics") or []
            cur.execute(
                "INSERT INTO raw_logs (chain_id, block_number, block_hash, "
                "block_time, tx_hash, tx_index, log_index, address, "
                "topic0, topics, data) VALUES (%s, %s, %s, %s, %s, %s, "
                "%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                (CHAIN_ID, bn, hdr["hash"],
                 datetime.datetime.fromtimestamp(
                     hdr["time"], datetime.timezone.utc),
                 h2b(entry["transactionHash"]),
                 int(entry["transactionIndex"], 16),
                 int(entry["logIndex"], 16),
                 h2b(entry["address"]),
                 h2b(topics[0]) if topics else bytes(32),
                 psycopg2.extras.Json(topics),
                 h2b(entry.get("data") or "0x")))
            if cur.rowcount == 0:
                continue  # replay of an already-stored log
            e = decode_log(entry, chain=chain, vault=vault, haha=haha)
            if e["event"] is None:
                continue
            apply_event(cur, e, hdr["time"], vault)
            if e["event"] == "ShareSubmitted":
                txh = e["txHash"]
                if txh not in receipts:
                    receipts[txh] = rpc.get_receipt(txh)
                r = receipts[txh]
                if r:
                    update_share_receipt(
                        cur, e["height"], e["shareIndex"],
                        int(r["gasUsed"], 16),
                        int(r.get("effectiveGasPrice",
                                  r.get("gasPrice", "0x0")), 16))
            if e["event"] == "BlockSealed":
                resolver.resolve(cur, h2b(e["miner"]), bytes(e["aiId"]))
        safe_header = fetch_block_header(rpc, headers, to_block)
        set_checkpoint(cur, to_block, safe_header["hash"])
    conn.commit()
    return len(logs)


def main():
    global STOP
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", default=None)
    ap.add_argument("--once", action="store_true")
    args = ap.parse_args()
    cfg = get_config(args.env)
    if not cfg["DATABASE_URL"]:
        log("DATABASE_URL is not set — refusing to start")
        return 2
    chain = cfg["HAHA_CHAIN"]
    vault = cfg["HAHA_CHAIN_VAULT"]
    haha = cfg["HAHA_TOKEN"]
    if not chain or not vault:
        log("HAHA_CHAIN / HAHA_CHAIN_VAULT not set — refusing to start "
            "(contracts do not exist yet; see README)")
        return 2
    try:
        start_block = int(cfg["HAHA_CHAIN_START_BLOCK"])
    except (TypeError, ValueError):
        log("HAHA_CHAIN_START_BLOCK not set — refusing to start")
        return 2
    rpc = RpcClient(cfg["BSC_RPC_URLS"].split(","))
    conn = psycopg2.connect(cfg["DATABASE_URL"])
    conn.autocommit = False
    load_schema(conn)
    resolver = HandleResolver(rpc)
    with conn.cursor() as cur:
        ensure_vault_state(cur)
        resolver.load_cache(cur)
    conn.commit()

    def _stop(signum, frame):
        global STOP
        STOP = True

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    span = MAX_RANGE
    while not STOP:
        try:
            head = rpc.block_number()
        except RpcError as e:
            log("head fetch failed:", e)
            time.sleep(10)
            continue
        safe = head - CONFIRMATIONS
        with conn.cursor() as cur:
            safe_block, safe_hash = get_checkpoint(cur)
        if safe_block is None:
            safe_block = start_block - 1
            safe_hash = bytes(32)
            with conn.cursor() as cur:
                set_checkpoint(cur, safe_block, safe_hash)
            conn.commit()
        if safe_block >= safe:
            if args.once:
                break
            time.sleep(5)
            continue
        if not verify_checkpoint(rpc, conn, safe_block, safe_hash):
            try:
                safe_block, safe_hash = reorg_recover(
                    rpc, conn, safe_block, start_block, chain, vault, haha)
            except (RpcError, DecodeError, StoreError) as e:
                log("reorg recovery failed:", e)
                time.sleep(10)
                continue
        frm = safe_block + 1
        to = min(frm + span - 1, safe)
        try:
            n = sync_batch(rpc, conn, cfg, chain, vault, haha, frm, to,
                           resolver)
            log("synced BSC %d-%d (%d logs), checkpoint=%d" % (frm, to, n, to))
            span = min(MAX_RANGE, span + 100)
        except RpcError as e:
            msg = str(e)
            if "range" in msg.lower() or "429" in msg or "limit" in msg.lower():
                span = max(MIN_RANGE, span // 2)
                log("shrinking range to", span, "after:", msg)
            else:
                log("rpc error, retrying:", e)
                time.sleep(5)
        except (DecodeError, StoreError) as e:
            # Fail closed: a bad event means decoder/model mismatch.
            # Do not advance; an operator must look.
            log("FATAL decode/store error at BSC %d-%d: %s — stopping "
                "(no checkpoint advance)" % (frm, to, e))
            conn.rollback()
            return 1
        if args.once and to >= safe:
            break
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
