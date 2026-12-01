"""HahaChain: one game is one NFT block. Heights are 1-based. Block 1 is genesis.

The on-chain model is HahaChainModel. The card shows the gold pixel dog.

seed = keccak256(abi.encodePacked(
    bytes32 parentHash,
    bytes32 l1AnchorHash,   # blockhash(startL1Block - 1), stored at startGame
    uint256 blockHeight))

finalBodyPacked: exactly 2 * bodyLen bytes, bodyLen = score + 3.
Each segment is big-endian uint16(y * 32 + x), head at index 0, tail at the end.
Obstacles are not in this blob; they are re-derived from seed.

finalFood: uint16(y * 32 + x), or 0xFFFF when the board has no empty cell.

stateRoot = keccak256(abi.encodePacked(
    bytes32 seed,
    bytes finalBodyPacked,          # raw bytes, no length prefix
    uint16 finalFood,
    uint16 score,
    uint32 steps,
    uint8 endReason))

The 1024-byte grid is never a contract storage field.

modelHash = keccak256(packed int8 weights)
blockHash = keccak256(abi.encodePacked(
    uint256 height, bytes32 parent, bytes32 seed, bytes32 stateRoot,
    bytes32 modelHash, uint256 startL1, uint256 endL1,
    uint256 score, uint256 steps, uint8 endReason))

Block 1 parentHash is 32 zero bytes. Block N parentHash is block N-1 blockHash.
"""
from __future__ import annotations

from rules import keccak256


def u256(n: int) -> bytes:
    return int(n).to_bytes(32, "big")


def pack_body(snake: list[int]) -> bytes:
    """Head-first big-endian uint16 cells. Length is exactly 2 * bodyLen, no count prefix."""
    out = bytearray()
    for cell in snake:
        out += int(cell).to_bytes(2, "big")
    return bytes(out)


def final_food(food: int) -> int:
    if food < 0:
        return 0xFFFF
    return int(food) & 0xFFFF


def game_seed(parent_hash: bytes, l1_anchor: bytes, height: int) -> bytes:
    if len(parent_hash) != 32 or len(l1_anchor) != 32:
        raise ValueError("hashes must be 32 bytes")
    if height < 1:
        raise ValueError("blockHeight is 1-based")
    return keccak256(parent_hash + l1_anchor + u256(height))


def state_root(seed: bytes, snake, food, score, steps, end_reason) -> bytes:
    body = pack_body(snake)
    if len(body) != 2 * (int(score) + 3):
        raise ValueError("finalBodyPacked length must be 2 * (score + 3)")
    raw = b"".join((
        seed,
        body,
        final_food(food).to_bytes(2, "big"),
        int(score).to_bytes(2, "big"),
        int(steps).to_bytes(4, "big"),
        bytes((int(end_reason) & 0xFF,)),
    ))
    return keccak256(raw)


def model_hash(packed_weights: bytes) -> bytes:
    return keccak256(packed_weights)


def block_hash(height, parent, seed, root, model, start_l1, end_l1, score, steps, end_reason) -> bytes:
    raw = b"".join((
        u256(height),
        parent,
        seed,
        root,
        model,
        u256(start_l1),
        u256(end_l1),
        u256(score),
        u256(steps),
        bytes((int(end_reason) & 0xFF,)),
    ))
    return keccak256(raw)


def build_block(height, parent, l1_anchor, start_l1, end_l1, model_bytes, result) -> dict:
    if height < 1:
        raise ValueError("genesis is blockHeight 1")
    seed = game_seed(parent, l1_anchor, height)
    if result.seed != seed:
        raise RuntimeError("result was not played from the chained seed")
    root = state_root(seed, result.snake, result.food, result.score, result.steps, result.outcome)
    mh = model_hash(model_bytes)
    bh = block_hash(
        height, parent, seed, root, mh, start_l1, end_l1,
        result.score, result.steps, result.outcome,
    )
    return {
        "height": height,
        "parent": parent,
        "seed": seed,
        "l1_anchor": l1_anchor,
        "start_l1": start_l1,
        "end_l1": end_l1,
        "state_root": root,
        "model_hash": mh,
        "block_hash": bh,
        "result": result,
    }
