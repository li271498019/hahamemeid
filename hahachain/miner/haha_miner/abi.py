"""Minimal ABI helpers for the HahaChain calls the miner needs.

Only what the miner uses: encoding call data for
``submitShare`` / ``seal`` / ``prove`` / ``currentWindow`` /
``shareHash`` / ``isEligibleMiner`` / ``tip`` / ``isProven`` /
``sealedHeaderOf`` (spec v1.2, SS6.1), and decoding the fixed-size
return values. No dynamic-type decoding except the single
``isEligibleMiner`` string tail.
"""

from .keccak import keccak256


def selector(signature):
    """First 4 bytes of keccak256(signature)."""
    return keccak256(signature.encode())[:4]


def u256(value):
    return int(value).to_bytes(32, "big")


def address_word(address):
    raw = bytes.fromhex(address.lower().removeprefix("0x"))
    if len(raw) != 20:
        raise ValueError("bad address: %r" % address)
    return b"\x00" * 12 + raw


def bytes32_word(value):
    if isinstance(value, str):
        raw = bytes.fromhex(value.lower().removeprefix("0x"))
    else:
        raw = bytes(value)
    if len(raw) != 32:
        raise ValueError("bad bytes32: %r" % value)
    return raw


def encode_bytes_arg(data):
    """ABI encoding of one ``bytes`` value (length word + padded data)."""
    raw = bytes(data)
    pad = (-len(raw)) % 32
    return len(raw).to_bytes(32, "big") + raw + b"\x00" * pad


def encode_call(signature, args):
    """Encode a call: selector + ABI-encoded static args.

    ``args`` is a list of 32-byte words (already encoded). Dynamic
    ``bytes`` args are passed as ``("bytes", data)`` tuples and get
    head/tail encoding.
    """
    head_size = 32 * len(args)
    head = bytearray()
    tail = bytearray()
    for arg in args:
        if isinstance(arg, tuple) and arg[0] == "bytes":
            head += (head_size + len(tail)).to_bytes(32, "big")
            tail += encode_bytes_arg(arg[1])
        else:
            head += bytes(arg)
    return selector(signature) + bytes(head) + bytes(tail)


def decode_words(data):
    """Split return data into 32-byte words; raises on bad length."""
    raw = bytes(data)
    if len(raw) == 0 or len(raw) % 32 != 0:
        raise ValueError("bad ABI return length: %d" % len(raw))
    return [raw[i:i + 32] for i in range(0, len(raw), 32)]


def word_uint(word):
    return int.from_bytes(word, "big")


def word_address(word):
    return "0x" + word[12:].hex()


def word_bool(word):
    return word[-1] != 0


def word_bytes32(word):
    return "0x" + word.hex()
