"""Bit-exact int8 inference for HahaChainModel.infer().

Same integer recipe the future HahaChainModel.infer() will use (Solidity int256):

  hidden: acc = sum_i W[j][i] * h[i] + b[j]
          h' = 0 if acc <= 0 else min(127, (acc * M + 2^(SH-1)) >> SH)
  output: y[k] = sum_j W_out[k][j] * h[j] + b_out[k]
  action = argmax y, ties keep the lowest index (strict '>').

No floats. Inputs are the 153 integers from rules.encode.
"""
from __future__ import annotations

import json

import numpy as np

SH = 24


def load(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _layer(h: list[int], W, b, M: int, half: int) -> list[int]:
    out = []
    for j in range(len(b)):
        acc = int(b[j])
        row = W[j]
        for i in range(len(h)):
            acc += int(row[i]) * int(h[i])
        if acc <= 0:
            out.append(0)
        else:
            v = (acc * int(M) + half) >> SH
            out.append(127 if v > 127 else int(v))
    return out


def forward(w: dict, x) -> dict:
    """Pure-Python forward. `x` is 153 ints. Returns h1, h2, logits, action."""
    half = 1 << (SH - 1)
    h = [int(v) for v in x]
    hidden = []
    for layer in w["layers"]:
        h = _layer(h, layer["W"], layer["b"], int(layer["M"]), half)
        hidden.append(h)
    logits = []
    for k in range(len(w["b_out"])):
        acc = int(w["b_out"][k])
        row = w["W_out"][k]
        for j in range(len(h)):
            acc += int(row[j]) * int(h[j])
        logits.append(acc)
    action = 0
    best = logits[0]
    for i in range(1, 4):
        if logits[i] > best:
            best = logits[i]
            action = i
    return {"h": hidden, "logits": logits, "action": action}


def _as_i64(rows) -> np.ndarray:
    return np.asarray(rows, dtype=np.int64)


class IntModel:
    """NumPy int64 forward. Checked against `forward` (arbitrary precision)."""

    def __init__(self, w: dict) -> None:
        if int(w["SH"]) != SH:
            raise ValueError("SH must be 24")
        self.half = 1 << (SH - 1)
        self.layers = []
        for layer in w["layers"]:
            self.layers.append((
                _as_i64(layer["W"]),
                _as_i64(layer["b"]),
                np.int64(int(layer["M"])),
            ))
        self.W_out = _as_i64(w["W_out"])
        self.b_out = _as_i64(w["b_out"])
        self.raw = w

    def logits(self, x: np.ndarray) -> np.ndarray:
        """x: (153,) or (B, 153) int. Returns int64 logits (..., 4)."""
        h = np.asarray(x, dtype=np.int64)
        single = h.ndim == 1
        if single:
            h = h.reshape(1, -1)
        for W, b, M in self.layers:
            acc = h @ W.T + b
            v = (acc * M + self.half) >> SH
            np.minimum(v, 127, out=v)
            h = np.where(acc > 0, v, np.int64(0))
        y = h @ self.W_out.T + self.b_out
        return y[0] if single else y

    def action(self, x: np.ndarray) -> int:
        y = self.logits(x)
        # np.argmax returns the first maximum, matching strict '>'.
        return int(np.argmax(y))

    def decide(self, st, obs) -> int:
        """0 straight, 1 right, 2 back, 3 left, mapped back to a world direction."""
        from rules import absolute_action, facing_of

        return absolute_action(facing_of(st), self.action(obs))


def pack_bytes(w: dict) -> bytes:
    """Packed blob for a future Solidity weights constant.

    offset 0    uint32 magic 0x48474431 ('HGD1')
    offset 4    uint8 version = 1
    offset 5    uint8 SH = 24
    offset 6    uint16 reserved = 0
    offset 8    uint64 M1
    offset 16   uint64 M2
    offset 24   int8  W1[96][153] row-major
                int32 b1[96]
                int8  W2[56][96]
                int32 b2[56]
                int8  W3[4][56]
                int32 b3[4]
    All multi-byte integers are big-endian.
    """
    parts = [bytearray() for _ in range(1)]
    out = bytearray()
    out += (0x48474431).to_bytes(4, "big")
    out.append(1)
    out.append(SH)
    out += (0).to_bytes(2, "big")
    out += int(w["layers"][0]["M"]).to_bytes(8, "big")
    out += int(w["layers"][1]["M"]).to_bytes(8, "big")

    def emit_W(rows):
        for row in rows:
            for v in row:
                iv = int(v)
                if not -128 <= iv <= 127:
                    raise ValueError("weight out of int8")
                out.append(iv & 0xFF)

    def emit_b(bs):
        for v in bs:
            iv = int(v)
            if not -2147483648 <= iv <= 2147483647:
                raise ValueError("bias out of int32")
            out.extend(iv.to_bytes(4, "big", signed=True))

    emit_W(w["layers"][0]["W"])
    emit_b(w["layers"][0]["b"])
    emit_W(w["layers"][1]["W"])
    emit_b(w["layers"][1]["b"])
    emit_W(w["W_out"])
    emit_b(w["b_out"])
    return bytes(out)


def unpack_bytes(blob: bytes, hidden: tuple = (64, 32), in_dim: int = 153) -> dict:
    if blob[:4] != (0x48474431).to_bytes(4, "big"):
        raise ValueError("bad magic")
    if blob[4] != 1 or blob[5] != SH:
        raise ValueError("bad version/SH")
    o = 8
    M1 = int.from_bytes(blob[o:o + 8], "big")
    o += 8
    M2 = int.from_bytes(blob[o:o + 8], "big")
    o += 8

    def take_W(nout, nin):
        rows = []
        nonlocal o
        for _ in range(nout):
            row = []
            for _ in range(nin):
                v = blob[o]
                o += 1
                if v >= 128:
                    v -= 256
                row.append(v)
            rows.append(row)
        return rows

    def take_b(n):
        nonlocal o
        bs = []
        for _ in range(n):
            bs.append(int.from_bytes(blob[o:o + 4], "big", signed=True))
            o += 4
        return bs

    W1 = take_W(hidden[0], in_dim)
    b1 = take_b(hidden[0])
    W2 = take_W(hidden[1], hidden[0])
    b2 = take_b(hidden[1])
    W3 = take_W(4, hidden[1])
    b3 = take_b(4)
    if o != len(blob):
        raise ValueError("trailing bytes")
    return {
        "SH": SH,
        "layers": [
            {"W": W1, "b": b1, "M": M1},
            {"W": W2, "b": b2, "M": M2},
        ],
        "W_out": W3,
        "b_out": b3,
    }
