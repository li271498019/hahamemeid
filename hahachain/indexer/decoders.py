# HahaChain indexer — event decoders.
#
# Pure stdlib + keccak (no eth-abi dependency, same as the V1 indexer).
# Each decoder takes one raw eth_getLogs entry and returns a dict of
# typed fields. topic0 is matched against abis.EVENT_BY_TOPIC0, so a
# signature typo fails loudly instead of silently dropping logs.
#
# Field order is the spec order (6.1 / 10.2). Indexed params come from
# topics[1..] in declaration order; the rest are abi-decoded from `data`.
#
# Two decode-time invariants from spec 5.3 are enforced here and raise
# DecodeError (fail closed — on-chain these checks revert, so a violating
# log means our decoder is wrong or the chain is broken; either way the
# syncer must stop and a human must look):
#   length == 3 + score
#   len(finalBodyPacked) == 2 * length
#   len(actionsPacked) == ceil((steps + (outcome != 4)) / 4)
#
# Tag provenance (#198): tags/firstTags arrive ONLY in GameProven.
# BlockSealed carries no tags and no score — a sealed block is
# sealed-without-proof until its GameProven lands.
#
# Transfer disambiguation: ERC-721 Transfer (HAT) and ERC-20 Transfer
# (HAHA) share one topic0. decode_log() needs the caller's address roles:
# pass chain=..., vault=..., haha=... (lowercase 0x addresses).
# The two Transfers have DIFFERENT shapes despite the shared topic0:
# ERC-721 carries tokenId as a 3rd indexed topic; ERC-20 carries value
# as the (non-indexed) data word, decoded here as "amount". store.py
# apply_haha_transfer reads e["amount"], apply_transfer reads
# e["tokenId"]; decoding HAHA with the ERC-721 shape used to emit
# "tokenId" and crash the store (KeyError, found by the first-ever
# store-test run, 2026-12-05).

import math

from abis import EVENT_BY_TOPIC0
from common import b2h, h2b

MAX_STEPS = 12600  # spec 3.2 / 5.3


class DecodeError(Exception):
    pass


def _word(data, i):
    return data[i * 32:(i + 1) * 32]


def _uint(word):
    return int.from_bytes(word, "big")


def _addr(word):
    return "0x" + word[12:].hex()


def _bytes32(word):
    return bytes(word)


def _read_static(data, pos, typ):
    """Read one static ABI value at word position pos. Returns value."""
    w = _word(data, pos)
    if typ == "address":
        return _addr(w)
    if typ == "bytes32":
        return _bytes32(w)
    if typ.startswith("uint"):
        return _uint(w)
    raise DecodeError("unsupported static type %s" % typ)


def _read_dynamic(data, offset_word):
    """Read a `bytes` value: offset word -> (length word, payload)."""
    off = _uint(offset_word)
    if off + 32 > len(data):
        raise DecodeError("bytes offset out of range: %d" % off)
    n = _uint(data[off:off + 32])
    start = off + 32
    if start + n > len(data):
        raise DecodeError("bytes payload out of range: %d bytes" % n)
    return bytes(data[start:start + n])


def decode_data(types, data):
    """Decode the non-indexed params of one log. `types` is a list of
    ABI type strings in declaration order. Returns a list of values."""
    if len(data) % 32 != 0:
        raise DecodeError("data length %d not a multiple of 32" % len(data))
    nwords = len(data) // 32
    out = []
    for pos, typ in enumerate(types):
        if pos >= nwords:
            raise DecodeError("data too short for %s" % typ)
        if typ == "bytes":
            out.append(_read_dynamic(data, _word(data, pos)))
        else:
            out.append(_read_static(data, pos, typ))
    return out


def decode_topic(topics, pos, typ):
    """Decode one indexed param from topics[pos] (topics[0] is topic0)."""
    w = h2b(topics[pos])
    if len(w) != 32:
        raise DecodeError("topic %d is %d bytes, want 32" % (pos, len(w)))
    if typ == "address":
        return _addr(w)
    if typ == "bytes32":
        return _bytes32(w)
    if typ.startswith("uint"):
        return _uint(w)
    raise DecodeError("unsupported indexed type %s" % typ)


