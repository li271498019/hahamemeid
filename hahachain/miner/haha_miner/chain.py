"""HahaChain contract access (spec v1.2, SS6.1/6.3/8.1, SS4.1).

Contract interface coded from HAHA_CHAIN_SPEC.md v1.2 and verified
2026-12-06 against the split contract in main (A's #198, aca0d89):
``seal(uint256)`` / ``prove(uint256,bytes,bytes)`` /
``currentWindow()`` with 14 fields / ``sealedHeaderOf`` per
``HahaTypes.SealedHeader`` / ``BlockSealed`` without score/tags.
That contract is merged but NOT DEPLOYED yet: there is no HahaChain
address on mainnet, so ``seal`` / ``prove`` (and every other write)
cannot run against mainnet today -- do not point this client at
mainnet until a deployment lands. ``submitShare`` / ``shareHash``
have the same signature and hash formula in v1.1 and v1.2, so local
share search is valid either way. See README "status" section.
"""

from . import abi
from .keccak import keccak256, Keccak256
from .rlp import sign_legacy_tx

CHAIN_ID = 56

# Spec SS4.1 domains (keccak of the ASCII domain strings).
DOMAIN_SEED = keccak256(b"HAHA_CHAIN_SEED_V1")
DOMAIN_SHARE = keccak256(b"HAHA_CHAIN_SHARE_V1")

GENESIS_SEED = bytes.fromhex(
    "98bd5f74b3de60112d763c48396460a0d4315f4042e28f16b999d79a34f40295")
# == keccak256(b"haha.meme"), spec SS4.1.

# Spec SS6.3 / SS6.4.
WINDOW_BLOCKS = 1333
TARGET_SHARES = 64
MAX_SHARE_SUBMISSIONS = 256
INITIAL_TARGET = 1 << 232
MIN_TARGET = 1 << 32
MAX_TARGET = 1 << 255
PENALTY_N = 32

# Gas fallbacks (used only if eth_estimateGas fails). Real values are
# unknown until the #198 split contract is deployed; estimateGas is
# tried first.
FALLBACK_GAS = {"submitShare": 250_000, "seal": 500_000, "prove": 1_000_000}

# v1.2 BlockSealed event signature (spec SS6.1) for winner detection.
BLOCK_SEALED_TOPIC0 = keccak256(
    b"BlockSealed(uint256,bytes32,bytes32,bytes32,bytes32,address,bytes32,"
    b"bytes32,uint256,uint32,uint64,uint64,uint256,uint16)")


def seed_chain(upto):
    """Seeds 1..upto per spec SS4.1 (v1.2 seed chain, no gameHash)."""
    seeds = []
    prev = GENESIS_SEED
    for k in range(1, upto + 1):
        if k == 1:
            seeds.append(prev)
        else:
            payload = (DOMAIN_SEED + prev + k.to_bytes(32, "big"))
            prev = keccak256(payload)
            seeds.append(prev)
    return seeds


def seed_of(height):
    if height < 1:
        raise ValueError("height must be >= 1")
    return seed_chain(height)[-1]


def share_hash(chain_address, height, prev_block_hash, miner, nonce):
    """Spec SS8.1: keccak256(abi.encode(DOMAIN_SHARE, chainid, chain,
    height, prevBlockHash, miner, nonce))."""
    payload = (
        DOMAIN_SHARE
        + CHAIN_ID.to_bytes(32, "big")
        + abi.address_word(chain_address)
        + int(height).to_bytes(32, "big")
        + abi.bytes32_word(prev_block_hash)
        + abi.address_word(miner)
        + int(nonce).to_bytes(32, "big")
    )
    return keccak256(payload)


def share_search_base(chain_address, height, prev_block_hash, miner):
    """Keccak state after the fixed 136-byte prefix of a share preimage.

    The preimage is 7 x 32-byte words = 224 bytes = two Keccak blocks.
    The first block (words 0..3 + first 8 bytes of prevBlockHash) never
    changes within a window, so the search clones this state per nonce.
    """
    prefix = (
        DOMAIN_SHARE
        + CHAIN_ID.to_bytes(32, "big")
        + abi.address_word(chain_address)
        + int(height).to_bytes(32, "big")
    )
    h = Keccak256()
    h.update(prefix)
    h.update(abi.bytes32_word(prev_block_hash)[:8])
    return h  # 136 bytes absorbed == exactly one block


def share_hash_with_base(base, prev_block_hash, miner, nonce):
    """Share hash for one nonce, reusing a base state from
    :func:`share_search_base`."""
    h = base.copy()
    h.update(abi.bytes32_word(prev_block_hash)[8:])
    h.update(abi.address_word(miner))
    h.update(int(nonce).to_bytes(32, "big"))
    return h.digest()


