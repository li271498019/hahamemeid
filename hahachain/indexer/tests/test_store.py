# Tests: store + checks against Postgres.
#
# Needs a Postgres database. Set HAHA_CHAIN_TEST_DATABASE_URL, e.g.:
#   HAHA_CHAIN_TEST_DATABASE_URL=postgresql://haha:haha@localhost:5432/haha_chain_indexer_test
# If it is unset or unreachable, every test SKIPS with an explicit
# message (the pure-Python suites still run). Never run this against
# the production haha_indexer database — the DSN must contain
# "haha_chain_indexer_test".
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    import psycopg2
except ImportError:
    psycopg2 = None

from decoders import decode_log
from store import apply_event, ensure_vault_state
import fixtures as fx

DSN = os.environ.get("HAHA_CHAIN_TEST_DATABASE_URL", "")


def _usable():
    if psycopg2 is None or not DSN or "haha_chain_indexer_test" not in DSN:
        return False
    try:
        c = psycopg2.connect(DSN)
        c.close()
        return True
    except Exception:
        return False


@unittest.skipUnless(_usable(),
                     "no Postgres test DB (set HAHA_CHAIN_TEST_DATABASE_URL "
                     "to a haha_chain_indexer_test DSN)")
class TestStore(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = psycopg2.connect(DSN)
        cls.conn.autocommit = True
        with cls.conn.cursor() as cur:
            cur.execute(open(os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                "schema.sql")).read())
            for t in ("raw_logs", "blocks", "hc_checkpoint", "hc_windows",
                      "hc_shares", "hc_games", "hc_blocks", "hc_block_tags",
                      "hc_owners", "hc_retargets", "hc_vault_state",
                      "hc_vault_nfts", "hc_tickets", "hc_draws",
                      "hc_haha_transfers", "hc_applied_batches", "hc_swaps",
                      "hc_swap_batches", "hc_handle_cache"):
                cur.execute("TRUNCATE TABLE %s" % t)
        cls.conn.autocommit = False
        with cls.conn.cursor() as cur:
            ensure_vault_state(cur)
        cls.conn.commit()
        with cls.conn.cursor() as cur:
            for log, bt in fx.lifecycle_logs():
                e = decode_log(log, chain=fx.CHAIN, vault=fx.VAULT,
                               haha=fx.HAHA)
                apply_event(cur, e, bt, fx.VAULT)
        cls.conn.commit()

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def test_tip_and_blocks(self):
        with self.conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM hc_blocks")
            self.assertEqual(cur.fetchone()[0], 2)
            cur.execute("SELECT score FROM hc_blocks WHERE height = 1")
            self.assertEqual(cur.fetchone()[0], 42)
            cur.execute("SELECT COUNT(*) FROM hc_shares")
            self.assertEqual(cur.fetchone()[0], 4)
            cur.execute("SELECT COUNT(*) FROM hc_games")
            self.assertEqual(cur.fetchone()[0], 2)
            cur.execute("SELECT height FROM hc_windows WHERE sealed")
            self.assertEqual([int(r[0]) for r in cur.fetchall()], [1, 2])
            cur.execute("SELECT owner FROM hc_owners WHERE token_id = 2")
            self.assertEqual(bytes(cur.fetchone()[0]).hex(),
                             fx.BOB[2:])
            # #198: both fixture blocks are proven; tags live in
            # hc_games (authoritative) with the seal snapshot in
            # hc_blocks, and provenCount == 2 with an empty queue.
            from store import pending_proof_heights, proven_count
            self.assertEqual(proven_count(cur), 2)
            self.assertEqual(pending_proof_heights(cur), [])
            cur.execute("SELECT proven_count FROM v_hc_proven_count")
            self.assertEqual(cur.fetchone()[0], 2)
            cur.execute("SELECT COUNT(*) FROM v_hc_pending_proof")
            self.assertEqual(cur.fetchone()[0], 0)
            cur.execute("SELECT tags, first_tags FROM hc_games "
                        "WHERE height = 1")
            self.assertEqual(tuple(int(x) for x in cur.fetchone()),
                             (fx.TAGS_1, fx.TAGS_1))
            cur.execute("SELECT proven, seed, window_start, window_end, "
                        "share_target, extensions, proven_block FROM "
                        "hc_blocks WHERE height = 1")
            row = cur.fetchone()
            self.assertTrue(row[0])
            self.assertEqual(bytes(row[1]).hex(),
                             fx.GENESIS_SEED.hex())
            self.assertEqual((row[2], row[3]), (1000, 2333))
            self.assertEqual(int(row[4]), fx.INITIAL_TARGET)
            self.assertEqual(row[5], 0)
            self.assertEqual(row[6], 2334)
            cur.execute("SELECT COUNT(*) FROM hc_block_tags "
                        "WHERE height = 1")
            self.assertEqual(cur.fetchone()[0], 2)  # 2 bits in TAGS_1

    @staticmethod
    def _height3_logs():
        # A height-3 seal (block 5000) + prove (block 5100) pair,
        # shared by the seal/prove order tests below. Rolled back by
        # the caller so the other tests still see the 2-block fixture.
        from abis import next_seed
        from common import keccak256
        seed3 = next_seed(fx.SEED_2, 3)
        seal = fx.make_log(
            5000, fx._tx(40), 0, 0, fx.CHAIN,
            "BlockSealed(uint256,bytes32,bytes32,bytes32,bytes32,address,"
            "bytes32,bytes32,uint256,uint32,uint64,uint64,uint256,uint16)",
            [fx.topic_uint(3), fx.topic_b32(fx._hash(303)),
             fx.topic_addr(fx.ALICE)],
            fx.encode_data([("bytes32", fx.BLOCKHASH_2),
                            ("bytes32", seed3),
                            ("bytes32", fx._hash(403)),
                            ("bytes32", bytes.fromhex(fx.AI_ALICE[2:])),
                            ("bytes32", fx.H_ALICE_2.to_bytes(32, "big")),
                            ("uint", fx.WORK_2), ("uint", 1),
                            ("uint", 3667), ("uint", 5000),
                            ("uint", fx.RETARGET_2), ("uint", 0)]))
        prove = fx.make_log(
            5100, fx._tx(41), 0, 0, fx.CHAIN,
            "GameProven(uint256,bytes32,uint8,address,bytes32,bytes32,"
            "bytes32,uint16,uint16,uint32,uint8,uint8,uint16,uint256,"
            "uint256,bytes,bytes)",
            [fx.topic_uint(3), fx.topic_b32(fx._hash(203)),
             fx.topic_addr(fx.PROVER)],
            fx.encode_data([("uint", 2), ("bytes32", seed3),
                            ("bytes32", fx.STATE_2),
                            ("bytes32", keccak256(fx.ACTIONS_2_PACKED,
                                                  raw=True)),
                            ("uint", 10), ("uint", 13), ("uint", 200),
                            ("uint", 2), ("uint", 1), ("uint", 0x00FF),
                            ("uint", fx.TAGS_2), ("uint", fx.TAGS_2),
                            ("bytes", fx.BODY_2),
                            ("bytes", fx.ACTIONS_2_PACKED)]))
        return seal, prove, seed3

    def test_sealed_without_proof_then_proven(self):
        # #198: seal a height 3 WITHOUT proving it, check the
        # sealed-without-proof state, then prove it and check the
        # transition. Rolled back at the end so the other tests still
        # see exactly the 2-block fixture.
        seal, prove, seed3 = self._height3_logs()
        from store import pending_proof_heights, proven_count
        try:
            with self.conn.cursor() as cur:
                e = decode_log(seal, chain=fx.CHAIN, vault=fx.VAULT,
                               haha=fx.HAHA)
                apply_event(cur, e, fx.block_time(5000), fx.VAULT)
                # Sealed-without-proof: block row exists, but no game
                # row, no score, no tags, no tag rows, proven False;
                # provenCount stays 2 and the queue holds height 3.
                cur.execute("SELECT proven, score, tags, first_tags, "
                            "seed, window_start, window_end FROM hc_blocks "
                            "WHERE height = 3")
                row = cur.fetchone()
                self.assertIsNotNone(row)
                self.assertFalse(row[0])
                self.assertIsNone(row[1])
                self.assertIsNone(row[2])
                self.assertIsNone(row[3])
                self.assertEqual(bytes(row[4]), seed3)
                self.assertEqual((row[5], row[6]), (3667, 5000))
                cur.execute("SELECT COUNT(*) FROM hc_games WHERE height = 3")
                self.assertEqual(cur.fetchone()[0], 0)
                cur.execute("SELECT COUNT(*) FROM hc_block_tags "
                            "WHERE height = 3")
                self.assertEqual(cur.fetchone()[0], 0)
                self.assertEqual(proven_count(cur), 2)
                self.assertEqual(pending_proof_heights(cur), [3])
                cur.execute("SELECT height FROM v_hc_pending_proof")
                self.assertEqual([int(r[0]) for r in cur.fetchall()], [3])
                # Now prove it: game row + mirror + tag rows appear,
                # provenCount becomes 3, queue empties.
                e = decode_log(prove, chain=fx.CHAIN, vault=fx.VAULT,
                               haha=fx.HAHA)
                apply_event(cur, e, fx.block_time(5100), fx.VAULT)
                cur.execute("SELECT proven, score, tags FROM hc_blocks "
                            "WHERE height = 3")
                row = cur.fetchone()
                self.assertTrue(row[0])
                self.assertEqual(row[1], 10)
                self.assertEqual(int(row[2]), fx.TAGS_2)
                cur.execute("SELECT tags, first_tags, seed FROM hc_games "
                            "WHERE height = 3")
                row = cur.fetchone()
                self.assertEqual(tuple(int(x) for x in row[:2]),
                                 (fx.TAGS_2, fx.TAGS_2))
                self.assertEqual(bytes(row[2]), seed3)
                # Normal order stores the prove block's time on the
                # game row too.
                from store import _ts
                cur.execute("SELECT proven_time FROM hc_games "
                            "WHERE height = 3")
                self.assertEqual(cur.fetchone()[0],
                                 _ts(fx.block_time(5100)))
                cur.execute("SELECT COUNT(*) FROM hc_block_tags "
                            "WHERE height = 3")
                self.assertEqual(cur.fetchone()[0], 2)  # 2 bits in TAGS_2
                self.assertEqual(proven_count(cur), 3)
                self.assertEqual(pending_proof_heights(cur), [])
        finally:
            self.conn.rollback()

    def test_prove_before_seal_fills_proven_time(self):
        # Replay order: a GameProven applied BEFORE its BlockSealed
        # (out-of-order replay) used to leave hc_blocks.proven_time
        # NULL — the prove block's time was not available at
        # seal-apply time. apply_game_proven now stores it on
        # hc_games, and apply_block_sealed mirrors it from the game
        # row. Rolled back at the end.
        from store import _ts, pending_proof_heights, proven_count
        seal, prove, seed3 = self._height3_logs()
        try:
            with self.conn.cursor() as cur:
                e = decode_log(prove, chain=fx.CHAIN, vault=fx.VAULT,
                               haha=fx.HAHA)
                apply_event(cur, e, fx.block_time(5100), fx.VAULT)
                # Prove first: game row exists with proven_time, but
                # no block row yet.
                cur.execute("SELECT proven_time FROM hc_games "
                            "WHERE height = 3")
                self.assertEqual(cur.fetchone()[0],
                                 _ts(fx.block_time(5100)))
                cur.execute("SELECT COUNT(*) FROM hc_blocks WHERE height = 3")
                self.assertEqual(cur.fetchone()[0], 0)
                # Now seal it: the block row is created with the
                # mirror filled from the game row, including
                # proven_time (the prove block's time, not the seal's).
                e = decode_log(seal, chain=fx.CHAIN, vault=fx.VAULT,
                               haha=fx.HAHA)
                apply_event(cur, e, fx.block_time(5000), fx.VAULT)
                cur.execute("SELECT proven, score, tags, proven_block, "
                            "proven_time, sealed_time FROM hc_blocks "
                            "WHERE height = 3")
                row = cur.fetchone()
                self.assertTrue(row[0])
                self.assertEqual(row[1], 10)
                self.assertEqual(int(row[2]), fx.TAGS_2)
                self.assertEqual(row[3], 5100)
                self.assertEqual(row[4], _ts(fx.block_time(5100)))
                self.assertEqual(row[5], _ts(fx.block_time(5000)))
                self.assertEqual(proven_count(cur), 3)
                self.assertEqual(pending_proof_heights(cur), [])
        finally:
            self.conn.rollback()

    def test_vault_state(self):
        with self.conn.cursor() as cur:
            cur.execute("SELECT live_count, live_score_sum, token_balance, "
                        "reserved_count, total_supply, total_swapped_score, "
                        "total_from_balance, total_minted, total_draws, "
                        "total_haha_in FROM hc_vault_state WHERE id = 1")
            row = cur.fetchone()
        self.assertEqual(tuple(int(x) for x in row),
                         (1, 42, 44 * 10**18, 0, 52 * 10**18, 52, 0,
                          52 * 10**18, 1, 44 * 10**18))

    def test_ticket_settled(self):
        with self.conn.cursor() as cur:
            cur.execute("SELECT status, settled_draws FROM hc_tickets "
                        "WHERE ticket_id = 1")
            self.assertEqual(cur.fetchone(), ("settled", 1))
            cur.execute("SELECT COUNT(*) FROM hc_draws")
            self.assertEqual(cur.fetchone()[0], 1)
            cur.execute("SELECT vaulted FROM hc_vault_nfts WHERE token_id = 2")
            self.assertFalse(cur.fetchone()[0])

    def test_checks_all_pass(self):
        from checks import Checker
        chk = Checker(self.conn, fx.VAULT)
        results = chk.run_all(tip=2)
        failed = [r for r in results if r[1] == "FAIL"]
        self.assertEqual(failed, [], failed)
        names = [r[0] for r in results]
        for want in ("I1", "I2", "I3", "I3-minted", "I4", "I5-count",
                     "I5-sum", "I5-owner", "I6", "I7-count", "I7-unique",
                     "C1-seeds", "C2-tags", "C5-proven-count"):
            self.assertIn(want, names)

    def test_c2_alarms_on_removed_bits(self):
        # A GameProven that sets a removed bit (pre-trim data or
        # corruption) must trip C2-tags. The fixture itself carries
        # only kept bits, so this uses a synthetic height-3 prove
        # with bit 3 (S_30_49, removed) added to TAGS_2. Rolled back
        # at the end so the other tests still see the 2-block fixture.
        from abis import next_seed
        from common import keccak256
        seed3 = next_seed(fx.SEED_2, 3)
        seal = fx.make_log(
            5000, fx._tx(40), 0, 0, fx.CHAIN,
            "BlockSealed(uint256,bytes32,bytes32,bytes32,bytes32,address,"
            "bytes32,bytes32,uint256,uint32,uint64,uint64,uint256,uint16)",
            [fx.topic_uint(3), fx.topic_b32(fx._hash(303)),
             fx.topic_addr(fx.ALICE)],
            fx.encode_data([("bytes32", fx.BLOCKHASH_2),
                            ("bytes32", seed3),
                            ("bytes32", fx._hash(403)),
                            ("bytes32", bytes.fromhex(fx.AI_ALICE[2:])),
                            ("bytes32", fx.H_ALICE_2.to_bytes(32, "big")),
                            ("uint", fx.WORK_2), ("uint", 1),
                            ("uint", 3667), ("uint", 5000),
                            ("uint", fx.RETARGET_2), ("uint", 0)]))
        prove = fx.make_log(
            5100, fx._tx(41), 0, 0, fx.CHAIN,
            "GameProven(uint256,bytes32,uint8,address,bytes32,bytes32,"
            "bytes32,uint16,uint16,uint32,uint8,uint8,uint16,uint256,"
            "uint256,bytes,bytes)",
            [fx.topic_uint(3), fx.topic_b32(fx._hash(203)),
             fx.topic_addr(fx.PROVER)],
            fx.encode_data([("uint", 2), ("bytes32", seed3),
                            ("bytes32", fx.STATE_2),
                            ("bytes32", keccak256(fx.ACTIONS_2_PACKED,
                                                  raw=True)),
                            ("uint", 10), ("uint", 13), ("uint", 200),
                            ("uint", 2), ("uint", 1), ("uint", 0x00FF),
                            ("uint", fx.TAGS_2 | (1 << 3)),
                            ("uint", fx.TAGS_2 | (1 << 3)),
                            ("bytes", fx.BODY_2),
                            ("bytes", fx.ACTIONS_2_PACKED)]))
        try:
            with self.conn.cursor() as cur:
                e = decode_log(seal, chain=fx.CHAIN, vault=fx.VAULT,
                               haha=fx.HAHA)
                apply_event(cur, e, fx.block_time(5000), fx.VAULT)
                e = decode_log(prove, chain=fx.CHAIN, vault=fx.VAULT,
                               haha=fx.HAHA)
                apply_event(cur, e, fx.block_time(5100), fx.VAULT)
            from checks import Checker
            chk = Checker(self.conn, fx.VAULT)
            results = chk.run_all(tip=3)
            c2 = [r for r in results if r[0] == "C2-tags"]
            self.assertEqual(len(c2), 1)
            self.assertEqual(c2[0][1], "FAIL")
            self.assertIn("(3, [3])", c2[0][2])
        finally:
            self.conn.rollback()

    def test_vault_endpoint_serves_trim_tags(self):
        # Regression: Api.__init__ used to set self.vault, shadowing
        # the vault() method, so GET /v1/vault raised TypeError
        # ('str' object is not callable) on main. The endpoint must
        # serve the trim's tag counts: only token 1 is vaulted
        # (score 42, tags S_RECORD + H_GENESIS), token 2 was drawn out.
        from api import Api
        got = Api(DSN, fx.VAULT).vault()
        self.assertEqual(got["tagCounts"], {"14": 1, "62": 1})
        self.assertEqual(got["topTraitTier"],
                         [{"tokenId": 1, "score": 42, "traitPoints": 16,
                           "traitTier": "Epic"}])
        self.assertEqual(got["liveCount"], 1)
        self.assertEqual(got["liveScoreSum"], "42")

    def test_replay_is_idempotent(self):
        # Re-applying the whole fixture must not move any accumulator.
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM hc_vault_state WHERE id = 1")
            before = cur.fetchone()
            for log, bt in fx.lifecycle_logs():
                e = decode_log(log, chain=fx.CHAIN, vault=fx.VAULT,
                               haha=fx.HAHA)
                apply_event(cur, e, bt, fx.VAULT)
        self.conn.commit()
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM hc_vault_state WHERE id = 1")
            after = cur.fetchone()
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
