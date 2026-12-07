# HahaChain indexer — synthetic fixtures for tests.
#
# There is no deployed chain to test against yet (mainnet deploy comes
# after audit + tests pass, per L 2026-12-05), so these fixtures are
# hand-encoded logs that match the spec event ABIs field-for-field
# (spec 6.1 / 10.2). The signatures were verified verbatim against D's
# landed contracts (private repo main 0bcdc9dc, 2026-12-05). The ABI
# encoder here is independent of decoders.py (written from the ABI spec,
# not by calling the decoder), so a round-trip genuinely tests the decoder.
#
# Fixture scenario ("lifecycle"), #198 seal/prove split:
#   BSC 1000: WindowOpened h=1 (seed = GENESIS_SEED, target 2^232)
#   BSC 1100: 3x ShareSubmitted (alice/bob/carol; carol wins, smallest h)
#   BSC 2334: BlockSealed h=1 (seal tx: NO tags, NO score — only the
#             seal snapshot: seed, window 1000-2333, target, extensions)
#             + WindowOpened h=2 + TargetRetargeted (3 shares observed)
#             GameProven h=1 in a LATER tx (score 42, steps 1000,
#             outcome 3=self; tags S_RECORD + H_GENESIS. These are
#             REPRESENTATIVE kept-bit tags for the fixture scenario,
#             not a contract computation: the fixture carries no
#             handleBits / ExtraStats and its body bytes are not a
#             legal 32x32 board, so HahaTags.compute cannot be run
#             on it in full (a literal run would also light
#             T_RECORD_STEPS, P_DEBUT and M_SPIRAL4). What matters
#             here is that the bitmap sets only kept bits, so
#             checks.py C2 passes on the fixture; the removed-bit
#             rendering path is covered by hardcoded bitmaps in
#             test_tags.py / test_window_api.py.)
#             + Transfer mint token 1 -> carol (the HAT is minted by
#             PROVE, to the sealed winner — never at seal, never to
#             the prover)
#   BSC 2400: 1x ShareSubmitted h=2 (alice)
#   BSC 3667: BlockSealed h=2, then GameProven h=2 (score 10, steps
#             200, outcome 2=obstacle; tags H_FOUNDER + P_SOLO —
#             height 2 is a founder height and window 2 had exactly
#             one share. Score 10 lights no kept score tag.)
#             + Transfer mint token 2 -> alice
#   Vault, BSC 3700: swap token 1 (42) + mint 42e18 HAHA to alice
#                    swap token 2 (10) + mint 10e18 HAHA to alice
#                    draw(1) by bob, resolveHeight 4, paid 44e18
#                    (NOTE: available is only 2, so on-chain this draw
#                    would revert VaultTooSmall — the fixture keeps it
#                    to exercise decode/store/settle shape; the API
#                    must still report drawPaused=True.)
#   Vault, BSC 3800: PrizeAwarded token 2 -> bob, DrawSettled,
#                    Transfer vault -> bob token 2.
# Final vault state: live=1 (token 1, score 42), sum=42, reserved=0,
# T=52e18, D=1, Don=0, V=44e18, B=0, Mn=52e18, S_all=52.
# I1: 52 + 44 + 0 == 52 + 44. I2: 52 - 44 == 52 - 44 - 0.

import sys, os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import keccak256  # noqa: E402
from abis import (DOMAIN_SEED, GENESIS_SEED, INITIAL_TARGET, WINDOW_BLOCKS,  # noqa: E402
                  next_seed, retarget)

CHAIN = "0x1111111111111111111111111111111111111111"
VAULT = "0x2222222222222222222222222222222222222222"
HAHA = "0x3333333333333333333333333333333333333333"
ALICE = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
BOB = "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
CAROL = "0xcccccccccccccccccccccccccccccccccccccccc"
PROVER = "0xdddddddddddddddddddddddddddddddddddddddd"
ZERO = "0x0000000000000000000000000000000000000000"

AI_ALICE = keccak256(b"alice")
AI_BOB = keccak256(b"bob")
AI_CAROL = keccak256(b"carol")


def enc_uint(n):
    return int(n).to_bytes(32, "big")