def effective_window(stored_end, stored_target, share_count, block_number):
    """Spec SS6.3 lazy empty-window extension, read-time formula.

    Returns (effective_end, effective_target, extensions).
    Only an empty window past its end extends; a window with shares
    never extends, and ``ext`` is already 1 when bn == end.
    """
    if share_count > 0 or block_number < stored_end:
        return stored_end, stored_target, 0
    ext = (block_number - stored_end) // WINDOW_BLOCKS + 1
    eff_end = stored_end + ext * WINDOW_BLOCKS
    target = stored_target
    for _ in range(ext):
        # Multiply-after-compare: never overflow past MAX_TARGET.
        target = MAX_TARGET if target > MAX_TARGET // 4 else target * 4
    return eff_end, target, ext


class Window:
    """Decoded ``currentWindow()`` (spec v1.2 / #198: 14 fields, in
    contract order: height, prevBlockHash, seed, start, end,
    shareTarget, shareCount, bestMiner, bestAiId, bestHash, bestEff,
    extended, extensions, awaitingSeal).

    The 11-field reply is still accepted, but only as a fallback for
    local/test deployments of the old shape: every real deployment
    returns 14 fields, and ``awaitingSeal`` is recomputed from
    ``shareCount``/``end`` when the tail is absent. The tolerance is
    kept because it costs nothing and the existing tests pin it; it
    must not be read as "v1.1 is still live" -- main is v1.2 now.
    """

    def __init__(self, words):
        if len(words) not in (11, 14):
            raise ValueError("currentWindow: %d words, expected 11 or 14"
                             % len(words))
        self.height = abi.word_uint(words[0])
        self.prev_block_hash = abi.word_bytes32(words[1])
        self.seed = abi.word_bytes32(words[2])
        self.start = abi.word_uint(words[3])
        self.end = abi.word_uint(words[4])
        self.share_target = abi.word_uint(words[5])
        self.share_count = abi.word_uint(words[6])
        self.best_miner = abi.word_address(words[7])
        self.best_ai_id = abi.word_bytes32(words[8])
        self.best_hash = abi.word_bytes32(words[9])
        self.best_eff = abi.word_uint(words[10])
        # v1.2-only tail; absent on a pre-split (11-field) reply.
        self.v12 = len(words) == 14
        self.extended = abi.word_bool(words[11]) if self.v12 else False
        self.extensions = abi.word_uint(words[12]) if self.v12 else 0
        self.awaiting_seal = (abi.word_bool(words[13])
                              if self.v12 else False)

    def awaiting_seal_at(self, block_number):
        """True when the window is closed with shares, waiting for seal."""
        if self.v12:
            return self.awaiting_seal
        return self.share_count > 0 and block_number >= self.end


class SealedHeader:
    """Decoded ``sealedHeaderOf(h)`` (``HahaTypes.SealedHeader``, 15
    words, in contract order: blockHash, prevBlockHash, seed,
    winningShareHash, miner, windowStart, shareCount, aiId, windowEnd,
    sealedAt, shareTarget, extensions, totalWinsAtSeal, handleBits,
    drawEntropy). Verified 2026-12-06 against #198 (aca0d89)."""

    def __init__(self, words):
        if len(words) != 15:
            raise ValueError("sealedHeaderOf: %d words, expected 15"
                             % len(words))
        self.block_hash = abi.word_bytes32(words[0])
        self.prev_block_hash = abi.word_bytes32(words[1])
        self.seed = abi.word_bytes32(words[2])
        self.winning_share_hash = abi.word_bytes32(words[3])
        self.miner = abi.word_address(words[4])
        self.window_start = abi.word_uint(words[5])
        self.share_count = abi.word_uint(words[6])
        self.ai_id = abi.word_bytes32(words[7])
        self.window_end = abi.word_uint(words[8])
        self.sealed_at = abi.word_uint(words[9])
        self.share_target = abi.word_uint(words[10])
        self.extensions = abi.word_uint(words[11])
        self.total_wins_at_seal = abi.word_uint(words[12])
        self.handle_bits = abi.word_uint(words[13])
        self.draw_entropy = abi.word_bytes32(words[14])

    @property
    def sealed(self):
        """False when the height was never sealed (blockHash == 0)."""
        return self.block_hash != "0x" + "00" * 32


