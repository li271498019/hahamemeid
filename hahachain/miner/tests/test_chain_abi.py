"""ABI encoding, currentWindow decoding (11- and 14-field replies),
winner detection from a seal receipt, haha-prove wrapper (fake binary).
No network, no real transactions."""

import json
import os
import stat
import tempfile
import unittest

from haha_miner import abi
from haha_miner.chain import (BLOCK_SEALED_TOPIC0, SealedHeader, Window,
                              winner_from_seal_receipt)
from haha_miner.prover import ProverError, find_haha_prove, prover_env, run_prove


# Function selectors pinned against the #198 split contract in main
# (aca0d89, verified 2026-12-06 with the miner's own keccak, itself
# cross-checked against the known selectors a9059cbb / 095ea7b3 /
# 18160ddd). If a signature string drifts, this test fails first.
EXPECTED_SELECTORS = {
    "seal(uint256)": "86fe212d",
    "prove(uint256,bytes,bytes)": "3623cd36",
    "submitShare(uint256)": "ba2c0f2f",
    "currentWindow()": "ba0bafb4",
    "seedOf(uint256)": "82829f74",
    "isProven(uint256)": "197ede63",
    "sealedHeaderOf(uint256)": "fed3e006",
    "tip()": "2755cd2d",
    "shareHash(uint256,bytes32,address,uint256)": "1ba90881",
    "isEligibleMiner(address)": "2fb9eed2",
}

# BlockSealed topic0 pinned against the #198 event:
# BlockSealed(uint256,bytes32,bytes32,bytes32,bytes32,address,bytes32,
# bytes32,uint256,uint32,uint64,uint64,uint256,uint16)
# (indexed: height, blockHash, miner).
EXPECTED_BLOCK_SEALED_TOPIC0 = (
    "d7f6b994b95730b9b513a195ee129bf7dc0c663b455fbe100c1ec6d8cf5a3bee")


def _window_words(nfields):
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
    if nfields == 14:
        words.append((1).to_bytes(32, "big"))                # extended
        words.append((2).to_bytes(32, "big"))                # extensions
        words.append((0).to_bytes(32, "big"))                # awaitingSeal
    return words


class TestAbi(unittest.TestCase):
    def test_selector_is_4_bytes(self):
        sel = abi.selector("submitShare(uint256)")
        self.assertEqual(len(sel), 4)
        self.assertEqual(sel.hex(), abi.selector("submitShare(uint256)").hex())

    def test_selectors_match_split_contract(self):
        """Every selector the miner sends, pinned to #198 (aca0d89)."""
        for sig, expected in EXPECTED_SELECTORS.items():
            self.assertEqual(abi.selector(sig).hex(), expected, sig)

    def test_block_sealed_topic0_pinned(self):
        self.assertEqual(BLOCK_SEALED_TOPIC0.hex(),
                         EXPECTED_BLOCK_SEALED_TOPIC0)

    def test_submit_share_calldata(self):
        data = abi.encode_call("submitShare(uint256)", [abi.u256(42)])
        self.assertEqual(data[:4], abi.selector("submitShare(uint256)"))
        self.assertEqual(int.from_bytes(data[4:36], "big"), 42)
        self.assertEqual(len(data), 36)

    def test_prove_calldata_dynamic_offsets(self):
        pv = b"\x01\x02\x03"
        proof = b"\x04\x05"
        data = abi.encode_call("prove(uint256,bytes,bytes)",
                               [abi.u256(7), ("bytes", pv), ("bytes", proof)])
        self.assertEqual(int.from_bytes(data[4:36], "big"), 7)
        # head offsets: pv at 0x60, proof after pv word block.
        self.assertEqual(int.from_bytes(data[36:68], "big"), 0x60)
        pv_off = 0x60
        pv_len = int.from_bytes(data[4 + pv_off:4 + pv_off + 32], "big")
        self.assertEqual(pv_len, 3)
        proof_off = int.from_bytes(data[68:100], "big")
        self.assertEqual(proof_off, 0x60 + 32 + 32)

    def test_decode_words_rejects_bad_length(self):
        with self.assertRaises(ValueError):
            abi.decode_words(b"\x00" * 31)