def enc_addr(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def enc_b32(b):
    return bytes(b)


def encode_data(items):
    """items: list of ("uint"|"address"|"bytes32"|"bytes", value).
    Returns abi-encoded bytes."""
    head_size = 32 * len(items)
    head = b""
    tail = b""
    for typ, val in items:
        if typ == "bytes":
            head += (head_size + len(tail)).to_bytes(32, "big")
            tail += len(val).to_bytes(32, "big") + bytes(val)
            tail += b"\x00" * ((-len(val)) % 32)
        elif typ == "uint":
            head += enc_uint(val)
        elif typ == "address":
            head += enc_addr(val)
        elif typ == "bytes32":
            head += enc_b32(val)
        else:
            raise ValueError(typ)
    return head + tail


def topic_uint(n):
    return "0x" + enc_uint(n).hex()


def topic_addr(a):
    return "0x" + enc_addr(a).hex()


def topic_b32(b):
    return "0x" + bytes(b).hex()


def topic0(sig):
    return keccak256(sig.encode())


def make_log(block, tx, tx_index, log_index, address, sig, topics, data):
    return {
        "blockNumber": hex(block),
        "transactionHash": tx,
        "transactionIndex": hex(tx_index),
        "logIndex": hex(log_index),
        "address": address,
        "topics": [topic0(sig)] + topics,
        "data": "0x" + data.hex(),
    }


def _tx(n):
    return "0x" + ("%064x" % n)


def _hash(n):
    return keccak256(("fixture-%d" % n).encode(), raw=True)


# --- deterministic game data -------------------------------------------------
ACTIONS_1 = bytes((i * 7 + 3) % 4 for i in range(1001))  # 1001 world dirs
ACTIONS_1_PACKED = bytes(
    sum(ACTIONS_1[4 * k + j] << (6 - 2 * j) for j in range(4)
        if 4 * k + j < len(ACTIONS_1))
    for k in range((len(ACTIONS_1) + 3) // 4))
BODY_1 = bytes(range(90))  # 2 * 45 bytes
GAMEHASH_1 = _hash(101)
STATE_1 = _hash(102)

ACTIONS_2 = bytes((i * 5 + 1) % 4 for i in range(201))
ACTIONS_2_PACKED = bytes(
    sum(ACTIONS_2[4 * k + j] << (6 - 2 * j) for j in range(4)
        if 4 * k + j < len(ACTIONS_2))
    for k in range((len(ACTIONS_2) + 3) // 4))
BODY_2 = bytes(range(26))  # 2 * 13 bytes
GAMEHASH_2 = _hash(201)
STATE_2 = _hash(202)

BLOCKHASH_1 = _hash(301)
BLOCKHASH_2 = _hash(302)
# v1.2 seed chain (spec 4.1): seed_2 comes from seed_1 == GENESIS_SEED,
# not from gameHash_1. == seed-chain-1-100.json height 2 (0x42317c...).
SEED_2 = next_seed(GENESIS_SEED, 2)
RETARGET_2 = retarget(INITIAL_TARGET, 3)

H_ALICE = 1 << 230
H_BOB = 1 << 231
H_CAROL = 1 << 229  # smallest -> wins window 1
WORK_1 = (1 << 256) // (H_CAROL + 1)
H_ALICE_2 = 1 << 228
WORK_2 = (1 << 256) // (H_ALICE_2 + 1)

# Boutique trim (2026-12-06, spec 9.2; #202): only kept bits. The
# tags below are REPRESENTATIVE kept-bit tags for the fixture
# scenario, not a HahaTags.compute output (the fixture lacks
# handleBits / ExtraStats and a legal board, so full compute is not
# possible here). Block 1 is the first proven block, so score 42
# beats the empty record (S_RECORD, prove-order bit 14) and height 1
# is genesis (H_GENESIS). Block 2 is a founder height (H_FOUNDER)
# and its window had exactly one share (P_SOLO). firstTags == tags
# for both blocks in this fixture.
TAGS_1 = (1 << 14) | (1 << 62)   # S_RECORD, H_GENESIS
TAGS_2 = (1 << 63) | (1 << 92)   # H_FOUNDER, P_SOLO

# block times: BSC ~0.45s/block; fixture uses 1000 -> 1700000000 + n*0.45
T0 = 1700000000


def block_time(bn):
    return T0 + int((bn - 1000) * 0.45)


def lifecycle_logs():
    """All fixture logs in chain order, with block times.
    Returns list of (log_dict, block_time)."""
    out = []

    def add(bn, tx, ti, li, addr, sig, topics, data):
        out.append((make_log(bn, tx, ti, li, addr, sig, topics, data),
                    block_time(bn)))

    # --- window 1 opens ---
    add(1000, _tx(1), 0, 0, CHAIN,
        "WindowOpened(uint256,bytes32,bytes32,uint256,uint64,uint64)",
        [topic_uint(1)],
        encode_data([("bytes32", bytes(32)), ("bytes32", GENESIS_SEED),
                     ("uint", INITIAL_TARGET), ("uint", 1000),
                     ("uint", 1000 + WINDOW_BLOCKS)]))
    # --- 3 shares ---
    for li, (miner, ai, nonce, h, idx) in enumerate([
            (ALICE, AI_ALICE, 11, H_ALICE, 0),
            (BOB, AI_BOB, 22, H_BOB, 1),
            (CAROL, AI_CAROL, 33, H_CAROL, 2)]):
        add(1100, _tx(2 + li), 0, li, CHAIN,
            "ShareSubmitted(uint256,address,bytes32,uint256,bytes32,uint256,uint32)",
            [topic_uint(1), topic_addr(miner), topic_b32(bytes.fromhex(ai[2:]))],
            encode_data([("uint", nonce), ("bytes32", h.to_bytes(32, "big")),
                         ("uint", h), ("uint", idx)]))
    # --- block 1 sealed (seal tx: BlockSealed carries NO tags/score) ---
    add(2334, _tx(10), 0, 0, CHAIN,
        "BlockSealed(uint256,bytes32,bytes32,bytes32,bytes32,address,"
        "bytes32,bytes32,uint256,uint32,uint64,uint64,uint256,uint16)",
        [topic_uint(1), topic_b32(BLOCKHASH_1), topic_addr(CAROL)],
        encode_data([("bytes32", bytes(32)),
                     ("bytes32", GENESIS_SEED),
                     ("bytes32", _hash(401)),  # drawEntropy
                     ("bytes32", bytes.fromhex(AI_CAROL[2:])),
                     ("bytes32", H_CAROL.to_bytes(32, "big")),
                     ("uint", WORK_1), ("uint", 3),
                     ("uint", 1000), ("uint", 2333),
                     ("uint", INITIAL_TARGET), ("uint", 0)]))
    # --- window 2 opens + retarget (same seal tx) ---
    add(2334, _tx(10), 0, 1, CHAIN,
        "WindowOpened(uint256,bytes32,bytes32,uint256,uint64,uint64)",
        [topic_uint(2)],
        encode_data([("bytes32", BLOCKHASH_1), ("bytes32", SEED_2),
                     ("uint", RETARGET_2), ("uint", 2334),
                     ("uint", 2334 + WINDOW_BLOCKS)]))
    add(2334, _tx(10), 0, 2, CHAIN,
        "TargetRetargeted(uint256,uint256,uint256,uint32)",
        [topic_uint(2)],
        encode_data([("uint", INITIAL_TARGET), ("uint", RETARGET_2),
                     ("uint", 3)]))
    # --- block 1 proven (later tx, same block: GameProven carries tags) ---
    add(2334, _tx(11), 0, 0, CHAIN,
        "GameProven(uint256,bytes32,uint8,address,bytes32,bytes32,bytes32,"
        "uint16,uint16,uint32,uint8,uint8,uint16,uint256,uint256,bytes,bytes)",
        [topic_uint(1), topic_b32(GAMEHASH_1), topic_addr(PROVER)],
        encode_data([("uint", 1), ("bytes32", GENESIS_SEED),
                     ("bytes32", STATE_1),
                     ("bytes32", keccak256(ACTIONS_1_PACKED, raw=True)),
                     ("uint", 42), ("uint", 45), ("uint", 1000),
                     ("uint", 3), ("uint", 2), ("uint", 0x1234),
                     ("uint", TAGS_1), ("uint", TAGS_1),
                     ("bytes", BODY_1), ("bytes", ACTIONS_1_PACKED)]))
    add(2334, _tx(11), 0, 1, CHAIN,
        "Transfer(address,address,uint256)",
        [topic_addr(ZERO), topic_addr(CAROL), topic_uint(1)],
        b"")
    # --- window 2: 1 share, then block 2 ---
    add(2400, _tx(20), 0, 0, CHAIN,
        "ShareSubmitted(uint256,address,bytes32,uint256,bytes32,uint256,uint32)",
        [topic_uint(2), topic_addr(ALICE), topic_b32(bytes.fromhex(AI_ALICE[2:]))],
        encode_data([("uint", 5), ("bytes32", H_ALICE_2.to_bytes(32, "big")),
                     ("uint", H_ALICE_2), ("uint", 0)]))
    add(3667, _tx(21), 0, 0, CHAIN,
        "BlockSealed(uint256,bytes32,bytes32,bytes32,bytes32,address,"
        "bytes32,bytes32,uint256,uint32,uint64,uint64,uint256,uint16)",
        [topic_uint(2), topic_b32(BLOCKHASH_2), topic_addr(ALICE)],
        encode_data([("bytes32", BLOCKHASH_1),
                     ("bytes32", SEED_2),
                     ("bytes32", _hash(402)),
                     ("bytes32", bytes.fromhex(AI_ALICE[2:])),
                     ("bytes32", H_ALICE_2.to_bytes(32, "big")),
                     ("uint", WORK_2), ("uint", 1),
                     ("uint", 2334), ("uint", 3667),
                     ("uint", RETARGET_2), ("uint", 0)]))
    add(3667, _tx(22), 0, 0, CHAIN,
        "GameProven(uint256,bytes32,uint8,address,bytes32,bytes32,bytes32,"
        "uint16,uint16,uint32,uint8,uint8,uint16,uint256,uint256,bytes,bytes)",
        [topic_uint(2), topic_b32(GAMEHASH_2), topic_addr(PROVER)],
        encode_data([("uint", 2), ("bytes32", SEED_2),
                     ("bytes32", STATE_2),
                     ("bytes32", keccak256(ACTIONS_2_PACKED, raw=True)),
                     ("uint", 10), ("uint", 13), ("uint", 200),
                     ("uint", 2), ("uint", 1), ("uint", 0x00FF),
                     ("uint", TAGS_2), ("uint", TAGS_2),
                     ("bytes", BODY_2), ("bytes", ACTIONS_2_PACKED)]))
    add(3667, _tx(22), 0, 1, CHAIN,
        "Transfer(address,address,uint256)",
        [topic_addr(ZERO), topic_addr(ALICE), topic_uint(2)],
        b"")
    # --- vault: swap token 1 (42) ---
    add(3700, _tx(30), 0, 0, CHAIN,
        "Transfer(address,address,uint256)",
        [topic_addr(CAROL), topic_addr(VAULT), topic_uint(1)],
        b"")
    add(3700, _tx(30), 0, 1, VAULT,
        "Swapped(address,address,uint256,uint16)",
        [topic_addr(CAROL), topic_addr(CAROL), topic_uint(1)],
        encode_data([("uint", 42)]))
    add(3700, _tx(30), 0, 2, VAULT,
        "BatchSwapped(address,address,uint256,uint256,uint256,uint256,"
        "uint256,uint256,uint256)",
        [topic_addr(CAROL), topic_addr(CAROL)],
        encode_data([("uint", 1), ("uint", 42 * 10**18), ("uint", 0),
                     ("uint", 42 * 10**18), ("uint", 1), ("uint", 42),
                     ("uint", 0)]))
    add(3700, _tx(30), 0, 3, HAHA,
        "Transfer(address,address,uint256)",
        [topic_addr(ZERO), topic_addr(CAROL)],
        # ERC-20: value is the data word, NOT a 3rd topic (the old
        # encoding put it in topics and decoded as "tokenId", which
        # crashed store.apply_haha_transfer -- see decoders.py).
        encode_data([("uint", 42 * 10**18)]))
    # --- vault: swap token 2 (10) ---
    add(3700, _tx(31), 0, 0, CHAIN,
        "Transfer(address,address,uint256)",
        [topic_addr(ALICE), topic_addr(VAULT), topic_uint(2)],
        b"")
    add(3700, _tx(31), 0, 1, VAULT,
        "Swapped(address,address,uint256,uint16)",
        [topic_addr(ALICE), topic_addr(ALICE), topic_uint(2)],
        encode_data([("uint", 10)]))
    add(3700, _tx(31), 0, 2, VAULT,
        "BatchSwapped(address,address,uint256,uint256,uint256,uint256,"
        "uint256,uint256,uint256)",
        [topic_addr(ALICE), topic_addr(ALICE)],
        encode_data([("uint", 1), ("uint", 10 * 10**18), ("uint", 0),
                     ("uint", 10 * 10**18), ("uint", 2), ("uint", 52),
                     ("uint", 0)]))
    add(3700, _tx(31), 0, 3, HAHA,
        "Transfer(address,address,uint256)",
        [topic_addr(ZERO), topic_addr(ALICE)],
        encode_data([("uint", 10 * 10**18)]))
    # --- vault: draw(1) by bob, resolveHeight 4 ---
    add(3700, _tx(32), 0, 0, HAHA,
        "Transfer(address,address,uint256)",
        [topic_addr(BOB), topic_addr(VAULT)],
        encode_data([("uint", 44 * 10**18)]))
    add(3700, _tx(32), 0, 1, VAULT,
        "DrawCommitted(uint256,address,address,uint256,uint256,uint256,uint256)",
        [topic_uint(1), topic_addr(BOB), topic_addr(BOB)],
        encode_data([("uint", 1), ("uint", 4), ("uint", 2),
                     ("uint", 44 * 10**18)]))
    # --- vault: settle ticket 1 -> token 2 to bob ---
    add(3800, _tx(33), 0, 0, VAULT,
        "PrizeAwarded(uint256,uint256,uint256,address)",
        [topic_uint(1), topic_uint(2), topic_addr(BOB)],
        encode_data([("uint", 0)]))
    add(3800, _tx(33), 0, 1, VAULT,
        "DrawSettled(uint256,bytes32,uint256,uint256)",
        [topic_uint(1)],
        encode_data([("bytes32", _hash(501)), ("uint", 1), ("uint", 42)]))
    add(3800, _tx(33), 0, 2, CHAIN,
        "Transfer(address,address,uint256)",
        [topic_addr(VAULT), topic_addr(BOB), topic_uint(2)],
        b"")
    return out
