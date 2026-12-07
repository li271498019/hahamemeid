"""Local PoW share search (spec SS8.1/SS8.2).

A share is valid when ``share_hash(height, prevBlockHash, miner,
nonce) < shareTarget``. The search is pure Python + stdlib so it
runs on Windows and Linux with no dependencies; it is therefore a
*reference* miner, not a competitive one -- see README "how fast".
The fixed 136-byte prefix of the preimage is absorbed once per
window (``share_search_base``) and cloned per nonce.

Multiprocess: with ``workers > 1`` nonce ranges are split across a
``ProcessPoolExecutor`` (spawn-safe on Windows: all worker arguments
are plain ints/bytes, the worker function is module-level).
"""

import os
from concurrent.futures import ProcessPoolExecutor

from .chain import share_hash_with_base, share_search_base


def _search_chunk(args):
    """Module-level worker: scan nonces [start, start+count). Returns
    (nonce, hash_bytes) of the first valid share, else None."""
    (chain_address, height, prev_block_hash, miner, target,
     start, count) = args
    base = share_search_base(chain_address, height, prev_block_hash, miner)
    target_int = int(target)
    for nonce in range(start, start + count):
        h = share_hash_with_base(base, prev_block_hash, miner, nonce)
        if int.from_bytes(h, "big") < target_int:
            return nonce, h
    return None


def find_share(chain_address, height, prev_block_hash, miner, target,
               start_nonce, count, workers=1):
    """Search ``count`` nonces from ``start_nonce``. Returns
    (nonce, hash_bytes) or None. ``workers``: 1 = in-process, >1 =
    process pool, 0 = os.cpu_count()."""
    if workers == 0:
        workers = os.cpu_count() or 1
    if workers <= 1:
        return _search_chunk((chain_address, height, prev_block_hash,
                              miner, target, start_nonce, count))
    per = (count + workers - 1) // workers
    chunks = []
    for i in range(workers):
        s = start_nonce + i * per
        c = min(per, start_nonce + count - s)
        if c <= 0:
            break
        chunks.append((chain_address, height, prev_block_hash, miner,
                       target, s, c))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for result in pool.map(_search_chunk, chunks):
            if result is not None:
                pool.shutdown(wait=False, cancel_futures=True)
                return result
    return None
