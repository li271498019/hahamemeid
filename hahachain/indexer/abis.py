# HahaChain indexer — event ABIs and chain constants.
#
# Every signature below is copied verbatim from HAHA_CHAIN_SPEC.md v1.2
# and from D's #198 contract (private repo main aca0d89, 2026-12-06):
#   HahaChain events  -> spec 6.1, as split by #198
#   Vault events      -> spec 10.2
#   ERC-721 Transfer -> standard
# #198 split seal from prove: `finalize`/`finalizeFromRunner` are gone;
# `seal(height)` seals (PoW only, mints nothing) and `prove(height,
# publicValues, proof)` proves (empty proof = Runner, non-empty = SP1
# Groth16) and mints the HAT to the sealed winner, never to msg.sender.
# BlockSealed no longer carries tags/firstTags/score; GameProven now
# carries tags/firstTags (plus finalBodyPacked/actionsPacked). WindowExtended
# gains `extensions`. Views: tip() is the sealed height; provenCount() ==
# totalSupply() is the proven height; headerOf returns the sealed fields
# plus the (zero-until-proven) game fields; currentWindow() appends
# extended/extensions/awaitingSeal. Errors: NotSealed/AlreadyProven are
# new; WrongHeight/NoShares/WindowNotEnded/AlreadySealed belong to seal
# now, not prove. BadPrevGame never existed in the contract (confirmed
# by grep over HahaChain.sol at aca0d89) and was never in this indexer.
# topic0 values (and function selectors below) are computed at import
# from the signature strings, never hand-typed, so a typo in a signature
# fails loudly in tests instead of silently missing logs.
#
# Frozen constants: spec 4.1 (domains, GENESIS_SEED; seed chain v1.2:
# seed_k from seed_{k-1}, never from gameHash), 6.3 (WINDOW_BLOCKS),
# 6.4 (TARGET_SHARES, MAX_SHARE_SUBMISSIONS, INITIAL/MIN/MAX_TARGET),
# 8.3 (PENALTY_N), 10.1 (DRAW_PRICE, MIN_VAULT_FOR_DRAW, MAX_DRAW_BATCH,
# MAX_DRAWS_PER_HEIGHT).

from common import keccak256

CHAIN_ID = 56
BSC_BLOCK_SECONDS = 0.45  # spec 6.3 measured mean; display only, never consensus

# --- spec 4.1 domains (keccak of the ASCII domain strings) ---
DOMAIN_GAME = keccak256(b"HAHA_CHAIN_GAME_V1")
DOMAIN_BLOCK = keccak256(b"HAHA_CHAIN_BLOCK_V1")
DOMAIN_SEED = keccak256(b"HAHA_CHAIN_SEED_V1")
DOMAIN_SHARE = keccak256(b"HAHA_CHAIN_SHARE_V1")
DOMAIN_DRAW = keccak256(b"HAHA_CHAIN_DRAW_V1")
DOMAIN_DRAW_PICK = keccak256(b"HAHA_CHAIN_DRAW_PICK_V1")

GENESIS_SEED = bytes.fromhex(
    "98bd5f74b3de60112d763c48396460a0d4315f4042e28f16b999d79a34f40295")
# == keccak256(bytes("haha.meme")); asserted in tests/test_decoders.py.

# --- spec 6.3 / 6.4 ---
WINDOW_BLOCKS = 1333
TARGET_SHARES = 64
MAX_SHARE_SUBMISSIONS = 256
INITIAL_TARGET = 1 << 232
MIN_TARGET = 1 << 32
MAX_TARGET = 1 << 255  # == 2^255 exactly, per HahaConstants.MAX_TARGET on
# main (verified 2026-12-05 re-check, incl. #178/#179). The deployed
# HahaChain MAX_TARGET is a constructor immutable, so confirm the deployed
# value reads 2^255 at M2 deploy; share check is h < target.
PENALTY_N = 32

# --- spec 10.1 ---
DRAW_PRICE = 44 * 10**18
MIN_VAULT_FOR_DRAW = 10
MAX_DRAW_BATCH = 20
MAX_DRAWS_PER_HEIGHT = 100

