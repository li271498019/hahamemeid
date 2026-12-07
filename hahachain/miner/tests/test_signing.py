"""Signing: address derivation, RFC 6979 signatures, ecrecover,
legacy-tx signing (EIP-155). Uses only public TEST ONLY keys."""

import unittest

from haha_miner.crypto import (
    address_from_privkey, address_from_pubkey, ecrecover, sign_hash)
from haha_miner.keccak import keccak256
from haha_miner.rlp import rlp_encode, sign_legacy_tx

# TEST ONLY keys (public test vectors, not real keys).
PRIVKEY_ONE = bytes.fromhex("00" * 31 + "01")
PRIVKEY_TEST = bytes.fromhex("11" * 32)


def _rlp_decode(data):
    """Minimal RLP decoder for the test (no external deps)."""
    def decode(pos):
        prefix = data[pos]
        if prefix < 0x80:
            return data[pos:pos + 1], pos + 1
        if prefix < 0xB8:
            n = prefix - 0x80
            return data[pos + 1:pos + 1 + n], pos + 1 + n
        nlen = prefix - 0xB7
        n = int.from_bytes(data[pos + 1:pos + 1 + nlen], "big")
        return data[pos + 1 + nlen:pos + 1 + nlen + n], pos + 1 + nlen + n
    if data[0] < 0xF8:
        total = data[0] - 0xC0
        pos, end = 1, 1 + total
    else:
        nlen = data[0] - 0xF7
        total = int.from_bytes(data[1:1 + nlen], "big")
        pos, end = 1 + nlen, 1 + nlen + total
    items = []
    while pos < end:
        item, pos = decode(pos)
        items.append(item)
    return items


class TestSigning(unittest.TestCase):
    def test_privkey_one_address(self):
        # Well-known Ethereum test vector (lowercase compare).
        self.assertEqual(address_from_privkey(PRIVKEY_ONE).lower(),
                         "0x7e5f4552091a69125d5dfcb7b8c2659029395bdf")

    def test_sign_and_recover(self):
        msg = keccak256(b"test message")
        r, s, recid = sign_hash(PRIVKEY_TEST, msg)
        pubkey = ecrecover(msg, r, s, recid)
        self.assertEqual(address_from_pubkey(pubkey),
                         address_from_privkey(PRIVKEY_TEST))

    def test_signature_is_deterministic(self):
        msg = keccak256(b"hello")
        self.assertEqual(sign_hash(PRIVKEY_TEST, msg),
                         sign_hash(PRIVKEY_TEST, msg))

    def test_low_s(self):
        n = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
        msg = keccak256(b"low-s check")
        _, s, _ = sign_hash(PRIVKEY_TEST, msg)
        self.assertLessEqual(s, n // 2)

    def test_legacy_tx_recovers_sender(self):
        raw = sign_legacy_tx(PRIVKEY_TEST, 56, 9, 50_000_000, 250_000,
                             "0x000000000000000000000000000000000000c0de",
                             0, b"\x12\x34")
        items = _rlp_decode(raw)
        self.assertEqual(len(items), 9)
        nonce = int.from_bytes(items[0], "big") if items[0] else 0
        self.assertEqual(nonce, 9)
        v = int.from_bytes(items[6], "big")
        r = int.from_bytes(items[7], "big")
        s = int.from_bytes(items[8], "big")
        recid = v - (56 * 2 + 35)
        unsigned = [9, 50_000_000, 250_000,
                    bytes.fromhex("00" * 18 + "c0de"), 0, b"\x12\x34",
                    56, 0, 0]
        sighash = keccak256(rlp_encode(unsigned))
        pubkey = ecrecover(sighash, r, s, recid)
        self.assertEqual(address_from_pubkey(pubkey),
                         address_from_privkey(PRIVKEY_TEST))


if __name__ == "__main__":
    unittest.main()
