# HahaChain indexer — backfill helper (same role as the V1
# season1_backfill.py: fill a block range that the live syncer missed,
# e.g. because HAHA_CHAIN_VAULT was configured late or a deploy block
# was set wrong). It does NOT move the global checkpoint.
#
# Stop the indexer first (it owns the checkpoint and the same rows).
# Then:  python3 backfill.py --from 137000000 --to 137001000 [--receipts]
#   --receipts also (re)fills gas_used/effectiveGasPrice for
#   ShareSubmitted rows with NULL receipt fields (e.g. after a reorg
#   rebuild, which cannot recover receipts from raw_logs).
#
# Refuses to run over blocks the checkpoint already covers unless
# --force is given, to avoid silently double-applying a range.

import argparse
import sys

import psycopg2

from common import get_config
from syncer import (get_checkpoint, load_schema, sync_batch, HandleResolver,
                    RpcClient)
from store import ensure_vault_state


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", default=None)
    ap.add_argument("--from", dest="from_block", type=int, required=True)
    ap.add_argument("--to", dest="to_block", type=int, required=True)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--receipts", action="store_true",
                    help="only refill missing share receipt fields")
    args = ap.parse_args()
    if args.to_block < args.from_block:
        print("empty range")
        return 2
    cfg = get_config(args.env)
    chain = cfg["HAHA_CHAIN"]
    vault = cfg["HAHA_CHAIN_VAULT"]
    haha = cfg["HAHA_TOKEN"]
    if not chain or not vault:
        print("HAHA_CHAIN / HAHA_CHAIN_VAULT not set — refusing to start")
        return 2
    rpc = RpcClient(cfg["BSC_RPC_URLS"].split(","))
    conn = psycopg2.connect(cfg["DATABASE_URL"])
    conn.autocommit = False
    load_schema(conn)
    with conn.cursor() as cur:
        ensure_vault_state(cur)
        safe_block, _ = get_checkpoint(cur)
    conn.commit()
    if args.receipts:
        from decoders import decode_log  # noqa
        with conn.cursor() as cur:
            cur.execute(
                "SELECT s.height, s.share_index, s.tx_hash FROM hc_shares s "
                "WHERE s.gas_used IS NULL AND s.block_number BETWEEN %s AND %s",
                (args.from_block, args.to_block))
            rows = cur.fetchall()
        print("refilling receipts for %d shares" % len(rows))
        seen = {}
        with conn.cursor() as cur:
            for height, idx, txh in rows:
                h = "0x" + bytes(txh).hex()
                if h not in seen:
                    seen[h] = rpc.get_receipt(h)
                r = seen[h]
                if r:
                    from store import update_share_receipt
                    update_share_receipt(
                        cur, height, idx, int(r["gasUsed"], 16),
                        int(r.get("effectiveGasPrice",
                                  r.get("gasPrice", "0x0")), 16))
        conn.commit()
        print("done")
        return 0
    if safe_block is not None and args.from_block <= safe_block and not args.force:
        print("range starts at/below checkpoint %d — refusing (use --force "
              "only if you know the range was never applied)" % safe_block)
        return 2
    resolver = HandleResolver(rpc)
    with conn.cursor() as cur:
        resolver.load_cache(cur)
    conn.commit()
    frm = args.from_block
    while frm <= args.to_block:
        to = min(frm + 1999, args.to_block)
        n = sync_batch(rpc, conn, cfg, chain, vault, haha, frm, to, resolver)
        print("backfilled BSC %d-%d (%d logs)" % (frm, to, n))
        frm = to + 1
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