# Event signatures. Format: (contract, name, signature, indexed_count).
# Indexed params occupy topics[1..n] in order; the rest are in `data`.
EVENTS = [
    ("chain", "WindowOpened",
     "WindowOpened(uint256,bytes32,bytes32,uint256,uint64,uint64)", 1),
    ("chain", "ShareSubmitted",
     "ShareSubmitted(uint256,address,bytes32,uint256,bytes32,uint256,uint32)", 3),
    ("chain", "WindowExtended",
     "WindowExtended(uint256,uint64,uint256,uint16)", 1),
    ("chain", "GameProven",
     "GameProven(uint256,bytes32,uint8,address,bytes32,bytes32,bytes32,"
     "uint16,uint16,uint32,uint8,uint8,uint16,uint256,uint256,bytes,bytes)", 3),
    ("chain", "BlockSealed",
     "BlockSealed(uint256,bytes32,bytes32,bytes32,bytes32,address,bytes32,"
     "bytes32,uint256,uint32,uint64,uint64,uint256,uint16)", 3),
    ("chain", "TargetRetargeted",
     "TargetRetargeted(uint256,uint256,uint256,uint32)", 1),
    ("chain", "Transfer",
     "Transfer(address,address,uint256)", 3),
    ("vault", "Swapped",
     "Swapped(address,address,uint256,uint16)", 3),
    ("vault", "BatchSwapped",
     "BatchSwapped(address,address,uint256,uint256,uint256,uint256,"
     "uint256,uint256,uint256)", 2),
    ("vault", "DrawCommitted",
     "DrawCommitted(uint256,address,address,uint256,uint256,uint256,uint256)", 3),
    ("vault", "PrizeAwarded",
     "PrizeAwarded(uint256,uint256,uint256,address)", 3),
    ("vault", "DrawSettled",
     "DrawSettled(uint256,bytes32,uint256,uint256)", 1),
]

# Runner events (spec 6.2) are NOT indexed: D has now published the exact
# signatures in HahaChainRunner.sol on main (verified 2026-12-05 re-check):
#   RunStarted(uint256 height)
#   RunStepped(uint256 height, uint256 step, uint256 action, int256[4] logits)
#   RunDone(uint256 height, bytes32 gameHash)
# They stay unindexed by design — RunStepped fires once per step (up to
# 12,600 logs per game) and spec 6.2 does not require indexing them. If the
# page ever needs runner progress, add them here with these exact signatures
# and give the syncer/store a runner table first; see README OQ-2.

TOPIC0 = {}
EVENT_BY_TOPIC0 = {}
for _contract, _name, _sig, _nidx in EVENTS:
    _t0 = keccak256(_sig.encode())
    TOPIC0[_name] = _t0
    EVENT_BY_TOPIC0[_t0] = (_contract, _name, _sig, _nidx)


def _selector(sig):
    return keccak256(sig.encode(), raw=True)[:4]


# --- #198 write functions (HahaChain.sol, aca0d89) ---
# seal(height): PoW only, mints nothing, opens window height+1.
# prove(height, publicValues, proof): empty proof = Runner path,
# non-empty proof = SP1 Groth16; mints the HAT to the sealed winner.
# finalize / finalizeFromRunner are deleted in #198 and must not appear here.
WRITE_FUNCTIONS = {
    "seal": "seal(uint256)",
    "prove": "prove(uint256,bytes,bytes)",
}
SELECTOR = {name: _selector(sig)
            for name, sig in WRITE_FUNCTIONS.items()}

