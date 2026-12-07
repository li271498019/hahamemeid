"""RLP encoding (only what a legacy BSC transaction needs)."""

from .keccak import keccak256
from .crypto import sign_hash


def rlp_encode(item):
    if isinstance(item, bytes):
        if len(item) == 1 and item[0] < 0x80:
            return item
        return _encode_length(len(item), 0x80) + item
    if isinstance(item, int):
        if item == 0:
            return b"\x80"
        return rlp_encode(item.to_bytes((item.bit_length() + 7) // 8, "big"))
    if isinstance(item, list):
        payload = b"".join(rlp_encode(x) for x in item)
        return _encode_length(len(payload), 0xC0) + payload
    raise TypeError("rlp: unsupported type %r" % type(item))


def _encode_length(length, offset):
    if length < 56:
        return bytes([offset + length])
    blen = length.to_bytes((length.bit_length() + 7) // 8, "big")
    return bytes([offset + 55 + len(blen)]) + blen


def sign_legacy_tx(privkey, chain_id, nonce, gas_price, gas_limit, to, value, data):
    """Sign a legacy (type-0) transaction, EIP-155. Returns raw tx bytes."""
    to_raw = bytes.fromhex(to.lower().removeprefix("0x"))
    unsigned = [nonce, gas_price, gas_limit, to_raw, value, bytes(data),
                chain_id, 0, 0]
    sighash = keccak256(rlp_encode(unsigned))
    r, s, recid = sign_hash(privkey, sighash)
    v = chain_id * 2 + 35 + recid
    signed = [nonce, gas_price, gas_limit, to_raw, value, bytes(data),
              v, r, s]
    return rlp_encode(signed)
