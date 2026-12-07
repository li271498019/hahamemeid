# Tests: event decoders against the synthetic lifecycle fixture.
# Run: python3 -m unittest discover -s tests -v   (from indexer/)
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from common import keccak256  # noqa: E402
from abis import EVENT_BY_TOPIC0, GENESIS_SEED  # noqa: E402
from decoders import DecodeError, decode_log  # noqa: E402
import fixtures as fx  # noqa: E402


class TestDecoders(unittest.TestCase):
    def setUp(self):
        self.logs = fx.lifecycle_logs()

    def test_all_logs_decode(self):
        names = []
        for log, _bt in self.logs:
            e = decode_log(log, chain=fx.CHAIN, vault=fx.VAULT, haha=fx.HAHA)
            self.assertIsNotNone(e["event"], "undecoded log: %r" % (log,))
            names.append(e["event"])
        self.assertEqual(len(names), 26)
        self.assertEqual(names.count("WindowOpened"), 2)
        self.assertEqual(names.count("ShareSubmitted"), 4)
        self.assertEqual(names.count("GameProven"), 2)
        self.assertEqual(names.count("BlockSealed"), 2)
        self.assertEqual(names.count("Transfer"), 8)
        self.assertEqual(names.count("TargetRetargeted"), 1)
        self.assertEqual(names.count("Swapped"), 2)
        self.assertEqual(names.count("BatchSwapped"), 2)
        self.assertEqual(names.count("DrawCommitted"), 1)
        self.assertEqual(names.count("PrizeAwarded"), 1)
        self.assertEqual(names.count("DrawSettled"), 1)

    def test_window_opened_genesis(self):
        e = decode_log(self.logs[0][0], chain=fx.CHAIN, vault=fx.VAULT,
                       haha=fx.HAHA)
        self.assertEqual(e["event"], "WindowOpened")
        self.assertEqual(e["height"], 1)
        self.assertEqual(bytes(e["seed"]), GENESIS_SEED)
        self.assertEqual(e["shareTarget"], 1 << 232)
        self.assertEqual(e["start"], 1000)
        self.assertEqual(e["end"], 1000 + 1333)
        # genesis seed is keccak256(b"haha.meme") per spec 4.1
        self.assertEqual(keccak256(b"haha.meme"),
                         "0x98bd5f74b3de60112d763c48396460a0d4315f4042e28f16b999d79a34f40295")

    def test_share_submitted(self):
        e = decode_log(self.logs[1][0], chain=fx.CHAIN, vault=fx.VAULT,
                       haha=fx.HAHA)
        self.assertEqual(e["miner"], fx.ALICE)
        self.assertEqual(e["nonce"], 11)
        self.assertEqual(int.from_bytes(e["shareHash"], "big"), 1 << 230)
        self.assertEqual(e["shareIndex"], 0)
        # quality = log2(2^256 / 2^230) = 26
        self.assertAlmostEqual(e["qualityBits"], 26.0)
        self.assertEqual(e["leadingZeroBits"], 256 - 231)
        e3 = decode_log(self.logs[3][0], chain=fx.CHAIN, vault=fx.VAULT,
                        haha=fx.HAHA)
        self.assertEqual(e3["miner"], fx.CAROL)  # smallest hash wins

    def test_game_proven_invariants(self):
        # #198 order: seal (logs[4]) precedes prove (logs[7]) in the
        # same block; the HAT mint is in the prove tx (logs[8]).
        e = decode_log(self.logs[7][0], chain=fx.CHAIN, vault=fx.VAULT,
                       haha=fx.HAHA)
        self.assertEqual(e["score"], 42)
        self.assertEqual(e["length"], 45)  # 3 + score
        self.assertEqual(len(e["actionsPacked"]), 251)  # ceil(1001/4)
        self.assertEqual(len(e["finalBodyPacked"]), 90)  # 2 * 45
        self.assertEqual(
            keccak256(e["actionsPacked"], raw=True), bytes(e["actionsHash"]))
        # #198: tags/firstTags arrive ONLY in GameProven.
        self.assertEqual(e["tags"], fx.TAGS_1)
        self.assertEqual(e["firstTags"], fx.TAGS_1)
        e2 = decode_log(self.logs[11][0], chain=fx.CHAIN, vault=fx.VAULT,
                        haha=fx.HAHA)
        self.assertEqual(e2["height"], 2)
        self.assertEqual(len(e2["actionsPacked"]), 51)  # ceil(201/4)
        self.assertEqual(e2["tags"], fx.TAGS_2)
        self.assertEqual(e2["firstTags"], fx.TAGS_2)

    def test_game_proven_bad_length_rejected(self):
        log, _ = self.logs[7]
        bad = dict(log)
        # rebuild data with length 44 instead of 45
        bad["data"] = "0x" + fx.encode_data([
            ("uint", 1), ("bytes32", GENESIS_SEED),
            ("bytes32", fx.STATE_1),
            ("bytes32", keccak256(fx.ACTIONS_1_PACKED, raw=True)),
            ("uint", 42), ("uint", 44), ("uint", 1000),
            ("uint", 3), ("uint", 2), ("uint", 0x1234),
            ("uint", fx.TAGS_1), ("uint", fx.TAGS_1),
            ("bytes", fx.BODY_1), ("bytes", fx.ACTIONS_1_PACKED)]).hex()
        with self.assertRaises(DecodeError):
            decode_log(bad, chain=fx.CHAIN, vault=fx.VAULT, haha=fx.HAHA)

    def test_game_proven_bad_body_rejected(self):
        # finalBodyPacked must be exactly 2*length bytes (BadBody).
        log, _ = self.logs[7]
        bad = dict(log)
        bad["data"] = "0x" + fx.encode_data([
            ("uint", 1), ("bytes32", GENESIS_SEED),
            ("bytes32", fx.STATE_1),
            ("bytes32", keccak256(fx.ACTIONS_1_PACKED, raw=True)),
            ("uint", 42), ("uint", 45), ("uint", 1000),
            ("uint", 3), ("uint", 2), ("uint", 0x1234),
            ("uint", fx.TAGS_1), ("uint", fx.TAGS_1),
            ("bytes", fx.BODY_1[:-2]), ("bytes", fx.ACTIONS_1_PACKED)]).hex()
        with self.assertRaises(DecodeError):
            decode_log(bad, chain=fx.CHAIN, vault=fx.VAULT, haha=fx.HAHA)

    def test_block_sealed(self):
        e = decode_log(self.logs[4][0], chain=fx.CHAIN, vault=fx.VAULT,
                       haha=fx.HAHA)
        self.assertEqual(e["miner"], fx.CAROL)
        self.assertEqual(e["work"], (1 << 256) // ((1 << 229) + 1))
        self.assertEqual(e["shareCount"], 3)
        # #198: BlockSealed carries NO tags, NO firstTags, NO score —
        # those arrive only with GameProven. It carries the seal
        # snapshot instead: seed, window start/end, shareTarget,
        # extensions.
        self.assertNotIn("tags", e)
        self.assertNotIn("firstTags", e)
        self.assertNotIn("score", e)
        self.assertEqual(bytes(e["seed"]), GENESIS_SEED)
        self.assertEqual(e["windowStart"], 1000)
        self.assertEqual(e["windowEnd"], 2333)
        self.assertEqual(e["shareTarget"], 1 << 232)
        self.assertEqual(e["extensions"], 0)
        e2 = decode_log(self.logs[10][0], chain=fx.CHAIN, vault=fx.VAULT,
                        haha=fx.HAHA)
        self.assertEqual(e2["height"], 2)
        self.assertEqual(e2["windowStart"], 2334)
        self.assertEqual(e2["windowEnd"], 3667)
        self.assertEqual(e2["shareTarget"], fx.RETARGET_2)
        self.assertNotIn("tags", e2)

    def test_window_extended_carries_extensions(self):
        # #198: WindowExtended gains a 4th field, extensions (uint16).
        log = fx.make_log(
            3000, fx._tx(99), 0, 0, fx.CHAIN,
            "WindowExtended(uint256,uint64,uint256,uint16)",
            [fx.topic_uint(1)],
            fx.encode_data([("uint", 3666), ("uint", 1 << 230),
                            ("uint", 2)]))
        e = decode_log(log, chain=fx.CHAIN, vault=fx.VAULT, haha=fx.HAHA)
        self.assertEqual(e["event"], "WindowExtended")
        self.assertEqual(e["height"], 1)
        self.assertEqual(e["newEnd"], 3666)
        self.assertEqual(e["newTarget"], 1 << 230)
        self.assertEqual(e["extensions"], 2)
        # A WindowExtended data payload missing the new `extensions`
        # word (the old 3-field encoding) must fail loudly.
        bad = fx.make_log(
            3000, fx._tx(99), 0, 0, fx.CHAIN,
            "WindowExtended(uint256,uint64,uint256,uint16)",
            [fx.topic_uint(1)],
            fx.encode_data([("uint", 3666), ("uint", 1 << 230)]))
        with self.assertRaises(DecodeError):
            decode_log(bad, chain=fx.CHAIN, vault=fx.VAULT, haha=fx.HAHA)

    def test_vault_events(self):
        by_event = {}
        for log, _ in self.logs:
            e = decode_log(log, chain=fx.CHAIN, vault=fx.VAULT,
                           haha=fx.HAHA)
            by_event.setdefault(e["event"], []).append(e)
        sw = by_event["Swapped"][0]
        self.assertEqual(sw["id"], 1)
        self.assertEqual(sw["score"], 42)
        bs = by_event["BatchSwapped"][0]
        self.assertEqual(bs["count"], 1)
        self.assertEqual(bs["payout"], 42 * 10**18)
        self.assertEqual(bs["minted"], 42 * 10**18)
        self.assertEqual(bs["tokenBalanceAfter"], 0)
        dc = by_event["DrawCommitted"][0]
        self.assertEqual(dc["ticketId"], 1)
        self.assertEqual(dc["n"], 1)
        self.assertEqual(dc["resolveHeight"], 4)
        self.assertEqual(dc["paid"], 44 * 10**18)
        pa = by_event["PrizeAwarded"][0]
        self.assertEqual(pa["drawIndex"], 0)
        self.assertEqual(pa["id"], 2)
        ds = by_event["DrawSettled"][0]
        self.assertEqual(ds["liveCountAfter"], 1)
        self.assertEqual(ds["liveScoreSumAfter"], 42)

    def test_transfer_disambiguation(self):
        # HAT mint (chain address) vs HAHA mint (token address) share a topic0.
        # #198: the HAT mint now arrives in the PROVE tx (logs[8]),
        # after BlockSealed (logs[4]) — never in the seal tx.
        hat = decode_log(self.logs[8][0], chain=fx.CHAIN, vault=fx.VAULT,
                         haha=fx.HAHA)
        self.assertEqual(hat["contract"], "chain")
        self.assertEqual(hat["tokenId"], 1)
        haha = decode_log(self.logs[16][0], chain=fx.CHAIN, vault=fx.VAULT,
                          haha=fx.HAHA)
        self.assertEqual(haha["contract"], "haha")
        # ERC-20 value is the data word, decoded as "amount" (not a
        # 3rd topic "tokenId"); store.apply_haha_transfer reads it.
        self.assertEqual(haha["amount"], 42 * 10**18)
        self.assertNotIn("tokenId", haha)
        # The old (wrong) encoding -- value as a 3rd topic -- must fail
        # loudly instead of silently decoding as a tokenId.
        bad = dict(self.logs[16][0])
        bad["topics"] = (self.logs[16][0]["topics"]
                         + [fx.topic_uint(42 * 10**18)])
        bad["data"] = "0x"
        with self.assertRaises(DecodeError):
            decode_log(bad, chain=fx.CHAIN, vault=fx.VAULT, haha=fx.HAHA)
        # A Transfer from an unrelated address is ignored.
        other = dict(self.logs[8][0])
        other["address"] = "0x9999999999999999999999999999999999999999"
        self.assertIsNone(decode_log(other, chain=fx.CHAIN, vault=fx.VAULT,
                                     haha=fx.HAHA)["event"])

    def test_seal_prove_abi(self):
        # #198 write functions / views / errors, all computed from the
        # contract signatures (HahaChain.sol aca0d89). finalize and
        # finalizeFromRunner are deleted; BadPrevGame never existed.
        from abis import (CURRENT_WINDOW_FIELDS, ERROR_SELECTOR,
                          HEADER_FIELDS, SELECTOR, VIEWS,
                          WRITE_FUNCTIONS, awaiting_seal)
        self.assertEqual(set(WRITE_FUNCTIONS),
                         {"seal", "prove"})
        self.assertNotIn("finalize", WRITE_FUNCTIONS)
        self.assertNotIn("finalizeFromRunner", WRITE_FUNCTIONS)
        self.assertEqual(WRITE_FUNCTIONS["seal"], "seal(uint256)")
        self.assertEqual(WRITE_FUNCTIONS["prove"],
                         "prove(uint256,bytes,bytes)")
        self.assertEqual(SELECTOR["seal"],
                         keccak256(b"seal(uint256)", raw=True)[:4])
        self.assertEqual(SELECTOR["prove"],
                         keccak256(b"prove(uint256,bytes,bytes)",
                                   raw=True)[:4])
        for view in ("tip", "provenCount", "totalSupply", "isProven",
                     "sealedHeaderOf", "headerOf", "currentWindow",
                     "seedOf"):
            self.assertIn(view, VIEWS)
        # headerOf: 15 sealed fields, then 15 prove fields, then proven.
        self.assertEqual(len(HEADER_FIELDS), 31)
        self.assertEqual(HEADER_FIELDS[:15],
                         ["blockHash", "prevBlockHash", "seed",
                          "winningShareHash", "miner", "windowStart",
                          "shareCount", "aiId", "windowEnd", "sealedAt",
                          "shareTarget", "extensions", "totalWinsAtSeal",
                          "handleBits", "drawEntropy"])
        self.assertEqual(HEADER_FIELDS[15:],
                         ["gameHash", "stateRoot", "actionsHash", "score",
                          "length", "steps", "outcome", "fatal",
                          "finalFood", "mode", "provenAt", "prover",
                          "tags", "firstTags", "bodyPointer", "proven"])
        # currentWindow(): original 11 fields, then the 3 #198 appends.
        self.assertEqual(CURRENT_WINDOW_FIELDS[-3:],
                         ["extended", "extensions", "awaitingSeal"])
        self.assertEqual(len(CURRENT_WINDOW_FIELDS), 14)
        self.assertIn("NotSealed", ERROR_SELECTOR)
        self.assertIn("AlreadyProven", ERROR_SELECTOR)
        self.assertNotIn("BadPrevGame", ERROR_SELECTOR)
        # awaitingSeal: shares + safe >= effective end; empty never.
        self.assertTrue(awaiting_seal(1, 3667, 3667))
        self.assertTrue(awaiting_seal(3, 5000, 3667))
        self.assertFalse(awaiting_seal(1, 3666, 3667))
        self.assertFalse(awaiting_seal(0, 99999, 3667))
        # extended window: judged by the EVENT end, not the as-opened end.
        self.assertFalse(awaiting_seal(1, 4000, 5000))
        self.assertTrue(awaiting_seal(1, 5000, 5000))

    def test_unknown_topic_ignored(self):
        log, _ = self.logs[0]
        other = dict(log)
        other["topics"] = ["0x" + "ab" * 32] + log["topics"][1:]
        self.assertIsNone(decode_log(other, chain=fx.CHAIN, vault=fx.VAULT,
                                     haha=fx.HAHA)["event"])

    def test_topic0s_come_from_spec_signatures(self):
        # Every registered topic0 must equal keccak of its spec signature.
        for t0, (_c, name, sig, _n) in EVENT_BY_TOPIC0.items():
            self.assertEqual(t0, keccak256(sig.encode()),
                             "topic0 mismatch for %s" % name)


if __name__ == "__main__":
    unittest.main()
