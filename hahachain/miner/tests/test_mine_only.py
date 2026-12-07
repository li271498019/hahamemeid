"""Mine-only mode (prove_enabled=false) and prove-elsewhere portability.

An 8 GB home machine cannot prove (Groth16 peaks at ~15 GB RSS,
spec SS5.6), so it must be able to mine + seal without running the
prover, and its queued wins must be provable on another machine
(data dir copied over) or by anyone else.

The only key material in tests is the well-known TEST ONLY vector
0x1111...1111. It is a public test key, never a real key.
"""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from haha_miner import cli
from haha_miner.chain import Window, seed_of
from haha_miner.config import DEFAULTS, load_config
from haha_miner.engine import ProveWorker
from haha_miner.queue import ProveQueue

# TEST ONLY key (public test vector, not a real key).
TEST_ONLY_KEY_HEX = "11" * 32
TEST_ONLY_KEY = bytes.fromhex(TEST_ONLY_KEY_HEX)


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
    def block_number(self):
        return 137800000

    def call(self, method, params=None):
        if method == "eth_chainId":
            return "0x38"
        raise AssertionError("unexpected RPC call %s" % method)


class _FakeChain:
    """Chain stub: window height 5, eligible, seed matches local chain."""

    def __init__(self):
        self.rpc = _FakeRpc()
        self.chain = "0x" + "ab" * 20
        self.prove_calls = []

    def current_window(self):
        return Window(_window_words_14())

    def seed_of(self, height):
        return "0x" + seed_of(height).hex()

    def is_eligible_miner(self):
        return True, "0x" + "cc" * 32, "test.haha"

    def is_proven(self, height):
        return False

    def prove(self, height, public_values, proof):
        self.prove_calls.append((height, public_values, proof))
        return "0x" + "ab" * 32, {"status": "0x1"}


class _FakeMiner:
    instances = []

    def __init__(self, *args, **kwargs):
        _FakeMiner.instances.append(self)

    def mine_forever(self):
        return None

    def stop(self):
        pass


class _FakeWorker:
    instances = []

    def __init__(self, *args, **kwargs):
        _FakeWorker.instances.append(self)

    def run_forever(self):
        return None

    def stop(self):
        pass