# --- #198 views (HahaChain.sol, aca0d89) ---
# tip() = highest sealed height (0 before the first seal), NOT the
# proven height. provenCount() == totalSupply(): HAT exists only once
# proven, so the two are equal by construction. isProven(h) is the
# per-height bit. seedOf(h) is readable for h <= tip+1 and follows the
# v1.2 seed chain (abis.next_seed), never gameHash.
VIEWS = {
    "tip": "tip()",
    "provenCount": "provenCount()",
    "totalSupply": "totalSupply()",
    "isProven": "isProven(uint256)",
    "seedOf": "seedOf(uint256)",
    "sealedHeaderOf": "sealedHeaderOf(uint256)",
    "headerOf": "headerOf(uint256)",
    "currentWindow": "currentWindow()",
    "blockHashOf": "blockHashOf(uint256)",
    "gameHashOf": "gameHashOf(uint256)",
    "bodyOf": "bodyOf(uint256)",
    "tokenURI": "tokenURI(uint256)",
}

# headerOf field order (HahaTypes.Header, aca0d89): the 15 sealed
# fields first, then the 15 prove fields, then proven. Unproven
# heights return the sealed fields with zero prove fields and
# proven == false; ownerOf/tokenURI/bodyOf revert for unproven ids.
HEADER_FIELDS = [
    "blockHash", "prevBlockHash", "seed", "winningShareHash", "miner",
    "windowStart", "shareCount", "aiId", "windowEnd", "sealedAt",
    "shareTarget", "extensions", "totalWinsAtSeal", "handleBits",
    "drawEntropy", "gameHash", "stateRoot", "actionsHash", "score",
    "length", "steps", "outcome", "fatal", "finalFood", "mode",
    "provenAt", "prover", "tags", "firstTags", "bodyPointer", "proven",
]
SEALED_HEADER_FIELDS = HEADER_FIELDS[:15]

# currentWindow() field order (HahaChain.sol, aca0d89): the original 11
# fields, then the 3 appended by #198. `end`/`shareTarget` here are the
# EFFECTIVE values (HahaChain._effectiveWindow()); `awaitingSeal` is
# shareCount > 0 and block.number >= the stored (effective) end.
CURRENT_WINDOW_FIELDS = [
    "height", "prevBlockHash", "seed", "start", "end", "shareTarget",
    "shareCount", "bestMiner", "bestAiId", "bestHash", "bestEff",
    "extended", "extensions", "awaitingSeal",
]

# --- #198 errors (HahaChain.sol, aca0d89) ---
# NotSealed / AlreadyProven are new in #198. WrongHeight / NoShares /
# WindowNotEnded / AlreadySealed belong to seal, not prove. BadPrevGame
# does not exist in the contract (and never did in this indexer).
ERRORS = {
    "NotSealed": "NotSealed(uint256)",
    "AlreadyProven": "AlreadyProven(uint256)",
    "AlreadySealed": "AlreadySealed(uint256)",
    "WrongHeight": "WrongHeight()",
    "NoShares": "NoShares()",
    "WindowNotEnded": "WindowNotEnded()",
    "WindowClosed": "WindowClosed()",
    "NotAiHolder": "NotAiHolder(address)",
    "AboveTarget": "AboveTarget()",
}
ERROR_SELECTOR = {name: _selector(sig) for name, sig in ERRORS.items()}


def share_hash(chain_address, height, prev_block_hash, miner, nonce):
    """Spec 8.1: keccak256(abi.encode(DOMAIN_SHARE, chainid, chain,
    height, prevBlockHash, miner, nonce)). All values abi.encode words
    (address left-padded to 32 bytes)."""
    payload = (bytes.fromhex(DOMAIN_SHARE[2:])
               + CHAIN_ID.to_bytes(32, "big")
               + bytes.fromhex(chain_address[2:].rjust(64, "0"))
               + height.to_bytes(32, "big")
               + bytes(prev_block_hash)
               + bytes.fromhex(miner[2:].rjust(64, "0"))
               + nonce.to_bytes(32, "big"))
    return keccak256(payload, raw=True)


