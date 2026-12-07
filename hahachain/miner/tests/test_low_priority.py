"""Low process priority (low_priority) for home laptops.

`low_priority = true` lowers the miner/worker process's scheduling
priority (POSIX nice 10, Windows below-normal) so mining does not
hog a laptop the user is also working on. It is best-effort: a
failed priority change never stops the miner from starting, and it
only applies to the long-running `mine` / `worker` commands.
"""

import os
import tempfile
import unittest
from unittest import mock

from haha_miner import cli
from haha_miner.config import DEFAULTS, load_config


class TestLowPriorityConfig(unittest.TestCase):
    def test_low_priority_defaults_false(self):
        self.assertFalse(DEFAULTS["low_priority"])

    def test_low_priority_parses_true(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "miner.toml")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write('chain_address = "0x%s"\nkey_file = "k.txt"\n'
                         'low_priority = true\n' % ("ab" * 20))
            self.assertTrue(load_config(path)["low_priority"])


class TestApplyLowPriority(unittest.TestCase):
    def test_posix_nice_10(self):
        with mock.patch.object(os, "name", "posix"), \
                mock.patch.object(os, "nice") as nice:
            cli.apply_low_priority()
        nice.assert_called_once_with(10)

    def test_windows_below_normal(self):
        fake_kernel32 = mock.Mock()
        fake_kernel32.GetCurrentProcess.return_value = 0x1234
        fake_windll = mock.Mock()
        fake_windll.kernel32 = fake_kernel32
        import ctypes
        with mock.patch.object(os, "name", "nt"), \
                mock.patch.object(ctypes, "windll", fake_windll,
                                  create=True):
            cli.apply_low_priority()
        fake_kernel32.SetPriorityClass.assert_called_once_with(
            0x1234, 0x00004000)

    def test_never_raises(self):
        with mock.patch.object(os, "name", "posix"), \
                mock.patch.object(os, "nice",
                                  side_effect=OSError("no permission")):
            cli.apply_low_priority()  # must not raise


class TestMainAppliesLowPriority(unittest.TestCase):
    def _run_main(self, command, low_priority):
        cfg = {"low_priority": low_priority, "lowmem": True}
        with mock.patch.object(cli, "_load_all",
                               return_value=(cfg, mock.Mock(), mock.Mock(),
                                             mock.Mock(), mock.Mock())), \
                mock.patch.object(cli, "_run_with_worker",
                                  return_value=0) as run, \
                mock.patch.object(cli, "apply_low_priority") as apply:
            rc = cli.main(["--config", "miner.toml", command])
        return rc, run, apply

    def test_mine_applies_when_enabled(self):
        rc, _run, apply = self._run_main("mine", True)
        self.assertEqual(rc, 0)
        apply.assert_called_once_with()

    def test_mine_skips_when_disabled(self):
        rc, _run, apply = self._run_main("mine", False)
        self.assertEqual(rc, 0)
        apply.assert_not_called()

    def test_worker_applies_when_enabled(self):
        rc, _run, apply = self._run_main("worker", True)
        self.assertEqual(rc, 0)
        apply.assert_called_once_with()

    def test_status_never_applies(self):
        cfg = {"low_priority": True}
        with mock.patch.object(cli, "cmd_status", return_value=0), \
                mock.patch.object(cli, "apply_low_priority") as apply:
            rc = cli.main(["--config", "miner.toml", "status"])
        self.assertEqual(rc, 0)
        apply.assert_not_called()


if __name__ == "__main__":
    unittest.main()
