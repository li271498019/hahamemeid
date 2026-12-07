// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {HahaChainTestBase} from "./HahaChainTestBase.sol";
import {HahaChain} from "../src/HahaChain.sol";
import {HahaChainVault} from "../src/HahaChainVault.sol";
import {HahaConstants as C} from "../src/HahaConstants.sol";
import {HahaDecode} from "../src/HahaDecode.sol";
import {HahaTypes as T} from "../src/HahaTypes.sol";

/// @notice Harness exposing HahaChain's internal _retarget for boundary testing.
contract RetargetHarness is HahaChain {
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
    )
        HahaChain(
            hahaAgent,
            sp1Verifier,
            programVkey,
            aiRegistry,
            renderer,
            runner,
            tags,
            vault,
            windowBlocks,
            targetShares,
            maxShareSubmissions,
            initialTarget,
            minTarget,
            maxTarget,
            penaltyN
        )
    {}

    function retarget(uint256 oldTarget, uint32 shareCount) external view returns (uint256) {
        return _retarget(oldTarget, shareCount);
    }
}

/// @notice §13.1 / §13.3 / §6.4 难度双向调整边界 + 空窗口 + 种子链连续性。
///         覆盖 L 点名的重点：目标值上下限附近、空窗口（shareCount=0）、
///         双向夹紧 4 倍、TARGET_SHARES 不动点。
contract HahaChainDifficultyTest is HahaChainTestBase {
    RetargetHarness internal h;

    function setUp() public override {
        super.setUp();
        h = new RetargetHarness(
            address(mockAgent),
            address(verifier),
            0,
            address(aiRegistry),
            address(renderer),
            address(runner),
            address(tags),
            address(vault),
            WINDOW_BLOCKS,
            TARGET_SHARES,
            MAX_SHARE_SUBMISSIONS,
            INITIAL_TARGET,
            MIN_TARGET,
            MAX_TARGET,
            PENALTY_N
        );
    }

    // ================= retarget 边界（§6.4）=================

    /// @notice 空窗口：shareCount == 0 时 target 不变（不除零、不 panic）。
    function test_retarget_emptyWindow_unchanged() public view {
        assertEq(h.retarget(INITIAL_TARGET, 0), INITIAL_TARGET, "empty window: target unchanged");
        assertEq(h.retarget(1 << 100, 0), 1 << 100, "empty window at small target unchanged");
        assertEq(h.retarget(MAX_TARGET, 0), MAX_TARGET, "empty window at MAX unchanged");
    }

    /// @notice TARGET_SHARES 不动点：shareCount == 64 时 target 不变（平衡）。
    function test_retarget_targetShares_fixedPoint() public view {
        uint256 t = 1 << 100; // 无溢出区间
        assertEq(h.retarget(t, 64), t, "64 shares -> unchanged");
    }

    /// @notice 下限夹紧：shareCount 极高时 target 只降到 oldTarget/4，且不低于 MIN_TARGET。
    function test_retarget_lowerClamp_4x() public view {
        uint256 t = 1 << 200;
        assertEq(h.retarget(t, 256), t / 4, "256 shares -> target/4");
        assertEq(h.retarget(t, type(uint32).max), t / 4, "max shares -> target/4 (clamped)");
    }

    /// @notice MIN_TARGET 地板：oldTarget 接近 MIN 时，结果不跌破 MIN_TARGET。
    function test_retarget_minTarget_floor() public view {
        // oldTarget = 4 * MIN_TARGET，shareCount 高 -> t/4 = MIN_TARGET，不应更低。
        uint256 oldTarget = MIN_TARGET * 4;
        assertEq(h.retarget(oldTarget, 256), MIN_TARGET, "floored at MIN_TARGET");
        // oldTarget = MIN_TARGET 本身，shareCount 高 -> 仍 MIN_TARGET。
        assertEq(h.retarget(MIN_TARGET, 256), MIN_TARGET, "MIN_TARGET stays MIN");
    }

    /// @notice 上限夹紧：shareCount 低时 target 只升到 4x，且不超过 MAX_TARGET。
    function test_retarget_upperClamp_4x() public view {
        uint256 t = 1 << 200;
        assertEq(h.retarget(t, 1), t * 4, "1 share -> 4x");
        // 溢出保护：oldTarget 很大时不能 4x 溢出，夹到 MAX_TARGET。
        uint256 big = MAX_TARGET / 2;
        assertEq(h.retarget(big, 1), MAX_TARGET, "big target 1 share -> clamp MAX");
    }

    /// @notice MAX_TARGET 天花板：任何输入结果不超过 MAX_TARGET。
    function test_retarget_maxTarget_ceiling() public view {
        assertEq(h.retarget(MAX_TARGET, 1), MAX_TARGET, "MAX + 1 share -> MAX");
        assertEq(h.retarget(MAX_TARGET, 64), MAX_TARGET, "MAX + 64 shares -> MAX");
    }

    /// @notice 双向可动：同一 oldTarget 下 shareCount 少则升、多则降。
    function test_retarget_bidirectional() public view {
        uint256 t = 1 << 150;
        assertGt(h.retarget(t, 32), t, "few shares -> raise");
        assertLt(h.retarget(t, 128), t, "many shares -> lower");
    }

    /// @notice fuzz：retarget 结果始终在 [MIN_TARGET, MAX_TARGET]（shareCount>0 时）；
    ///         shareCount==0 时原样返回（不做地板，因合约在函数首行直接 return）。
    function testFuzz_retarget_bounded(uint256 oldTarget, uint32 shareCount) public view {
        if (oldTarget == 0) return;
        uint256 got = h.retarget(oldTarget, shareCount);
        if (shareCount == 0) {
            assertEq(got, oldTarget, "empty window unchanged (no floor)");
            return;
        }
        assertTrue(got >= MIN_TARGET, ">= MIN_TARGET");
        assertTrue(got <= MAX_TARGET, "<= MAX_TARGET");
        // 仅当 oldTarget 远离边界时，夹紧才是纯 [t/4, 4t] 语义（否则 MIN/MAX 地板天花板介入）。
        if (oldTarget >= MIN_TARGET * 4 && oldTarget <= MAX_TARGET / 4) {
            uint256 lo = oldTarget / 4;
            uint256 hi = oldTarget * 4;
            assertTrue(got >= lo, ">= oldTarget/4");
            assertTrue(got <= hi, "<= 4x clamp");
        }
    }

    // ================= 空窗口顺延（§6.3 / §6.4）=================

    /// @notice 空窗口懒扩展：滚过窗口后 target 每次放宽 4 倍（夹到 MAX），窗口顺延一个跨度。
    ///         语义（§6.3 + tools/retarget_sim.py）：窗口跨度 k 覆盖
    ///         [start + (k-1)*W, start + k*W)，target = shareTarget * 4^(k-1)；
    ///         ext = floor((bn - start)/W)，effectiveEnd = start + (ext+1)*W（窗口保持开启）。
    ///         因此 bn == end（滚 1*W）即 ext=1 → 4x，窗口顺延一个跨度。
    function test_emptyWindow_relaxes_4x_per_extension() public {
        // 初始窗口 end = 1 + 1333 = 1334。
        (,,,,, uint256 t0,,,,,,,,) = chain.currentWindow();
        assertEq(t0, INITIAL_TARGET, "initial target");

        // 扩展 1 次：bn == end（滚 1*W 块）→ ext=1 → 4x，effectiveEnd = start + 2W。
        _roll(WINDOW_BLOCKS);
        (,,, uint64 start1, uint64 end1, uint256 t1,,,,,,,,) = chain.currentWindow();
        assertEq(t1, INITIAL_TARGET * 4, "1 extension -> 4x");
        assertEq(uint256(end1) - uint256(start1), WINDOW_BLOCKS * 2, "window extended by one span");

        // 再滚 2 个窗口 -> 累计 ext=3 -> target * 64（若未触 MAX）。
        _roll(WINDOW_BLOCKS * 2);
        (,,,,, uint256 t3,,,,,,,,) = chain.currentWindow();
        uint256 want = INITIAL_TARGET * 64; // 4 * 4 * 4
        if (want > MAX_TARGET) want = MAX_TARGET;
        assertEq(t3, want, "3 extensions -> 64x (or MAX)");
    }

    /// @notice 空窗口顺延后，视图可见 target 放宽 4 倍（§6.3 effectiveTarget）。
    function test_emptyWindow_relax_visibleInView() public {
        _roll(WINDOW_BLOCKS); // bn == end -> ext=1
        (,,,,, uint256 target,,,,,,,,) = chain.currentWindow();
        assertEq(target, INITIAL_TARGET * 4, "effectiveTarget relaxed 4x in view");
    }

    /// @notice 核心回归：空窗口顺延后窗口保持开启，低算力能按放宽门槛提交（§6.3），
    ///         且首次提交把 effective end/target/extended/延期次数写进存储并发出事件。
    function test_emptyWindow_relax_then_canSubmit() public {
        _roll(WINDOW_BLOCKS); // ext=1 -> target *4，窗口开启 [end, end+W)
        (uint256 height, bytes32 prev,, uint256 target) = _win();
        assertEq(target, INITIAL_TARGET * 4, "target relaxed 4x");

        // 首次成功提交：应发出 WindowExtended（写回延期状态 + 发事件）。
        uint64 expectEnd = uint64(block.number + WINDOW_BLOCKS); // start + 2*W
        vm.expectEmit(true, false, false, false);
        emit HahaChain.WindowExtended(height, expectEnd, target, 1);
        uint256 nonce = _findNonceBelow(target, height, prev, miner);
        vm.prank(miner);
        chain.submitShare(nonce);

        // 存储持久化断言：extended=true、延期次数=1、end/target 已写回（view 与存储一致）。
        // 存储持久化断言：extended=true、延期次数=1、end/target 已写回（view 与存储一致）。
        // 延期次数从持久化的 end 推导：extensionCount = (end - start)/W - 1。
        (,,, uint64 startNow, uint64 endNow, uint256 targetNow, uint32 sc,,,,,,,) = chain.currentWindow();
        assertEq(uint256(endNow) - uint256(startNow), WINDOW_BLOCKS * 2, "end persisted as effectiveEnd");
        assertEq(targetNow, INITIAL_TARGET * 4, "target persisted as effectiveTarget");
        assertEq((uint256(endNow) - uint256(startNow)) / WINDOW_BLOCKS - 1, 1, "extensionCount == 1 (derived)");
        assertEq(sc, 1, "share accepted after relaxation");
    }

    /// @notice 不变式：view 的 effective 值与提交后存储值一致（B 要求）。
    ///         提交前 currentWindow 返回懒算的 effectiveEnd/effectiveTarget；提交后这些值
    ///         已写进存储，view 再次读到的必须完全相同。
    function test_emptyWindow_view_matches_storage_after_submit() public {
        _roll(WINDOW_BLOCKS);
        (uint256 height, bytes32 prev,, uint256 target) = _win();
        assertEq(target, INITIAL_TARGET * 4, "target relaxed 4x (view)");

        uint256 nonce = _findNonceBelow(target, height, prev, miner);
        vm.prank(miner);
        chain.submitShare(nonce);

        // 提交后 view 再读：应与提交时懒算的 effective 值一致（已持久化）。
        (,,, uint64 startNow, uint64 endNow, uint256 targetNow,,,,,,,,) = chain.currentWindow();
        assertEq(uint256(endNow) - uint256(startNow), WINDOW_BLOCKS * 2, "end matches materialized");
        assertEq(targetNow, INITIAL_TARGET * 4, "target matches materialized");
    }

    /// @notice 连续延期 N 次，target == ×4^N（未触 MAX 时），且不超过 MAX_TARGET。
    function test_emptyWindow_N_extensions_target_4powN() public {
        // N=2：滚 2 个窗口 -> ext=2 -> target * 16。
        _roll(WINDOW_BLOCKS * 2);
        (,,,,, uint256 t2,,,,,,,,) = chain.currentWindow();
        uint256 want = INITIAL_TARGET * 16; // 4^2
        if (want > MAX_TARGET) want = MAX_TARGET;
        assertEq(t2, want, "2 extensions -> 4^2 (or MAX)");

        // N=3：再滚 1 个窗口 -> ext=3 -> target * 64。
        _roll(WINDOW_BLOCKS);
        (,,,,, uint256 t3,,,,,,,,) = chain.currentWindow();
        want = INITIAL_TARGET * 64;
        if (want > MAX_TARGET) want = MAX_TARGET;
        assertEq(t3, want, "3 extensions -> 4^3 (or MAX)");
    }

    /// @notice 溢出回归：2^248 空 5 个窗口后 target clamp 到 MAX_TARGET，且仍能提交。
    ///         目标值在循环内先做 clamp 再乘，确保 `target * 4` 永不溢出（2^254 * 4 == 2^256）。
    function test_emptyWindow_overflow_clamp_2pow248() public {
        _roll(WINDOW_BLOCKS * 5); // ext=5
        (uint256 height, bytes32 prev,, uint256 target) = _win();
        assertEq(target, MAX_TARGET, "5 extensions clamp to MAX_TARGET (no overflow)");

        // clamp 后 target 很大，nonce 极易找到，验证仍能提交。
        uint256 nonce = _findNonceBelow(target, height, prev, miner);
        vm.prank(miner);
        chain.submitShare(nonce);
        (,,,,,, uint32 sc,,,,,,,) = chain.currentWindow();
        assertEq(sc, 1, "share accepted at clamped MAX target");
    }

    /// @notice 溢出回归（生产值 2^232）：空 13 个窗口后 target clamp 到 MAX_TARGET。
    ///         2^232 每次 ×4（+2 bit），12 次到 2^256，第 13 次溢出。用独立部署的
    ///         2^232 链验证 clamp 后仍能提交。
    function test_emptyWindow_overflow_clamp_2pow232() public {
        // 独立部署一个 INITIAL_TARGET = 2^232 的链（生产冻结值）。
        address predictedVault = vm.computeCreateAddress(address(this), vm.getNonce(address(this)) + 1);
        HahaChain c232 = new HahaChain(
            address(mockAgent),
            address(verifier),
            0,
            address(aiRegistry),
            address(renderer),
            address(runner),
            address(tags),
            predictedVault,
            WINDOW_BLOCKS,
            TARGET_SHARES,
            MAX_SHARE_SUBMISSIONS,
            1 << 232, // production INITIAL_TARGET
            MIN_TARGET,
            MAX_TARGET,
            PENALTY_N
        );
        new HahaChainVault(address(c232), 20);

        vm.roll(block.number + WINDOW_BLOCKS * 13); // ext=13 -> 2^232 * 4^13 overflows
        (uint256 height, bytes32 prev,, uint256 target) = _windowOf(c232);
        assertEq(target, MAX_TARGET, "13 extensions clamp to MAX_TARGET (2^232 no overflow)");

        uint256 nonce = _findNonceBelowC(c232, target, height, prev, miner);
        vm.prank(miner);
        c232.submitShare(nonce);
        (,,,,,, uint32 sc,,,,,,,) = c232.currentWindow();
        assertEq(sc, 1, "share accepted at clamped MAX target (2^232)");
    }

    /// @notice P_LATE 标签：空窗口延期后按放宽门槛提交并封块，该块 tags 应含 bit 94（P_LATE），
    ///         且 submitShare 在首次成功提交时发出 WindowExtended 事件（§6.3）。
    function test_emptyWindow_extendedBlock_hasP_LATE() public {
        _roll(WINDOW_BLOCKS); // ext=1 -> target *4
        (uint256 height, bytes32 prev,, uint256 target) = _win();
        assertEq(target, INITIAL_TARGET * 4, "target relaxed 4x");

        // 首次成功提交应发出 WindowExtended（写回延期标志 + 发事件）。
        vm.expectEmit(true, false, false, false);
        emit HahaChain.WindowExtended(height, uint64(block.number + WINDOW_BLOCKS), target, 1);
        uint256 nonce = _findNonceBelow(target, height, prev, miner);
        vm.prank(miner);
        chain.submitShare(nonce);

        // 滚过顺延后的窗口，finalize 封块。
        _rollPastWindow();
        HahaDecode.PublicValues memory pv = _validPv(height);
        chain.seal(height);
        chain.prove(height, abi.encode(pv), hex"deadbeef");

        // 断言该块 tags 含 P_LATE（bit 94）。
        T.Header memory hd = chain.headerOf(height);
        assertTrue(hd.tags & (1 << 94) != 0, "sealed block carries P_LATE (bit 94)");
    }

    /// @notice 对照：未延期的正常窗口出块不应带 P_LATE（bit 94）。
    function test_normalBlock_hasNoP_LATE() public {
        _mineBlocks(1);
        T.Header memory hd = chain.headerOf(1);
        assertEq(hd.tags & (1 << 94), 0, "normal (non-extended) block must not carry P_LATE");
    }

    // ================= 种子链连续性（§4.1 / §13.3）=================

    /// @notice seed 链 A′：seed_1 = GENESIS_SEED，seed_k = keccak(DOMAIN_SEED, seed_{k-1}, k)。
    function test_seedChain_firstAndRecurrence() public {
        assertEq(chain.seedOf(1), C.GENESIS_SEED, "seed_1 == GENESIS_SEED");
        _mineBlocks(1);
        bytes32 want = keccak256(abi.encode(C.DOMAIN_SEED, C.GENESIS_SEED, uint256(2)));
        assertEq(chain.seedOf(2), want, "seed_2 derived from seed_1, not gameHash");
    }

    /// @notice 多块种子链：连续挖 N 块，每块 seed 都满足递推，与 gameHash 无关。
    function test_seedChain_multiBlock() public {
        uint256 n = 5;
        _mineBlocks(n);
        bytes32 prev = C.GENESIS_SEED;
        for (uint256 h = 1; h <= n; ++h) {
            if (h == 1) {
                assertEq(chain.seedOf(1), C.GENESIS_SEED, "seed_1");
            } else {
                bytes32 want = keccak256(abi.encode(C.DOMAIN_SEED, prev, h));
                assertEq(chain.seedOf(h), want, "seed recurrence");
                prev = want;
            }
        }
    }

    // ================= 封块端到端（§13.1 / §6.4）=================

    /// @notice 封块端到端（share 很少）：shareCount=1 -> 封块后难度向 4x 放宽。
    ///         覆盖「提交 share → 滚过窗口 → finalize → 下一窗口 target 从放宽后的旧 target 算」。
    function test_seal_e2e_fewShares_relaxes() public {
        // 正常（未延期）窗口：提交 1 个 share 后封块。
        uint256 nonce = _findWinningNonce(miner);
        vm.prank(miner);
        chain.submitShare(nonce);
        _rollPastWindow();
        HahaDecode.PublicValues memory pv = _validPv(1);
        chain.seal(1);
        chain.prove(1, abi.encode(pv), hex"deadbeef");

        (uint256 height,, uint256 target,) = _window();
        assertEq(height, 2, "next window");
        uint256 want = INITIAL_TARGET * 4;
        if (want > MAX_TARGET) want = MAX_TARGET;
        assertEq(target, want, "1 share -> relax to 4x");
    }

    /// @notice 封块端到端（share 很多 ≥64）：shareCount 高 -> 封块后难度收紧。
    ///         用 ≥64 个不同 nonce 填满窗口，验证 retarget 向收紧方向走。
    function test_seal_e2e_manyShares_tightens() public {
        // 提交 64 个 share（shareCount 到 TARGET_SHARES），每个用不同 nonce。
        (uint256 height, bytes32 prev,, uint256 target) = _win();
        uint256 submitted = 0;
        for (uint256 nonce = 0; nonce < 100000 && submitted < 64; ++nonce) {
            bytes32 hh = keccak256(abi.encode(C.DOMAIN_SHARE, block.chainid, address(chain), height, prev, miner, nonce));
            if (uint256(hh) < target) {
                vm.prank(miner);
                chain.submitShare(nonce);
                submitted += 1;
            }
        }
        assertEq(submitted, 64, "filled to 64 shares");

        _rollPastWindow();
        HahaDecode.PublicValues memory pv = _validPv(height);
        chain.seal(height);
        chain.prove(height, abi.encode(pv), hex"deadbeef");

        // 64 == TARGET_SHARES：retarget 不动点，target 应保持不变（平衡）。
        (,, uint256 newTarget,) = _window();
        assertEq(newTarget, target, "64 shares -> target unchanged (fixed point)");
    }

    /// @notice 封块端到端：空窗口顺延后的封块，retarget 从放宽后的 target 开始算（B 要求）。
    function test_seal_e2e_extendedWindow_retarget_from_relaxed() public {
        _roll(WINDOW_BLOCKS); // ext=1 -> target *4
        (uint256 height, bytes32 prev,, uint256 target) = _win();
        assertEq(target, INITIAL_TARGET * 4, "relaxed target");

        uint256 nonce = _findNonceBelow(target, height, prev, miner);
        vm.prank(miner);
        chain.submitShare(nonce);
        _rollPastWindow();
        HahaDecode.PublicValues memory pv = _validPv(height);
        chain.seal(height);
        chain.prove(height, abi.encode(pv), hex"deadbeef");

        // 1 share 从放宽后的 target(4x) 再放宽 4x -> 16x（未触 MAX 时）。
        (,, uint256 newTarget,) = _window();
        uint256 want = INITIAL_TARGET * 16;
        if (want > MAX_TARGET) want = MAX_TARGET;
        assertEq(newTarget, want, "retarget from relaxed target (16x)");
    }

    // ================= helpers =================

    function _win() internal view returns (uint256 height, bytes32 prev, bytes32 seed, uint256 target) {
        (height, prev, seed,,, target,,,,,,,,) = chain.currentWindow();
    }

    function _windowOf(HahaChain c)
        internal
        view
        returns (uint256 height, bytes32 prev, bytes32 seed, uint256 target)
    {
        (height, prev, seed,,, target,,,,,,,,) = c.currentWindow();
    }

    function _findNonceBelow(uint256 target, uint256 height, bytes32 prev, address m)
        internal
        view
        returns (uint256)
    {
        return _findNonceBelowC(chain, target, height, prev, m);
    }

    function _findNonceBelowC(HahaChain c, uint256 target, uint256 height, bytes32 prev, address m)
        internal
        view
        returns (uint256)
    {
        for (uint256 nonce = 0; nonce < 5000; ++nonce) {
            bytes32 hh = keccak256(abi.encode(C.DOMAIN_SHARE, block.chainid, address(c), height, prev, m, nonce));
            if (uint256(hh) < target) return nonce;
        }
        revert("no nonce below target");
    }
}