# (name, abi type, indexed?) in spec declaration order, per event.
EVENT_FIELDS = {
    "WindowOpened": [
        ("height", "uint256", True), ("prevBlockHash", "bytes32", False),
        ("seed", "bytes32", False), ("shareTarget", "uint256", False),
        ("start", "uint64", False), ("end", "uint64", False)],
    "ShareSubmitted": [
        ("height", "uint256", True), ("miner", "address", True),
        ("aiId", "bytes32", True), ("nonce", "uint256", False),
        ("shareHash", "bytes32", False), ("effHash", "uint256", False),
        ("shareIndex", "uint32", False)],
    "WindowExtended": [
        ("height", "uint256", True), ("newEnd", "uint64", False),
        ("newTarget", "uint256", False), ("extensions", "uint16", False)],
    "GameProven": [
        ("height", "uint256", True), ("gameHash", "bytes32", True),
        ("mode", "uint8", False), ("prover", "address", True),
        ("seed", "bytes32", False), ("stateRoot", "bytes32", False),
        ("actionsHash", "bytes32", False), ("score", "uint16", False),
        ("length", "uint16", False), ("steps", "uint32", False),
        ("outcome", "uint8", False), ("fatal", "uint8", False),
        ("finalFood", "uint16", False), ("tags", "uint256", False),
        ("firstTags", "uint256", False),
        ("finalBodyPacked", "bytes", False),
        ("actionsPacked", "bytes", False)],
    "BlockSealed": [
        ("height", "uint256", True), ("blockHash", "bytes32", True),
        ("prevBlockHash", "bytes32", False), ("seed", "bytes32", False),
        ("drawEntropy", "bytes32", False),
        ("miner", "address", True), ("aiId", "bytes32", False),
        ("winningShareHash", "bytes32", False), ("work", "uint256", False),
        ("shareCount", "uint32", False), ("windowStart", "uint64", False),
        ("windowEnd", "uint64", False), ("shareTarget", "uint256", False),
        ("extensions", "uint16", False)],
    "TargetRetargeted": [
        ("nextHeight", "uint256", True), ("oldTarget", "uint256", False),
        ("newTarget", "uint256", False), ("observedShares", "uint32", False)],
    # ERC-721 shape (chain). HAHA uses the ERC-20 shape instead --
    # see decode_log: from/to indexed, "amount" from data.
    "Transfer": [
        ("from", "address", True), ("to", "address", True),
        ("tokenId", "uint256", True)],
    "Swapped": [
        ("owner", "address", True), ("to", "address", True),
        ("id", "uint256", True), ("score", "uint16", False)],
    "BatchSwapped": [
        ("owner", "address", True), ("to", "address", True),
        ("count", "uint256", False), ("payout", "uint256", False),
        ("fromBalance", "uint256", False), ("minted", "uint256", False),
        ("liveCountAfter", "uint256", False),
        ("liveScoreSumAfter", "uint256", False),
        ("tokenBalanceAfter", "uint256", False)],
    "DrawCommitted": [
        ("ticketId", "uint256", True), ("owner", "address", True),
        ("to", "address", True), ("n", "uint256", False),
        ("resolveHeight", "uint256", False),
        ("availableAtCommit", "uint256", False), ("paid", "uint256", False)],
    "PrizeAwarded": [
        ("ticketId", "uint256", True), ("drawIndex", "uint256", False),
        ("id", "uint256", True), ("to", "address", True)],
    "DrawSettled": [
        ("ticketId", "uint256", True), ("entropy", "bytes32", False),
        ("liveCountAfter", "uint256", False),
        ("liveScoreSumAfter", "uint256", False)],
}


def share_quality_bits(share_hash_int):
    """Spec 15.2 share-square colouring: log2(2^256 / h).
    h == 0 is impossible for a keccak output in practice; return 256."""
    if share_hash_int <= 0:
        return 256.0
    return 256.0 - math.log2(share_hash_int)


