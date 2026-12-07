"""BSC JSON-RPC client, stdlib only (urllib), with multi-URL failover.

No API keys: the default endpoints are the public BSC dataseeds.
All methods raise :class:`RpcError` on transport failure, RPC error,
or timeout so the caller can retry on the next URL / next loop tick.
"""

import json
import time
import urllib.request
import urllib.error

DEFAULT_RPC_URLS = [
    "https://bsc-dataseed.binance.org",
    "https://bsc-dataseed1.defibit.io",
    "https://bsc.publicnode.com",
]

DEFAULT_TIMEOUT = 15


class RpcError(Exception):
    pass


class RpcClient:
    def __init__(self, urls=None, timeout=DEFAULT_TIMEOUT):
        self.urls = list(urls) if urls else list(DEFAULT_RPC_URLS)
        if not self.urls:
            raise ValueError("rpc: no URLs configured")
        self.timeout = timeout
        self._next = 0

    def _post(self, url, payload):
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            raise RpcError("HTTP %s from %s" % (exc.code, url))
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RpcError("%s: %s" % (url, exc))

    def call(self, method, params=None):
        """Try each URL in rotation until one answers; raise RpcError if none do."""
        payload = {"jsonrpc": "2.0", "id": 1, "method": method,
                   "params": params or []}
        errors = []
        for i in range(len(self.urls)):
            url = self.urls[(self._next + i) % len(self.urls)]
            try:
                result = self._post(url, payload)
            except RpcError as exc:
                errors.append(str(exc))
                continue
            self._next = (self._next + i + 1) % len(self.urls)
            if "error" in result:
                err = result["error"]
                raise RpcError("RPC error %s: %s" % (err.get("code"), err.get("message")))
            return result.get("result")
        raise RpcError("all RPC URLs failed: " + "; ".join(errors))

    # -- typed helpers -------------------------------------------------
    def block_number(self):
        return int(self.call("eth_blockNumber"), 16)

    def gas_price(self):
        return int(self.call("eth_gasPrice"), 16)

    def get_nonce(self, address):
        return int(self.call("eth_getTransactionCount",
                             [address, "pending"]), 16)

    def eth_call(self, to, data, block="latest"):
        return self.call("eth_call", [{"to": to, "data": data}, block])

    def estimate_gas(self, sender, to, data, value=0):
        return int(self.call("eth_estimateGas", [{
            "from": sender, "to": to, "value": hex(value),
            "data": data}]), 16)

    def send_raw_transaction(self, raw_tx):
        return self.call("eth_sendRawTransaction", ["0x" + raw_tx.hex()])

    def get_transaction_receipt(self, tx_hash):
        return self.call("eth_getTransactionReceipt", [tx_hash])

    def wait_receipt(self, tx_hash, timeout=180, poll=3):
        """Poll until the receipt appears; returns None on timeout."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            receipt = self.get_transaction_receipt(tx_hash)
            if receipt is not None:
                return receipt
            time.sleep(poll)
        return None