class TestWindow(unittest.TestCase):
    def test_decode_11_fields(self):
        win = Window(_window_words(11))
        self.assertEqual(win.height, 5)
        self.assertEqual(win.share_count, 3)
        self.assertFalse(win.v12)
        self.assertEqual(win.best_miner,
                         "0x" + "11" * 20)

    def test_decode_14_fields(self):
        win = Window(_window_words(14))
        self.assertTrue(win.v12)
        # Full field order per #198 currentWindow().
        self.assertEqual(win.height, 5)
        self.assertEqual(win.prev_block_hash, "0x" + "aa" * 32)
        self.assertEqual(win.seed, "0x" + "bb" * 32)
        self.assertEqual(win.start, 1000)
        self.assertEqual(win.end, 2333)
        self.assertEqual(win.share_target, 1 << 232)
        self.assertEqual(win.share_count, 3)
        self.assertEqual(win.best_miner, "0x" + "11" * 20)
        self.assertEqual(win.best_ai_id, "0x" + "cc" * 32)
        self.assertEqual(win.best_hash, "0x" + "dd" * 32)
        self.assertEqual(win.best_eff, 123)
        self.assertTrue(win.extended)
        self.assertEqual(win.extensions, 2)
        self.assertFalse(win.awaiting_seal)

    def test_awaiting_seal_fallback(self):
        win = Window(_window_words(11))
        self.assertTrue(win.awaiting_seal_at(2333))
        self.assertFalse(win.awaiting_seal_at(2332))

    def test_bad_word_count(self):
        with self.assertRaises(ValueError):
            Window(_window_words(11)[:5])


class TestWinnerFromReceipt(unittest.TestCase):
    def test_finds_miner_topic(self):
        winner = "0x" + "22" * 20
        receipt = {"logs": [{
            "topics": ["0x" + BLOCK_SEALED_TOPIC0.hex(),
                       "0x" + (5).to_bytes(32, "big").hex(),
                       "0x" + ("ab" * 32),
                       "0x" + ("00" * 12 + "22" * 20)],
            "data": "0x"}]}
        self.assertEqual(winner_from_seal_receipt(receipt), winner)

    def test_no_matching_log(self):
        self.assertIsNone(winner_from_seal_receipt({"logs": []}))
        self.assertIsNone(winner_from_seal_receipt(None))


def _sealed_header_words():
    """15 words in HahaTypes.SealedHeader order (#198)."""
    words = []
    words.append(bytes.fromhex("11" * 32))                   # blockHash
    words.append(bytes.fromhex("22" * 32))                   # prevBlockHash
    words.append(bytes.fromhex("33" * 32))                   # seed
    words.append(bytes.fromhex("44" * 32))                   # winningShareHash
    words.append(b"\x00" * 12 + bytes.fromhex("55" * 20))    # miner
    words.append((1000).to_bytes(32, "big"))                 # windowStart
    words.append((7).to_bytes(32, "big"))                    # shareCount
    words.append(bytes.fromhex("66" * 32))                   # aiId
    words.append((2333).to_bytes(32, "big"))                 # windowEnd
    words.append((3000).to_bytes(32, "big"))                 # sealedAt
    words.append((1 << 232).to_bytes(32, "big"))             # shareTarget
    words.append((2).to_bytes(32, "big"))                    # extensions
    words.append((3).to_bytes(32, "big"))                    # totalWinsAtSeal
    words.append((5).to_bytes(32, "big"))                    # handleBits
    words.append(bytes.fromhex("77" * 32))                   # drawEntropy
    return words


class TestSealedHeader(unittest.TestCase):
    def test_decode_15_fields_in_struct_order(self):
        hd = SealedHeader(_sealed_header_words())
        self.assertEqual(hd.block_hash, "0x" + "11" * 32)
        self.assertEqual(hd.prev_block_hash, "0x" + "22" * 32)
        self.assertEqual(hd.seed, "0x" + "33" * 32)
        self.assertEqual(hd.winning_share_hash, "0x" + "44" * 32)
        self.assertEqual(hd.miner, "0x" + "55" * 20)
        self.assertEqual(hd.window_start, 1000)
        self.assertEqual(hd.share_count, 7)
        self.assertEqual(hd.ai_id, "0x" + "66" * 32)
        self.assertEqual(hd.window_end, 2333)
        self.assertEqual(hd.sealed_at, 3000)
        self.assertEqual(hd.share_target, 1 << 232)
        self.assertEqual(hd.extensions, 2)
        self.assertEqual(hd.total_wins_at_seal, 3)
        self.assertEqual(hd.handle_bits, 5)
        self.assertEqual(hd.draw_entropy, "0x" + "77" * 32)
        self.assertTrue(hd.sealed)

    def test_unsealed_header(self):
        words = [b"\x00" * 32] * 15
        hd = SealedHeader(words)
        self.assertFalse(hd.sealed)

    def test_bad_word_count(self):
        with self.assertRaises(ValueError):
            SealedHeader(_sealed_header_words()[:14])


