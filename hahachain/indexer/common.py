# HahaChain indexer — shared helpers.
#
# Conventions borrowed from the production V1 indexer (repo indexer/):
# env file at /etc/haha/haha-chain-indexer.env (0600, server only), BSC
# JSON-RPC client with rotation + exponential backoff, keccak256 via
# pycryptodome, topic0 computed from the event signature, uint256 as
# NUMERIC in Postgres, addresses/hashes as BYTEA. This module is
# standalone: it does NOT import the V1 indexer and never touches the
# V1 database (haha_indexer). The HahaChain indexer has its own database
# (haha_chain_indexer) and its own env file.
#
# No secrets in code: DATABASE_URL / BSC_RPC_URLS / contract addresses
# come only from the env file (see env.example).

import json
import os
import time
import urllib.error
import urllib.request

try:
    from Cryptodome.Hash import keccak as _keccak_mod
except ImportError:  # local dev venvs install pycryptodome as Crypto
    from Crypto.Hash import keccak as _keccak_mod

CHAIN_ID = 56
CONFIRMATIONS = 3  # same as V1 production: BSC reorgs deeper than 3 are ~never seen
MAX_RANGE = 2000   # eth_getLogs span; halved on "range too large" / 429
MIN_RANGE = 50
RPC_TIMEOUT = 15
RPC_MAX_RPS = 5    # per endpoint, per second (same as V1)

ZERO_ADDRESS = "0x" + "00" * 20
ZERO_BYTES32 = "0x" + "00" * 32


def keccak256(data, raw=False):
    """keccak256. Accepts bytes, or a hex string with 0x. Returns a 0x hex
    string by default, or raw bytes with raw=True."""
    if isinstance(data, str):
        data = bytes.fromhex(data[2:] if data.startswith("0x") else data)
    k = _keccak_mod.new(digest_bits=256)
    k.update(data)
    out = k.digest()
    return out if raw else "0x" + out.hex()


def topic0(signature):
    """topic0 of an event signature string, e.g.
    topic0("Transfer(address,address,uint256)")."""
    return keccak256(signature.encode())


def get_config(env_path=None):
    """Load KEY=VALUE env file (ignores blanks/# comments) into os.environ
    without overwriting already-set variables. Returns dict of the values
    this indexer reads. Raises FileNotFoundError if the file is missing —
    fail closed, never fall back to defaults for addresses/DB."""
    path = env_path or os.environ.get(
        "HAHA_CHAIN_INDEXER_ENV", "/etc/haha/haha-chain-indexer.env")
    cfg = {}
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip().strip('"').strip("'")
                os.environ.setdefault(k.strip(), cfg[k.strip()])
    else:
        if os.environ.get("HAHA_CHAIN_ALLOW_NO_ENV") != "1":
            raise FileNotFoundError(
                "env file not found: %s (set HAHA_CHAIN_INDEXER_ENV or "
                "HAHA_CHAIN_ALLOW_NO_ENV=1 for tests)" % path)
    cfg["DATABASE_URL"] = os.environ.get("DATABASE_URL", "")
    cfg["BSC_RPC_URLS"] = os.environ.get("BSC_RPC_URLS", "")
    cfg["HAHA_CHAIN"] = os.environ.get("HAHA_CHAIN", "").lower()
    cfg["HAHA_CHAIN_VAULT"] = os.environ.get("HAHA_CHAIN_VAULT", "").lower()
    cfg["HAHA_TOKEN"] = os.environ.get("HAHA_TOKEN", "").lower()
    cfg["HAHA_CHAIN_START_BLOCK"] = os.environ.get(
        "HAHA_CHAIN_START_BLOCK", "")
    return cfg


def h2b(s):
    """0x hex -> bytes."""
    return bytes.fromhex(s[2:] if s.startswith("0x") else s)


def b2h(b):
    """bytes -> 0x hex."""
    return "0x" + bytes(b).hex()


def addr2b(a):
    return h2b(a)


def mask_url(url):
    """For logs: hide any password/query token in a URL."""
    if "://" in url and "@" in url.split("://", 1)[1]:
        scheme, rest = url.split("://", 1)
        return scheme + "://" + "***@" + rest.split("@", 1)[1]
    return url


class RpcError(Exception):
    pass


class RpcClient:
    """Minimal BSC JSON-RPC client: rotates endpoints, per-endpoint rate
    limit, exponential backoff 1-60s, switch endpoint after 3 consecutive
    failures. Same shape as the V1 indexer's RpcClient, trimmed to the
    calls this indexer needs (no eth_call batching beyond single calls)."""

    def __init__(self, urls):
        self.urls = [u.strip() for u in urls if u.strip()]
        if not self.urls:
            raise RpcError("no BSC_RPC_URLS configured")
        self.idx = 0
        self.failures = 0
        self.last_call = 0.0

    def _throttle(self):
        now = time.time()
        gap = 1.0 / RPC_MAX_RPS
        if now - self.last_call < gap:
            time.sleep(gap - (now - self.last_call))
        self.last_call = time.time()

    def call(self, method, params=None):
        payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method,
                              "params": params or []}).encode()
        backoff = 1.0
        for attempt in range(12):
            url = self.urls[self.idx]
            self._throttle()
            req = urllib.request.Request(
                url, data=payload,
                headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=RPC_TIMEOUT) as r:
                    body = json.loads(r.read())
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                self.failures += 1
                if self.failures >= 3:
                    self.idx = (self.idx + 1) % len(self.urls)
                    self.failures = 0
                time.sleep(min(backoff, 60.0))
                backoff *= 2
                continue
            self.failures = 0
            if "error" in body:
                err = body["error"]
                msg = str(err.get("message", err))
                if "429" in msg or "limit" in msg.lower():
                    time.sleep(min(backoff, 60.0))
                    backoff *= 2
                    continue
                raise RpcError("%s: %s" % (method, msg))
            return body.get("result")
        raise RpcError("%s: failed after retries" % method)

    def block_number(self):
        return int(self.call("eth_blockNumber"), 16)

    def get_block(self, number):
        return self.call("eth_getBlockByNumber", [hex(number), False])

    def get_logs(self, address, from_block, to_block, topics=None):
        params = {"fromBlock": hex(from_block), "toBlock": hex(to_block),
                  "address": address}
        if topics:
            params["topics"] = topics
        return self.call("eth_getLogs", [params]) or []

    def get_receipt(self, tx_hash):
        return self.call("eth_getTransactionReceipt", [tx_hash])

    def eth_call(self, to, data, block="latest"):
        return self.call("eth_call", [{"to": to, "data": data}, block])
