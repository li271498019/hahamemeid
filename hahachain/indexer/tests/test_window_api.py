# Tests: Api.window() / Api.block_detail() serve the READ-TIME effective
# window (spec 6.3 / HahaChain._effectiveWindow as fixed by PR #183),
# not the stored snapshot -- except when a WindowExtended event was
# recorded (#184), in which case the event's effective end/target are
# served. No database needed: the Api connection is replaced with a
# fake that returns fixed rows, including deliberately STALE stored
# effective_* values, so the tests prove the API recomputes them (or
# serves the event's, when extended is True).
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from abis import INITIAL_TARGET, MAX_TARGET, WINDOW_BLOCKS
from api import Api


class _FakeCursor:
    def __init__(self, rows):
        self._rows = rows
        self._out = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        if "v_hc_current_window" in sql:
            self._out = [self._rows["window"]]
        elif "hc_checkpoint" in sql:
            self._out = [self._rows["safe"]]
        elif "hc_retargets" in sql:
            self._out = [self._rows["retarget"]]
        elif "hc_handle_cache" in sql:
            self._out = [self._rows["handle"]]
        elif "hc_blocks" in sql:
            self._out = [self._rows["block"]]
        elif "hc_games" in sql:
            self._out = [self._rows["game"]]
        elif "hc_owners" in sql:
            self._out = [self._rows["owner"]]
        elif "hc_windows" in sql:
            self._out = [self._rows["win"]]
        else:
            raise AssertionError("unexpected SQL: %s" % sql)

    def fetchone(self):
        return self._out[0] if self._out else None

    def fetchall(self):
        return list(self._out)


class _FakeConn:
    def __init__(self, rows):
        self._rows = rows

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def cursor(self, *a, **k):
        return _FakeCursor(self._rows)


def _window_row(**over):
    row = {
        "height": 2,
        "seed": bytes.fromhex("11" * 32),
        "share_target": INITIAL_TARGET,
        "start_block": 2334,
        "end_block": 3667,
        # Stored snapshot: as-opened values (extended False). The API
        # must ignore them and recompute from end_block/share_target --
        # unless extended is True, i.e. a WindowExtended event was
        # recorded (#184), in which case the stored values ARE the
        # event's effective end/target and must be served.
        "extended": False,
        "effective_end": 3667,
        "effective_target": INITIAL_TARGET,
        "share_count": 1,
        "best_miner": bytes.fromhex("aa" * 20),
        "best_ai_id": bytes.fromhex("22" * 32),
        "best_hash": bytes.fromhex("33" * 32),
        "best_eff": 1 << 228,
    }
    row.update(over)
    return row


def _api(rows):
    api = Api("postgresql://fake/fake", "0x2222222222222222222222222222222222222222")
    api.conn = lambda: _FakeConn(rows)
    return api


def _rows(safe_block, window=None, retarget=None, handle=("alice",)):
    return {
        "window": window if window is not None else _window_row(),
        "safe": {"safe_block": safe_block},
        "retarget": retarget,
        "handle": handle,
        "block": None, "game": None, "owner": None, "win": None,
    }


