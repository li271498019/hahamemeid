"""haha-miner CLI.

    python -m haha_miner --config miner.toml init     # first-run setup
    python -m haha_miner --config miner.toml mine      # mine (+ prove,
                                                       # unless prove_enabled=false: mine only)
    python -m haha_miner --config miner.toml worker    # prove queue only
    python -m haha_miner --config miner.toml status    # window + queue
    python -m haha_miner --config miner.toml check     # setup dry-run
    python -m haha_miner --config miner.toml preprove --height 42

The private key is read from the key file named in the config, never
from the command line, and never printed.
"""

import argparse
import logging
import os
import sys
import threading
from pathlib import Path

from .chain import ChainClient, seed_of
from .config import (ConfigError, load_config, load_key, miner_address)
from .engine import Miner, ProveWorker
from .prover import ProverError, find_haha_prove
from .queue import ProveQueue
from .rpc import RpcClient, RpcError


def _setup_logging(verbose):
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(level=level,
                        format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%H:%M:%S")


def _load_all(cfg_path):
    """Config + key + RPC + chain client + queue. Returns a namespace."""
    cfg = load_config(cfg_path)
    key = load_key(cfg["key_file"])
    rpc = RpcClient(cfg["rpc_urls"])
    gas_cap = int(cfg["gas_price_cap_gwei"]) * 10**9
    chain = ChainClient(rpc, cfg["chain_address"], key, gas_cap,
                        receipt_timeout=cfg["receipt_timeout_seconds"])
    queue = ProveQueue(cfg["data_dir"])
    return cfg, key, rpc, chain, queue


def prove_worker_enabled(cfg):
    """Whether `mine` should run the background prove worker.

    False only when the user set prove_enabled=false: the mine-only
    home machine (8 GB RAM -- proving peaks at ~15 GB RSS, spec SS5.6).
    The `worker` command always proves: it is an explicit request to
    prove, so it is not gated here.
    """
    return bool(cfg.get("prove_enabled", True))


def _template_config_path():
    """config.example.toml next to the installed package, if present."""
    candidate = Path(__file__).resolve().parent.parent / "config.example.toml"
    return candidate if candidate.is_file() else None


def _minimal_config_text():
    """Fallback config text when config.example.toml is not next to
    the package (e.g. only the package was installed)."""
    from .config import DEFAULTS
    lines = [
        "# haha-miner config (written by `init`; see config.example.toml",
        "# in the repo for the commented version).",
        "# Never put a private key in this file -- only the PATH to the key file.",
    ]
    for key, value in DEFAULTS.items():
        if key == "key_file" and not value:
            # The template ships a placeholder path so `init` can load
            # the fresh config and point at the missing key file.
            lines.append('key_file = "~/.haha-miner/key.txt"')
        elif isinstance(value, bool):
            lines.append("%s = %s" % (key, "true" if value else "false"))
        elif isinstance(value, int):
            lines.append("%s = %d" % (key, value))
        elif isinstance(value, str):
            lines.append('%s = "%s"' % (key, value))
        elif isinstance(value, list):
            lines.append("%s = [%s]"
                         % (key, ", ".join('"%s"' % v for v in value)))
    return "\n".join(lines) + "\n"


def cmd_init(cfg_path):
    """First-run setup: config + data dir + key-file guidance.

    Never generates a key: the key must be the user's own .ai-holding
    key (a fresh random key holds no .ai, and mining with it would
    only burn gas). Never overwrites an existing config. Returns 0
    when everything (including the key) is ready, 1 with exact next
    steps otherwise. Idempotent: safe to re-run.
    """
    if sys.version_info < (3, 11):
        print("FAIL: haha-miner needs Python 3.11+ (found %d.%d.%d)"
              % sys.version_info[:3])
        return 1
    cfg_path = Path(cfg_path)
    if cfg_path.exists():
        print("config: already exists at %s (not overwriting)" % cfg_path)
    else:
        template = _template_config_path()
        text = (template.read_text(encoding="utf-8") if template is not None
                else _minimal_config_text())
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        cfg_path.write_text(text, encoding="utf-8")
        print("config: wrote %s (edit chain_address and key_file)"
              % cfg_path)
    try:
        cfg = load_config(str(cfg_path), require_chain=False)
    except ConfigError as exc:
        print("FAIL: %s" % exc)
        return 1
    data_dir = Path(cfg["data_dir"])
    data_dir.mkdir(parents=True, exist_ok=True)
    print("data dir: %s" % data_dir)
    key_path = Path(cfg["key_file"])
    if not key_path.exists():
        print("key file: MISSING at %s" % key_path)
        print("  Create it with your own .ai-holding key (one 32-byte hex")
        print("  key, with or without 0x, nothing else), then re-run `init`:")
        if os.name == "posix":
            print("    umask 077")
            print("    printf '0x...' > %s" % key_path)
            print("    chmod 600 %s" % key_path)
        else:
            print("    Put the key file at %s" % key_path)
            print("    (Windows has no chmod: keep it in a folder only you")
            print("    can open, never in a synced/shared folder.)")
        print("  The key must be the address that holds your .ai -- a fresh")
        print("  random key holds no .ai and mining with it only burns gas.")
        return 1
    try:
        key = load_key(cfg["key_file"])
    except ConfigError as exc:
        print("key file: FAIL: %s" % exc)
        return 1
    print("key file: OK (miner address %s)" % miner_address(key))
    if cfg["chain_address"].lower() == "0x" + "00" * 20:
        print("NOTE: chain_address is still the 0x0 placeholder (no HahaChain")
        print("  deployed yet). Setup is otherwise done; set the deployed")
        print("  address in %s, then run `check`." % cfg_path)
    else:
        print("chain: %s" % cfg["chain_address"])
    print("init: OK -- next: python -m haha_miner --config %s check"
          % cfg_path)
    return 0


def apply_low_priority():
    """Best-effort: lower this process's scheduling priority so mining
    does not hog a home laptop (POSIX: nice 10; Windows: below-normal
    priority class). Never raises: a failed priority change must not
    stop the miner from starting."""
    try:
        if os.name == "posix":
            os.nice(10)
        elif os.name == "nt":
            import ctypes
            kernel32 = ctypes.windll.kernel32
            kernel32.SetPriorityClass(kernel32.GetCurrentProcess(),
                                      0x00004000)  # BELOW_NORMAL_PRIORITY_CLASS
    except Exception:
        pass


def cmd_status(cfg_path):
    cfg = load_config(cfg_path, require_chain=False)
    rpc = RpcClient(cfg["rpc_urls"])
    queue = ProveQueue(cfg["data_dir"])
    try:
        block_number = rpc.block_number()
    except RpcError as exc:
        print("RPC unreachable: %s" % exc)
        return 1
    print("BSC block: %d" % block_number)
    print("chain: %s" % cfg["chain_address"])
    print("data dir: %s" % cfg["data_dir"])
    print("lowmem: %s" % cfg["lowmem"])
    # On-chain reads (window, HAT balance, per-job isProven) are
    # best-effort: any single RPC failure prints "n/a" and status
    # still reports the rest. No key file is needed for these reads;
    # the HAT balance is the only one that needs the miner address.
    chain = None
    if cfg["chain_address"].lower() == "0x" + "00" * 20:
        print("window: n/a (no chain deployed yet)")
        print("HAT balance: n/a (no chain deployed yet)")
    else:
        gas_cap = int(cfg["gas_price_cap_gwei"]) * 10**9
        chain = ChainClient(rpc, cfg["chain_address"], None, gas_cap)
        try:
            window = chain.current_window()
        except (RpcError, ValueError) as exc:
            window = None
            print("window: n/a (%s)" % exc)
        if window is not None:
            print("window: h%d start=%d end=%d shares=%d awaitingSeal=%s"
                  % (window.height, window.start, window.end,
                     window.share_count, window.awaiting_seal))
            if window.share_count:
                print("  best: %s (ai %s) eff=%d"
                      % (window.best_miner, window.best_ai_id,
                         window.best_eff))
        try:
            key = load_key(cfg["key_file"])
            key_error = None
        except ConfigError as exc:
            # Print the real reason (missing file, wrong mode, bad hex,
            # ...), not a generic "no key file": a 0640 key file exists
            # but must be chmod 600 first, and that is what the user
            # needs to fix.
            key = None
            key_error = exc
        if key is None:
            print("HAT balance: n/a (%s)" % key_error)
        else:
            try:
                print("HAT balance: %d" % chain.balance_of(miner_address(key)))
            except (RpcError, ValueError) as exc:
                print("HAT balance: n/a (%s)" % exc)
    jobs = queue.list_jobs()
    print("prove queue: %d job(s)" % len(jobs))
    for job in jobs:
        suffix = (" -- %s" % job["error"]) if job.get("error") else ""
        if chain is not None and job["status"] != "proved":
            try:
                proven = chain.is_proven(job["height"])
            except (RpcError, ValueError):
                proven = None
            if proven:
                suffix += (" -- on-chain PROVEN (by someone else); "
                           "queue is stale")
            elif proven is False:
                suffix += " -- not proven on-chain yet"
        print("  height %d: %s (attempts %d)%s" % (
            job["height"], job["status"], job.get("attempts", 0), suffix))
    return 0


def cmd_check(cfg_path):
    try:
        cfg, key, rpc, chain, queue = _load_all(cfg_path)
    except (ConfigError, RpcError) as exc:
        print("FAIL: %s" % exc)
        return 1
    print("config: OK")
    print("key file: OK (miner address %s)" % miner_address(key))
    try:
        block_number = rpc.block_number()
        print("RPC: OK (BSC block %d)" % block_number)
        chain_id = chain.rpc.call("eth_chainId")
        print("chain id: %d" % int(chain_id, 16))
        window = chain.current_window()
        print("currentWindow: OK -- height %d, shares %d, target 2^%d, "
              "end %d (v1.2 reply: %s)" % (
                  window.height, window.share_count,
                  window.share_target.bit_length() - 1, window.end,
                  window.v12))
        # Cross-check the local seed chain (A') against on-chain seedOf.
        local_seed = "0x" + seed_of(window.height).hex()
        onchain_seed = chain.seed_of(window.height)
        if local_seed.lower() != onchain_seed.lower():
            print("FAIL: local seed for height %d (%s) != on-chain "
                  "seedOf (%s)" % (window.height, local_seed,
                                   onchain_seed))
            return 1
        print("seed chain: OK -- local seed matches seedOf(%d)"
              % window.height)
        ok, ai_id, handle = chain.is_eligible_miner()
        print(".ai eligibility: %s (handle %s, aiId %s)" % (
            "OK" if ok else "NOT ELIGIBLE -- submitShare will revert",
            handle or "(none)", ai_id))
        if not ok:
            print("FAIL: this address holds no .ai identity; mining "
                  "would only burn gas.")
            return 1
    except RpcError as exc:
        print("FAIL: RPC call failed: %s" % exc)
        return 1
    if not prove_worker_enabled(cfg):
        print("prove: DISABLED (prove_enabled=false, mine-only) -- "
              "haha-prove is not needed on this machine; wins queue "
              "for proving elsewhere.")
    else:
        try:
            binary = find_haha_prove(cfg["haha_prove"])
            print("haha-prove: found at %s" % binary)
        except ProverError as exc:
            print("haha-prove: NOT FOUND -- %s" % exc)
            print("NOTE: mining still works without it; only proving needs it.")
    print("check: OK")
    return 0


def cmd_preprove(cfg_path, height):
    cfg, key, rpc, chain, queue = _load_all(cfg_path)
    seed = seed_of(height)
    queue.enqueue(height, "0x" + seed.hex(), chain.chain, 56)
    print("enqueued height %d (seed 0x%s) -- run `worker` to prove it"
          % (height, seed.hex()))
    if not prove_worker_enabled(cfg):
        print("NOTE: proving is disabled on this machine "
              "(prove_enabled=false); this job waits until a prover "
              "runs `worker` on it -- copy the data dir to a bigger "
              "machine, or let someone else prove it.")
    return 0


def _run_with_worker(cfg, rpc, queue, chain, run_miner):
    run_prover = (not run_miner) or prove_worker_enabled(cfg)
    worker = None
    worker_thread = None
    if run_prover:
        worker = ProveWorker(cfg, rpc, queue, chain)
        worker_thread = threading.Thread(target=worker.run_forever,
                                         daemon=True)
        worker_thread.start()
    else:
        print("mine-only mode (prove_enabled=false): wins queue for "
              "proving elsewhere; no prover runs on this machine.")
    miner = None
    try:
        if run_miner:
            miner = Miner(cfg, rpc, queue, chain)
            miner.mine_forever()
        elif worker_thread is not None:
            worker_thread.join()
    except KeyboardInterrupt:
        print("\nstopping...")
    finally:
        if worker is not None:
            worker.stop()
        if miner is not None:
            miner.stop()
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="haha-miner",
        description="HahaChain home-miner: PoW shares, seal, prove.")
    parser.add_argument("--config", default="miner.toml",
                        help="config file (default: miner.toml)")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="first-run setup: write config, make data "
                                "dir, check key file")
    sub.add_parser("mine", help="mine windows (and prove wins, unless "
                                "prove_enabled=false: mine only)")
    sub.add_parser("worker", help="prove queue only (no mining)")
    sub.add_parser("status", help="show window + prove queue (read-only)")
    sub.add_parser("check", help="validate setup without sending anything")
    pre = sub.add_parser("preprove",
                         help="queue a future height's proof early "
                              "(seeds are public, spec SS4.3)")
    pre.add_argument("--height", type=int, required=True)
    args = parser.parse_args(argv)
    _setup_logging(args.verbose)

    try:
        if args.command == "init":
            return cmd_init(args.config)
        if args.command == "status":
            return cmd_status(args.config)
        if args.command == "check":
            return cmd_check(args.config)
        if args.command == "preprove":
            return cmd_preprove(args.config, args.height)
        cfg, key, rpc, chain, queue = _load_all(args.config)
        if cfg.get("low_priority"):
            apply_low_priority()
        if args.command == "mine":
            return _run_with_worker(cfg, rpc, queue, chain, run_miner=True)
        if args.command == "worker":
            return _run_with_worker(cfg, rpc, queue, chain, run_miner=False)
    except ConfigError as exc:
        print("FAIL: %s" % exc)
        return 1
    except RpcError as exc:
        print("FAIL: RPC error: %s" % exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
