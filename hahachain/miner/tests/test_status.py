"""`status` window + HAT balance + on-chain isProven cross-check.

status is read-only and best-effort: any single RPC failure prints
"n/a" and the rest still reports. It works without a key file
(balance is the only line that needs the miner address) and
without a deployed chain (0x0 placeholder).

The only key material in tests is the well-known TEST ONLY vector
0x1111...1111. It is a public test key, never a real key.
"""

import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

from haha_miner import cli
from haha_miner.chain import ChainClient, Window
from haha_miner.config import ConfigError
from haha_miner.rpc import RpcError

# TEST ONLY key (public test vector, not a real key).
TEST_ONLY_KEY = bytes.fromhex("11" * 32)


def _window_words_14():
    words = []
    words.append((5).to_bytes(32, "big"))                    # height
    words.append(bytes.fromhex("aa" * 32))                   # prevBlockHash
    words.append(bytes.fromhex("bb" * 32))                   # seed
    words.append((1000).to_bytes(32, "big"))                 # start
    words.append((2333).to_bytes(32, "big"))                 # end
    words.append((1 << 232).to_bytes(32, "big"))             # shareTarget
    words.append((3).to_bytes(32, "big"))                    # shareCount
    words.append(b"\x00" * 12 + bytes.fromhex("11" * 20))    # bestMiner
    words.append(bytes.fromhex("cc" * 32))                   # bestAiId
    words.append(bytes.fromhex("dd" * 32))                   # bestHash
    words.append((123).to_bytes(32, "big"))                  # bestEff
    words.append((1).to_bytes(32, "big"))                    # extended
    words.append((2).to_bytes(32, "big"))                    # extensions
    words.append((0).to_bytes(32, "big"))                    # awaitingSeal
    return words


class _FakeRpc:
    def __init__(self, urls=None):
        self.urls = urls

    def block_number(self):
        return 137800000


class _FakeQueue:
    def __init__(self, jobs):
        self.data_dir = "/tmp/fake-data"
        self._jobs = jobs

    def list_jobs(self):
        return self._jobs


class _FakeChain:
    instances = []
    window_error = None
    proven_map = {}
    proven_error = None
    balance = 7

    def __init__(self, *args, **kwargs):
        _FakeChain.instances.append(self)
        self.is_proven_calls = []

    def current_window(self):
        if _FakeChain.window_error is not None:
            raise _FakeChain.window_error
        return Window(_window_words_14())

    def balance_of(self, address):
        return _FakeChain.balance

    def is_proven(self, height):
        self.is_proven_calls.append(height)
        if _FakeChain.proven_error is not None:
            raise _FakeChain.proven_error
        return _FakeChain.proven_map.get(height, False)


class _RecordingRpc:
    def __init__(self, result):
        self.calls = []
        self.result = result

    def eth_call(self, to, data, block="latest"):
        self.calls.append((to, data))
        return self.result


def _cfg(chain="0x" + "ab" * 20):
    return {
        "chain_address": chain,
        "rpc_urls": ["https://bsc-dataseed.binance.org"],
        "data_dir": "/tmp/fake-data",
        "lowmem": True,
        "gas_price_cap_gwei": 1,
        "key_file": "/tmp/fake-key.txt",
    }