class TestWindowApi(unittest.TestCase):
    def test_mid_window_no_extension(self):
        got = _api(_rows(2400)).window()
        self.assertTrue(got["open"])
        self.assertEqual(got["effectiveEnd"], 3667)
        self.assertEqual(got["effectiveTarget"], str(INITIAL_TARGET))
        self.assertFalse(got["extended"])
        self.assertEqual(got["extension"], 0)
        self.assertFalse(got["windowEnded"])
        self.assertEqual(got["remainingBlocks"], 1267)
        self.assertAlmostEqual(got["remainingMinutes"], 9.5)
        # as-opened values are still reported alongside the effective ones
        self.assertEqual(got["endBlock"], 3667)
        self.assertEqual(got["shareTarget"], str(INITIAL_TARGET))

    def test_window_with_shares_at_end_does_not_extend(self):
        # A window that already has shares never extends (#183
        # shareCount guard): safe == end gives extension 0, values as
        # opened. The window has ended (remaining 0) and awaits seal.
        got = _api(_rows(3667)).window()
        self.assertEqual((got["extension"], got["effectiveEnd"]), (0, 3667))
        self.assertEqual(got["effectiveTarget"], str(INITIAL_TARGET))
        self.assertFalse(got["extended"])
        self.assertTrue(got["windowEnded"])
        self.assertTrue(got["awaitingSeal"])
        self.assertEqual(got["extensions"], 0)
        self.assertEqual(got["remainingBlocks"], 0)
        self.assertEqual(got["shareCount"], 1)

    def test_empty_window_at_end_is_extension_one(self):
        # #183 off-by-one fix: an EMPTY window is already extended by
        # one span the moment its as-opened end is reached (safe == end
        # gives extension 1, not 0). The countdown turns positive
        # again: remaining 1333.
        got = _api(_rows(3667, window=_window_row(share_count=0))).window()
        self.assertEqual(got["extension"], 1)
        self.assertEqual(got["effectiveEnd"], 3667 + WINDOW_BLOCKS)
        self.assertEqual(got["effectiveTarget"], str(INITIAL_TARGET * 4))
        self.assertTrue(got["extended"])
        self.assertTrue(got["windowEnded"])
        self.assertFalse(got["awaitingSeal"])  # empty: never awaiting seal
        self.assertEqual(got["extensions"], 1)
        self.assertEqual(got["remainingBlocks"], WINDOW_BLOCKS)
        self.assertEqual(got["shareCount"], 0)

    def test_empty_window_at_end_plus_one(self):
        # One block past end, still inside the first extension span.
        got = _api(_rows(3668, window=_window_row(share_count=0))).window()
        self.assertEqual(got["extension"], 1)
        self.assertEqual(got["effectiveEnd"], 3667 + WINDOW_BLOCKS)
        self.assertEqual(got["effectiveTarget"], str(INITIAL_TARGET * 4))
        self.assertEqual(got["remainingBlocks"], WINDOW_BLOCKS - 1)

    def test_empty_window_one_span_past_end(self):
        # safe = end + 1333: extension 2, effectiveEnd steps to
        # end + 2*1333, target relaxed x16, remaining back to 1333.
        got = _api(_rows(3667 + WINDOW_BLOCKS,
                         window=_window_row(share_count=0))).window()
        self.assertEqual(got["extension"], 2)
        self.assertEqual(got["effectiveEnd"], 3667 + 2 * WINDOW_BLOCKS)
        self.assertEqual(got["effectiveTarget"], str(INITIAL_TARGET * 16))
        self.assertTrue(got["extended"])
        self.assertEqual(got["remainingBlocks"], WINDOW_BLOCKS)

    def test_consecutive_extensions(self):
        # Step through extensions 1..4: each lapsed span adds one
        # extension, steps effectiveEnd by 1333, and relaxes target x4.
        for k in range(1, 5):
            safe = 3667 + (k - 1) * WINDOW_BLOCKS
            got = _api(_rows(safe,
                             window=_window_row(share_count=0))).window()
            self.assertEqual(got["extension"], k, safe)
            self.assertEqual(got["effectiveEnd"],
                             3667 + k * WINDOW_BLOCKS, safe)
            self.assertEqual(got["effectiveTarget"],
                             str(INITIAL_TARGET * (4 ** k)), safe)
            self.assertEqual(got["remainingBlocks"], WINDOW_BLOCKS, safe)

    def test_multi_extension_capped_at_max_target(self):
        # safe 12 spans past end: extension 13 (12 + the +1), target
        # capped at MAX_TARGET (2**232 * 4**13 = 2**258 > 2**255).
        got = _api(_rows(3667 + 12 * WINDOW_BLOCKS,
                         window=_window_row(share_count=0))).window()
        self.assertEqual(got["extension"], 13)
        self.assertEqual(got["effectiveEnd"], 3667 + 13 * WINDOW_BLOCKS)
        self.assertEqual(got["effectiveTarget"], str(MAX_TARGET))
        self.assertTrue(got["extended"])

    def test_expired_window_with_shares_does_not_extend(self):
        # Five spans past end but the window has shares: no extension,
        # values as opened, remaining negative -- it awaits seal.
        got = _api(_rows(3667 + 5 * WINDOW_BLOCKS)).window()
        self.assertEqual(got["extension"], 0)
        self.assertEqual(got["effectiveEnd"], 3667)
        self.assertEqual(got["effectiveTarget"], str(INITIAL_TARGET))
        self.assertFalse(got["extended"])
        self.assertTrue(got["windowEnded"])
        self.assertTrue(got["awaitingSeal"])
        self.assertEqual(got["remainingBlocks"], -5 * WINDOW_BLOCKS)

    def test_event_values_win_over_recomputation(self):
        # The window extended, then its first share landed at the
        # extended threshold and a WindowExtended event was recorded
        # (#184): the API serves the event's effective end/target, not
        # a recomputation. Safe is far past the event end -- recomputing
        # without the event would give extension 0 / end 3667 (the
        # window has shares), the old formula extension 3 / end 7666.
        win = _window_row(share_count=1, extended=True,
                          effective_end=3667 + WINDOW_BLOCKS,
                          effective_target=INITIAL_TARGET * 4)
        got = _api(_rows(3667 + 3 * WINDOW_BLOCKS, window=win)).window()
        self.assertEqual(got["extension"], 1)
        self.assertEqual(got["effectiveEnd"], 3667 + WINDOW_BLOCKS)
        self.assertEqual(got["effectiveTarget"], str(INITIAL_TARGET * 4))
        self.assertTrue(got["extended"])
        self.assertTrue(got["windowEnded"])
        # Judged by the EVENT end (5000): safe is past it, so awaiting seal.
        self.assertTrue(got["awaitingSeal"])
        self.assertEqual(got["extensions"], 1)
        self.assertEqual(got["remainingBlocks"],
                         3667 + WINDOW_BLOCKS - (3667 + 3 * WINDOW_BLOCKS))
        self.assertEqual(got["shareCount"], 1)

    def test_awaiting_seal_uses_event_end_not_opened_end(self):
        # Extended window, first share landed, but the chain has NOT
        # reached the event end yet: windowEnded (vs as-opened end) is
        # true, but awaitingSeal is false — the page must not offer seal.
        win = _window_row(share_count=1, extended=True,
                          effective_end=3667 + WINDOW_BLOCKS,
                          effective_target=INITIAL_TARGET * 4)
        got = _api(_rows(4000, window=win)).window()
        self.assertTrue(got["windowEnded"])
        self.assertFalse(got["awaitingSeal"])
        self.assertEqual(got["remainingBlocks"],
                         3667 + WINDOW_BLOCKS - 4000)

    def test_difficulty_direction(self):
        rows = _rows(2400, retarget={"old_target": INITIAL_TARGET,
                                     "new_target": INITIAL_TARGET * 4})
        self.assertEqual(_api(rows).window()["difficultyDirection"], "down")


