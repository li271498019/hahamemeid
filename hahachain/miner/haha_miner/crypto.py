"""secp256k1 signing, pure Python, stdlib only.

Used to sign BSC transactions from the miner's local key file.
Deterministic nonce per RFC 6979 (HMAC-SHA256), low-s signatures,
EIP-155 ``v``. Also provides ``ecrecover`` (used by the tests to prove
a signature recovers the signer's address) and address derivation.
"""

from .keccak import keccak256
import hashlib
import hmac as hmac_mod

_P = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFC2F
_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
_GX = 0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798
_GY = 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8
_G = (_GX, _GY)


def _inv(a, m):
    return pow(a % m, -1, m)


def _point_add(p, q):
    if p is None:
        return q
    if q is None:
        return p
    x1, y1 = p
    x2, y2 = q
    if x1 == x2 and (y1 + y2) % _P == 0:
        return None
    if p == q:
        lam = (3 * x1 * x1) * _inv(2 * y1, _P) % _P
    else:
        lam = (y2 - y1) * _inv(x2 - x1, _P) % _P
    x3 = (lam * lam - x1 - x2) % _P
    y3 = (lam * (x1 - x3) - y1) % _P
    return (x3, y3)


def _scalar_mul(k, point=_G):
    result = None
    addend = point
    while k:
        if k & 1:
            result = _point_add(result, addend)
        addend = _point_add(addend, addend)
        k >>= 1
    return result


def public_key_bytes(privkey):
    """Uncompressed public key, 64 bytes (x || y), no 0x04 prefix."""
    x, y = _scalar_mul(int.from_bytes(privkey, "big"))
    return x.to_bytes(32, "big") + y.to_bytes(32, "big")


def address_from_privkey(privkey):
    """Ethereum address (0x...) derived from a 32-byte private key."""
    return "0x" + keccak256(public_key_bytes(privkey))[12:].hex()


def _rfc6979_k(privkey, msg_hash):
    """Deterministic nonce, RFC 6979 with HMAC-SHA256."""
    x = privkey
    h1 = msg_hash
    v = b"\x01" * 32
    k = b"\x00" * 32
    k = hmac_mod.new(k, v + b"\x00" + x + h1, hashlib.sha256).digest()
    v = hmac_mod.new(k, v, hashlib.sha256).digest()
    k = hmac_mod.new(k, v + b"\x01" + x + h1, hashlib.sha256).digest()
    v = hmac_mod.new(k, v, hashlib.sha256).digest()
    while True:
        v = hmac_mod.new(k, v, hashlib.sha256).digest()
        candidate = int.from_bytes(v, "big")
        if 1 <= candidate < _N:
            return candidate
        k = hmac_mod.new(k, v + b"\x00", hashlib.sha256).digest()
        v = hmac_mod.new(k, v, hashlib.sha256).digest()


def sign_hash(privkey, msg_hash):
    """Sign a 32-byte hash. Returns (r, s, recid) with low-s."""
    z = int.from_bytes(msg_hash, "big")
    k = _rfc6979_k(privkey, msg_hash)
    r_point = _scalar_mul(k)
    r = r_point[0] % _N
    recid = (r_point[1] & 1) | (2 if r_point[0] >= _N else 0)
    s = (_inv(k, _N) * (z + r * int.from_bytes(privkey, "big"))) % _N
    if s > _N // 2:  # low-s: flip s, flip recid parity
        s = _N - s
        recid ^= 1
    return r, s, recid


def ecrecover(msg_hash, r, s, recid):
    """Recover the uncompressed public key (64 bytes) from a signature."""
    z = int.from_bytes(msg_hash, "big")
    x = r + (_N if recid >= 2 else 0)
    if x >= _P:
        raise ValueError("ecrecover: invalid r")
    # y^2 = x^3 + 7; p % 4 == 3 so sqrt is pow(y, (p+1)//4).
    alpha = (pow(x, 3, _P) + 7) % _P
    beta = pow(alpha, (_P + 1) // 4, _P)
    if pow(beta, 2, _P) != alpha:
        raise ValueError("ecrecover: invalid point")
    y = beta if (beta & 1) == (recid & 1) else _P - beta
    point_r = (x, y)
    r_inv = _inv(r, _N)
    u1 = (-z * r_inv) % _N
    u2 = (s * r_inv) % _N
    point = _point_add(_scalar_mul(u1), _scalar_mul(u2, point_r))
    if point is None:
        raise ValueError("ecrecover: point at infinity")
    return point[0].to_bytes(32, "big") + point[1].to_bytes(32, "big")


def address_from_pubkey(pubkey64):
    return "0x" + keccak256(pubkey64)[12:].hex()