def next_seed(prev_seed, height):
    """Spec 4.1 (v1.2): seed_k = keccak256(abi.encode(DOMAIN_SEED,
    seed_{k-1}, k)). The seed chain depends only on the genesis seed
    and the height -- never on the previous game's gameHash (v1.1),
    the winning share, the nonce, the proof, or any BSC state.
    seed_1 == GENESIS_SEED, so seed_2 == next_seed(GENESIS_SEED, 2).
    abi.encode of (bytes32, bytes32, uint256) = 3 x 32-byte words.
    Verified against hahachain/prover/fixtures/game-vectors/
    seed-chain-1-100.json (100 seeds; see tests/test_derived.py)."""
    payload = (bytes.fromhex(DOMAIN_SEED[2:]) + bytes(prev_seed)
               + height.to_bytes(32, "big"))
    return keccak256(payload, raw=True)


def draw_entropy(height, prev_block_hash, winning_share_hash):
    """Spec 4.4/10.4: keccak256(abi.encode(DOMAIN_DRAW, k,
    prevBlockHash_k, winningShareHash_k))."""
    payload = (bytes.fromhex(DOMAIN_DRAW[2:]) + height.to_bytes(32, "big")
               + bytes(prev_block_hash) + bytes(winning_share_hash))
    return keccak256(payload, raw=True)


def effective_window(end_block, share_target, safe_block, share_count=0):
    """Read-time lazy window extension (spec 6.3), matching
    HahaChain._effectiveWindow() in PR #183
    (hahachain/d-m2-empty-window-fix) literally:
        if safe_block < end_block or share_count > 0:
            extension 0, end/target as opened
        extension = (safe_block - end_block) // WINDOW_BLOCKS + 1
        effective_end = end_block + extension * WINDOW_BLOCKS
        effective_target = min(share_target * 4**extension, MAX_TARGET)
    The +1 and the share_count guard are the #183 off-by-one fix: an
    empty window is already extended by one span the moment its
    as-opened end is reached (safe_block == end_block gives extension
    1, not 0), so the window reopens for shares and the countdown
    stays positive -- remaining is in (0, WINDOW_BLOCKS] for an empty
    expired window. A window that already has shares never extends:
    it awaits seal, and remaining <= 0 there is legitimate, not
    an error.
    Integer division floors (Solidity `/` on uints floors too). The
    contract multiplies target by 4 once per extension in a loop and
    clamps BEFORE each multiply (OQ-9, fixed in #184, merged with #198):
    `if (target > MAX_TARGET / 4) target = MAX_TARGET` before
    `target *= 4`, so it saturates instead of reverting; min(
    share_target * 4**extension, MAX_TARGET) is the same result for
    every input.
    This function knows nothing about WindowExtended events: a window
    whose stored values were updated by such an event (#184) is served
    from the event's effective_end/effective_target by the API layer
    (api._window_effective), not here.
    Returns (extension, effective_end, effective_target)."""
    if safe_block < end_block or share_count > 0:
        return (0, end_block, share_target)
    extension = (safe_block - end_block) // WINDOW_BLOCKS + 1
    return (extension,
            end_block + extension * WINDOW_BLOCKS,
            min(share_target * (4 ** extension), MAX_TARGET))


def awaiting_seal(share_count, safe_block, effective_end):
    """#198 currentWindow().awaitingSeal: the window has shares and the
    chain has reached the window's (effective) end, so the window is
    closed and waits for `seal` — it no longer accepts shares and it
    never extends. `effective_end` is the end the page must judge by:
    the WindowExtended event's end when one was recorded, else the
    as-opened end (a window with shares never extends, so the two agree
    unless an extension event was recorded — and the contract's stored
    w.end IS the extended end after such an event, see submitShare).
    An empty window is never awaiting seal, however far past end it is:
    it keeps extending instead."""
    return share_count > 0 and safe_block >= effective_end


def retarget(old_target, observed_shares):
    """Spec 6.4: T' = clamp(T * 64 / shareCount, T/4, T*4), then clamp to
    [MIN_TARGET, MAX_TARGET]. Integer math only (Solidity mulDiv)."""
    if observed_shares < 1:
        raise ValueError("retarget is for non-empty windows only; "
                         "empty windows use the x4 extension rule (6.3)")
    t = old_target * TARGET_SHARES // observed_shares
    t = max(old_target // 4, min(old_target * 4, t))
    return max(MIN_TARGET, min(MAX_TARGET, t))