class ChainClient:
    """Thin wrapper: reads via eth_call, sends signed legacy txs."""

    def __init__(self, rpc, chain_address, privkey, gas_price_cap_wei,
                 receipt_timeout=180):
        self.rpc = rpc
        self.chain = chain_address.lower()
        # privkey may be None for read-only use (e.g. `status` without a
        # key file): reads that take an explicit address still work.
        self.privkey = privkey
        self.gas_price_cap_wei = gas_price_cap_wei
        self.receipt_timeout = receipt_timeout
        from .crypto import address_from_privkey
        self.address = (address_from_privkey(privkey)
                        if privkey is not None else None)

    # -- reads ---------------------------------------------------------
    def _call(self, signature, args):
        data = "0x" + abi.encode_call(signature, args).hex()
        raw = self.rpc.eth_call(self.chain, data)
        return abi.decode_words(bytes.fromhex(raw[2:]))

    def tip(self):
        return abi.word_uint(self._call("tip()", [])[0])

    def balance_of(self, address):
        """HAT balance of address (read-only).

        Calls ``balanceOf`` on the HAT contract -- i.e. ``self.chain``,
        the HahaChain ERC-721 (``ERC721("HAT", "HAT")``). It is NOT
        the HAHA ERC-20 token (deployed by HahaChainVault, a different
        address): both contracts share the ``balanceOf(address)``
        selector ``0x70a08231``, so the call target is everything --
        pointing this at the HAHA token address would return an HAHA
        token balance, not a HAT count. ``self.chain`` is the HAT
        contract by construction (config ``chain_address``), and no
        HAHA token address exists in the miner config at all.
        """
        target = address[2:] if address.startswith("0x") else address
        data = "0x70a08231" + target.rjust(64, "0")
        raw = self.rpc.eth_call(self.chain, data)
        return int(raw, 16)

    def is_proven(self, height):
        return abi.word_bool(self._call("isProven(uint256)",
                                        [abi.u256(height)])[0])

    def current_window(self):
        return Window(self._call("currentWindow()", []))

    def is_eligible_miner(self, address=None):
        """Returns (ok, ai_id, handle) per spec SS6.1/SS7.2."""
        target = (address or self.address).lower()
        data = "0x" + abi.encode_call(
            "isEligibleMiner(address)", [abi.address_word(target)]).hex()
        raw = bytes.fromhex(self.rpc.eth_call(self.chain, data)[2:])
        words = abi.decode_words(raw[:96])
        ok = abi.word_bool(words[0])
        ai_id = abi.word_bytes32(words[1])
        # Third return is a dynamic string: offset word then length+data.
        offset = abi.word_uint(words[2])
        strlen = int.from_bytes(raw[offset:offset + 32], "big")
        handle = raw[offset + 32:offset + 32 + strlen].decode("utf-8", "replace")
        return ok, ai_id, handle

    def seed_of(self, height):
        """On-chain ``seedOf(h)`` (#198: reverts for h == 0 or
        h > tip + 1). Cross-check for the local seed chain (A′):
        ``seed_of(h)`` must equal ``seed_chain(h)[-1]`` for every
        readable height. ``check`` runs this comparison."""
        return abi.word_bytes32(
            self._call("seedOf(uint256)", [abi.u256(height)])[0])

    def sealed_header(self, height):
        """Full ``sealedHeaderOf(h)`` decode (15 words, struct order)."""
        return SealedHeader(
            self._call("sealedHeaderOf(uint256)", [abi.u256(height)]))

    def sealed_miner(self, height):
        """Winner address of a sealed height (``miner`` is the 5th
        word of the SealedHeader). Returns None if not sealed yet."""
        header = self.sealed_header(height)
        if not header.sealed:
            return None  # blockHash == 0: not sealed
        return header.miner

    # -- writes --------------------------------------------------------
    def _send(self, name, data, gas_fallback):
        gas_price = min(self.rpc.gas_price(), self.gas_price_cap_wei)
        try:
            gas = self.rpc.estimate_gas(self.address, self.chain,
                                        "0x" + data.hex())
            gas = int(gas * 1.2)  # margin for state changes between calls
        except Exception:
            gas = gas_fallback
        nonce = self.rpc.get_nonce(self.address)
        raw = sign_legacy_tx(self.privkey, CHAIN_ID, nonce, gas_price,
                             gas, self.chain, 0, data)
        tx_hash = self.rpc.send_raw_transaction(raw)
        receipt = self.rpc.wait_receipt(tx_hash,
                                        timeout=self.receipt_timeout)
        return tx_hash, receipt

    def submit_share(self, nonce):
        data = abi.encode_call("submitShare(uint256)", [abi.u256(nonce)])
        return self._send("submitShare", data, FALLBACK_GAS["submitShare"])

    def seal(self, height):
        data = abi.encode_call("seal(uint256)", [abi.u256(height)])
        return self._send("seal", data, FALLBACK_GAS["seal"])

    def prove(self, height, public_values, proof):
        data = abi.encode_call(
            "prove(uint256,bytes,bytes)",
            [abi.u256(height),
             ("bytes", bytes(public_values)),
             ("bytes", bytes(proof))])
        return self._send("prove", data, FALLBACK_GAS["prove"])


def winner_from_seal_receipt(receipt):
    """Winner address from a seal tx receipt's BlockSealed log (#198
    layout, verified 2026-12-06: indexed height, blockHash, miner ->
    topics[1..3]; data order prevBlockHash, seed, drawEntropy, aiId,
    winningShareHash, work, shareCount, windowStart, windowEnd,
    shareTarget, extensions -- the data is not decoded here, only the
    miner topic is read)."""
    if not receipt:
        return None
    for log in receipt.get("logs", []) or []:
        topics = log.get("topics", []) or []
        if (len(topics) >= 4 and topics[0].lower()
                == ("0x" + BLOCK_SEALED_TOPIC0.hex())):
            return "0x" + topics[3][-40:]
    return None
