"""Keccak-256 vectors + incremental/copy behaviour."""

import unittest

from haha_miner.keccak import Keccak256, keccak256


class TestKeccak(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(
            keccak256(b"").hex(),
            "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470")

    def test_abc(self):
        self.assertEqual(
            keccak256(b"abc").hex(),
            "4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45")

    def test_genesis_seed_vector(self):
        # Spec SS4.1: GENESIS_SEED = keccak256(b"haha.meme").
        self.assertEqual(
            keccak256(b"haha.meme").hex(),
            "98bd5f74b3de60112d763c48396460a0d4315f4042e28f16b999d79a34f40295")

    def test_incremental_matches_oneshot(self):
        data = b"x" * 300  # spans more than two blocks
        h = Keccak256()
        for i in range(0, len(data), 37):
            h.update(data[i:i + 37])
        self.assertEqual(h.digest(), keccak256(data))

    def test_copy_reuses_prefix(self):
        base = Keccak256()
        base.update(b"A" * 136)
        a = base.copy()
        a.update(b"one")
        b = base.copy()
        b.update(b"two")
        self.assertNotEqual(a.digest(), b.digest())
        # Same suffix after the same prefix gives the same digest.
        c = base.copy()
        c.update(b"one")
        self.assertEqual(a.digest(), c.digest())


if __name__ == "__main__":
    unittest.main()