class TestProveEnabledConfig(unittest.TestCase):
    def _write(self, directory, text, name="miner.toml"):
        path = os.path.join(directory, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def test_prove_enabled_defaults_true(self):
        self.assertTrue(DEFAULTS["prove_enabled"])
        with tempfile.TemporaryDirectory() as d:
            path = self._write(d, 'chain_address = "0x%s"\nkey_file = "k.txt"\n'
                               % ("ab" * 20))
            self.assertTrue(load_config(path)["prove_enabled"])

    def test_prove_enabled_parses_false(self):
        with tempfile.TemporaryDirectory() as d:
            path = self._write(d, 'chain_address = "0x%s"\nkey_file = "k.txt"\n'
                               'prove_enabled = false\n' % ("ab" * 20))
            self.assertFalse(load_config(path)["prove_enabled"])

    def test_prove_worker_enabled_helper(self):
        self.assertTrue(cli.prove_worker_enabled({"prove_enabled": True}))
        self.assertFalse(cli.prove_worker_enabled({"prove_enabled": False}))
        # Old configs without the key behave as before (prove on).
        self.assertTrue(cli.prove_worker_enabled({}))


class TestMineOnlyGating(unittest.TestCase):
    def setUp(self):
        _FakeMiner.instances.clear()
        _FakeWorker.instances.clear()

    def _run(self, prove_enabled, run_miner):
        cfg = {"prove_enabled": prove_enabled, "lowmem": True,
               "prove_max_attempts": 3}
        with mock.patch.object(cli, "Miner", _FakeMiner), \
                mock.patch.object(cli, "ProveWorker", _FakeWorker):
            return cli._run_with_worker(cfg, mock.Mock(), mock.Mock(),
                                        mock.Mock(), run_miner)

    def test_mine_skips_prove_worker_when_disabled(self):
        self.assertEqual(self._run(False, True), 0)
        self.assertEqual(len(_FakeMiner.instances), 1)
        self.assertEqual(len(_FakeWorker.instances), 0)

    def test_mine_starts_prove_worker_when_enabled(self):
        self.assertEqual(self._run(True, True), 0)
        self.assertEqual(len(_FakeMiner.instances), 1)
        self.assertEqual(len(_FakeWorker.instances), 1)

    def test_worker_command_always_proves(self):
        # `worker` is an explicit request to prove: it is not gated
        # by prove_enabled (that flag only affects `mine`).
        self.assertEqual(self._run(False, False), 0)
        self.assertEqual(len(_FakeWorker.instances), 1)


class TestCheckMineOnly(unittest.TestCase):
    def test_check_skips_haha_prove_when_mine_only(self):
        cfg = {"prove_enabled": False, "haha_prove": "haha-prove"}
        queue = mock.Mock()
        loaded = (cfg, TEST_ONLY_KEY, _FakeRpc(), _FakeChain(), queue)
        with mock.patch.object(cli, "_load_all", return_value=loaded), \
                mock.patch.object(cli, "find_haha_prove") as find:
            find.side_effect = AssertionError(
                "haha-prove must not be looked up in mine-only mode")
            out = io.StringIO()
            with redirect_stdout(out):
                rc = cli.cmd_check("miner.toml")
        self.assertEqual(rc, 0)
        self.assertIn("prove: DISABLED", out.getvalue())
        self.assertIn("check: OK", out.getvalue())
        find.assert_not_called()


class TestProofFilePortability(unittest.TestCase):
    def test_proof_file_prefers_stored_path_when_it_exists(self):
        with tempfile.TemporaryDirectory() as d:
            queue = ProveQueue(d)
            stored = os.path.join(d, "elsewhere.json")
            with open(stored, "w", encoding="utf-8") as fh:
                fh.write("{}")
            job = queue.enqueue(42, "0x" + "aa" * 32, "0x" + "ab" * 20, 56)
            job["proof_file"] = stored
            worker = ProveWorker({"lowmem": True, "prove_max_attempts": 3},
                                 None, queue, None)
            self.assertEqual(worker._proof_file_for(job), stored)

    def test_proof_file_falls_back_to_local_data_dir(self):
        # Data dir copied from another machine: the stored absolute
        # path points at the old machine (gone), but the proof file
        # for this height is in the current data dir.
        with tempfile.TemporaryDirectory() as d:
            queue = ProveQueue(d)
            local = queue.proof_path(42)
            local.write_text("{}", encoding="utf-8")
            job = queue.enqueue(42, "0x" + "aa" * 32, "0x" + "ab" * 20, 56)
            job["proof_file"] = "/old/machine/proofs/h42.json"
            worker = ProveWorker({"lowmem": True, "prove_max_attempts": 3},
                                 None, queue, None)
            self.assertEqual(worker._proof_file_for(job), str(local))

    def test_proof_file_none_when_nowhere(self):
        with tempfile.TemporaryDirectory() as d:
            queue = ProveQueue(d)
            job = queue.enqueue(42, "0x" + "aa" * 32, "0x" + "ab" * 20, 56)
            job["proof_file"] = "/old/machine/proofs/h42.json"
            worker = ProveWorker({"lowmem": True, "prove_max_attempts": 3},
                                 None, queue, None)
            self.assertEqual(worker._proof_file_for(job),
                             "/old/machine/proofs/h42.json")
            job["proof_file"] = None
            self.assertIsNone(worker._proof_file_for(job))

    def test_submit_proof_uses_local_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            queue = ProveQueue(d)
            local = queue.proof_path(42)
            local.write_text(json.dumps({
                "height": 42,
                "publicValues": "0x" + "11" * 32,
                "proof": "0x" + "22" * 64,
            }), encoding="utf-8")
            queue.enqueue(42, "0x" + "aa" * 32, "0x" + "ab" * 20, 56)
            queue.update(42, status="proof-ready",
                         proof_file="/old/machine/proofs/h42.json")
            chain = _FakeChain()
            worker = ProveWorker({"lowmem": True, "prove_max_attempts": 3},
                                 None, queue, chain)
            job = queue.next_proof_ready()
            self.assertTrue(worker._submit_proof(job))
            done = queue.get(42)
            self.assertEqual(done["status"], "proved")
            self.assertEqual(done["proof_file"], str(local))
            self.assertEqual(len(chain.prove_calls), 1)
            height, pv, proof = chain.prove_calls[0]
            self.assertEqual(height, 42)
            self.assertEqual(pv, bytes.fromhex("11" * 32))
            self.assertEqual(proof, bytes.fromhex("22" * 64))


if __name__ == "__main__":
    unittest.main()
