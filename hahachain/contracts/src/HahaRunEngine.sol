// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {HahaConstants as C} from "./HahaConstants.sol";
import {HahaDecode} from "./HahaDecode.sol";
import {IHahaAgent} from "./interfaces/IExternal.sol";
import {HahaRunEncode} from "./HahaRunEncode.sol";

/// @notice Reads the sealed height uses. `RUNNER()` is checked by `HahaChainRunner.setChain`.
interface IHahaChainHook {
    function seedOf(uint256 h) external view returns (bytes32);
    function tip() external view returns (uint256);
    function isProven(uint256 h) external view returns (bool);
    function blockHashOf(uint256 h) external view returns (bytes32);
    function programVkey() external view returns (bytes32);
    function RUNNER() external view returns (address);
}

/// @title HahaRunEngine
/// @notice One sealed height, played the way `game.rs::play` plays it: no loop fast-forward.
///         Storage and the step live here so `HahaChainRunner` stays a thin facade.
/// @dev Created by the runner constructor. `runner` is that contract (`msg.sender` of this
///      constructor). One decision per `step` call. Anyone may drive the runner; only the
///      runner may call this contract.
contract HahaRunEngine {
    struct StepView {
        uint32 at; // living steps before this decision (guest hook index)
        uint8 action; // world direction, including the fatal one
        int256 y0;
        int256 y1;
        int256 y2;
        int256 y3;
        bool finished;
        bytes32 gameHash;
    }

    struct Run {
        bool active;
        bool done;
        bytes32 seed;
        uint16 score;
        uint16 bodyLen;
        uint16 headPos;
        uint32 steps;
        uint8 outcome;
        uint8 fatal;
        int32 food; // -1: none
        uint64 foodK;
        uint32 drySteps;
        int16 lastRel;
        uint32 longestDry;
        uint16 longestStraight;
        uint16 straightRun;
        uint32 turns;
        uint32 firstFoodStep;
        uint16 foodsIn100;
        uint32 lastFoodStep;
        uint32 nActions;
        uint16 finalFood;
        uint256 obst0;
        uint256 obst1;
        uint256 obst2;
        uint256 obst3;
        uint16[1024] ring; // cell index, head at headPos, then neck, then tail
        bytes actionsPacked;
        bytes finalBodyPacked;
        bytes32 actionsHash;
        bytes32 stateRoot;
        bytes32 gameHash;
    }

    IHahaAgent public immutable HAHA_AGENT;
    HahaRunEncode public immutable coder;
    address public immutable runner;
    address public chain;

    mapping(uint256 => Run) private runs;
    bool private locked;

    error OnlyRunner();
    error ChainUnset();
    error AlreadyStarted(uint256 height);
    error NotStarted(uint256 height);
    error AlreadyDone(uint256 height);
    error NotSealed(uint256 height);
    error AlreadyProven(uint256 height);
    error RunnerNotDone(uint256 height);
    error Reentered();
    error LengthMismatch(uint256 len, uint256 score);
    error ObstaclesDidNotConverge();

    modifier onlyRunner() {
        if (msg.sender != runner) revert OnlyRunner();
        _;
    }

    constructor(address hahaAgent, address coder_) {
        runner = msg.sender;
        HAHA_AGENT = IHahaAgent(hahaAgent);
        coder = HahaRunEncode(coder_);
    }

    function bind(address chain_) external onlyRunner {
        chain = chain_;
    }

    /// @notice Initialise `height` from `chain.seedOf`. Sealed, not yet proven, not started.
    function start(uint256 height) external onlyRunner {
        if (locked) revert Reentered();
        locked = true;
        if (chain == address(0)) revert ChainUnset();
        Run storage r = runs[height];
        if (r.active || r.done) revert AlreadyStarted(height);
        IHahaChainHook hook = IHahaChainHook(chain);
        if (height == 0 || height > hook.tip() || hook.blockHashOf(height) == bytes32(0)) {
            revert NotSealed(height);
        }
        if (hook.isProven(height)) revert AlreadyProven(height);
        bytes32 seed = hook.seedOf(height);
        r.active = true;
        _init(r, seed);
        locked = false;
    }

    /// @notice One decision: encode, `HahaAgent.infer`, argmax, world direction, apply.
    ///         Finishes in this call on death or after `MAX_STEPS` living steps.
    function step(uint256 height) external onlyRunner returns (StepView memory out) {
        if (locked) revert Reentered();
        locked = true;
        Run storage r = runs[height];
        if (!r.active) revert NotStarted(height);
        if (r.done) revert AlreadyDone(height);

        (bytes memory grid, uint16[] memory body, uint8 face) = _snapshot(r);
        bytes memory obs = coder.encode(grid, body, face, r.food, r.drySteps, r.lastRel);
        (int256 y0, int256 y1, int256 y2, int256 y3) = HAHA_AGENT.infer(obs);
        uint8 rel = _argmax(y0, y1, y2, y3);
        uint8 world = (face + rel) & 3;

        if (r.nActions > 0) {
            uint8 prev = _actionAt(r, r.nActions - 1);
            if (prev != world) {
                r.turns += 1;
                r.straightRun = 1;
            } else {
                r.straightRun += 1;
            }
        } else {
            r.straightRun = 1;
        }
        if (r.straightRun > r.longestStraight) r.longestStraight = r.straightRun;
        _append(r, world);

        uint16 scoreBefore = r.score;
        uint32 at = r.steps;
        bool died = _apply(r, world);
        if (!died && r.score > scoreBefore) {
            uint32 f = r.steps;
            if (r.firstFoodStep == type(uint32).max) r.firstFoodStep = f;
            if (f <= 100) r.foodsIn100 += 1;
            uint32 gap = f - r.lastFoodStep;
            if (gap > r.longestDry) r.longestDry = gap;
            r.lastFoodStep = f;
        }

        out.at = at;
        out.action = world;
        out.y0 = y0;
        out.y1 = y1;
        out.y2 = y2;
        out.y3 = y3;
        if (died || r.steps >= C.MAX_STEPS) {
            _finish(r, height, died);
            out.finished = true;
            out.gameHash = r.gameHash;
        }
        locked = false;
    }

    function result(uint256 height)
        external
        view
        onlyRunner
        returns (HahaDecode.PublicValues memory pv, HahaDecode.ExtraStats memory stats)
    {
        Run storage r = runs[height];
        if (!r.done) revert RunnerNotDone(height);
        stats = HahaDecode.ExtraStats({
            longestDry: r.longestDry,
            longestStraight: r.longestStraight,
            turns: r.turns,
            firstFoodStep: r.firstFoodStep,
            foodsIn100: r.foodsIn100
        });
        pv = HahaDecode.PublicValues({
            version: 1,
            chainId: block.chainid,
            chain: chain,
            height: uint64(height),
            seed: r.seed,
            modelHash: HAHA_AGENT.modelHash(),
            maxSteps: uint32(C.MAX_STEPS),
            score: r.score,
            length: r.bodyLen,
            steps: r.steps,
            outcome: r.outcome,
            fatal: r.fatal,
            finalFood: r.finalFood,
            finalBodyPacked: r.finalBodyPacked,
            actionsPacked: r.actionsPacked,
            stateRoot: r.stateRoot,
            actionsHash: r.actionsHash,
            gameHash: r.gameHash,
            stats: stats
        });
    }

    function observe(uint256 height) external view onlyRunner returns (bytes memory) {
        Run storage r = runs[height];
        if (!r.active) revert NotStarted(height);
        (bytes memory grid, uint16[] memory body, uint8 face) = _snapshot(r);
        return coder.encode(grid, body, face, r.food, r.drySteps, r.lastRel);
    }

    function facingOf(uint256 height) external view onlyRunner returns (uint8) {
        Run storage r = runs[height];
        if (!r.active) revert NotStarted(height);
        return _facing(r);
    }

    function foodOf(uint256 height) external view onlyRunner returns (int32) {
        return runs[height].food;
    }

    function actionsPackedOf(uint256 height) external view onlyRunner returns (bytes memory) {
        return runs[height].actionsPacked;
    }

    // ---- rules.new_game / apply / pack (game.rs, no fast-forward) ----

    function _init(Run storage r, bytes32 seed) private {
        r.seed = seed;
        r.food = -1;
        r.firstFoodStep = type(uint32).max;
        r.fatal = 255;
        uint8 facing = uint8(uint256(keccak256(abi.encodePacked(seed, "dir"))) % 4);
        uint8 back = (facing + 2) & 3;
        (int256 odx, int256 ody) = _dir(back);
        r.headPos = 0;
        r.bodyLen = 3;
        for (uint256 i; i < 3; ) {
            int256 x = int256(16) + odx * int256(i);
            int256 y = int256(16) + ody * int256(i);
            r.ring[i] = uint16((uint256(y) << 5) | uint256(x));
            unchecked {
                ++i;
            }
        }
        (int32 food, uint64 k) = _spawn(r, false);
        r.food = food;
        r.foodK = k;

        uint256 n = 50 + (uint256(keccak256(abi.encodePacked(seed, "nobs"))) % 51);
        uint256 placed;
        uint256 iter;
        while (placed < n) {
            bytes32 d = keccak256(abi.encodePacked(seed, "obstacle", iter));
            unchecked {
                ++iter;
            }
            uint256 cell = ((uint256(uint8(d[1])) % 32) << 5) | (uint256(uint8(d[0])) % 32);
            if (
                _inSpawn(cell) || (food >= 0 && uint256(uint32(food)) == cell) || _isBody(r, cell)
                    || _isObst(r, cell)
            ) {
                if (iter > 200000) revert ObstaclesDidNotConverge();
                continue;
            }
            _setObst(r, cell);
            unchecked {
                ++placed;
            }
        }
    }

    /// @dev True if the dog died. Position, score and steps stay as they were; outcome and fatal change.
    function _apply(Run storage r, uint8 action) private returns (bool) {
        uint8 a = action > 3 ? 0 : action;
        uint16 head = r.ring[r.headPos];
        int256 hx = int256(uint256(head & 31));
        int256 hy = int256(uint256(head >> 5));
        (int256 dx, int256 dy) = _dir(a);
        int256 nx = hx + dx;
        int256 ny = hy + dy;
        if (nx < 0 || ny < 0 || nx >= 32 || ny >= 32) {
            r.outcome = C.OUTCOME_WALL;
            r.fatal = a;
            return true;
        }
        uint256 nidx = (uint256(ny) << 5) | uint256(nx);
        bool eating = r.food >= 0 && uint256(uint32(r.food)) == nidx;
        uint256 tail = r.ring[(uint256(r.headPos) + uint256(r.bodyLen) - 1) & 1023];
        bool obst = _isObst(r, nidx);
        bool body = _isBody(r, nidx);
        if (obst || (body && (eating || nidx != tail))) {
            r.outcome = obst ? C.OUTCOME_OBSTACLE : C.OUTCOME_SELF;
            r.fatal = a;
            return true;
        }
        uint8 rel;
        unchecked {
            // wrapping, same as `(a - facing) & 3` in game.rs
            rel = (a - _facing(r)) & 3;
        }
        r.lastRel = rel == 1 ? int16(127) : rel == 3 ? int16(-127) : int16(0);

        r.headPos = uint16((uint256(r.headPos) + 1023) & 1023);
        r.ring[r.headPos] = uint16(nidx);
        r.bodyLen += 1;
        if (eating) {
            r.drySteps = 0;
            r.score += 1;
            (int32 nf, uint64 nk) = _spawn(r, true);
            r.food = nf;
            r.foodK = nk;
        } else {
            r.drySteps += 1;
            r.bodyLen -= 1;
        }
        r.steps += 1;
        return false;
    }

    function _finish(Run storage r, uint256 height, bool died) private {
        if (!died) {
            r.outcome = C.OUTCOME_CLEARED;
            r.fatal = C.FATAL_CLEARED;
        }
        uint32 tailDry = r.steps - r.lastFoodStep;
        if (tailDry > r.longestDry) r.longestDry = tailDry;
        if (uint256(r.bodyLen) != 3 + uint256(r.score)) revert LengthMismatch(r.bodyLen, r.score);
        r.finalBodyPacked = _packBody(r);
        r.finalFood = r.food < 0 ? uint16(0xFFFF) : uint16(uint32(r.food));
        r.actionsHash = keccak256(r.actionsPacked);
        r.stateRoot = _stateRoot(r);
        bytes32 vkey = IHahaChainHook(chain).programVkey();
        // Same abi.encode as HahaChain._computeGameHash. uint16/uint32 pad to 32 bytes.
        r.gameHash = keccak256(
            abi.encode(
                C.DOMAIN_GAME,
                block.chainid,
                chain,
                height,
                r.seed,
                HAHA_AGENT.modelHash(),
                vkey,
                r.stateRoot,
                r.actionsHash,
                r.score,
                r.bodyLen,
                r.steps,
                r.outcome,
                r.fatal
            )
        );
        r.done = true;
    }

    function _spawn(Run storage r, bool useObstacles) private view returns (int32 food, uint64 k) {
        k = r.foodK;
        for (uint256 t; t < 8192; ) {
            bytes32 d = keccak256(abi.encodePacked(r.seed, "food", uint256(k)));
            unchecked {
                k += 1;
                ++t;
            }
            uint256 cell = ((uint256(uint8(d[1])) % 32) << 5) | (uint256(uint8(d[0])) % 32);
            if (useObstacles && _isObst(r, cell)) continue;
            if (_isBody(r, cell)) continue;
            return (int32(int256(cell)), k);
        }
        return (-1, k);
    }

    function _snapshot(Run storage r) private view returns (bytes memory grid, uint16[] memory body, uint8 face) {
        grid = new bytes(1024);
        uint256[4] memory obst = [r.obst0, r.obst1, r.obst2, r.obst3];
        for (uint256 i; i < 1024; ) {
            if ((obst[i >> 8] >> (i & 255)) & 1 == 1) grid[i] = bytes1(uint8(1));
            unchecked {
                ++i;
            }
        }
        uint256 len = r.bodyLen;
        body = new uint16[](len);
        uint256 head = r.headPos;
        for (uint256 i; i < len; ) {
            uint16 c = r.ring[(head + i) & 1023];
            body[i] = c;
            grid[c] = bytes1(uint8(3));
            unchecked {
                ++i;
            }
        }
        if (r.food >= 0) grid[uint256(uint32(r.food))] = bytes1(uint8(2));
        face = _facing(r);
    }

    function _packBody(Run storage r) private view returns (bytes memory out) {
        uint256 len = r.bodyLen;
        out = new bytes(len * 2);
        uint256 head = r.headPos;
        for (uint256 i; i < len; ) {
            uint16 c = r.ring[(head + i) & 1023];
            out[i * 2] = bytes1(uint8(c & 31));
            out[i * 2 + 1] = bytes1(uint8(c >> 5));
            unchecked {
                ++i;
            }
        }
    }

    /// @dev stateRoot = keccak(seed | score u32 | length u32 | steps u32 | steps/4 u32 | outcome | fatal | board).
    function _stateRoot(Run storage r) private view returns (bytes32) {
        return keccak256(
            abi.encodePacked(
                r.seed,
                uint32(r.score),
                uint32(r.bodyLen),
                r.steps,
                uint32(r.steps / 4),
                r.outcome,
                r.fatal,
                _board(r)
            )
        );
    }

    function _board(Run storage r) private view returns (bytes memory board) {
        board = new bytes(1024);
        uint256[4] memory obst = [r.obst0, r.obst1, r.obst2, r.obst3];
        for (uint256 i; i < 1024; ) {
            if ((obst[i >> 8] >> (i & 255)) & 1 == 1) board[i] = bytes1(uint8(2));
            unchecked {
                ++i;
            }
        }
        if (r.food >= 0) board[uint256(uint32(r.food))] = bytes1(uint8(3));
        uint256 len = r.bodyLen;
        uint256 head = r.headPos;
        for (uint256 i; i < len; ) {
            uint16 c = r.ring[(head + i) & 1023];
            board[c] = bytes1(uint8(i == 0 ? 5 : 4));
            unchecked {
                ++i;
            }
        }
    }

    function _append(Run storage r, uint8 a) private {
        uint256 k = r.nActions;
        uint256 byteIndex = k >> 2;
        if (r.actionsPacked.length == byteIndex) r.actionsPacked.push();
        uint8 shift = uint8(6 - 2 * (k & 3));
        uint8 cur = uint8(r.actionsPacked[byteIndex]);
        r.actionsPacked[byteIndex] = bytes1(cur | uint8((a & 3) << shift));
        r.nActions = uint32(k + 1);
    }

    function _actionAt(Run storage r, uint256 k) private view returns (uint8) {
        uint8 b = uint8(r.actionsPacked[k >> 2]);
        return (b >> uint8(6 - 2 * (k & 3))) & 3;
    }

    function _facing(Run storage r) private view returns (uint8) {
        uint16 h = r.ring[r.headPos];
        uint16 n = r.ring[(uint256(r.headPos) + 1) & 1023];
        int256 dx = int256(uint256(h & 31)) - int256(uint256(n & 31));
        int256 dy = int256(uint256(h >> 5)) - int256(uint256(n >> 5));
        if (dx == 1) return 1;
        if (dx == -1) return 3;
        if (dy == 1) return 2;
        return 0;
    }

    function _isBody(Run storage r, uint256 cell) private view returns (bool) {
        uint256 len = r.bodyLen;
        uint256 head = r.headPos;
        for (uint256 i; i < len; ) {
            if (r.ring[(head + i) & 1023] == uint16(cell)) return true;
            unchecked {
                ++i;
            }
        }
        return false;
    }

    function _isObst(Run storage r, uint256 cell) private view returns (bool) {
        uint256 bits = cell < 256 ? r.obst0 : cell < 512 ? r.obst1 : cell < 768 ? r.obst2 : r.obst3;
        return (bits >> (cell & 255)) & 1 == 1;
    }

    function _setObst(Run storage r, uint256 cell) private {
        uint256 bit = uint256(1) << (cell & 255);
        if (cell < 256) r.obst0 |= bit;
        else if (cell < 512) r.obst1 |= bit;
        else if (cell < 768) r.obst2 |= bit;
        else r.obst3 |= bit;
    }

    function _inSpawn(uint256 cell) private pure returns (bool) {
        uint256 x = cell & 31;
        uint256 y = cell >> 5;
        return x >= 15 && x <= 17 && y >= 15 && y <= 17;
    }

    function _dir(uint8 a) private pure returns (int256 dx, int256 dy) {
        if (a == 0) return (0, -1);
        if (a == 1) return (1, 0);
        if (a == 2) return (0, 1);
        return (-1, 0);
    }

    function _argmax(int256 y0, int256 y1, int256 y2, int256 y3) private pure returns (uint8 a) {
        int256 best = y0;
        if (y1 > best) {
            best = y1;
            a = 1;
        }
        if (y2 > best) {
            best = y2;
            a = 2;
        }
        if (y3 > best) {
            a = 3;
        }
    }
}
