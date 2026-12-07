"""Share hash (spec SS8.1), seed chain (SS4.1), effective window (SS6.3)."""

import unittest

from haha_miner.chain import (
    GENESIS_SEED, MAX_TARGET, WINDOW_BLOCKS, effective_window, seed_chain,
    seed_of, share_hash, share_hash_with_base, share_search_base)
from haha_miner.keccak import keccak256

CHAIN = "0x000000000000000000000000000000000000c0de"  # placeholder
MINER = "0x1111111111111111111111111111111111111111"
PREV = "0x" + "ab" * 32


class TestShareHash(unittest.TestCase):
    def test_matches_manual_abi_encode(self):
        # Independent layout: 7 x 32-byte words, no helper reuse.
        domain = keccak256(b"HAHA_CHAIN_SHARE_V1")
        payload = (
            domain
            + (56).to_bytes(32, "big")
            + bytes.fromhex("00" * 12 + CHAIN[2:])
            + (7).to_bytes(32, "big")
            + bytes.fromhex(PREV[2:])
            + bytes.fromhex("00" * 12 + MINER[2:])
            + (3).to_bytes(32, "big")
        )
        self.assertEqual(share_hash(CHAIN, 7, PREV, MINER, 3),
                         keccak256(payload))

    def test_nonce_changes_hash(self):
        self.assertNotEqual(share_hash(CHAIN, 7, PREV, MINER, 0),
                            share_hash(CHAIN, 7, PREV, MINER, 1))

    def test_prefix_base_reuse(self):
        base = share_search_base(CHAIN, 7, PREV, MINER)
        for nonce in (0, 1, 12345):
            self.assertEqual(
                share_hash_with_base(base, PREV, MINER, nonce),
                share_hash(CHAIN, 7, PREV, MINER, nonce))

    def test_easy_target_finds_share(self):
        # With a target of 2^255 about half the nonces are valid.
        target = 1 << 255
        hits = sum(
            1 for nonce in range(20)
            if int.from_bytes(share_hash(CHAIN, 7, PREV, MINER, nonce),
                              "big") < target)
        self.assertGreater(hits, 0)
        self.assertLess(hits, 20)


class TestSeedChain(unittest.TestCase):
    def test_genesis(self):
        self.assertEqual(seed_of(1), GENESIS_SEED)
        self.assertEqual(seed_chain(1), [GENESIS_SEED])

    def test_step_matches_spec_formula(self):
        domain = keccak256(b"HAHA_CHAIN_SEED_V1")
        seeds = seed_chain(3)
        expect2 = keccak256(domain + seeds[0] + (2).to_bytes(32, "big"))
        expect3 = keccak256(domain + seeds[1] + (3).to_bytes(32, "big"))
        self.assertEqual(seeds[1], expect2)
        self.assertEqual(seeds[2], expect3)

    def test_deterministic(self):
        self.assertEqual(seed_chain(5), seed_chain(5))


class TestEffectiveWindow(unittest.TestCase):
    def test_no_extension_before_end(self):
        end, target, ext = effective_window(1000, 1 << 200, 0, 999)
        self.assertEqual((end, target, ext), (1000, 1 << 200, 0))

    def test_empty_window_at_end_extends_once(self):
        # Spec SS6.3: ext is already 1 when bn == end.
        end, target, ext = effective_window(1000, 1 << 200, 0, 1000)
        self.assertEqual(ext, 1)
        self.assertEqual(end, 1000 + WINDOW_BLOCKS)
        self.assertEqual(target, 1 << 202)  # x4 once

    def test_empty_window_far_past_end(self):
        end, target, ext = effective_window(1000, 1 << 200, 0,
                                            1000 + 2 * WINDOW_BLOCKS)
        self.assertEqual(ext, 3)
        self.assertEqual(end, 1000 + 3 * WINDOW_BLOCKS)
        self.assertEqual(target, 1 << 206)  # x4 three times

    def test_target_saturates_at_max(self):
        end, target, ext = effective_window(1000, MAX_TARGET - 1, 0, 1000)
        self.assertEqual(target, MAX_TARGET)
        self.assertEqual(ext, 1)

    def test_window_with_shares_never_extends(self):
        end, target, ext = effective_window(1000, 1 << 200, 5,
                                            1000 + 9 * WINDOW_BLOCKS)
        self.assertEqual((end, target, ext), (1000, 1 << 200, 0))


if __name__ == "__main__":
    unittest.main()
