"""Prove queue: persistence, crash recovery, resume."""

import json
import os
import tempfile
import unittest

from haha_miner.queue import ProveQueue


class TestProveQueue(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.q = ProveQueue(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_enqueue_and_reload(self):
        self.q.enqueue(42, "0x" + "aa" * 32,
                       "0x000000000000000000000000000000000000c0de", 56)
        q2 = ProveQueue(self.tmp.name)
        job = q2.get(42)
        self.assertIsNotNone(job)
        self.assertEqual(job["status"], "queued")
        self.assertEqual(job["seed"], "0x" + "aa" * 32)

    def test_enqueue_is_idempotent(self):
        self.q.enqueue(7, "0x" + "bb" * 32, "0x" + "00" * 20, 56)
        again = self.q.enqueue(7, "0x" + "bb" * 32, "0x" + "00" * 20, 56)
        self.assertEqual(again["height"], 7)
        self.assertEqual(len(self.q.list_jobs()), 1)

    def test_proving_goes_back_to_queued_on_restart(self):
        self.q.enqueue(9, "0x" + "cc" * 32, "0x" + "00" * 20, 56)
        self.q.update(9, status="proving", attempts=1)
        q2 = ProveQueue(self.tmp.name)
        job = q2.get(9)
        self.assertEqual(job["status"], "queued")
        self.assertEqual(job["attempts"], 1)

    def test_submitted_survives_restart(self):
        # A prove tx may already be on-chain; the worker resolves it
        # from chain state instead of re-proving.
        self.q.enqueue(10, "0x" + "dd" * 32, "0x" + "00" * 20, 56)
        self.q.update(10, status="submitted", tx_hash="0x" + "ee" * 32,
                      proof_file="/tmp/proofs/h10.json")
        q2 = ProveQueue(self.tmp.name)
        job = q2.get(10)
        self.assertEqual(job["status"], "submitted")
        self.assertEqual(job["tx_hash"], "0x" + "ee" * 32)

    def test_next_queued_is_lowest_height_first(self):
        for h in (30, 5, 17):
            self.q.enqueue(h, "0x" + "ff" * 32, "0x" + "00" * 20, 56)
        self.assertEqual(self.q.next_queued()["height"], 5)
        self.q.update(5, status="proved")
        self.assertEqual(self.q.next_queued()["height"], 17)

    def test_queue_file_is_valid_json(self):
        self.q.enqueue(1, "0x" + "11" * 32, "0x" + "00" * 20, 56)
        data = json.loads(
            open(os.path.join(self.tmp.name, "queue.json"),
                 encoding="utf-8").read())
        self.assertEqual(data["version"], 1)
        self.assertEqual(len(data["jobs"]), 1)

    def test_corrupt_queue_starts_empty(self):
        with open(os.path.join(self.tmp.name, "queue.json"), "w") as fh:
            fh.write("{not json")
        q2 = ProveQueue(self.tmp.name)
        self.assertEqual(q2.list_jobs(), [])


if __name__ == "__main__":
    unittest.main()
