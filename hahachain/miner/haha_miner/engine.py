"""Mining loop + background prove worker.

One process, two threads:
- main thread: mine the current window (search -> submitShare), and
  seal a closed window (anyone may seal, spec SS6.5.2). When this
  miner wins a block, the height is enqueued for proving.
- worker thread: drain the durable prove queue one job at a time
  (prove is slow -- 25-40 min per average game on a home machine --
  so it must never block mining).

``mine`` and ``run_worker`` are the two long-running entry points;
``status`` is a read-only snapshot for the CLI.
"""

import logging
import os
import random
import threading
import time

from .chain import ChainClient, seed_of, winner_from_seal_receipt
from .prover import find_haha_prove, parse_proof_output, run_prove, ProverError
from .queue import ProveQueue
from .search import find_share

log = logging.getLogger("haha_miner")

BATCH_NONCES = 200_000  # nonces searched per window re-check


class Miner:
    def __init__(self, cfg, rpc, queue, chain_client):
        self.cfg = cfg
        self.rpc = rpc
        self.queue = queue
        self.chain = chain_client
        self._stop = threading.Event()
        self._nonce_rng = random.Random()

    def stop(self):
        self._stop.set()

    # -- mining --------------------------------------------------------
    def mine_forever(self):
        log.info("mining as %s (chain %s)", self.chain.address, self.chain.chain)
        while not self._stop.is_set():
            try:
                self._tick()
            except Exception as exc:  # RPC hiccup, reverted tx, ...
                log.warning("tick failed: %s", exc)
            self._stop.wait(self.cfg["poll_interval_seconds"])

    def _tick(self):
        block_number = self.rpc.block_number()
        window = self.chain.current_window()
        if window.awaiting_seal_at(block_number):
            self._seal_window(window)
            return
        if window.share_count > 0 and block_number >= window.end:
            # v1.1-shaped reply: closed window without the v1.2 flag.
            self._seal_window(window)
            return
        self._mine_window(window)

    def _seal_window(self, window):
        log.info("window %d closed (shares=%d), sealing...",
                 window.height, window.share_count)
        try:
            tx_hash, receipt = self.chain.seal(window.height)
        except Exception as exc:
            log.warning("seal(%d) failed: %s", window.height, exc)
            return
        if receipt is None:
            log.warning("seal tx %s: no receipt yet, will re-check next tick",
                        tx_hash)
            return
        if int(receipt.get("status", "0x0"), 16) != 1:
            log.warning("seal tx %s reverted", tx_hash)
            return
        winner = winner_from_seal_receipt(receipt)
        if winner is None:
            winner = self.chain.sealed_miner(window.height)
        log.info("block %d sealed by %s (tx %s)",
                 window.height, winner, tx_hash)
        if winner and winner.lower() == self.chain.address.lower():
            seed = seed_of(window.height)
            self.queue.enqueue(window.height, "0x" + seed.hex(),
                               self.chain.chain, 56)
            log.info("we won block %d -- queued for proving", window.height)

    def _mine_window(self, window):
        target = window.share_target
        start_nonce = self._nonce_rng.randrange(0, 1 << 62)
        submits = 0
        best_hash = None
        while not self._stop.is_set():
            found = find_share(
                self.chain.chain, window.height, window.prev_block_hash,
                self.chain.address, target, start_nonce, BATCH_NONCES,
                workers=self.cfg["workers"])
            if found is not None:
                nonce, h = found
                if best_hash is None or h < best_hash:
                    self._submit_share(window, nonce, h)
                    submits += 1
                    best_hash = h
                    if submits >= self.cfg["max_submits_per_window"]:
                        log.info("submitted %d share(s) for window %d; "
                                 "waiting for window to close",
                                 submits, window.height)
                        return
                start_nonce = nonce + 1
                continue
            start_nonce += BATCH_NONCES
            # Re-read the window: it may have closed or extended.
            try:
                block_number = self.rpc.block_number()
                fresh = self.chain.current_window()
            except Exception as exc:
                log.warning("window refresh failed: %s", exc)
                return
            if fresh.height != window.height:
                log.info("window advanced to %d", fresh.height)
                return
            if fresh.awaiting_seal_at(block_number):
                self._seal_window(fresh)
                return
            window = fresh
            target = window.share_target

    def _submit_share(self, window, nonce, h):
        log.info("valid share for window %d: nonce=%d hash=0x%s",
                 window.height, nonce, h.hex())
        try:
            tx_hash, receipt = self.chain.submit_share(nonce)
        except Exception as exc:
            log.warning("submitShare(%d) failed: %s", nonce, exc)
            return
        if receipt is None:
            log.warning("submitShare tx %s: no receipt yet", tx_hash)
            return
        status = int(receipt.get("status", "0x0"), 16)
        log.info("submitShare tx %s: %s",
                 tx_hash, "confirmed" if status == 1 else "REVERTED")


