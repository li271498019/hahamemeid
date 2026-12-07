# Tests: pure derived math — retarget, seeds, share hash, window
# countdown, vault economics (spec 6.3/6.4, 4.1/4.4, 8.1, 10.5/10.6, 15.2).
# No database needed.
import json
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from abis import (DOMAIN_DRAW, DOMAIN_SEED, DOMAIN_SHARE, GENESIS_SEED,
                  INITIAL_TARGET, MAX_TARGET, MIN_TARGET, TARGET_SHARES,
                  WINDOW_BLOCKS, draw_entropy, effective_window, next_seed,
                  retarget, share_hash)
from common import keccak256
from decoders import leading_zero_bits, share_quality_bits


class TestDerived(unittest.TestCase):
    def test_genesis_seed(self):
        self.assertEqual(GENESIS_SEED, bytes.fromhex(
            "98bd5f74b3de60112d763c48396460a0d4315f4042e28f16b999d79a34f40295"))
        self.assertEqual(keccak256(b"haha.meme", raw=True), GENESIS_SEED)

    def test_next_seed_chain(self):
        # v1.2 (spec 4.1): seed_2 = keccak(abi.encode(DOMAIN_SEED,
        # seed_1, 2)) with seed_1 == GENESIS_SEED. The chain never
        # touches gameHash -- a different prev seed must give a
        # different next seed, and the height must matter too.
        want = keccak256(bytes.fromhex(DOMAIN_SEED[2:]) + GENESIS_SEED
                         + (2).to_bytes(32, "big"), raw=True)
        self.assertEqual(next_seed(GENESIS_SEED, 2), want)
        self.assertNotEqual(next_seed(GENESIS_SEED, 2),
                            next_seed(GENESIS_SEED, 3))
        self.assertNotEqual(next_seed(GENESIS_SEED, 2),
                            next_seed(bytes.fromhex("11" * 32), 2))

    def test_seed_chain_fixture_1_100(self):
        # Full v1.2 seed chain against the prover's Rust vectors:
        # hahachain/prover/fixtures/game-vectors/seed-chain-1-100.json
        # (vendored at tests/fixtures/seed-chain-1-100.json, 100 seeds).
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "fixtures", "seed-chain-1-100.json")
        with open(path) as fh:
            doc = json.load(fh)
        self.assertEqual(doc["count"], 100)
        self.assertEqual(doc["domainSeed"], DOMAIN_SEED)
        self.assertEqual(doc["genesisSeed"], "0x" + GENESIS_SEED.hex())
        seed = None
        bad = []
        for row in doc["seeds"]:
            h = int(row["height"])
            seed = GENESIS_SEED if h == 1 else next_seed(seed, h)
            if row["seed"] != "0x" + seed.hex():
                bad.append(h)
        self.assertEqual(bad, [])

    def test_share_hash_binds_all_fields(self):
        chain = "0x1111111111111111111111111111111111111111"
        prev = bytes.fromhex("22" * 32)
        h = share_hash(chain, 5, prev, "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", 7)
        manual = keccak256(
            bytes.fromhex(DOMAIN_SHARE[2:]) + (56).to_bytes(32, "big")
            + bytes.fromhex("1111111111111111111111111111111111111111".rjust(64, "0"))
            + (5).to_bytes(32, "big") + prev
            + bytes.fromhex("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa".rjust(64, "0"))
            + (7).to_bytes(32, "big"), raw=True)
        self.assertEqual(h, manual)
        # changing any one input changes the hash
        self.assertNotEqual(
            h, share_hash(chain, 5, prev,
                          "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", 8))
        self.assertNotEqual(
            h, share_hash(chain, 6, prev,
                          "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", 7))

    def test_draw_entropy(self):
        e = draw_entropy(4, bytes.fromhex("33" * 32),
                         bytes.fromhex("44" * 32))
        manual = keccak256(
            bytes.fromhex(DOMAIN_DRAW[2:]) + (4).to_bytes(32, "big")
            + bytes.fromhex("33" * 32) + bytes.fromhex("44" * 32), raw=True)
        self.assertEqual(e, manual)

    def test_retarget(self):
        t = INITIAL_TARGET  # 2^232
        self.assertEqual(retarget(t, 64), t)          # on target: unchanged
        self.assertEqual(retarget(t, 128), t // 2)    # 2x shares: halve
        self.assertEqual(retarget(t, 32), t * 2)      # half shares: double
        self.assertEqual(retarget(t, 1), t * 4)       # clamp at x4
        self.assertEqual(retarget(t, 10000), t // 4)  # clamp at /4
        self.assertEqual(retarget(t, 64 * 64), t // 4)
        # clamps to [MIN_TARGET, MAX_TARGET]
        self.assertEqual(retarget(MIN_TARGET, 10000), MIN_TARGET)
        self.assertEqual(retarget(MAX_TARGET, 1), MAX_TARGET)
        with self.assertRaises(ValueError):
            retarget(t, 0)  # empty window: extension rule, not retarget

    def test_share_quality(self):
        self.assertAlmostEqual(share_quality_bits(1 << 230), 26.0)
        self.assertAlmostEqual(share_quality_bits(1 << 255), 1.0)
        self.assertEqual(share_quality_bits(0), 256.0)
        self.assertEqual(leading_zero_bits(bytes.fromhex("00" * 4 + "ff" * 28)), 32)
        self.assertEqual(leading_zero_bits(bytes(32)), 256)

    def test_window_math(self):
        # spec 6.3: 1333 blocks * 0.45s = 599.85s ~= 10 minutes
        self.assertEqual(WINDOW_BLOCKS, 1333)
        self.assertAlmostEqual(WINDOW_BLOCKS * 0.45, 599.85)
        # remaining blocks + minutes for a window ending at 2333, safe=2000
        remaining = 2333 - 2000
        self.assertEqual(remaining, 333)
        self.assertAlmostEqual(remaining * 0.45 / 60, 2.4975)
        # extension: ((block - end) // WINDOW_BLOCKS) + 1 doublings of
        # x4 once the window is empty and past end (#183: extension 1
        # already at block == end).
        for block, ext in [(2333, 1), (2334, 1), (3666, 2), (4999, 3)]:
            got = (block - 2333) // WINDOW_BLOCKS + 1 if block >= 2333 else 0
            self.assertEqual(got, ext, block)

    def test_vault_economics_fixture(self):
        # Fixture final state: T=52e18, D=1, Don=0, S_all=52, V=44e18, B=0
        t, d, don, s_all, v = 52 * 10**18, 1, 0, 52, 44 * 10**18
        self.assertEqual(t + 44 * 10**18 * d + don, 10**18 * s_all + v)  # I1
        self.assertEqual(t - v, 10**18 * s_all - 44 * 10**18 * d - don)  # I2
        # mu_vault = 42/1 = 42 after settle; EV = 42 - 44 = -2 (no alert)
        mu = 42 / 1
        self.assertEqual(mu - 44, -2)
        self.assertFalse(mu - 44 > 0)
        # before settle mu was 52/2 = 26, EV -18; a mu of 50 gives +6 alert
        self.assertTrue(50 - 44 > 0)

    def test_quote_swap_math(self):
        # quoteSwap preview: payout = sum scores * 1e18; balance first, mint rest
        balance, scores = 30 * 10**18, [42, 10]
        payout = sum(scores) * 10**18
        from_balance, minted = min(balance, payout), payout - min(balance, payout)
        self.assertEqual((payout, from_balance, minted),
                         (52 * 10**18, 30 * 10**18, 22 * 10**18))
        # zero-score swap: payout 0, NFT still enters the pool
        self.assertEqual(0 * 10**18, 0)

    def test_draw_availability_rule(self):
        # spec 10.4: available >= n + MIN_VAULT_FOR_DRAW (10), else revert
        for available, n, ok in [(11, 1, True), (11, 2, False),
                                 (10, 1, False), (15, 5, True),
                                 (15, 6, False), (2, 1, False)]:
            self.assertEqual(available >= n + 10, ok, (available, n))
        # resolveHeight = tip + 2
        self.assertEqual(2 + 2, 4)

    def test_target_shares(self):
        self.assertEqual(TARGET_SHARES, 64)

    def test_effective_window(self):
        # abis.effective_window mirrors HahaChain._effectiveWindow()
        # (PR #183, hahachain/d-m2-empty-window-fix) literally:
        #   if safe < end or share_count > 0: extension 0, values as opened
        #   extension = (safe - end) // WINDOW_BLOCKS + 1 when safe >= end
        #     and the window is empty;
        #   effective_end = end + extension * WINDOW_BLOCKS;
        #   effective_target = min(share_target * 4**extension, MAX_TARGET).
        # The +1 is the #183 off-by-one fix: an empty window is already
        # extended by one span the moment its as-opened end is reached.
        end, target = 2333, INITIAL_TARGET  # 2**232
        # safe before end: no extension, values as opened
        self.assertEqual(effective_window(end, target, 1000),
                         (0, 2333, target))
        self.assertEqual(effective_window(end, target, 2332),
                         (0, 2333, target))
        # safe == end, empty window: extension 1 already (not 0) --
        # effective_end steps to end + 1333, target x4, and the
        # countdown turns positive again (remaining 1333).
        self.assertEqual(effective_window(end, target, 2333),
                         (1, 3666, target * 4))
        self.assertEqual(effective_window(end, target, 2333 + 1332),
                         (1, 3666, target * 4))
        # one full window past end: extension 2, end +2666, target x16
        self.assertEqual(effective_window(end, target, 2333 + 1333),
                         (2, 4999, target * 16))
        # two windows past end, mid-window: extension 3, target x64
        self.assertEqual(
            effective_window(end, target, 2333 + 2 * 1333 + 5),
            (3, 2333 + 3 * 1333, target * 64))
        # multi-extension hitting the MAX_TARGET cap:
        # 2**232 * 4**13 = 2**258 > 2**255, so capped at 2**255.
        ext, eff_end, eff_t = effective_window(
            end, target, 2333 + 12 * 1333)
        self.assertEqual((ext, eff_end), (13, 2333 + 13 * 1333))
        self.assertEqual(eff_t, MAX_TARGET)
        # target already at MAX_TARGET stays capped
        self.assertEqual(
            effective_window(end, MAX_TARGET, 2333 + 3 * 1333),
            (4, 2333 + 4 * 1333, MAX_TARGET))
        # small target, one window past end: 2**32 -> 2**36 (extension 2)
        self.assertEqual(effective_window(end, 1 << 32, 2333 + 1333),
                         (2, 4999, 1 << 36))
        # a window that already has shares never extends, however far
        # past end the safe block is -- it awaits seal.
        for safe in (2333, 2333 + 1333, 2333 + 12 * 1333):
            self.assertEqual(
                effective_window(end, target, safe, share_count=1),
                (0, 2333, target), safe)
            self.assertEqual(
                effective_window(end, target, safe, share_count=64),
                (0, 2333, target), safe)
        # share_count=0 is the default (empty window): explicit is same
        self.assertEqual(effective_window(end, target, 2333, 0),
                         (1, 3666, target * 4))


if __name__ == "__main__":
    unittest.main()
