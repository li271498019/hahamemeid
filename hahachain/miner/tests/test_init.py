"""`init` first-run setup.

init writes a config from the template (never overwriting one),
creates the data dir, and checks the key file. It never generates a
key: the key must be the user's own .ai-holding key.

The only key material in tests is the well-known TEST ONLY vector
0x1111...1111. It is a public test key, never a real key.
"""

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from haha_miner import cli

# TEST ONLY key (public test vector, not a real key).
TEST_ONLY_KEY_HEX = "11" * 32


class TestInit(unittest.TestCase):
    def _write_config(self, directory, key_file, chain="0x" + "00" * 20):
        path = os.path.join(directory, "miner.toml")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write('chain_address = "%s"\n' % chain)
            fh.write('key_file = "%s"\n' % key_file)
            fh.write('data_dir = "%s"\n' % os.path.join(directory, "data"))
            fh.write('rpc_urls = ["https://bsc-dataseed.binance.org/"]\n')
        return path

    def _run_init(self, cfg_path, home=None):
        out = io.StringIO()
        env = {"HOME": home} if home else {}
        with mock.patch.dict(os.environ, env, clear=False), redirect_stdout(out):
            rc = cli.cmd_init(cfg_path)
        return rc, out.getvalue()

    def test_init_writes_config_from_template(self):
        with tempfile.TemporaryDirectory() as d:
            home = os.path.join(d, "home")
            os.makedirs(home)
            cfg_path = os.path.join(d, "miner.toml")
            rc, out = self._run_init(cfg_path, home=home)
            # No key file yet, so init stops with exact next steps.
            self.assertEqual(rc, 1)
            self.assertTrue(os.path.isfile(cfg_path))
            with open(cfg_path, encoding="utf-8") as fh:
                text = fh.read()
            self.assertIn("chain_address", text)
            self.assertIn("key_file", text)
            # Data dir is created under the (patched) home, not the real one.
            self.assertTrue(os.path.isdir(os.path.join(home, ".haha-miner")))
            self.assertIn("key file: MISSING", out)
            self.assertIn("chmod 600", out)
            # init never creates a key file.
            self.assertFalse(os.path.exists(
                os.path.join(home, ".haha-miner", "key.txt")))

    def test_init_does_not_overwrite_config(self):
        with tempfile.TemporaryDirectory() as d:
            key_file = os.path.join(d, "key.txt")
            cfg_path = self._write_config(d, key_file)
            marker = "# marker-keep-me\n"
            with open(cfg_path, "a", encoding="utf-8") as fh:
                fh.write(marker)
            rc, _out = self._run_init(cfg_path)
            self.assertEqual(rc, 1)  # key still missing
            with open(cfg_path, encoding="utf-8") as fh:
                self.assertIn(marker, fh.read())

    def test_init_missing_key_returns_1_with_instructions(self):
        with tempfile.TemporaryDirectory() as d:
            key_file = os.path.join(d, "no-such-key.txt")
            cfg_path = self._write_config(d, key_file)
            rc, out = self._run_init(cfg_path)
            self.assertEqual(rc, 1)
            self.assertIn("key file: MISSING", out)
            self.assertIn(key_file, out)
            if os.name == "posix":
                self.assertIn("chmod 600 %s" % key_file, out)

    def test_init_ok_with_key(self):
        with tempfile.TemporaryDirectory() as d:
            key_file = os.path.join(d, "key.txt")
            with open(key_file, "w", encoding="utf-8") as fh:
                fh.write("0x" + TEST_ONLY_KEY_HEX)
            os.chmod(key_file, 0o600)
            cfg_path = self._write_config(d, key_file)
            rc, out = self._run_init(cfg_path)
            self.assertEqual(rc, 0)
            self.assertIn("key file: OK", out)
            self.assertIn("miner address 0x19e7e376e7c213b7e7e7e46cc70a5dd086daff2a",
                          out)
            self.assertIn("0x0 placeholder", out)
            self.assertIn("init: OK", out)
            self.assertTrue(os.path.isdir(os.path.join(d, "data")))

    def test_init_ok_with_deployed_chain(self):
        with tempfile.TemporaryDirectory() as d:
            key_file = os.path.join(d, "key.txt")
            with open(key_file, "w", encoding="utf-8") as fh:
                fh.write(TEST_ONLY_KEY_HEX)
            os.chmod(key_file, 0o600)
            cfg_path = self._write_config(d, key_file,
                                          chain="0x" + "ab" * 20)
            rc, out = self._run_init(cfg_path)
            self.assertEqual(rc, 0)
            self.assertIn("chain: 0x%s" % ("ab" * 20), out)
            self.assertNotIn("placeholder", out)

    def test_init_rejects_bad_key(self):
        with tempfile.TemporaryDirectory() as d:
            key_file = os.path.join(d, "key.txt")
            with open(key_file, "w", encoding="utf-8") as fh:
                fh.write("not-a-key")
            cfg_path = self._write_config(d, key_file)
            rc, out = self._run_init(cfg_path)
            self.assertEqual(rc, 1)
            self.assertIn("key file: FAIL", out)

    def test_init_rejects_old_python(self):
        with tempfile.TemporaryDirectory() as d:
            cfg_path = os.path.join(d, "miner.toml")
            with mock.patch.object(sys, "version_info",
                                   (3, 10, 0, "final", 0)):
                out = io.StringIO()
                with redirect_stdout(out):
                    rc = cli.cmd_init(cfg_path)
            self.assertEqual(rc, 1)
            self.assertIn("needs Python 3.11+", out.getvalue())
            self.assertFalse(os.path.exists(cfg_path))

    def test_minimal_config_text_is_valid(self):
        from haha_miner.config import load_config
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "miner.toml")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(cli._minimal_config_text())
            cfg = load_config(path, require_chain=False)
            self.assertEqual(cfg["chain_address"], "0x" + "00" * 20)
            self.assertTrue(cfg["lowmem"])


if __name__ == "__main__":
    unittest.main()
