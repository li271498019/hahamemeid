/**
 * Keccak-256 (Ethereum / abi.encodePacked), not NIST SHA3-256.
 * Compact Keccak-f[1600]. Lanes are little-endian uint64.
 */

const MASK = (1n << 64n) - 1n;

const RC = [
  0x0000000000000001n, 0x0000000000008082n, 0x800000000000808an,
  0x8000000080008000n, 0x000000000000808bn, 0x0000000080000001n,
  0x8000000080008081n, 0x8000000000008009n, 0x000000000000008an,
  0x0000000000000088n, 0x0000000080008009n, 0x000000008000000an,
  0x000000008000808bn, 0x800000000000008bn, 0x8000000000008089n,
  0x8000000000008003n, 0x8000000000008002n, 0x8000000000000080n,
  0x000000000000800an, 0x800000008000000an, 0x8000000080008081n,
  0x8000000000008080n, 0x0000000080000001n, 0x8000000080008008n,
];

const ROTC = [
  1, 3, 6, 10, 15, 21, 28, 36, 45, 55, 2, 14,
  27, 41, 56, 8, 25, 43, 62, 18, 39, 61, 20, 44,
];

const PILN = [
  10, 7, 11, 17, 18, 3, 5, 16, 8, 21, 24, 4,
  15, 23, 19, 13, 12, 2, 20, 14, 22, 9, 6, 1,
];

function rotl(x, n) {
  const s = BigInt(n);
  return ((x << s) | (x >> (64n - s))) & MASK;
}

function keccakf(s) {
  const bc = new Array(5);
  for (let round = 0; round < 24; round++) {
    for (let i = 0; i < 5; i++) {
      bc[i] = s[i] ^ s[i + 5] ^ s[i + 10] ^ s[i + 15] ^ s[i + 20];
    }
    for (let i = 0; i < 5; i++) {
      const t = bc[(i + 4) % 5] ^ rotl(bc[(i + 1) % 5], 1);
      for (let j = 0; j < 25; j += 5) s[j + i] ^= t;
    }
    let t = s[1];
    for (let i = 0; i < 24; i++) {
      const j = PILN[i];
      bc[0] = s[j];
      s[j] = rotl(t, ROTC[i]);
      t = bc[0];
    }
    for (let j = 0; j < 25; j += 5) {
      for (let i = 0; i < 5; i++) bc[i] = s[j + i];
      for (let i = 0; i < 5; i++) {
        s[j + i] = (bc[i] ^ ((~bc[(i + 1) % 5]) & bc[(i + 2) % 5])) & MASK;
      }
    }
    s[0] ^= RC[round];
  }
}

/** @param {Uint8Array} data @returns {Uint8Array} 32 bytes */
export function keccak256(data) {
  const rate = 136;
  const s = new Array(25).fill(0n);
  const n = data.length;
  let offset = 0;
  for (let i = 0; i < n; i++) {
    const lane = offset >> 3;
    const shift = BigInt((offset & 7) * 8);
    s[lane] = (s[lane] ^ (BigInt(data[i]) << shift)) & MASK;
    offset++;
    if (offset === rate) {
      keccakf(s);
      offset = 0;
    }
  }
  {
    const lane = offset >> 3;
    const shift = BigInt((offset & 7) * 8);
    s[lane] = (s[lane] ^ (0x01n << shift)) & MASK;
  }
  {
    const last = rate - 1;
    const lane = last >> 3;
    const shift = BigInt((last & 7) * 8);
    s[lane] = (s[lane] ^ (0x80n << shift)) & MASK;
  }
  keccakf(s);
  const out = new Uint8Array(32);
  for (let i = 0; i < 32; i++) {
    out[i] = Number((s[i >> 3] >> BigInt((i & 7) * 8)) & 0xffn);
  }
  return out;
}
