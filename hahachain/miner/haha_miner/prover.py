"""haha-prove wrapper (B's prover, spec SS5.2 / docs/prover-interface.md).

The miner NEVER implements proving itself: it shells out to the
external ``haha-prove`` binary and reads the JSON it writes. The
binary must be built from ``hahachain/prover`` (``cargo build
--release -p hahachain-script``; SP1 v6.1.0) and on PATH or pointed
to by config ``haha_prove``.

Command used (groth16 = the mode this client uses):
    haha-prove prove --height <H> --mode groth16 \
        --chain <HahaChain address> --chain-id 56 \
        --out <data_dir>/proofs/h<H>.json

The chain also accepts the Runner path: an empty ``proof`` makes
``HahaChain.prove`` read ``RUNNER.result(height)`` (#204, real
``HahaChainRunner``: ``start(height)`` / ``step(height)`` -- one
transaction per game step -- / ``result(height)``; it reverts
``RunnerDisabled`` when ``RUNNER`` is address(0)). This client
deliberately does NOT use it: it only ever submits groth16 proofs,
and ``run_prove`` rejects an empty proof. Using the Runner path
would require sending ``start``/``step`` transactions for the whole
game first, which this client does not implement -- wins are proved
with groth16 on a bigger machine, or by anyone else (HAT mints to
the sealed winner, spec SS6.5, whoever submits the proof).

Output JSON fields (from script/src/bin/haha_prove.rs): height,
steps, score, cycles, mode, prove_seconds, verify_seconds, vkey,
publicValues ("0x..."), proof ("0x...", empty unless groth16/plonk).
The seed for height H comes from the v1.2 seed chain inside the
prover, so no per-height input file is needed.

Low-memory mode (default ON, spec SS5.6): the prover runs with the
environment from ``prover/lowmem.env.example`` -- every SP1_WORKER_* = 1,
SP1_PROVER=cpu. Measured on B's 15 GB machine: an average game takes
25-40 min wall clock, peak RSS ~15 GB, peak swap ~25 GB. With
lowmem OFF on a 32 GB / 8-16 core machine, set
SP1_WORKER_NUM_CORE_WORKERS=2..4 in the environment instead (see
README); the miner never overrides an explicitly set variable.
"""

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from .config import LOWMEM_ENV


class ProverError(Exception):
    pass


def find_haha_prove(configured):
    """Resolve the haha-prove binary path or raise."""
    if configured and os.path.sep in configured:
        if os.path.isfile(configured) and os.access(configured, os.X_OK):
            return configured
        raise ProverError("haha-prove not executable: %s" % configured)
    found = shutil.which(configured or "haha-prove")
    if not found:
        raise ProverError(
            "haha-prove not found (looked for %r on PATH). Build it from "
            "hahachain/prover: cargo build --release -p hahachain-script "
            "and put target/release/haha-prove on PATH, or set haha_prove "
            "in the config." % (configured or "haha-prove"))
    return found


def prover_env(lowmem):
    """Environment for the haha-prove subprocess."""
    env = dict(os.environ)
    if lowmem:
        # Low-memory defaults, but never override values the user set.
        for key, value in LOWMEM_ENV.items():
            env.setdefault(key, value)
    env.setdefault("SP1_PROVER", "cpu")
    return env


def run_prove(binary, height, chain_address, chain_id, out_path,
              lowmem=True, log_path=None):
    """Run haha-prove for one height. Returns the parsed output dict.

    Raises ProverError on nonzero exit, missing output, or a proof
    whose publicValues do not match this height.
    """
    cmd = [binary, "prove", "--height", str(int(height)),
           "--mode", "groth16",
           "--chain", chain_address,
           "--chain-id", str(int(chain_id)),
           "--out", str(out_path)]
    out_path = Path(out_path)
    env = prover_env(lowmem)
    log_fh = open(log_path, "ab") if log_path else None
    started = time.time()
    try:
        proc = subprocess.run(cmd, env=env, stdout=subprocess.PIPE,
                              stderr=log_fh, timeout=None)
    finally:
        if log_fh is not None:
            log_fh.close()
    if proc.returncode != 0:
        raise ProverError(
            "haha-prove exited %d for height %d after %.0fs (see %s)"
            % (proc.returncode, height, time.time() - started,
               log_path or "stderr"))
    try:
        result = json.loads(out_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ProverError("haha-prove output unreadable for height %d: %s"
                          % (height, exc))
    if int(result.get("height", -1)) != int(height):
        raise ProverError("haha-prove output height mismatch: %r" % result.get("height"))
    proof = result.get("proof") or ""
    public_values = result.get("publicValues") or ""
    if not proof.startswith("0x") or len(proof) <= 2:
        raise ProverError(
            "haha-prove produced no groth16 proof bytes for height %d "
            "(mode must be groth16)" % height)
    if not public_values.startswith("0x") or len(public_values) <= 2:
        raise ProverError("haha-prove produced no publicValues for height %d"
                          % height)
    result["_prove_seconds_wall"] = time.time() - started
    return result


def parse_proof_output(path):
    """Read a proof JSON file; returns (public_values_bytes, proof_bytes)."""
    result = json.loads(Path(path).read_text(encoding="utf-8"))
    pv = bytes.fromhex(result["publicValues"][2:])
    proof = bytes.fromhex(result["proof"][2:])
    return pv, proof
