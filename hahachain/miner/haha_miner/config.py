"""Configuration + local key handling.

Config file is TOML (Python 3.11+ ``tomllib``). The private key is
NEVER in the config file: only a path to a separate key file, which
must be mode 0600 (POSIX) -- the miner refuses to start otherwise.
The key is loaded once, used only for signing, and never logged.

Low-memory mode defaults ON (spec SS5.6, ``prover/lowmem.env.example``):
every ``SP1_WORKER_*`` set to 1, ``SP1_PROVER=cpu``.
"""

import os
import stat
import sys
import tomllib
from pathlib import Path

from .crypto import address_from_privkey

# Export lines match hahachain/prover/lowmem.env.example (comments in that file are not copied).
# All SP1 worker counts = 1 so a 16 GB home machine can prove an
# average game (peak RSS ~15 GB, see spec SS5.6).
LOWMEM_ENV = {
    "SP1_PROVER": "cpu",
    "SP1_WORKER_NUM_SPLICING_WORKERS": "1",
    "SP1_WORKER_SPLICING_BUFFER_SIZE": "1",
    "SP1_WORKER_NUMBER_OF_SEND_SPLICE_WORKERS_PER_SPLICE": "1",
    "SP1_WORKER_SEND_SPLICE_INPUT_BUFFER_SIZE_PER_SPLICE": "1",
    "SP1_WORKER_NUM_CORE_WORKERS": "1",
    "SP1_WORKER_CORE_BUFFER_SIZE": "1",
    "SP1_WORKER_NUM_SETUP_WORKERS": "1",
    "SP1_WORKER_SETUP_BUFFER_SIZE": "1",
    "SP1_WORKER_NUM_RECURSION_EXECUTOR_WORKERS": "1",
    "SP1_WORKER_RECURSION_EXECUTOR_BUFFER_SIZE": "1",
    "SP1_WORKER_NUM_PREPARE_REDUCE_WORKERS": "1",
    "SP1_WORKER_PREPARE_REDUCE_BUFFER_SIZE": "1",
    "SP1_WORKER_NUM_RECURSION_PROVER_WORKERS": "1",
    "SP1_WORKER_RECURSION_PROVER_BUFFER_SIZE": "1",
    "SP1_WORKER_NUMBER_OF_GAS_EXECUTORS": "1",
    "SP1_WORKER_GAS_EXECUTOR_BUFFER_SIZE": "1",
    "RUST_LOG": "info",
}

DEFAULT_DATA_DIR = (
    Path(os.environ["APPDATA"]) / "haha-miner"
    if sys.platform == "win32" and os.environ.get("APPDATA")
    else Path.home() / ".haha-miner"
)

DEFAULTS = {
    "rpc_urls": [
        "https://bsc-dataseed.binance.org",
        "https://bsc-dataseed1.defibit.io",
        "https://bsc.publicnode.com",
    ],
    "chain_address": "0x0000000000000000000000000000000000000000",
    "key_file": "",
    "data_dir": str(DEFAULT_DATA_DIR),
    "haha_prove": "haha-prove",
    "lowmem": True,
    # Prove wins on this machine. False = mine only: wins stay queued
    # (data_dir/proofs) for a bigger machine, or for anyone else --
    # HAT still mints to the sealed winner (spec SS6.5). An 8 GB home
    # machine MUST set false: proving peaks at ~15 GB RSS (spec SS5.6).
    "prove_enabled": True,
    "low_priority": False,  # lower process priority (nice 10 / Windows
                            # below-normal) so mining does not hog a laptop
    "workers": 0,  # 0 = auto (os.cpu_count)
    "poll_interval_seconds": 5,
    "max_submits_per_window": 1,
    "prove_max_attempts": 3,
    "gas_price_cap_gwei": 1,
    "receipt_timeout_seconds": 180,
}


class ConfigError(Exception):
    pass


def default_data_dir():
    return DEFAULT_DATA_DIR


def load_config(path, require_chain=True):
    """Load TOML config, apply defaults, validate. Returns a dict."""
    path = Path(path)
    if not path.exists():
        raise ConfigError("config file not found: %s (copy %s and fill it in)"
                          % (path, "config.example.toml"))
    with open(path, "rb") as fh:
        try:
            raw = tomllib.load(fh)
        except tomllib.TOMLDecodeError as exc:
            raise ConfigError("bad TOML in %s: %s" % (path, exc))
    cfg = dict(DEFAULTS)
    for key, value in raw.items():
        if key not in DEFAULTS:
            raise ConfigError("unknown config key %r in %s" % (key, path))
        cfg[key] = value
    if not cfg["key_file"]:
        raise ConfigError("key_file is not set in %s" % path)
    if require_chain and cfg["chain_address"].lower() == "0x" + "00" * 20:
        raise ConfigError(
            "chain_address is still the 0x0 placeholder -- set the deployed "
            "HahaChain address (none is deployed yet; see README)")
    if cfg["workers"] < 0:
        raise ConfigError("workers must be >= 0")
    if cfg["max_submits_per_window"] < 1:
        raise ConfigError("max_submits_per_window must be >= 1")
    cfg["data_dir"] = os.path.expanduser(str(cfg["data_dir"]))
    cfg["key_file"] = os.path.expanduser(str(cfg["key_file"]))
    return cfg


def load_key(key_file):
    """Load a 32-byte private key from a file. Enforces 0600 on POSIX.

    The file holds one hex key (with or without 0x). The key value is
    never printed or logged anywhere in this codebase.
    """
    path = Path(os.path.expanduser(str(key_file)))
    if not path.exists():
        raise ConfigError("key file not found: %s" % path)
    if os.name == "posix":
        mode = stat.S_IMODE(path.stat().st_mode)
        if mode & 0o077:
            raise ConfigError(
                "key file %s has mode %o -- run `chmod 600 %s` first "
                "(private key must not be readable by anyone else)"
                % (path, mode, path))
    text = path.read_text(encoding="utf-8").strip()
    if text.lower().startswith("0x"):
        text = text[2:]
    try:
        key = bytes.fromhex(text)
    except ValueError:
        raise ConfigError("key file %s is not hex" % path)
    if len(key) != 32 or key == b"\x00" * 32:
        raise ConfigError("key file %s is not a 32-byte private key" % path)
    return key


def miner_address(key):
    return address_from_privkey(key)