class TestBlockDetailWindow(unittest.TestCase):
    def _detail(self, sealed_block, win, game=None, block_over=None):
        block = {
            "block_hash": bytes.fromhex("44" * 32),
            "prev_block_hash": bytes(32),
            "seed": bytes.fromhex("11" * 32),
            "draw_entropy": bytes.fromhex("55" * 32),
            "miner": bytes.fromhex("cc" * 20),
            "ai_id": bytes.fromhex("66" * 32),
            "winning_share_hash": bytes.fromhex("77" * 32),
            "work": 134217727,
            "share_count": 3,
            "score": 42,
            "tags": (1 << 3) | (1 << 32) | (1 << 62) | (1 << 83),
            "first_tags": (1 << 3) | (1 << 32) | (1 << 62) | (1 << 83),
            "sealed_block": sealed_block,
            "sealed_time": None,
            "proven": game is not None,
            "proven_block": 2350 if game is not None else None,
            "proven_time": None,
            "share_target": INITIAL_TARGET,
            "extensions": 0,
        }
        if block_over:
            block.update(block_over)
        if game is None:
            # Sealed-without-proof: no game row; the block mirror is
            # NULL too (score/tags come from the game, never the seal).
            game = None
            block["score"] = None
            block["tags"] = None
            block["first_tags"] = None
        rows = _rows(0, handle=None)
        rows.update({"block": block, "game": game, "owner": None,
                     "win": win})
        return _api(rows).block_detail(1)

    def _game_row(self):
        return {
            "game_hash": bytes.fromhex("88" * 32),
            "mode": 1,
            "prover": bytes.fromhex("dd" * 20),
            "seed": bytes.fromhex("11" * 32),
            "state_root": bytes.fromhex("99" * 32),
            "actions_hash": bytes.fromhex("aa" * 32),
            "score": 42, "length": 45, "steps": 1000, "outcome": 3,
            "fatal": 2, "final_food": 0x1234,
            "tags": (1 << 3) | (1 << 32) | (1 << 62) | (1 << 83),
            "first_tags": (1 << 3) | (1 << 32) | (1 << 62) | (1 << 83),
            "final_body_packed": bytes(range(90)),
            "actions_packed": bytes(251),
        }

    def test_window_fields_at_seal(self):
        win = {"start_block": 1000, "end_block": 2333,
               "share_target": INITIAL_TARGET, "share_count": 3,
               "extended": False, "effective_end": 2333,
               "effective_target": INITIAL_TARGET}
        got = self._detail(2334, win)
        self.assertEqual(got["windowStart"], 1000)
        self.assertEqual(got["windowEnd"], 2333)
        # sealed 1 block past end with shares: no extension (a window
        # with shares never extends, #183) -- values as opened.
        self.assertEqual(got["windowExtension"], 0)
        self.assertEqual(got["windowEffectiveEnd"], 2333)
        self.assertEqual(got["windowEffectiveTarget"], str(INITIAL_TARGET))
        self.assertEqual(got["windowShareCount"], 3)
        # GameProven/BlockSealed stay separate: no game row -> None
        self.assertIsNone(got["game"])
        # #198 sealed-without-proof: no score, no tags, not proven —
        # the HAT does not exist yet.
        self.assertFalse(got["proven"])
        self.assertIsNone(got["score"])
        self.assertIsNone(got["scoreTier"])
        self.assertEqual(got["tags"], [])
        self.assertEqual(got["firstTags"], [])
        self.assertEqual(got["traitPoints"], 0)
        self.assertIsNone(got["provenBlock"])
        # Seal snapshot is present even before proving.
        self.assertEqual(got["sealShareTarget"], str(INITIAL_TARGET))
        self.assertEqual(got["sealExtensions"], 0)

    def test_proven_block_detail_reads_tags_from_game(self):
        # With a game row, score/tags come from GameProven (#198) —
        # the block mirror agrees, but the API must not read the seal
        # for them (a seal carries none). Prove the point by zeroing
        # the block mirror: the detail must still show the game values.
        win = {"start_block": 1000, "end_block": 2333,
               "share_target": INITIAL_TARGET, "share_count": 3,
               "extended": False, "effective_end": 2333,
               "effective_target": INITIAL_TARGET}
        got = self._detail(2334, win, game=self._game_row(),
                           block_over={"tags": None, "first_tags": None,
                                       "score": None})
        self.assertTrue(got["proven"])
        self.assertEqual(got["provenBlock"], 2350)
        self.assertEqual(got["score"], 42)
        self.assertEqual(got["scoreTier"], "Silver")
        # Removed bits stay in the raw fixture bitmap and drop out of
        # the rendered list. Only H_GENESIS (SI, weight 16) remains.
        self.assertEqual([t["name"] for t in got["tags"]], ["H_GENESIS"])
        self.assertEqual(got["traitPoints"], 16)
        self.assertEqual(got["traitTier"], "Epic")
        self.assertIsNotNone(got["game"])
        self.assertEqual(got["game"]["score"], 42)

    def test_window_extension_at_seal_uses_event_values(self):
        # The window extended and its first share landed at the
        # extended threshold, so a WindowExtended event was recorded
        # (#184): block_detail serves the event's effective end/target,
        # not a recomputation (which would give extension 0 / end 2333
        # for a window with shares).
        win = {"start_block": 1000, "end_block": 2333,
               "share_target": INITIAL_TARGET, "share_count": 3,
               "extended": True,
               "effective_end": 2333 + 2 * WINDOW_BLOCKS,
               "effective_target": INITIAL_TARGET * 16}
        got = self._detail(2333 + 2 * WINDOW_BLOCKS + 10, win)
        self.assertEqual(got["windowExtension"], 2)
        self.assertEqual(got["windowEffectiveEnd"], 2333 + 2 * WINDOW_BLOCKS)
        self.assertEqual(got["windowEffectiveTarget"],
                         str(INITIAL_TARGET * 16))
        self.assertEqual(got["windowShareCount"], 3)

    def test_missing_window_row(self):
        got = self._detail(2334, None)
        self.assertIsNone(got["windowStart"])
        self.assertIsNone(got["windowEnd"])
        self.assertIsNone(got["windowExtension"])
        self.assertIsNone(got["windowEffectiveEnd"])
        self.assertIsNone(got["windowEffectiveTarget"])
        self.assertIsNone(got["windowShareCount"])


if __name__ == "__main__":
    unittest.main()
