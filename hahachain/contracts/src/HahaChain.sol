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

/// @notice The HahaChainRunner (hardcore mode). `prove` calls `result` when `proof` is empty.
interface IHahaChainRunner {
    /// @dev Returns the completed game result for `height`, or reverts if not done.
    function result(uint256 height)
        external
        view
        returns (HahaDecode.PublicValues memory pv, HahaDecode.ExtraStats memory stats);
}

/// @title HahaChain
/// @notice A BSC layer-2 NFT hash chain built on the deployed HahaAgent v6 model.
///         Each snake game is one block and, once proven, one HAT (ERC-721). `.ai` holders
///         mine via proof-of-work. v1.2 splits sealing (`seal`, PoW only) from proving
///         (`prove`: empty proof = Runner, non-empty = SP1 Groth16). No admin, no pause.
/// @dev Heavy logic stays in external contracts: HahaDecode, HahaTags, renderer, runner.
///      Runtime size budget is 23,500 bytes (CI). `PROGRAM_VKEY` stays configurable and is
///      not frozen.
contract HahaChain is ERC721, ReentrancyGuard {
    // ---- Immutable external references (section 6.1) ----
    IHahaAgent public immutable HAHA_AGENT;
    bytes32 public immutable MODEL_HASH;
    ISp1Verifier public immutable SP1_VERIFIER;
    bytes32 internal immutable PROGRAM_VKEY;
    IBinanceAiRegistry public immutable AI_REGISTRY;
    address public immutable RENDERER;
    address public immutable RUNNER;
    address public immutable TAGS;
    address public immutable VAULT;
    bytes32 public immutable GENESIS_SEED;
    uint256 public immutable WINDOW_BLOCKS;
    uint256 public immutable TARGET_SHARES;
    uint256 internal immutable MAX_SHARE_SUBMISSIONS;
    uint256 public immutable INITIAL_TARGET;
    uint256 internal immutable MIN_TARGET;
    uint256 internal immutable MAX_TARGET;
    uint256 internal immutable PENALTY_N;
    uint256 internal immutable DEPLOY_CHAINID;

    // ---- Window state (single current window; tip = height - 1 = latest sealed height) ----
    struct Window {
        uint256 height;
        bytes32 prevBlockHash;
        bytes32 seed;
        uint64 start;
        uint64 end;
        uint256 shareTarget;
        uint32 shareCount;
        address bestMiner;
        bytes32 bestAiId;
        bytes32 bestHash;
        uint256 bestEff;
        bool extended;
        uint16 extensions;
    }
    Window internal _window;

    // ---- Per-height seal / prove records ----
    mapping(uint256 => T.SealedHeader) internal _sealed;
    mapping(uint256 => T.GameRecord) internal _games;
    mapping(uint256 => bool) internal _proven;
    uint256 public provenCount;

    // ---- Share dedup ----
    mapping(bytes32 => bool) public usedShare;

    // ---- Recent wins ring buffer (PENALTY_N blocks, seal order) ----
    mapping(bytes32 => uint8) public recentWins;

    // ---- Prove-order record state (S_RECORD / T_RECORD_STEPS / firstTags) ----
    uint256 public recordScore;
    uint256 public recordSteps;
    mapping(bytes32 => uint256) public totalWins; // seal order, for P_DEBUT snapshot
    uint256 public seenTags;

    // ---- Best share handle bits (name tags), snapshotted into the sealed header ----
    bytes32 internal _bestHandleBits;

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
    error NotSealed(uint256);
    error AlreadyProven(uint256);
    error BadVersion();
    error BadChain();
    error BadSeed();
    error BadModel();
    error BadMaxSteps();
    error BadLength();
    error BadBody();
    error BadActions();
    error BadOutcome();
    error BadGameHash();
    error RunnerDisabled();
    error RunnerNotDone();
    error TransferToVaultOnlyViaSwap();

    // ---- Events (section 6.1; field lists are the indexer ABI) ----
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
    event WindowExtended(uint256 indexed height, uint64 newEnd, uint256 newTarget, uint16 extensions);
    event BlockSealed(
        uint256 indexed height,
        bytes32 indexed blockHash,
        bytes32 prevBlockHash,
        bytes32 seed,
        bytes32 drawEntropy,
        address indexed miner,
        bytes32 aiId,
        bytes32 winningShareHash,
        uint256 work,
        uint32 shareCount,
        uint64 windowStart,
        uint64 windowEnd,
        uint256 shareTarget,
        uint16 extensions
    );
    event TargetRetargeted(uint256 indexed nextHeight, uint256 oldTarget, uint256 newTarget, uint32 observedShares);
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
        uint256 tags,
        uint256 firstTags,
        bytes finalBodyPacked,
        bytes actionsPacked
    );

    constructor(
        address hahaAgent,
        address sp1Verifier,
        bytes32 programVkey,
        address aiRegistry,
        address renderer,
        address runner,
        address tags,
        address vault,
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
        // Not frozen. Deployer passes the vkey; do not bake a machine-local ELF hash in.
        PROGRAM_VKEY = programVkey;
        AI_REGISTRY = IBinanceAiRegistry(aiRegistry);
        // M3: Runner and Renderer must be real contracts. address(0) has no code.
        require(renderer.code.length != 0, "HahaChain: renderer has no code");
        require(runner.code.length != 0, "HahaChain: runner has no code");
        RENDERER = renderer;
        RUNNER = runner;
        TAGS = tags;
        VAULT = vault;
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

    /// @notice Highest sealed height. 0 before the first seal. Not the proven height.
    function tip() public view returns (uint256) {
        return _window.height - 1;
    }

    function isProven(uint256 h) external view returns (bool) {
        return _proven[h];
    }

    /// @notice HAT supply. Equals `provenCount` (unproven heights are not tokens).
    function totalSupply() external view returns (uint256) {
        return provenCount;
    }

    /// @dev Effective end, target, and extension count.
    ///      A non-empty window does not extend. An empty window at or past `end` extends by
    ///      `ext = floor((block.number - end) / W) + 1`, `end' = end + ext * W`, and the
    ///      target quadruples once per extension, saturating at MAX_TARGET. Multiply only
    ///      after the `MAX_TARGET / 4` check so `target * 4` cannot overflow.
    function _effectiveWindow()
        internal
        view
        returns (uint64 end, uint256 target, bool extended, uint16 extensions)
    {
        Window storage w = _window;
        if (block.number < w.end || w.shareCount > 0) {
            return (w.end, w.shareTarget, w.extended, w.extensions);
        }
        uint256 extension = (block.number - w.end) / WINDOW_BLOCKS + 1;
        end = w.end + uint64(extension * WINDOW_BLOCKS);
        target = w.shareTarget;
        for (uint256 i; i < extension; ++i) {
            if (target > MAX_TARGET / 4) {
                target = MAX_TARGET;
                break;
            }
            target *= 4;
        }
        extended = true;
        extensions = extension > type(uint16).max ? type(uint16).max : uint16(extension);
    }

    // ================= PoW share submission =================

    /// @notice Pure share hash (section 8.1).
    function shareHash(uint256 height, bytes32 prev, address miner, uint256 nonce) public view returns (bytes32) {
        return keccak256(abi.encode(C.DOMAIN_SHARE, block.chainid, address(this), height, prev, miner, nonce));
    }

    function submitShare(uint256 nonce) external {
        Window storage w = _window;
        HahaAiIdentity.Result memory id = HahaAiIdentity.aiIdentityOf(AI_REGISTRY, msg.sender);
        if (!id.ok) revert NotAiHolder(msg.sender);

        (uint64 end, uint256 target, bool extended, uint16 extensions) = _effectiveWindow();

        // A non-empty window past its nominal end is closed and waits for seal.
        if (block.number >= w.end && w.shareCount > 0) revert WindowClosed();

        // First successful share after an empty-window extension writes storage and emits.
        // A later revert (AboveTarget, etc.) rolls this write back with the transaction.
        if (w.shareCount == 0 && block.number >= w.end) {
            w.end = end;
            w.shareTarget = target;
            w.extensions = extensions;
            w.extended = extended;
            emit WindowExtended(w.height, end, target, extensions);
        }

        bytes32 h = shareHash(w.height, w.prevBlockHash, msg.sender, nonce);
        if (uint256(h) >= target) revert AboveTarget();
        if (usedShare[h]) revert ShareAlreadyUsed(h);

        bool atCap = w.shareCount >= MAX_SHARE_SUBMISSIONS;
        uint256 hEff = _effectiveHash(h, id.aiId);
        if (atCap && hEff >= w.bestEff) revert ShareWindowFull();

        usedShare[h] = true;
        uint32 shareIndex = w.shareCount;
        if (!atCap) {
            w.shareCount = w.shareCount + 1;
        }

        // `bestMiner == 0` accepts the first share even when a saturated hEff equals the
        // initial bestEff (type(uint256).max).
        if (w.bestMiner == address(0) || hEff < w.bestEff) {
            w.bestMiner = msg.sender;
            w.bestAiId = id.aiId;
            w.bestHash = h;
            w.bestEff = hEff;
            _bestHandleBits = _handleBits(id.handle);
        }

        emit ShareSubmitted(w.height, msg.sender, id.aiId, nonce, h, hEff, shareIndex);
    }

    /// @dev Effective hash = h * (1 + recentWins), saturated (section 8.2).
    function _effectiveHash(bytes32 h, bytes32 aiId) internal view returns (uint256) {
        uint256 raw = uint256(h);
        uint256 wins = recentWins[aiId];
        if (wins == 0) return raw;
        uint256 mult = 1 + wins;
        if (raw > type(uint256).max / mult) return type(uint256).max;
        return raw * mult;
    }

    /// @dev Handle bits: bit0 short (<=3), bit1 numeric, bit2 palindrome.
    function _handleBits(string memory handle) internal pure returns (bytes32) {
        bytes memory b = bytes(handle);
        uint256 bits = 0;
        if (b.length <= 3) bits |= 1;
        bool numeric = true;
        for (uint256 i; i < b.length; ++i) {
            if (b[i] < 0x30 || b[i] > 0x39) {
                numeric = false;
                break;
            }
        }
        if (numeric) bits |= 2;
        bool pal = true;
        for (uint256 i; i < b.length / 2; ++i) {
            if (b[i] != b[b.length - 1 - i]) {
                pal = false;
                break;
            }
        }
        if (pal) bits |= 4;
        return bytes32(bits);
    }

    // ================= Seal (PoW only) =================

    /// @notice Seal height `k`. Anyone. No proof. Mints nothing. Opens window k+1.
    function seal(uint256 height) external {
        if (_sealed[height].blockHash != bytes32(0)) revert AlreadySealed(height);
        Window storage w = _window;
        if (height != w.height) revert WrongHeight();
        if (w.shareCount == 0 || w.bestMiner == address(0)) revert NoShares();
        (uint64 end,,,) = _effectiveWindow();
        if (block.number < end) revert WindowNotEnded();

        bytes32 drawEntropy = keccak256(abi.encode(C.DOMAIN_DRAW, height, w.prevBlockHash, w.bestHash));
        uint256 work = _work(w.bestHash);
        bytes32 blockHash = keccak256(
            abi.encode(
                C.DOMAIN_BLOCK,
                block.chainid,
                address(this),
                height,
                w.prevBlockHash,
                w.seed,
                w.bestMiner,
                w.bestAiId,
                w.bestHash,
                work,
                w.start,
                w.end,
                w.shareCount
            )
        );

        totalWins[w.bestAiId] += 1;
        uint256 winsNow = totalWins[w.bestAiId];
        uint32 winsAtSeal = winsNow > type(uint32).max ? type(uint32).max : uint32(winsNow);

        _sealed[height] = T.SealedHeader({
            blockHash: blockHash,
            prevBlockHash: w.prevBlockHash,
            seed: w.seed,
            winningShareHash: w.bestHash,
            miner: w.bestMiner,
            windowStart: w.start,
            shareCount: w.shareCount,
            aiId: w.bestAiId,
            windowEnd: w.end,
            sealedAt: uint64(block.number),
            shareTarget: w.shareTarget,
            extensions: w.extensions,
            totalWinsAtSeal: winsAtSeal,
            handleBits: uint8(uint256(_bestHandleBits)),
            drawEntropy: drawEntropy
        });

        // Seal-order penalty. Evict the winner from PENALTY_N blocks ago.
        recentWins[w.bestAiId] += 1;
        uint256 evictHeight = height > PENALTY_N ? height - PENALTY_N : 0;
        if (evictHeight > 0) {
            bytes32 evAi = _sealed[evictHeight].aiId;
            if (evAi != bytes32(0) && recentWins[evAi] > 0) recentWins[evAi] -= 1;
        }

        emit BlockSealed(
            height,
            blockHash,
            w.prevBlockHash,
            w.seed,
            drawEntropy,
            w.bestMiner,
            w.bestAiId,
            w.bestHash,
            work,
            w.shareCount,
            w.start,
            w.end,
            w.shareTarget,
            w.extensions
        );

        uint256 oldTarget = w.shareTarget;
        uint32 observed = w.shareCount;
        bytes32 nextSeed = keccak256(abi.encode(C.DOMAIN_SEED, w.seed, height + 1));
        uint256 newTarget = _retarget(oldTarget, observed);
        emit TargetRetargeted(height + 1, oldTarget, newTarget, observed);
        _openWindow(height + 1, blockHash, nextSeed, block.number, newTarget);
    }

    // ================= Prove (single entry) =================

    /// @notice Prove a sealed height. Anyone, any order, no deadline.
    /// @dev Empty `proof` is the Runner path. Any non-empty `proof` is SP1 Groth16.
    ///      The HAT is minted to the miner snapshotted at seal, never to `msg.sender`.
    function prove(uint256 height, bytes calldata publicValues, bytes calldata proof) external nonReentrant {
        if (height == 0 || height > tip() || _sealed[height].blockHash == bytes32(0)) revert NotSealed(height);
        if (_proven[height]) revert AlreadyProven(height);

        HahaDecode.PublicValues memory pv;
        HahaDecode.ExtraStats memory stats;
        uint8 mode;
        if (proof.length == 0) {
            if (RUNNER == address(0)) revert RunnerDisabled();
            (pv, stats) = IHahaChainRunner(RUNNER).result(height);
            mode = T.MODE_RUNNER;
        } else {
            (pv, stats) = HahaDecode.decodePublicValues(publicValues);
            mode = T.MODE_ZK;
        }

        _validatePv(height, pv);
        if (mode == T.MODE_ZK) {
            // Real SP1 verifier returns nothing and reverts on failure.
            SP1_VERIFIER.verifyProof(PROGRAM_VKEY, publicValues, proof);
        }
        _commitGame(height, pv, stats, mode, msg.sender);
    }

    /// @dev Section 5.3 checks, shared by the Groth16 and Runner paths. Cheap checks first.
    function _validatePv(uint256 height, HahaDecode.PublicValues memory pv) internal view {
        if (pv.version != 1) revert BadVersion();
        if (pv.chainId != block.chainid || pv.chain != address(this)) revert BadChain();
        if (pv.height != height) revert WrongHeight();
        if (pv.seed != _sealed[height].seed) revert BadSeed();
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
        if (_computeGameHash(height, pv) != pv.gameHash) revert BadGameHash();
    }

    /// @dev Write the game record, prove-order tags, then mint. Does not touch the window,
    ///      difficulty, recentWins, or tip.
    function _commitGame(
        uint256 height,
        HahaDecode.PublicValues memory pv,
        HahaDecode.ExtraStats memory stats,
        uint8 mode,
        address prover
    ) internal {
        T.SealedHeader memory s = _sealed[height];
        bytes32 gHash = pv.gameHash;
        address bodyPointer = SSTORE2.write(pv.finalBodyPacked);

        uint256 tags = IHahaTags(TAGS).computeForBlock(
            height,
            pv.score,
            pv.length,
            pv.steps,
            pv.outcome,
            pv.fatal,
            pv.finalFood,
            s.blockHash,
            gHash,
            s.seed,
            s.winningShareHash,
            s.shareTarget,
            s.shareCount,
            s.extensions > 0,
            s.aiId,
            height > 1 ? _sealed[height - 1].aiId : bytes32(0),
            uint256(s.handleBits),
            uint256(s.totalWinsAtSeal),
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

        _games[height] = T.GameRecord({
            gameHash: gHash,
            stateRoot: pv.stateRoot,
            actionsHash: pv.actionsHash,
            score: pv.score,
            length: pv.length,
            steps: pv.steps,
            outcome: pv.outcome,
            fatal: pv.fatal,
            finalFood: pv.finalFood,
            mode: mode,
            provenAt: uint64(block.number),
            prover: prover,
            tags: tags,
            firstTags: firstTags,
            bodyPointer: bodyPointer
        });

        if (pv.score > recordScore) recordScore = pv.score;
        if (pv.steps > recordSteps) recordSteps = pv.steps;
        seenTags |= tags;
        _proven[height] = true;
        provenCount += 1;

        emit GameProven(
            height,
            gHash,
            mode,
            prover,
            s.seed,
            pv.stateRoot,
            pv.actionsHash,
            pv.score,
            pv.length,
            pv.steps,
            pv.outcome,
            pv.fatal,
            pv.finalFood,
            tags,
            firstTags,
            pv.finalBodyPacked,
            pv.actionsPacked
        );

        // Last external interaction. nonReentrant blocks a receiver callback from re-entering.
        _safeMint(s.miner, height);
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
        w.extensions = 0;
        _bestHandleBits = bytes32(0);
        emit WindowOpened(height, prevBlockHash, seed, target, w.start, w.end);
    }

    /// @dev ASERT-style retarget (section 6.4). Symmetric, clamped 4x both directions.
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

    /// @dev work = floor(2^256 / (bestHash + 1)). `(max - h)/(h+1) + 1` avoids the off-by-one
    ///      of `max / (h+1)` when h+1 is a power of two.
    function _work(bytes32 bestHash) internal pure returns (uint256) {
        uint256 h = uint256(bestHash);
        return (type(uint256).max - h) / (h + 1) + 1;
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

    function sealedHeaderOf(uint256 h) external view returns (T.SealedHeader memory) {
        return _sealed[h];
    }

    function headerOf(uint256 h) external view returns (T.Header memory hd) {
        T.SealedHeader memory s = _sealed[h];
        T.GameRecord memory g = _games[h];
        hd.blockHash = s.blockHash;
        hd.prevBlockHash = s.prevBlockHash;
        hd.seed = s.seed;
        hd.winningShareHash = s.winningShareHash;
        hd.miner = s.miner;
        hd.windowStart = s.windowStart;
        hd.shareCount = s.shareCount;
        hd.aiId = s.aiId;
        hd.windowEnd = s.windowEnd;
        hd.sealedAt = s.sealedAt;
        hd.shareTarget = s.shareTarget;
        hd.extensions = s.extensions;
        hd.totalWinsAtSeal = s.totalWinsAtSeal;
        hd.handleBits = s.handleBits;
        hd.drawEntropy = s.drawEntropy;
        hd.gameHash = g.gameHash;
        hd.stateRoot = g.stateRoot;
        hd.actionsHash = g.actionsHash;
        hd.score = g.score;
        hd.length = g.length;
        hd.steps = g.steps;
        hd.outcome = g.outcome;
        hd.fatal = g.fatal;
        hd.finalFood = g.finalFood;
        hd.mode = g.mode;
        hd.provenAt = g.provenAt;
        hd.prover = g.prover;
        hd.tags = g.tags;
        hd.firstTags = g.firstTags;
        hd.bodyPointer = g.bodyPointer;
        hd.proven = _proven[h];
    }

    function blockHashOf(uint256 h) external view returns (bytes32) {
        return _sealed[h].blockHash;
    }

    function gameHashOf(uint256 h) external view returns (bytes32) {
        return _games[h].gameHash;
    }

    /// @notice Seed of height `h`, readable for `h <= tip + 1`.
    /// @dev seed_1 = GENESIS_SEED. seed_k = keccak256(abi.encode(DOMAIN_SEED, seed_{k-1}, k)).
    function seedOf(uint256 h) external view returns (bytes32) {
        if (h == 0 || h > _window.height) revert NotSealed(h);
        if (h == _window.height) return _window.seed;
        return _sealed[h].seed;
    }

    /// @notice Verification key mixed into `gameHash`. Configurable at deploy, not frozen.
    /// @dev The runner reads this so its `gameHash` matches `_computeGameHash`.
    function programVkey() external view returns (bytes32) {
        return PROGRAM_VKEY;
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
            uint256 bestEff,
            bool extended,
            uint16 extensions,
            bool awaitingSeal
        )
    {
        Window storage w = _window;
        (end, shareTarget, extended, extensions) = _effectiveWindow();
        awaitingSeal = w.shareCount > 0 && block.number >= w.end;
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
            w.bestEff,
            extended,
            extensions,
            awaitingSeal
        );
    }

    function isEligibleMiner(address a) external view returns (bool ok, bytes32 aiId, string memory handle) {
        HahaAiIdentity.Result memory id = HahaAiIdentity.aiIdentityOf(AI_REGISTRY, a);
        return (id.ok, id.aiId, id.handle);
    }

    function bodyOf(uint256 h) external view returns (bytes memory) {
        _requireOwned(h);
        return SSTORE2.read(_games[h].bodyPointer);
    }

    function tokenURI(uint256 h) public view override returns (string memory) {
        _requireOwned(h);
        (bool ok, bytes memory data) = RENDERER.staticcall(abi.encodeWithSignature("tokenURI(uint256)", h));
        if (!ok) return "";
        return abi.decode(data, (string));
    }

    /// @dev A HAT may enter the vault only via the vault's own `transferFrom` (swap).
    function _update(address to, uint256 tokenId, address auth) internal override returns (address) {
        if (to == VAULT && msg.sender != VAULT) revert TransferToVaultOnlyViaSwap();
        return super._update(to, tokenId, auth);
    }
}