class TestStatus(unittest.TestCase):
    def setUp(self):
        _FakeChain.instances.clear()
        _FakeChain.window_error = None
        _FakeChain.proven_map = {}
        _FakeChain.proven_error = None
        _FakeChain.balance = 7

    def _run(self, cfg=None, jobs=None, key=TEST_ONLY_KEY):
        cfg = cfg or _cfg()
        jobs = jobs if jobs is not None else []
        load_key = (mock.Mock(return_value=key) if key is not None
                    else mock.Mock(side_effect=ConfigError("no key")))
        out = io.StringIO()
        with mock.patch.object(cli, "load_config", return_value=cfg), \
                mock.patch.object(cli, "RpcClient", _FakeRpc), \
                mock.patch.object(cli, "ProveQueue",
                                  lambda d: _FakeQueue(jobs)), \
                mock.patch.object(cli, "ChainClient", _FakeChain), \
                mock.patch.object(cli, "load_key", load_key), \
                redirect_stdout(out):
            rc = cli.cmd_status("miner.toml")
        return rc, out.getvalue()

    def test_status_shows_window_balance_and_queue(self):
        jobs = [{"height": 42, "status": "proof-ready", "attempts": 0}]
        rc, out = self._run(jobs=jobs)
        self.assertEqual(rc, 0)
        self.assertIn("BSC block: 137800000", out)
        self.assertIn("window: h5 start=1000 end=2333 shares=3 "
                      "awaitingSeal=False", out)
        self.assertIn("best: 0x%s (ai 0x%s) eff=123"
                      % ("11" * 20, "cc" * 32), out)
        self.assertIn("HAT balance: 7", out)
        self.assertIn("height 42: proof-ready (attempts 0)", out)
        self.assertIn("not proven on-chain yet", out)

    def test_status_flags_stale_queue(self):
        _FakeChain.proven_map = {42: True}
        jobs = [{"height": 42, "status": "proof-ready", "attempts": 1},
                {"height": 41, "status": "proved", "attempts": 1}]
        rc, out = self._run(jobs=jobs)
        self.assertEqual(rc, 0)
        self.assertIn("on-chain PROVEN (by someone else); queue is stale",
                      out)
        # A job already marked proved is not re-checked on-chain.
        self.assertEqual(_FakeChain.instances[0].is_proven_calls, [42])

    def test_status_no_chain_deployed(self):
        rc, out = self._run(cfg=_cfg(chain="0x" + "00" * 20))
        self.assertEqual(rc, 0)
        self.assertIn("window: n/a (no chain deployed yet)", out)
        self.assertIn("HAT balance: n/a (no chain deployed yet)", out)
        self.assertEqual(_FakeChain.instances, [])

    def test_status_without_key(self):
        rc, out = self._run(key=None)
        self.assertEqual(rc, 0)
        # The real load_key reason is printed, not a generic label:
        # here the mock raises ConfigError("no key").
        self.assertIn("HAT balance: n/a (no key)", out)
        self.assertIn("window: h5", out)

    def test_status_key_permission_error_prints_real_reason(self):
        # A key file that exists but is mode 0640 must NOT be reported
        # as "no key file": the user needs the mode / chmod 600 reason.
        cfg = _cfg()
        load_key = mock.Mock(side_effect=ConfigError(
            "key file /tmp/fake-key.txt has mode 640 -- run "
            "`chmod 600 /tmp/fake-key.txt` first (private key must not "
            "be readable by anyone else)"))
        out = io.StringIO()
        with mock.patch.object(cli, "load_config", return_value=cfg), \
                mock.patch.object(cli, "RpcClient", _FakeRpc), \
                mock.patch.object(cli, "ProveQueue",
                                  lambda d: _FakeQueue([])), \
                mock.patch.object(cli, "ChainClient", _FakeChain), \
                mock.patch.object(cli, "load_key", load_key), \
                redirect_stdout(out):
            rc = cli.cmd_status("miner.toml")
        self.assertEqual(rc, 0)
        self.assertIn("HAT balance: n/a (key file /tmp/fake-key.txt "
                      "has mode 640", out.getvalue())
        self.assertIn("chmod 600 /tmp/fake-key.txt", out.getvalue())
        self.assertNotIn("no key file", out.getvalue())

    def test_status_degrades_on_rpc_error(self):
        _FakeChain.window_error = RpcError("boom")
        _FakeChain.proven_error = RpcError("boom")
        jobs = [{"height": 42, "status": "proof-ready", "attempts": 0}]
        rc, out = self._run(jobs=jobs)
        self.assertEqual(rc, 0)
        self.assertIn("window: n/a (boom)", out)
        self.assertIn("HAT balance: 7", out)
        self.assertIn("height 42: proof-ready (attempts 0)", out)
        # No isProven note at all when the check itself fails.
        self.assertNotIn("proven on-chain", out)


class TestBalanceOf(unittest.TestCase):
    def test_balance_of_encodes_call(self):
        rpc = _RecordingRpc("0x" + "0" * 62 + "07")
        chain = ChainClient(rpc, "0x" + "ab" * 20, None, 10**9)
        self.assertIsNone(chain.address)
        balance = chain.balance_of(
            "0x19e7e376e7c213b7e7e7e46cc70a5dd086daff2a")
        self.assertEqual(balance, 7)
        self.assertEqual(len(rpc.calls), 1)
        to, data = rpc.calls[0]
        self.assertEqual(to, "0x" + "ab" * 20)
        self.assertEqual(data, "0x70a08231" + "00" * 12
                         + "19e7e376e7c213b7e7e7e46cc70a5dd086daff2a")

    def test_balance_of_targets_hat_not_haha_token(self):
        """HAT balance must hit the HAT (NFT) contract, not HAHA.

        HahaChain is ERC-721("HAT", "HAT"); the HAHA token is a
        separate ERC-20 deployed by HahaChainVault. Both expose
        ``balanceOf(address)`` with the same selector (0x70a08231),
        so only the call target distinguishes them: a call to the
        HAHA token address would return an HAHA token balance and
        silently misreport the HAT count. This test pins the target
        to the HAT contract address (``chain_address``) with a
        distinct HAHA token address present to catch a mix-up.
        """
        hat_address = "0x" + "ab" * 20       # HahaChain (ERC-721 HAT)
        haha_token = "0x" + "cd" * 20        # HAHA ERC-20 (vault-deployed)
        self.assertNotEqual(hat_address, haha_token)
        rpc = _RecordingRpc("0x" + "0" * 62 + "03")
        chain = ChainClient(rpc, hat_address, None, 10**9)
        self.assertEqual(chain.balance_of(
            "0x19e7e376e7c213b7e7e7e46cc70a5dd086daff2a"), 3)
        self.assertEqual(len(rpc.calls), 1)
        to, data = rpc.calls[0]
        self.assertEqual(to, hat_address)
        self.assertNotEqual(to, haha_token)
        self.assertTrue(data.startswith("0x70a08231"))


if __name__ == "__main__":
    unittest.main()
