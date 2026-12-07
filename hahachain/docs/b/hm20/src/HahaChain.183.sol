
// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {ERC721} from "@openzeppelin/contracts/token/ERC721/ERC721.sol";
import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import {Math} from "@openzeppelin/contracts/utils/math/Math.sol";
import {HahaConstants as C} from "./HahaConstants.sol";
import {HahaTypes as T} from "./HahaTypes.sol";
import {HahaDecode} from "./HahaDecode.sol";
import {IBinanceAiRegistry} from "./interfaces/IBinanceAiRegistry.sol";
import {IHahaAgent, ISp1Verifier} from "./interfaces/IExternal.sol";
import {HahaAiIdentity} from "./libraries/HahaAiIdentity.sol";
import {SSTORE2} from "./libraries/SSTORE2.sol";

/// @notice The HahaTags rarity engine (deployed once, external call).
interface IHahaTags {
    function computeForBlock(
        uint256 height,
        uint16 score,
        uint16 length,
        uint32 steps,
        uint8 outcome,
        uint8 fatal,
        uint16 finalFood,
        bytes32 blockHash,
        bytes32 gameHash,
        bytes32 seed,
        bytes32 winningShareHash,
        uint256 shareTarget,
        uint32 shareCount,
        bool windowExtended,
        bytes32 aiId,
        bytes32 prevAiId,
        uint256 handleBits,
        uint256 totalWins,
        uint32 longestDry,
        uint16 longestStraight,
        uint32 turns,
        uint32 firstFoodStep,
        uint16 foodsIn100,
        bytes calldata finalBodyPacked,
        bytes calldata actionsPacked,
        uint256 recordScore,
        uint256 recordSteps
    ) external view returns (uint256);
}

/// @notice The HahaChainRunner (optional hardcore mode). May be address(0).
interface IHahaChainRunner {
    /// @dev Returns the completed game result for `height`, or reverts RunnerNotDone.
    function result(uint256 height)
        external
        view
        returns (HahaDecode.PublicValues memory pv, HahaDecode.ExtraStats memory stats);
}

