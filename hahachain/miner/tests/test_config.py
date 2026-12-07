"""Config parsing, lowmem defaults, key-file handling.

The only key material in tests is the well-known TEST ONLY vector
0x1111...1111 (and 0x01). These are public test keys, never real keys.
"""

import os
import stat
import tempfile
import unittest

from haha_miner.config import (
    DEFAULTS, LOWMEM_ENV, ConfigError, load_config, load_key)

# TEST ONLY key (public test vector, not a real key).
TEST_ONLY_KEY_HEX = "11" * 32

LOWMEM_ENV_PATH = os.path.join(
    os.path.dirname(__file__), "..", "..", "prover", "lowmem.env.example")


class TestConfig(unittest.TestCase):
    def _write(self, directory, text, name="miner.toml"):
        path = os.path.join(directory, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def test_defaults_lowmem_on(self):
        self.assertTrue(DEFAULTS["lowmem"])
        self.assertEqual(DEFAULTS["gas_price_cap_gwei"], 1)
        self.assertEqual(DEFAULTS["max_submits_per_window"], 1)

    def test_lowmem_env_matches_prover_lowmem_env(self):
        # Every assignment in hahachain/prover/lowmem.env.example must be in LOWMEM_ENV.
        with open(LOWMEM_ENV_PATH, encoding="utf-8") as fh:
            lines = [
                line.strip() for line in fh
                if line.strip() and not line.strip().startswith("#")
            ]
        for line in lines:
            key, _, value = line.removeprefix("export ").partition("=")
            self.assertIn(key, LOWMEM_ENV)
            self.assertEqual(LOWMEM_ENV[key], value)
        for key, value in LOWMEM_ENV.items():
            if key.startswith("SP1_WORKER_"):
                self.assertEqual(value, "1", key)

    def test_load_minimal_config(self):
        with tempfile.TemporaryDirectory() as d:
            path = self._write(d, 'chain_address = "0x%s"\nkey_file = "k.txt"\n'
                               % ("ab" * 20))
            cfg = load_config(path)
            self.assertTrue(cfg["lowmem"])
            self.assertEqual(cfg["workers"], 0)
            self.assertEqual(cfg["chain_address"], "0x" + "ab" * 20)

    def test_placeholder_chain_address_refused(self):
        with tempfile.TemporaryDirectory() as d:
            path = self._write(d, 'key_file = "k.txt"\n')
            with self.assertRaises(ConfigError):
                load_config(path)

    def test_unknown_key_refused(self):
        with tempfile.TemporaryDirectory() as d:
            path = self._write(d, 'key_file = "k.txt"\nnope = 1\n'
                               'chain_address = "0x%s"\n' % ("ab" * 20))
            with self.assertRaises(ConfigError):
                load_config(path)

    def test_missing_config(self):
        with self.assertRaises(ConfigError):
            load_config("/nonexistent/miner.toml")

    def test_key_file_loads(self):
        with tempfile.TemporaryDirectory() as d:
            key_path = os.path.join(d, "key.txt")
            with open(key_path, "w") as fh:
                fh.write("0x" + TEST_ONLY_KEY_HEX + "\n")
            os.chmod(key_path, 0o600)
            self.assertEqual(load_key(key_path).hex(), TEST_ONLY_KEY_HEX)

    def test_key_file_world_readable_refused(self):
        if os.name != "posix":
            self.skipTest("POSIX permission check only")
        with tempfile.TemporaryDirectory() as d:
            key_path = os.path.join(d, "key.txt")
            with open(key_path, "w") as fh:
                fh.write(TEST_ONLY_KEY_HEX)
            os.chmod(key_path, 0o644)
            with self.assertRaises(ConfigError):
                load_key(key_path)

    def test_key_file_bad_hex_refused(self):
        with tempfile.TemporaryDirectory() as d:
            key_path = os.path.join(d, "key.txt")
            with open(key_path, "w") as fh:
                fh.write("not-a-key")
            os.chmod(key_path, 0o600)
            with self.assertRaises(ConfigError):
                load_key(key_path)


if __name__ == "__main__":
    unittest.main()
