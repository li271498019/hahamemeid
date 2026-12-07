"""Durable prove queue: jobs survive restarts (crash/resume).

One JSON file (``queue.json``) in the data dir, written atomically
(tmp file + ``os.replace``). A job is one sealed height this miner won
(or asked to pre-prove). States:

    queued -> proving -> proof-ready -> submitted -> proved
                         \-> failed (retried up to N times, then stays
                             failed for manual inspection)

A job found in ``proving`` at startup goes back to ``queued`` (the
prover process died mid-proof; the proof output file, if any, is
discarded). Proof JSON files live in ``proofs/h<height>.json`` next to
the queue and are only trusted when they decode with the right height
and seed.
"""

import json
import os
import threading
import time
from pathlib import Path

STATUSES = ("queued", "proving", "proof-ready", "submitted", "proved",
            "failed")


class ProveQueue:
    def __init__(self, data_dir):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.proofs_dir = self.data_dir / "proofs"
        self.proofs_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.data_dir / "queue.json"
        self._lock = threading.Lock()
        self._jobs = self._load()

    # -- persistence ---------------------------------------------------
    def _load(self):
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return {}
        jobs = {}
        for job in data.get("jobs", []):
            try:
                height = int(job["height"])
            except (KeyError, TypeError, ValueError):
                continue
            job.setdefault("status", "queued")
            jobs[height] = job
        # Crash recovery: a job left in "proving" never finished its
        # proof run (the proof output file, if any, is partial).
        # "submitted" is left alone: the worker re-checks the chain on
        # startup (isProven -> proved, else re-submit from proof file).
        for job in jobs.values():
            if job["status"] == "proving":
                job["status"] = "queued"
                job["error"] = "interrupted by restart; re-queued"
                job["updated_at"] = int(time.time())
        return jobs

    def _save(self):
        tmp = self.path.with_suffix(".json.tmp")
        payload = {"version": 1,
                   "jobs": [self._jobs[h] for h in sorted(self._jobs)]}
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    # -- operations ----------------------------------------------------
    def enqueue(self, height, seed, chain, chain_id):
        """Add a height, or return the existing job if already queued."""
        height = int(height)
        with self._lock:
            if height in self._jobs:
                return self._jobs[height]
            job = {
                "height": height,
                "seed": seed if seed.startswith("0x") else "0x" + seed,
                "chain": chain,
                "chain_id": int(chain_id),
                "status": "queued",
                "attempts": 0,
                "proof_file": None,
                "tx_hash": None,
                "error": None,
                "created_at": int(time.time()),
                "updated_at": int(time.time()),
            }
            self._jobs[height] = job
            self._save()
            return job

    def get(self, height):
        with self._lock:
            return self._jobs.get(int(height))

    def list_jobs(self):
        with self._lock:
            return [dict(self._jobs[h]) for h in sorted(self._jobs)]

    def next_queued(self):
        """Oldest queued job (lowest height first)."""
        with self._lock:
            for height in sorted(self._jobs):
                if self._jobs[height]["status"] == "queued":
                    return dict(self._jobs[height])
        return None

    def next_proof_ready(self):
        with self._lock:
            for height in sorted(self._jobs):
                if self._jobs[height]["status"] == "proof-ready":
                    return dict(self._jobs[height])
        return None

    def update(self, height, **fields):
        with self._lock:
            job = self._jobs.get(int(height))
            if job is None:
                return None
            job.update(fields)
            job["updated_at"] = int(time.time())
            self._save()
            return dict(job)

    def proof_path(self, height):
        return self.proofs_dir / ("h%d.json" % int(height))