class ProveWorker:
    """Drains the prove queue sequentially in a background thread."""

    def __init__(self, cfg, rpc, queue, chain_client):
        self.cfg = cfg
        self.rpc = rpc
        self.queue = queue
        self.chain = chain_client
        self._stop = threading.Event()

    def stop(self):
        self._stop.set()

    def run_forever(self):
        log.info("prove worker started (lowmem=%s)", self.cfg["lowmem"])
        while not self._stop.is_set():
            try:
                if not self._step():
                    self._stop.wait(self.cfg["poll_interval_seconds"])
            except Exception as exc:
                log.warning("prove step failed: %s", exc)
                self._stop.wait(self.cfg["poll_interval_seconds"])

    def _step(self):
        """One unit of work. Returns True if something was done."""
        # 1. A job whose prove tx was sent but the process died: resolve
        #    it from chain state first (no re-proving).
        for job in self.queue.list_jobs():
            if job["status"] == "submitted":
                return self._resolve_submitted(job)
        # 2. A job with a proof file ready: submit it.
        job = self.queue.next_proof_ready()
        if job is not None:
            return self._submit_proof(job)
        # 3. Oldest queued job: generate its proof (slow).
        job = self.queue.next_queued()
        if job is None:
            return False
        return self._prove_job(job)

    def _resolve_submitted(self, job):
        height = job["height"]
        try:
            if self.chain.is_proven(height):
                self.queue.update(height, status="proved", error=None)
                log.info("block %d proved (tx %s confirmed on-chain)",
                         height, job.get("tx_hash"))
                return True
        except Exception as exc:
            log.warning("isProven check failed for %d: %s", height, exc)
            return True  # retry next round
        # Not proven yet: re-submit from the stored proof file.
        if job.get("proof_file"):
            return self._submit_proof(job)
        self.queue.update(height, status="queued",
                          error="submitted without proof file; re-queued")
        return True

    def _prove_job(self, job):
        height = job["height"]
        attempts = int(job.get("attempts", 0)) + 1
        self.queue.update(height, status="proving", attempts=attempts,
                          error=None)
        out_path = self.queue.proof_path(height)
        log_path = out_path.with_suffix(".log")
        log.info("proving block %d (attempt %d/%d, lowmem=%s) -- "
                 "expect 25-40 min on a home machine",
                 height, attempts, self.cfg["prove_max_attempts"],
                 self.cfg["lowmem"])
        try:
            binary = find_haha_prove(self.cfg["haha_prove"])
            result = run_prove(binary, height, self.chain.chain, 56,
                               out_path, lowmem=self.cfg["lowmem"],
                               log_path=log_path)
        except ProverError as exc:
            log.warning("prove failed for block %d: %s", height, exc)
            if attempts >= self.cfg["prove_max_attempts"]:
                self.queue.update(height, status="failed", error=str(exc))
            else:
                self.queue.update(height, status="queued", error=str(exc))
            return True
        log.info("proof ready for block %d: %d steps, score %d, %.0fs "
                 "(proof file %s)", height, result.get("steps"),
                 result.get("score"), result.get("_prove_seconds_wall", 0),
                 out_path)
        self.queue.update(height, status="proof-ready",
                          proof_file=str(out_path), error=None)
        return True

    def _proof_file_for(self, job):
        """Usable proof file for a job.

        The stored path wins when it exists. Otherwise fall back to
        the proof file for this height in the current data dir: a data
        dir copied from another machine keeps its proofs by height,
        but the stored absolute path still points at the old machine
        (mine on the laptop, prove on the big machine). Returns the
        stored path (possibly None) when no proof file exists anywhere;
        the caller then reports the original problem.
        """
        stored = job.get("proof_file")
        if stored and os.path.isfile(stored):
            return stored
        local = self.queue.proof_path(job["height"])
        if local.is_file():
            return str(local)
        return stored

    def _submit_proof(self, job):
        height = job["height"]
        try:
            if self.chain.is_proven(height):
                self.queue.update(height, status="proved", error=None)
                log.info("block %d already proven, marking done", height)
                return True
            proof_file = self._proof_file_for(job)
            if proof_file is None:
                self.queue.update(height, status="queued",
                                  error="no proof file for height %d" % height)
                return True
            if proof_file != job.get("proof_file"):
                self.queue.update(height, proof_file=proof_file)
            public_values, proof = parse_proof_output(proof_file)
        except Exception as exc:
            log.warning("proof file for block %d unreadable: %s",
                        height, exc)
            self.queue.update(height, status="queued",
                              error="proof file unreadable: %s" % exc)
            return True
        log.info("submitting prove(%d)...", height)
        try:
            tx_hash, receipt = self.chain.prove(height, public_values, proof)
        except Exception as exc:
            log.warning("prove(%d) tx failed: %s", height, exc)
            self.queue.update(height, status="queued", error=str(exc))
            return True
        if receipt is None:
            self.queue.update(height, status="submitted", tx_hash=tx_hash)
            log.info("prove tx %s sent, awaiting receipt", tx_hash)
            return True
        if int(receipt.get("status", "0x0"), 16) == 1:
            self.queue.update(height, status="proved", tx_hash=tx_hash,
                              error=None)
            log.info("block %d PROVED (tx %s)", height, tx_hash)
        else:
            log.warning("prove tx %s reverted", tx_hash)
            self.queue.update(height, status="failed",
                              error="prove tx reverted: %s" % tx_hash)
        return True