/// @title HahaChain
/// @notice A BSC layer-2 NFT hash chain built on the deployed HahaAgent v6 model.
///         Each snake game is one block and one HAT (ERC-721) token. `.ai` holders mine
///         blocks via proof-of-work; a zero-knowledge proof (or on-chain runner) proves
///         the game was played correctly. No admin, no pause, no upgrade.
/// @dev The runtime bytecode is kept under 20KB. Heavy logic is pushed to external linked
///      contracts: HahaDecode (public-value decoding), HahaTags (rarity tags), renderer
///      (tokenURI + strings), runner (hardcore mode).
contract HahaChain is ERC721, ReentrancyGuard {
    // ---- Immutable external references (section 6.1) ----
    IHahaAgent public immutable HAHA_AGENT;
    bytes32 public immutable MODEL_HASH;
    ISp1Verifier public immutable SP1_VERIFIER;
    bytes32 internal immutable PROGRAM_VKEY;
    IBinanceAiRegistry public immutable AI_REGISTRY;
    address public immutable RENDERER;
    address public immutable RUNNER; // may be address(0)
    address public immutable TAGS; // HahaTags external contract
    bytes32 public immutable GENESIS_SEED;
    uint256 public immutable WINDOW_BLOCKS;
    uint256 public immutable TARGET_SHARES;
    uint256 internal immutable MAX_SHARE_SUBMISSIONS;
    uint256 public immutable INITIAL_TARGET;
    uint256 internal immutable MIN_TARGET;
    uint256 internal immutable MAX_TARGET;
    uint256 internal immutable PENALTY_N;
    uint256 internal immutable DEPLOY_CHAINID;

    // ---- Window state (lazy) ----
    struct Window {
        uint256 height; // the block being mined (tip + 1)
        bytes32 prevBlockHash; // blockHash_{k-1}
        bytes32 seed; // seed of this height
        uint64 start; // BSC block number when opened
        uint64 end; // start + WINDOW_BLOCKS
        uint256 shareTarget; // current admission target
        uint32 shareCount; // count of admitted shares (capped)
        address bestMiner;
        bytes32 bestAiId;
        bytes32 bestHash; // raw winning share hash
        uint256 bestEff; // bestHash * (1 + recentWins)
        bool extended; // whether this window has been lazily extended
    }
    Window internal _window;

    // ---- Per-height headers ----
    mapping(uint256 => T.Header) internal _headers;

    // ---- Share dedup ----
    mapping(bytes32 => bool) public usedShare;

    // ---- Recent wins ring buffer (PENALTY_N blocks) ----
    mapping(bytes32 => uint8) public recentWins;

    // ---- Chain state for tags ----
    uint256 public recordScore; // highest score so far (before current block)
    uint256 public recordSteps; // longest steps so far (before current block)
    mapping(bytes32 => uint256) public totalWins; // per aiId, for P_DEBUT
    uint256 public seenTags; // bitmask of all tags ever seen (for firstTags)

    // ---- Best share handle bits (name tags) ----
    bytes32 internal _bestHandleBits; // bit0 short, bit1 numeric, bit2 palindrome

    // ---- Errors (section 6.1) ----
    error NotAiHolder(address);
    error WindowClosed();
    error WindowNotEnded();
    error AboveTarget();
    error ShareAlreadyUsed(bytes32);
    error ShareWindowFull();
    error NoShares();
    error AlreadySealed(uint256);
    error WrongHeight();
    error BadVersion();
    error BadChain();
    error BadPrevGame();
    error BadSeed();
    error BadModel();
    error BadMaxSteps();
    error BadLength();
    error BadBody();
    error BadActions();
    error BadOutcome();
    error BadGameHash();
    error RunnerNotDone();
    error RunnerDisabled();
    error TransferToVaultOnlyViaSwap();

    // ---- Events (section 6.1) ----
    event WindowOpened(
        uint256 indexed height, bytes32 prevBlockHash, bytes32 seed, uint256 shareTarget, uint64 start, uint64 end
    );
    event ShareSubmitted(
        uint256 indexed height,
        address indexed miner,
        bytes32 indexed aiId,
        uint256 nonce,
        bytes32 shareHash,
        uint256 effHash,
        uint32 shareIndex
    );
    event WindowExtended(uint256 indexed height, uint64 newEnd, uint256 newTarget);
    event GameProven(
        uint256 indexed height,
        bytes32 indexed gameHash,
        uint8 mode,
        address indexed prover,
        bytes32 seed,
        bytes32 stateRoot,
        bytes32 actionsHash,
        uint16 score,
        uint16 length,
        uint32 steps,
        uint8 outcome,
        uint8 fatal,
        uint16 finalFood,
        bytes finalBodyPacked,
        bytes actionsPacked
    );
    event BlockSealed(
        uint256 indexed height,
        bytes32 indexed blockHash,
        bytes32 prevBlockHash,
        bytes32 drawEntropy,
        uint256 tags,
        uint256 firstTags,
        address indexed miner,
        bytes32 aiId,
        bytes32 winningShareHash,
        uint256 work,
        uint32 shareCount,
        uint16 score
    );
    event TargetRetargeted(uint256 indexed nextHeight, uint256 oldTarget, uint256 newTarget, uint32 observedShares);

    constructor(
        address hahaAgent,
        address sp1Verifier,
        bytes32 programVkey,
        address aiRegistry,
        address renderer,
        address runner,
        address tags,
        uint256 windowBlocks,
        uint256 targetShares,
        uint256 maxShareSubmissions,
        uint256 initialTarget,
        uint256 minTarget,
        uint256 maxTarget,
        uint256 penaltyN
    ) ERC721("HAT", "HAT") {
        HAHA_AGENT = IHahaAgent(hahaAgent);
        MODEL_HASH = HAHA_AGENT.modelHash();
        require(MODEL_HASH == C.MODEL_HASH, "HahaChain: bad model hash");
        SP1_VERIFIER = ISp1Verifier(sp1Verifier);
        PROGRAM_VKEY = programVkey;
        AI_REGISTRY = IBinanceAiRegistry(aiRegistry);
        RENDERER = renderer;
        RUNNER = runner;
        TAGS = tags;
        GENESIS_SEED = C.GENESIS_SEED;
        WINDOW_BLOCKS = windowBlocks;
        TARGET_SHARES = targetShares;
        MAX_SHARE_SUBMISSIONS = maxShareSubmissions;
        INITIAL_TARGET = initialTarget;
        MIN_TARGET = minTarget;
        MAX_TARGET = maxTarget;
        PENALTY_N = penaltyN;
        DEPLOY_CHAINID = block.chainid;

        _openWindow(1, bytes32(0), C.GENESIS_SEED, block.number, initialTarget);
    }

    // ================= Window & tip =================

    function tip() public view returns (uint256) {
        return _window.height - 1;
    }

    /// @dev Returns the effective end and effective target.
    ///      - Non-empty window (shareCount > 0): ended at its nominal `w.end`; it awaits
    ///        finalize and must NOT extend (spec §6.3 extension is empty-window only).
    ///      - Empty window past `w.end`: lazy extension (§6.3). The window spans are
    ///        `[start + k*W, start + (k+1)*W)` at target `shareTarget * 4^k` (clamped), so
    ///        the number of lapsed spans is `ext = floor((block.number - start) / W) =
    ///        (block.number - end) / W + 1`, `effectiveEnd = end + ext * W`, and the window
    ///        stays OPEN (block.number < effectiveEnd) so miners can seal at the relaxed
    ///        threshold. Without the `+1`/shareCount guard the empty window would be closed
    ///        the instant it lapses, defeating the "difficulty can only ever relax" recovery
    ///        (spec §6.3: "回来后第一块就能封上").
    function _effectiveWindow() internal view returns (uint64 end, uint256 target) {
        Window storage w = _window;
        if (block.number < w.end || w.shareCount > 0) return (w.end, w.shareTarget);
        uint256 extension = (block.number - w.end) / WINDOW_BLOCKS + 1;
        end = w.end + uint64(extension * WINDOW_BLOCKS);
        target = w.shareTarget;
        for (uint256 i; i < extension; ++i) {
            target = target * 4;
            if (target > MAX_TARGET) {
                target = MAX_TARGET;
                break;
            }
        }
    }

    // ================= PoW share submission =================

    /// @notice Pure share hash (section 8.1).
    function shareHash(uint256 height, bytes32 prev, address miner, uint256 nonce)
        public
        view
        returns (bytes32)
    {
        return keccak256(abi.encode(C.DOMAIN_SHARE, block.chainid, address(this), height, prev, miner, nonce));
    }

    function submitShare(uint256 nonce) external {
        Window storage w = _window;
        // .ai gate (section 7.2).
        HahaAiIdentity.Result memory id = HahaAiIdentity.aiIdentityOf(AI_REGISTRY, msg.sender);
        if (!id.ok) revert NotAiHolder(msg.sender);

        // Window must be open (including lazy extension).
        (uint64 end, uint256 target) = _effectiveWindow();
        if (block.number >= end) revert WindowClosed();

        bytes32 h = shareHash(w.height, w.prevBlockHash, msg.sender, nonce);
        if (uint256(h) >= target) revert AboveTarget();
        if (usedShare[h]) revert ShareAlreadyUsed(h);

        // At cap, only accept shares that refresh bestEff.
        bool atCap = w.shareCount >= MAX_SHARE_SUBMISSIONS;
        uint256 hEff = _effectiveHash(h, id.aiId);
        if (atCap && hEff >= w.bestEff) revert ShareWindowFull();

        usedShare[h] = true;
        uint32 shareIndex = w.shareCount;
        if (!atCap) {
            w.shareCount = w.shareCount + 1;
        }

        // Update best if this is the first share, or strictly better. The `bestMiner == 0`
        // guard handles the edge case where a saturated hEff equals the initial bestEff
        // (type(uint256).max): the first share must still be accepted, otherwise a window
        // with only saturated shares could never seal (bestMiner stays zero).
        if (w.bestMiner == address(0) || hEff < w.bestEff) {
            w.bestMiner = msg.sender;
            w.bestAiId = id.aiId;
            w.bestHash = h;
            w.bestEff = hEff;
            _bestHandleBits = _handleBits(id.handle);
        }

        emit ShareSubmitted(w.height, msg.sender, id.aiId, nonce, h, hEff, shareIndex);
    }

    /// @dev Effective hash = h * (1 + recentWins) saturated (section 8.2).
    function _effectiveHash(bytes32 h, bytes32 aiId) internal view returns (uint256) {
        uint256 raw = uint256(h);
        uint256 w = recentWins[aiId];
        if (raw == 0) return 0;
        if (w == 0) return raw;
        uint256 mult = 1 + w;
        if (raw > type(uint256).max / mult) return type(uint256).max;
        return raw * mult;
    }

    /// @dev Compute handle-derived bits: bit0 short (<=3), bit1 numeric, bit2 palindrome.
    function _handleBits(string memory handle) internal pure returns (bytes32) {
        bytes memory b = bytes(handle);
        uint256 bits = 0;
        if (b.length <= 3) bits |= 1;
        bool numeric = b.length > 0;
        for (uint256 i; i < b.length; ++i) {
            if (b[i] < 0x30 || b[i] > 0x39) {
                numeric = false;
                break;
            }
        }
        if (numeric) bits |= 2;
        bool pal = b.length >= 1;
        for (uint256 i; i < b.length / 2; ++i) {
            if (b[i] != b[b.length - 1 - i]) {
                pal = false;
                break;
            }
        }
        if (pal) bits |= 4;
        return bytes32(bits);
    }

    // ================= Finalize (ZK proof) =================

    function finalize(uint256 height, bytes calldata publicValues, bytes calldata proof) external nonReentrant {
        Window storage w = _window;
        if (height != w.height) revert WrongHeight();
        if (w.shareCount == 0) revert NoShares();
        (uint64 end,) = _effectiveWindow();
        if (block.number < end) revert WindowNotEnded();
        if (_headers[height].blockHash != bytes32(0)) revert AlreadySealed(height);

        (HahaDecode.PublicValues memory pv, HahaDecode.ExtraStats memory stats) =
            HahaDecode.decodePublicValues(publicValues);

        // ---- Cheap checks first (section 5.3 step 2) ----
        if (pv.version != 1) revert BadVersion();
        if (pv.chainId != block.chainid || pv.chain != address(this)) revert BadChain();
        if (pv.height != height) revert WrongHeight();
        if (pv.prevGameHash != _gameHashOf(height - 1)) revert BadPrevGame();
        if (pv.seed != _seedOf(height)) revert BadSeed();
        if (pv.modelHash != MODEL_HASH) revert BadModel();
        if (pv.maxSteps != C.MAX_STEPS) revert BadMaxSteps();
        if (pv.length != 3 + pv.score) revert BadLength();
        if (pv.finalBodyPacked.length != 2 * pv.length) revert BadBody();
        uint256 expectedActionLen = (pv.steps + (pv.outcome != C.OUTCOME_CLEARED ? 1 : 0) + 3) / 4;
        if (pv.actionsPacked.length != expectedActionLen) revert BadActions();
        if (
            !(
                pv.outcome == C.OUTCOME_WALL || pv.outcome == C.OUTCOME_OBSTACLE || pv.outcome == C.OUTCOME_SELF
                    || pv.outcome == C.OUTCOME_CLEARED
            )
        ) revert BadOutcome();
        if (pv.outcome == C.OUTCOME_CLEARED && (pv.steps != C.MAX_STEPS || pv.fatal != C.FATAL_CLEARED)) {
            revert BadOutcome();
        }
        if (pv.outcome != C.OUTCOME_CLEARED && (pv.steps == C.MAX_STEPS || pv.fatal == C.FATAL_CLEARED)) {
            revert BadOutcome();
        }
        if (keccak256(pv.actionsPacked) != pv.actionsHash) revert BadActions();

        // ---- Independently recompute gameHash (section 4.1) and compare ----
        bytes32 gHash = _computeGameHash(height, pv);
        if (gHash != pv.gameHash) revert BadGameHash();

        // ---- Verify the proof (section 5.3 step 3) ----
        // The real SP1 verifier has no return value and reverts on failure; a require on a
        // returned bool would decode empty return data and revert every valid proof.
        SP1_VERIFIER.verifyProof(PROGRAM_VKEY, publicValues, proof);

        _seal(height, gHash, pv, stats, T.MODE_ZK, msg.sender);
    }

    function finalizeFromRunner(uint256 height) external nonReentrant {
        if (RUNNER == address(0)) revert RunnerDisabled();
        Window storage w = _window;
        if (height != w.height) revert WrongHeight();
        if (w.shareCount == 0) revert NoShares();
        (uint64 end,) = _effectiveWindow();
        if (block.number < end) revert WindowNotEnded();
        if (_headers[height].blockHash != bytes32(0)) revert AlreadySealed(height);

        // Read the completed result from the runner.
        (HahaDecode.PublicValues memory pv, HahaDecode.ExtraStats memory stats) = IHahaChainRunner(RUNNER).result(height);

        // Same validation as the zk path (minus proof), and same gameHash recomputation.
        if (pv.height != height) revert WrongHeight();
        if (pv.prevGameHash != _gameHashOf(height - 1)) revert BadPrevGame();
        if (pv.seed != _seedOf(height)) revert BadSeed();
        if (pv.modelHash != MODEL_HASH) revert BadModel();
        if (pv.length != 3 + pv.score) revert BadLength();
        if (pv.finalBodyPacked.length != 2 * pv.length) revert BadBody();
        uint256 expectedActionLen = (pv.steps + (pv.outcome != C.OUTCOME_CLEARED ? 1 : 0) + 3) / 4;
        if (pv.actionsPacked.length != expectedActionLen) revert BadActions();
        if (keccak256(pv.actionsPacked) != pv.actionsHash) revert BadActions();
        bytes32 gHash = _computeGameHash(height, pv);
        if (gHash != pv.gameHash) revert BadGameHash();

        _seal(height, gHash, pv, stats, T.MODE_RUNNER, msg.sender);
    }

    // ================= Internal: sealing =================

    function _seal(
        uint256 height,
        bytes32 gHash,
        HahaDecode.PublicValues memory pv,
        HahaDecode.ExtraStats memory stats,
        uint8 mode,
        address prover
    ) internal {
        Window storage w = _window;

        // Compute draw entropy (section 4.4).
        bytes32 drawEntropy = keccak256(abi.encode(C.DOMAIN_DRAW, height, w.prevBlockHash, w.bestHash));

        // Compute blockHash (section 4.1).
        uint256 work = _work(w.bestHash);
        bytes32 blockHash = keccak256(
            abi.encode(
                C.DOMAIN_BLOCK,
                block.chainid,
                address(this),
                height,
                w.prevBlockHash,
                gHash,
                w.bestMiner,
                w.bestAiId,
                w.bestHash,
                work,
                w.start,
                w.end,
                w.shareCount
            )
        );

        // Store body to SSTORE2.
        address bodyPointer = SSTORE2.write(pv.finalBodyPacked);

        // Compute rarity tags (external call to HahaTags).
        uint256 tags = IHahaTags(TAGS).computeForBlock(
            height,
            pv.score,
            pv.length,
            pv.steps,
            pv.outcome,
            pv.fatal,
            pv.finalFood,
            blockHash,
            gHash,
            w.seed,
            w.bestHash,
            w.shareTarget,
            w.shareCount,
            w.extended,
            w.bestAiId,
            height > 1 ? _headers[height - 1].aiId : bytes32(0),
            uint256(_bestHandleBits),
            totalWins[w.bestAiId] + 1, // including this block (P_DEBUT fires on first win)
            stats.longestDry,
            stats.longestStraight,
            stats.turns,
            stats.firstFoodStep,
            stats.foodsIn100,
            pv.finalBodyPacked,
            pv.actionsPacked,
            recordScore,
            recordSteps
        );
        uint256 firstTags = tags & ~seenTags;

        // Write header.
        T.Header memory hd = T.Header({
            blockHash: blockHash,
            prevBlockHash: w.prevBlockHash,
            gameHash: gHash,
            seed: w.seed,
            stateRoot: pv.stateRoot,
            actionsHash: pv.actionsHash,
            winningShareHash: w.bestHash,
            miner: w.bestMiner,
            windowStart: w.start,
            shareCount: w.shareCount,
            aiId: w.bestAiId,
            score: pv.score,
            length: pv.length,
            steps: pv.steps,
            outcome: pv.outcome,
            fatal: pv.fatal,
            finalFood: pv.finalFood,
            windowEnd: w.end,
            sealedAt: uint64(block.number),
            mode: mode,
            drawEntropy: drawEntropy,
            tags: tags,
            firstTags: firstTags,
            bodyPointer: bodyPointer
        });
        _headers[height] = hd;

        // Update chain state (recordScore/recordSteps are BEFORE this block's tags).
        if (pv.score > recordScore) recordScore = pv.score;
        if (pv.steps > recordSteps) recordSteps = pv.steps;
        totalWins[w.bestAiId] += 1;
        seenTags |= tags;

        // Update recentWins ring buffer.
        recentWins[w.bestAiId] += 1;
        uint256 evictHeight = height > PENALTY_N ? height - PENALTY_N : 0;
        if (evictHeight > 0) {
            T.Header memory ev = _headers[evictHeight];
            if (ev.aiId != bytes32(0) && recentWins[ev.aiId] > 0) {
                recentWins[ev.aiId] -= 1;
            }
        }

        // Emit events.
        emit GameProven(
            height,
            gHash,
            mode,
            prover,
            w.seed,
            pv.stateRoot,
            pv.actionsHash,
            pv.score,
            pv.length,
            pv.steps,
            pv.outcome,
            pv.fatal,
            pv.finalFood,
            pv.finalBodyPacked,
            pv.actionsPacked
        );
        emit BlockSealed(
            height,
            blockHash,
            w.prevBlockHash,
            drawEntropy,
            tags,
            firstTags,
            w.bestMiner,
            w.bestAiId,
            w.bestHash,
            work,
            w.shareCount,
            pv.score
        );

        // Mint NFT to winner.
        _mint(w.bestMiner, height);

        // Retarget and open next window.
        uint256 newTarget = _retarget(w.shareTarget, w.shareCount);
        emit TargetRetargeted(height + 1, w.shareTarget, newTarget, w.shareCount);
        _openWindow(height + 1, blockHash, _seedOf(height + 1), block.number, newTarget);
    }

    // ================= Internal: window, retarget =================

    function _openWindow(uint256 height, bytes32 prevBlockHash, bytes32 seed, uint256 start, uint256 target) internal {
        Window storage w = _window;
        w.height = height;
        w.prevBlockHash = prevBlockHash;
        w.seed = seed;
        w.start = uint64(start);
        w.end = uint64(start + WINDOW_BLOCKS);
        w.shareTarget = target;
        w.shareCount = 0;
        w.bestMiner = address(0);
        w.bestAiId = bytes32(0);
        w.bestHash = bytes32(0);
        w.bestEff = type(uint256).max;
        w.extended = false;
        _bestHandleBits = bytes32(0);
        emit WindowOpened(height, prevBlockHash, seed, target, w.start, w.end);
    }

    /// @dev ASERT-style retarget (section 6.4). Symmetric, clamped 4x both directions.
    ///      Computes `oldTarget * TARGET_SHARES / shareCount` exactly via OZ Math.mulDiv.
    ///      When shareCount <= TARGET_SHARES the unclamped result is >= oldTarget; if the
    ///      product overflows uint256 the result necessarily exceeds the 4x bound, so clamp
    ///      to `hi` directly. When shareCount > TARGET_SHARES the result is < oldTarget and
    ///      always representable, so mulDiv's 512-bit intermediate is exact (target drops,
    ///      never wrongly relaxes).
    function _retarget(uint256 oldTarget, uint32 shareCount) internal view returns (uint256) {
        if (shareCount == 0) return oldTarget;
        uint256 lo = oldTarget / 4;
        uint256 hi = oldTarget >= MAX_TARGET / 4 ? MAX_TARGET : oldTarget * 4;

        uint256 t;
        if (shareCount <= TARGET_SHARES && oldTarget > type(uint256).max / TARGET_SHARES) {
            t = hi;
        } else {
            t = Math.mulDiv(oldTarget, TARGET_SHARES, shareCount);
        }

        if (t < lo) t = lo;
        if (t > hi) t = hi;
        if (t < MIN_TARGET) t = MIN_TARGET;
        if (t > MAX_TARGET) t = MAX_TARGET;
        return t;
    }

    // ================= Hashing helpers =================

    /// @dev work = floor(2^256 / (bestHash + 1)) (section 4.1). The exact form
    ///      (max - h)/(h+1) + 1 avoids the off-by-one that `max / (h+1)` produces when h+1 is
    ///      a power of two. `bestHash` is the raw share hash, not the effective hash.
    function _work(bytes32 bestHash) internal pure returns (uint256) {
        uint256 h = uint256(bestHash);
        return (type(uint256).max - h) / (h + 1) + 1;
    }

    function _seedOf(uint256 height) internal view returns (bytes32) {
        if (height == 1) return GENESIS_SEED;
        return keccak256(abi.encode(C.DOMAIN_SEED, _gameHashOf(height - 1), height));
    }

    function _gameHashOf(uint256 height) internal view returns (bytes32) {
        if (height == 0) return bytes32(0);
        return _headers[height].gameHash;
    }

    function _computeGameHash(uint256 height, HahaDecode.PublicValues memory pv) internal view returns (bytes32) {
        return keccak256(
            abi.encode(
                C.DOMAIN_GAME,
                block.chainid,
                address(this),
                height,
                pv.seed,
                pv.modelHash,
                PROGRAM_VKEY,
                pv.stateRoot,
                pv.actionsHash,
                pv.score,
                pv.length,
                pv.steps,
                pv.outcome,
                pv.fatal
            )
        );
    }

    // ================= Views =================

    function headerOf(uint256 h) external view returns (T.Header memory) {
        return _headers[h];
    }

    function blockHashOf(uint256 h) external view returns (bytes32) {
        return _headers[h].blockHash;
    }

    function gameHashOf(uint256 h) external view returns (bytes32) {
        return _headers[h].gameHash;
    }

    function seedOf(uint256 h) external view returns (bytes32) {
        return _seedOf(h);
    }

    function currentWindow()
        external
        view
        returns (
            uint256 height,
            bytes32 prevBlockHash,
            bytes32 seed,
            uint64 start,
            uint64 end,
            uint256 shareTarget,
            uint32 shareCount,
            address bestMiner,
            bytes32 bestAiId,
            bytes32 bestHash,
            uint256 bestEff
        )
    {
        Window storage w = _window;
        (end, shareTarget) = _effectiveWindow();
        return (
            w.height,
            w.prevBlockHash,
            w.seed,
            w.start,
            end,
            shareTarget,
            w.shareCount,
            w.bestMiner,
            w.bestAiId,
            w.bestHash,
            w.bestEff
        );
    }

    function isEligibleMiner(address a) external view returns (bool ok, bytes32 aiId, string memory handle) {
        HahaAiIdentity.Result memory id = HahaAiIdentity.aiIdentityOf(AI_REGISTRY, a);
        return (id.ok, id.aiId, id.handle);
    }

    function bodyOf(uint256 h) external view returns (bytes memory) {
        address p = _headers[h].bodyPointer;
        if (p == address(0)) return new bytes(0);
        return SSTORE2.read(p);
    }

    function tokenURI(uint256 h) public view override returns (string memory) {
        if (RENDERER == address(0)) return "";
        (bool ok, bytes memory data) = RENDERER.staticcall(abi.encodeWithSignature("tokenURI(uint256)", h));
        if (!ok) return "";
        return abi.decode(data, (string));
    }

    // ================= ERC-721 guard: no direct transfer into vault =================

    /// @dev The vault's address is not known at compile time (it is deployed by the vault's
    ///      constructor, or the vault is deployed by this contract). The actual restriction is
    ///      enforced in the vault: `_update` reverts when `to == vault && msg.sender != vault`.
    ///      This hook is a no-op here; the vault-specific guard lives in HahaChainVault.
    function _update(address to, uint256 tokenId, address auth) internal override returns (address) {
        return super._update(to, tokenId, auth);
    }
}

