"""Pure-Python Keccak-256 (NOT NIST SHA3-256: different padding).

Keccak-256 is what Solidity ``keccak256`` and the HahaChain spec use
(spec SS4.1/8.1). Python's ``hashlib.sha3_256`` is the NIST variant and
must NOT be substituted here.

The implementation is deliberately small and dependency-free so the
miner runs on a stock Windows / Linux Python install. It supports
incremental absorption plus ``copy()`` so the share search can absorb
the fixed 136-byte prefix of a share hash once and reuse it for every
nonce (the share preimage is 224 bytes = two Keccak blocks).
"""

_MASK64 = (1 << 64) - 1

# Round constants, Keccak-f[1600].
_RC = [
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A,
    0x8000000080008000, 0x000000000000808B, 0x0000000080000001,
    0x8000000080008081, 0x8000000000008009, 0x000000000000008A,
    0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089,
    0x8000000000008003, 0x8000000000008002, 0x8000000000000080,
    0x000000000000800A, 0x800000008000000A, 0x8000000080008081,
    0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
]

# Rotation offsets are inlined in _keccak_f1600 below (unrolled Rho+Pi);
# the layout is x + 5 * y, new position y + 5 * ((2x + 3y) mod 5).


def _rol(x, n):
    return ((x << n) | (x >> (64 - n))) & _MASK64 if n else x & _MASK64


def _keccak_f1600(state):
    """Keccak-f[1600], unrolled for speed (verified equal to the
    table-driven version on random states; ~2x faster in CPython)."""
    a = state
    for rnd in range(24):
        # Theta
        c0 = a[0] ^ a[5] ^ a[10] ^ a[15] ^ a[20]
        c1 = a[1] ^ a[6] ^ a[11] ^ a[16] ^ a[21]
        c2 = a[2] ^ a[7] ^ a[12] ^ a[17] ^ a[22]
        c3 = a[3] ^ a[8] ^ a[13] ^ a[18] ^ a[23]
        c4 = a[4] ^ a[9] ^ a[14] ^ a[19] ^ a[24]
        d0 = c4 ^ _rol(c1, 1)
        d1 = c0 ^ _rol(c2, 1)
        d2 = c1 ^ _rol(c3, 1)
        d3 = c2 ^ _rol(c4, 1)
        d4 = c3 ^ _rol(c0, 1)
        a[0] ^= d0; a[5] ^= d0; a[10] ^= d0; a[15] ^= d0; a[20] ^= d0
        a[1] ^= d1; a[6] ^= d1; a[11] ^= d1; a[16] ^= d1; a[21] ^= d1
        a[2] ^= d2; a[7] ^= d2; a[12] ^= d2; a[17] ^= d2; a[22] ^= d2
        a[3] ^= d3; a[8] ^= d3; a[13] ^= d3; a[18] ^= d3; a[23] ^= d3
        a[4] ^= d4; a[9] ^= d4; a[14] ^= d4; a[19] ^= d4; a[24] ^= d4
        # Rho + Pi
        b0 = a[0]
        b1 = _rol(a[6], 44)
        b2 = _rol(a[12], 43)
        b3 = _rol(a[18], 21)
        b4 = _rol(a[24], 14)
        b5 = _rol(a[3], 28)
        b6 = _rol(a[9], 20)
        b7 = _rol(a[10], 3)
        b8 = _rol(a[16], 45)
        b9 = _rol(a[22], 61)
        b10 = _rol(a[1], 1)
        b11 = _rol(a[7], 6)
        b12 = _rol(a[13], 25)
        b13 = _rol(a[19], 8)
        b14 = _rol(a[20], 18)
        b15 = _rol(a[4], 27)
        b16 = _rol(a[5], 36)
        b17 = _rol(a[11], 10)
        b18 = _rol(a[17], 15)
        b19 = _rol(a[23], 56)
        b20 = _rol(a[2], 62)
        b21 = _rol(a[8], 55)
        b22 = _rol(a[14], 39)
        b23 = _rol(a[15], 41)
        b24 = _rol(a[21], 2)
        # Chi + Iota
        a[0] = b0 ^ (~b1 & b2); a[1] = b1 ^ (~b2 & b3)
        a[2] = b2 ^ (~b3 & b4); a[3] = b3 ^ (~b4 & b0)
        a[4] = b4 ^ (~b0 & b1)
        a[5] = b5 ^ (~b6 & b7); a[6] = b6 ^ (~b7 & b8)
        a[7] = b7 ^ (~b8 & b9); a[8] = b8 ^ (~b9 & b5)
        a[9] = b9 ^ (~b5 & b6)
        a[10] = b10 ^ (~b11 & b12); a[11] = b11 ^ (~b12 & b13)
        a[12] = b12 ^ (~b13 & b14); a[13] = b13 ^ (~b14 & b10)
        a[14] = b14 ^ (~b10 & b11)
        a[15] = b15 ^ (~b16 & b17); a[16] = b16 ^ (~b17 & b18)
        a[17] = b17 ^ (~b18 & b19); a[18] = b18 ^ (~b19 & b15)
        a[19] = b19 ^ (~b15 & b16)
        a[20] = b20 ^ (~b21 & b22); a[21] = b21 ^ (~b22 & b23)
        a[22] = b22 ^ (~b23 & b24); a[23] = b23 ^ (~b24 & b20)
        a[24] = b24 ^ (~b20 & b21)
        a[0] ^= _RC[rnd]
    return a


class Keccak256:
    """Incremental Keccak-256. ``copy()`` clones the absorbed state."""

    RATE = 136  # bytes; capacity 512 bits

    def __init__(self):
        self._state = [0] * 25
        self._buf = bytearray()
        self._done = False

    def copy(self):
        other = Keccak256.__new__(Keccak256)
        other._state = list(self._state)
        other._buf = bytearray(self._buf)
        other._done = self._done
        return other

    def update(self, data):
        if self._done:
            raise ValueError("keccak: update after digest")
        self._buf += data
        while len(self._buf) >= self.RATE:
            block = bytes(self._buf[: self.RATE])
            del self._buf[: self.RATE]
            for i in range(self.RATE // 8):
                lane = int.from_bytes(block[i * 8:(i + 1) * 8], "little")
                self._state[i] ^= lane
            _keccak_f1600(self._state)
        return self

    def digest(self):
        if not self._done:
            # Keccak pad10*1 with domain suffix 0x01.
            tail = bytes(self._buf) + b"\x01" + b"\x00" * (self.RATE - len(self._buf) - 1)
            tail = tail[: self.RATE - 1] + bytes([tail[self.RATE - 1] | 0x80])
            for i in range(self.RATE // 8):
                lane = int.from_bytes(tail[i * 8:(i + 1) * 8], "little")
                self._state[i] ^= lane
            _keccak_f1600(self._state)
            self._done = True
            self._buf = bytearray()
        out = bytearray()
        for i in range(4):  # 32 bytes = first 4 lanes
            out += self._state[i].to_bytes(8, "little")
        return bytes(out)

    def hexdigest(self):
        return self.digest().hex()


def keccak256(data):
    """One-shot Keccak-256, returns 32 bytes."""
    return Keccak256().update(data).digest()