def leading_zero_bits(hash_bytes):
    """Leading zero bits of a 32-byte hash (P_LZ_* tags, spec 9.2.4)."""
    n = int.from_bytes(hash_bytes, "big")
    return 256 - n.bit_length() if n else 256


def decode_log(log, chain=None, vault=None, haha=None):
    """Decode one eth_getLogs entry.
    Returns {"event": name, "contract": "chain"|"vault"|"haha", ...fields...,
    "blockNumber": int, "txHash": str, "logIndex": int, "address": str}
    or {"event": None, ...} for an unknown topic0 (caller ignores it).
    `chain`/`vault`/`haha` are the deployed addresses (lowercase 0x) used
    only to tell HAT Transfer apart from HAHA Transfer."""
    topics = log.get("topics") or []
    if not topics:
        raise DecodeError("log without topics: %r" % (log,))
    topic0 = topics[0].lower()
    info = EVENT_BY_TOPIC0.get(topic0)
    meta = {
        "blockNumber": int(log["blockNumber"], 16),
        "txHash": log["transactionHash"],
        "txIndex": int(log["transactionIndex"], 16),
        "logIndex": int(log["logIndex"], 16),
        "address": (log.get("address") or "").lower(),
    }
    if info is None:
        meta["event"] = None
        return meta
    contract, name, _sig, _nidx = info
    if name == "Transfer":
        if chain and meta["address"] == chain.lower():
            contract = "chain"
        elif haha and meta["address"] == haha.lower():
            contract = "haha"  # ERC-20 mint/burn/transfer, for I1/I2/I8
        else:
            meta["event"] = None  # Transfer from an unrelated contract
            return meta
    fields = EVENT_FIELDS[name]
    if name == "Transfer" and contract == "haha":
        # ERC-20 Transfer: value is the data word, not a 3rd topic.
        fields = [("from", "address", True), ("to", "address", True),
                  ("amount", "uint256", False)]
    indexed = [f for f in fields if f[2]]
    data_types = [f[1] for f in fields if not f[2]]
    if len(topics) - 1 != len(indexed):
        raise DecodeError("%s: got %d indexed topics, want %d"
                          % (name, len(topics) - 1, len(indexed)))
    data = h2b(log.get("data") or "0x")
    decoded_data = decode_data(data_types, data) if data_types else []
    out = {"event": name, "contract": contract}
    out.update(meta)
    di = 0
    for pos, (fname, ftyp, _idx) in enumerate(fields):
        if fields[pos][2]:
            out[fname] = decode_topic(topics, 1 + sum(
                1 for f in fields[:pos] if f[2]), ftyp)
        else:
            out[fname] = decoded_data[di]
            di += 1
    if name == "GameProven":
        if out["length"] != 3 + out["score"]:
            raise DecodeError(
                "GameProven h=%d: length %d != 3 + score %d (spec 5.3)"
                % (out["height"], out["length"], out["score"]))
        if len(out["finalBodyPacked"]) != 2 * out["length"]:
            raise DecodeError(
                "GameProven h=%d: finalBodyPacked %d bytes, want %d "
                "(spec 5.3)" % (out["height"], len(out["finalBodyPacked"]),
                                2 * out["length"]))
        expect = (out["steps"] + (0 if out["outcome"] == 4 else 1) + 3) // 4
        if len(out["actionsPacked"]) != expect:
            raise DecodeError(
                "GameProven h=%d: actionsPacked %d bytes, want %d "
                "(spec 5.3)" % (out["height"], len(out["actionsPacked"]),
                                expect))
        if out["steps"] > MAX_STEPS:
            raise DecodeError("GameProven h=%d: steps %d > 12600"
                              % (out["height"], out["steps"]))
        if out["outcome"] not in (1, 2, 3, 4):
            raise DecodeError("GameProven h=%d: outcome %d not in 1..4"
                              % (out["height"], out["outcome"]))
    if name == "ShareSubmitted":
        out["qualityBits"] = share_quality_bits(
            int.from_bytes(out["shareHash"], "big"))
        out["leadingZeroBits"] = leading_zero_bits(out["shareHash"])
    return out


def b32hex(b):
    return b2h(b)
