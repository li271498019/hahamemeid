# Tests: tag vectors regression (spec 9.2, v1.2 freeze).
#
# Source: hahachain/prover/fixtures/tag-vectors.json in the repo
# (1,785,689 bytes, 1600 vectors; doc['tags'] is the 120 tag names in
# bit order, each vector has 'name' and 'expected' = hex bitmap).
# The fixture is NOT vendored here: it is 1.8 MB and lives with the
# prover, so this test finds it by walking up from this file to the
# repo root (hahachain/prover/fixtures/tag-vectors.json) and SKIPS
# with an explicit message when the checkout does not contain it
# (e.g. indexer-only staging copies). When present it asserts, for
# every vector: the tag order matches tags.py bit for bit, no
# unknown/reserved bits are set, and trait_points() over the real
# bitmaps equals the sum of the frozen SI weights.
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tags import BY_BIT, TAGS, tag_names, trait_points, unknown_bits


def _find_tag_vectors():
    here = os.path.dirname(os.path.abspath(__file__))
    d = here
    for _ in range(8):
        cand = os.path.join(d, "hahachain", "prover", "fixtures",
                            "tag-vectors.json")
        if os.path.exists(cand):
            return cand
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return None


PATH = _find_tag_vectors()


@unittest.skipUnless(PATH, "tag-vectors.json not in this checkout "
                           "(need hahachain/prover/fixtures/tag-vectors.json)")
class TestTagVectors(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(PATH) as fh:
            cls.doc = json.load(fh)

    def test_tag_order_matches_tags_py(self):
        self.assertEqual(self.doc["tags"],
                         [name for _b, name, _g, _c, _w, _d in TAGS])

    def test_vectors_have_no_unknown_bits(self):
        bad = []
        for v in self.doc["vectors"]:
            bm = int(v["expected"], 16)
            if unknown_bits(bm):
                bad.append((v["name"], unknown_bits(bm)))
        self.assertEqual(bad, [])

    def test_trait_points_over_real_bitmaps(self):
        # trait_points() over the real vectors must equal the manual
        # top-11 sum: the contract caps every bitmap to its 11 highest
        # weights (HahaTags._cap11: highest weight first, ties to the
        # smaller bit; SC bits occupy cap slots), then sums the SI
        # weights of the kept ones (HahaTags.traitPoints). Historical
        # 120-tag bitmaps can carry more than 11 kept bits (599 of the
        # 1600 vectors do), so the plain SI sum is only the right
        # answer for bitmaps with 11 or fewer kept bits.
        checked = 0
        for v in self.doc["vectors"]:
            bm = int(v["expected"], 16)
            kept = sorted(((BY_BIT[b][4] or 0, b)
                           for b, _n, g in tag_names(bm)),
                          key=lambda w_b: (-w_b[0], w_b[1]))
            want = sum(w for w, b in kept[:11]
                       if BY_BIT[b][2] == "SI")
            self.assertEqual(trait_points(bm), want, v["name"])
            checked += 1
        self.assertGreater(checked, 0)

    def test_capped_points_match_plain_sum_under_11(self):
        # Bitmaps with 11 or fewer kept bits are unaffected by the cap:
        # the top-11 sum must equal the plain SI sum.
        checked = 0
        for v in self.doc["vectors"]:
            bm = int(v["expected"], 16)
            kept = [b for b, _n, g in tag_names(bm)]
            if len(kept) > 11:
                continue
            plain = sum(BY_BIT[b][4] for b in kept
                        if BY_BIT[b][2] == "SI"
                        and BY_BIT[b][4] is not None)
            self.assertEqual(trait_points(bm), plain, v["name"])
            checked += 1
        self.assertGreater(checked, 0)

    def test_removed_bits_add_no_points(self):
        # The fixture bitmaps are the pre-premium 120-tag oracle. Bit 54
        # (W_FEW_OBS) is removed, so it must not change trait points.
        from tags import RM_BITS
        self.assertEqual(BY_BIT[54][2], "RM")
        self.assertIn(54, RM_BITS)
        seen = 0
        for v in self.doc["vectors"]:
            bm = int(v["expected"], 16)
            if (bm >> 54) & 1:
                seen += 1
                self.assertEqual(trait_points(bm),
                                 trait_points(bm & ~(1 << 54)),
                                 v["name"])
        self.assertGreater(seen, 0)


if __name__ == "__main__":
    unittest.main()