class _FakeRpc:
    """Offline eth_call stub: answers sealedHeaderOf / seedOf only."""

    def __init__(self, header_words, seed):
        self.header_words = header_words
        self.seed = seed

    def eth_call(self, to, data, block="latest"):
        raw = bytes.fromhex(data[2:])
        sel = raw[:4]
        if sel == abi.selector("sealedHeaderOf(uint256)"):
            return "0x" + b"".join(self.header_words).hex()
        if sel == abi.selector("seedOf(uint256)"):
            return "0x" + self.seed.hex()
        raise AssertionError("unexpected call: %s" % data)


class TestChainClientReads(unittest.TestCase):
    def test_sealed_header_and_seed_of(self):
        from haha_miner.chain import ChainClient
        seed = bytes.fromhex("33" * 32)
        rpc = _FakeRpc(_sealed_header_words(), seed)
        client = ChainClient(rpc, "0x" + "00" * 20,
                             bytes.fromhex("11" * 32), 10**9)
        header = client.sealed_header(5)
        self.assertEqual(header.miner, "0x" + "55" * 20)
        self.assertEqual(header.seed, "0x" + "33" * 32)
        self.assertEqual(client.sealed_miner(5), "0x" + "55" * 20)
        self.assertEqual(client.seed_of(5), "0x" + "33" * 32)

    def test_sealed_miner_none_when_unsealed(self):
        from haha_miner.chain import ChainClient
        rpc = _FakeRpc([b"\x00" * 32] * 15, bytes(32))
        client = ChainClient(rpc, "0x" + "00" * 20,
                             bytes.fromhex("11" * 32), 10**9)
        self.assertIsNone(client.sealed_miner(5))


class TestProverWrapper(unittest.TestCase):
    def _fake_binary(self, directory, body):
        path = os.path.join(directory, "haha-prove")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("#!/usr/bin/env python3\n" + body)
        os.chmod(path, 0o755)
        return path

    def test_prover_env_lowmem(self):
        env = prover_env(lowmem=True)
        self.assertEqual(env["SP1_PROVER"], "cpu")
        self.assertEqual(env["SP1_WORKER_NUM_CORE_WORKERS"], "1")
        self.assertEqual(env["RUST_LOG"], "info")

    def test_prover_env_does_not_override_user_values(self):
        os.environ["SP1_WORKER_NUM_CORE_WORKERS"] = "4"
        try:
            env = prover_env(lowmem=True)
            self.assertEqual(env["SP1_WORKER_NUM_CORE_WORKERS"], "4")
        finally:
            del os.environ["SP1_WORKER_NUM_CORE_WORKERS"]

    def test_find_missing_binary(self):
        with self.assertRaises(ProverError):
            find_haha_prove("definitely-not-a-real-binary-xyz")

    def test_run_prove_with_fake_binary(self):
        with tempfile.TemporaryDirectory() as d:
            out_path = os.path.join(d, "h9.json")
            body = (
                "import json, sys\n"
                "out = sys.argv[sys.argv.index('--out') + 1]\n"
                "json.dump({'height': 9, 'steps': 100, 'score': 5,\n"
                "  'mode': 'groth16', 'prove_seconds': 1.0,\n"
                "  'publicValues': '0x' + 'ab' * 40,\n"
                "  'proof': '0x' + 'cd' * 64}, open(out, 'w'))\n")
            binary = self._fake_binary(d, body)
            result = run_prove(binary, 9, "0x" + "00" * 20, 56, out_path,
                               lowmem=True)
            self.assertEqual(result["height"], 9)
            self.assertTrue(result["proof"].startswith("0x"))

    def test_run_prove_rejects_empty_proof(self):
        with tempfile.TemporaryDirectory() as d:
            out_path = os.path.join(d, "h9.json")
            body = (
                "import json, sys\n"
                "out = sys.argv[sys.argv.index('--out') + 1]\n"
                "json.dump({'height': 9, 'publicValues': '0x' + 'ab' * 40,\n"
                "  'proof': '0x'}, open(out, 'w'))\n")
            binary = self._fake_binary(d, body)
            with self.assertRaises(ProverError):
                run_prove(binary, 9, "0x" + "00" * 20, 56, out_path,
                          lowmem=True)

    def test_run_prove_nonzero_exit(self):
        with tempfile.TemporaryDirectory() as d:
            out_path = os.path.join(d, "h9.json")
            binary = self._fake_binary(d, "import sys; sys.exit(3)\n")
            with self.assertRaises(ProverError):
                run_prove(binary, 9, "0x" + "00" * 20, 56, out_path,
                          lowmem=True)


if __name__ == "__main__":
    unittest.main()
