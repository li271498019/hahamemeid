"""Section 4.3 seed test: off-chain (Python) vs on-chain (HahaAgent.infer).

Replays full games two ways and diffs every step bit-for-bit:
  - off-chain: rules.py + infer_int.py (pure Python inference)
  - on-chain:  rules.py game logic + eth_call HahaAgent.infer for the logits

trajHash and resultHash are computed identically on both sides, in Python.

Usage:
  python verify_chain.py --rpc URL --agent ADDR --seeds 20 --out out/
  python verify_chain.py --rpc URL --agent ADDR --vectors-only
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

import numpy as np
from Crypto.Hash import keccak

from infer_int import IntModel, unpack_bytes
from rules import (
    CLEARED,
    HIDDEN,
    IN_DIM,
    MAX_STEPS,
    OUTCOME_NAME,
    absolute_action,
    apply,
    board_bytes,
    encode,
    facing_of,
    game_time_sec,
    initial_direction,
    keccak256,
    new_game,
    obstacle_count,
    result_hash,
    _restore_cycle,
    xy_of,
)

HERE = Path(__file__).resolve().parent
TEST_TAG = b"haha-greedy-dog-test-v1"
MODEL_HASH = "0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550"


def test_seed(i: int) -> bytes:
    return keccak256(TEST_TAG + int(i).to_bytes(32, "big"))


def _keccak_hex(data: bytes) -> str:
    return "0x" + data.hex()


def step_traj_hash(prev: bytes, obs_bytes: bytes, logits: list[int], rel: int) -> bytes:
    lb = b"".join(int(l).to_bytes(8, "little", signed=True) for l in logits)
    return keccak256(prev + obs_bytes + lb + bytes([rel & 0xFF]))


def fn_selector(sig: str) -> bytes:
    k = keccak.new(digest_bits=256)
    k.update(sig.encode("ascii"))
    return k.digest()[:4]


INFER_SELECTOR = fn_selector("infer(bytes)")


def encode_infer(obs_bytes: bytes) -> str:
    head = INFER_SELECTOR
    offset = (32).to_bytes(32, "big")
    length = len(obs_bytes).to_bytes(32, "big")
    padded = obs_bytes + b"\x00" * ((32 - len(obs_bytes) % 32) % 32)
    return "0x" + (head + offset + length + padded).hex()


def decode_infer(hexstr: str) -> list[int]:
    b = bytes.fromhex(hexstr[2:])
    return [int.from_bytes(b[i * 32:(i + 1) * 32], "big", signed=True) for i in range(4)]


class RpcClient:
    def __init__(self, url: str, agent: str):
        self.url = url
        self.agent = agent
        self.calls = 0
        self.bytes_in = 0
        self.bytes_out = 0

    def infer(self, obs_bytes: bytes) -> list[int]:
        data = encode_infer(obs_bytes)
        payload = json.dumps({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "eth_call",
            "params": [{"to": self.agent, "data": data, "gas": "0x1c9c380"}, "latest"],
        }).encode()
        req = urllib.request.Request(
            self.url, data=payload, headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=120) as r:
            res = json.loads(r.read())
        if "error" in res:
            raise RuntimeError(f"eth_call failed: {res['error']}")
        self.calls += 1
        self.bytes_in += len(obs_bytes)
        self.bytes_out += 128
        return decode_infer(res["result"])


def _opening(st) -> dict:
    return {
        "obstacleCount": obstacle_count(st.seed),
        "initialHeading": initial_direction(st.seed),
        "snakeStart": [list(xy_of(i)) for i in st.snake],
        "firstFood": list(xy_of(st.food)) if st.food >= 0 else None,
        "fur": st.fur,
    }


def play_trace(seed: bytes, infer_fn) -> tuple[dict, list[dict], dict]:
    st = new_game(seed)
    steps: list[dict] = []
    traj = keccak256(seed)
    seen: dict[tuple, int] = {}
    snaps: list[tuple] = []

    opening = _opening(st)

    while st.steps < MAX_STEPS:
        token = (tuple(st.snake), st.food, st.score)
        prev = seen.get(token)
        if prev is not None:
            period = st.steps - prev
            offset = (MAX_STEPS - prev) % period
            _restore_cycle(st, snaps[prev + offset], MAX_STEPS)
            break
        seen[token] = st.steps
        snaps.append((token[0], st.food, st.food_k, st.score, st.dry_steps, st.last_rel))

        step_index = st.steps
        obs = np.empty(IN_DIM, np.int64)
        encode(st, obs)
        obs_bytes = bytes((int(v) & 0xFF) for v in obs)

        logits = infer_fn(obs_bytes)
        rel = int(np.argmax(logits))
        world = absolute_action(facing_of(st), rel)

        score_before = st.score
        died = apply(st, world)
        ate = (not died) and (st.score > score_before)

        traj = step_traj_hash(traj, obs_bytes, logits, rel)
        steps.append({
            "step": step_index,
            "input": [int(v) for v in obs],
            "logits": [int(l) for l in logits],
            "relativeAction": rel,
            "worldDirection": world,
            "head": list(xy_of(st.snake[0])),
            "ate": ate,
            "score": st.score,
            "trajHash": _keccak_hex(traj),
        })
        if died:
            break
    else:
        st.outcome = CLEARED
        st.fatal = 255

    board = board_bytes(st)
    rh = result_hash(st, board)
    final = {
        "score": st.score,
        "length": len(st.snake),
        "steps": st.steps,
        "gameTimeSec": game_time_sec(st.steps),
        "outcome": st.outcome,
        "fatal": st.fatal,
        "finalHead": list(xy_of(st.snake[0])),
        "finalFood": list(xy_of(st.food)) if st.food >= 0 else None,
        "resultHash": _keccak_hex(rh),
        "trajHash": _keccak_hex(traj),
    }
    return opening, steps, final


def _diff_game(seed_hex: str, off: tuple, on: tuple) -> list[str]:
    errors: list[str] = []
    off_op, off_steps, off_final = off
    on_op, on_steps, on_final = on

    if off_op != on_op:
        errors.append(f"opening mismatch: off={off_op} on={on_op}")
    if len(off_steps) != len(on_steps):
        errors.append(f"step count mismatch: off={len(off_steps)} on={len(on_steps)}")
        return errors

    for a, b in zip(off_steps, on_steps):
        if a != b:
            # narrow the first differing key
            for key in a:
                if a[key] != b[key]:
                    errors.append(
                        f"step {a['step']} field '{key}': off={a[key]} on={b[key]}"
                    )
                    break
            break

    if off_final != on_final:
        for key in off_final:
            if off_final[key] != on_final[key]:
                errors.append(
                    f"final field '{key}': off={off_final[key]} on={on_final[key]}"
                )
                break

    return errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rpc", required=True)
    ap.add_argument("--agent", required=True)
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--out", default="verify-out")
    ap.add_argument("--vectors-only", action="store_true")
    args = ap.parse_args()

    w = unpack_bytes(
        (HERE / "weights" / "weights-int8.bin").read_bytes(), hidden=HIDDEN, in_dim=IN_DIM
    )
    model = IntModel(w)
    client = RpcClient(args.rpc, args.agent)

    def offline_infer(obs_bytes: bytes) -> list[int]:
        obs = np.frombuffer(obs_bytes, dtype=np.int8).astype(np.int64)
        return [int(x) for x in model.logits(obs)]

    seed_pairs: list[tuple[str, str]] = []
    tv = json.loads((HERE / "weights" / "test-vectors.json").read_text())
    for c in tv["cases"]:
        seed_pairs.append((c["seed"], c["seed"]))

    if not args.vectors_only:
        for i in range(args.seeds):
            s = test_seed(i)
            seed_pairs.append(("test" + str(i), s.hex()))

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    all_games = []
    n_ok = 0
    n_fail = 0
    for label, seed_hex in seed_pairs:
        seed = bytes.fromhex(seed_hex)
        off = play_trace(seed, offline_infer)
        on = play_trace(seed, client.infer)
        errs = _diff_game(seed_hex, off, on)
        ok = len(errs) == 0
        n_ok += ok
        n_fail += 0 if ok else 1
        status = "OK" if ok else "FAIL"
        print(f"[{status}] {label}  steps={len(off[1])}  score={off[2]['score']}  outcome={OUTCOME_NAME[off[2]['outcome']]}")
        if errs:
            for e in errs:
                print(f"    {e}")
        all_games.append({
            "seedString": "0x" + seed_hex,
            "seed": "0x" + seed_hex,
            "opening": off[0],
            "match": ok,
            "diff": errs,
            "offChain": {"steps": off[1], "final": off[2]},
            "onChain": {"steps": on[1], "final": on[2]},
        })

    report = {
        "model": "v6",
        "modelHash": MODEL_HASH,
        "agent": args.agent,
        "games": all_games,
        "dataTransfer": {
            "ethCalls": client.calls,
            "bytesIn": client.bytes_in,
            "bytesOut": client.bytes_out,
            "bytesTotal": client.bytes_in + client.bytes_out,
            "gasUsed": 0,
        },
        "summary": {"ok": n_ok, "fail": n_fail, "total": len(seed_pairs)},
    }

    out_file = out_dir / "verify-report.json"
    out_file.write_text(json.dumps(report, indent=2))
    print(f"\nsummary: {n_ok} ok / {n_fail} fail / {len(seed_pairs)} total")
    print(f"report written to {out_file}")
    print(f"eth_calls={client.calls} bytes_total={client.bytes_in + client.bytes_out}")
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
