// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {HahaChainTestBase} from "./HahaChainTestBase.sol";
import {HahaChain} from "../src/HahaChain.sol";
import {HahaChainVault} from "../src/HahaChainVault.sol";
import {HAHA} from "../src/HAHA.sol";
import {HahaConstants as C} from "../src/HahaConstants.sol";
import {HahaDecode} from "../src/HahaDecode.sol";
import {HahaTypes as T} from "../src/HahaTypes.sol";

/// @notice Mock runner that returns a prepared PublicValues. Used for the empty-proof path.
contract MockRunner {
    error RunnerNotDone(uint256 height);

    mapping(uint256 => HahaDecode.PublicValues) internal _pv;
    mapping(uint256 => bool) internal _ready;

    function set(uint256 height, HahaDecode.PublicValues memory pv) external {
        _pv[height] = pv;
        _ready[height] = true;
    }

    function result(uint256 height)
        external
        view
        returns (HahaDecode.PublicValues memory pv, HahaDecode.ExtraStats memory stats)
    {
        if (!_ready[height]) revert RunnerNotDone(height);
        pv = _pv[height];
        stats = pv.stats;
    }
}

/// @notice v1.2 seal/prove pipeline (§6.5, §13.12) and the single `prove` entry (§6.5 / D2).
contract HahaChainPipelineTest is HahaChainTestBase {
    uint256 internal constant S_RECORD = uint256(1) << 14;
    uint256 internal constant P_LATE = uint256(1) << 94;
    uint256 internal constant P_DEBUT = uint256(1) << 95;

    function _pvWithScore(uint256 height, uint16 score) internal view returns (HahaDecode.PublicValues memory pv) {
        pv = _validPv(height);
        pv.score = score;
        pv.length = uint16(3 + score);
        pv.finalBodyPacked = new bytes(uint256(pv.length) * 2);
        pv.gameHash = keccak256(
            abi.encode(
                C.DOMAIN_GAME,
                block.chainid,
                address(chain),
                height,
                pv.seed,
                C.MODEL_HASH,
                bytes32(0),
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

    function _sealOne(address m) internal returns (uint256 height) {
        uint256 nonce = _findWinningNonce(m);
        vm.prank(m);
        chain.submitShare(nonce);
        (height,,,) = _window();
        _rollPastWindow();
        chain.seal(height);
    }

    /// @notice §13.12.1 连续封 100 块不交证明。含一次空窗顺延。证明数为 0，种子链与 blockHash 链成立。
    function test_13_12_seal100_withoutProofs() public {
        bytes32 prevSeed = C.GENESIS_SEED;
        bytes32 prevBlock = bytes32(0);
        for (uint256 i = 1; i <= 100; ++i) {
            if (i == 4) _roll(WINDOW_BLOCKS * 2); // empty-window extension before this seal
            uint256 height = _sealOne(miner);
            assertEq(height, i, "height");
            assertEq(chain.tip(), i, "tip");
            assertEq(chain.provenCount(), 0, "no proofs");
            assertEq(chain.totalSupply(), 0, "no HATs");
            T.SealedHeader memory s = chain.sealedHeaderOf(height);
            assertEq(s.prevBlockHash, prevBlock, "block hash chain");
            assertTrue(s.drawEntropy != bytes32(0), "draw entropy at seal");
            assertEq(s.miner, miner, "winner snapshotted");
            if (i == 1) {
                assertEq(s.seed, C.GENESIS_SEED, "seed_1");
            } else {
                bytes32 want = keccak256(abi.encode(C.DOMAIN_SEED, prevSeed, i));
                assertEq(s.seed, want, "seed chain");
            }
            if (i == 4) assertTrue(s.extensions > 0, "empty window wrote extensions");
            prevSeed = s.seed;
            prevBlock = s.blockHash;
            vm.expectRevert();
            chain.ownerOf(height);
        }
        (bool ok, bytes32 aiId,) = chain.isEligibleMiner(miner);
        assertTrue(ok);
        assertEq(chain.recentWins(aiId), 32, "penalty ring saturates at PENALTY_N");

        // A later 0-score proof does not move any sealed block hash.
        bytes32 hash50 = chain.blockHashOf(50);
        HahaDecode.PublicValues memory pv = _pvWithScore(100, 0);
        chain.prove(100, abi.encode(pv), hex"deadbeef");
        assertEq(chain.blockHashOf(50), hash50, "late proof does not rewrite block hashes");
        assertEq(chain.headerOf(100).score, 0, "zero score still proves");
        assertEq(chain.ownerOf(100), miner, "HAT minted to the sealed winner");
        assertEq(chain.provenCount(), 1);
        assertEq(chain.tip(), 100, "prove does not move tip");
    }

    /// @notice §13.12.2 积压 10 块后由第三方乱序补证。记录类标签跟证明顺序，P_DEBUT / P_LATE 跟封块快照。
    function test_13_12_outOfOrderProofs_recordTagsFollowProveOrder() public {
        // Height 1: normal window, score 3. Height 2: same miner, score 10.
        _sealOne(miner);
        _sealOne(miner);
        assertEq(chain.sealedHeaderOf(1).totalWinsAtSeal, 1, "first seal is the debut");
        assertEq(chain.sealedHeaderOf(2).totalWinsAtSeal, 2, "second seal is not the debut");

        address third = address(0xBEEF);
        HahaDecode.PublicValues memory hi = _pvWithScore(2, 10);
        HahaDecode.PublicValues memory lo = _pvWithScore(1, 3);
        vm.prank(third);
        chain.prove(2, abi.encode(hi), hex"deadbeef");
        vm.prank(third);
        chain.prove(1, abi.encode(lo), hex"deadbeef");

        T.Header memory h2 = chain.headerOf(2);
        T.Header memory h1 = chain.headerOf(1);
        assertTrue((h2.tags & S_RECORD) != 0, "first proof takes the record");
        assertTrue((h1.tags & S_RECORD) == 0, "later lower score does not take the record");
        assertTrue((h1.tags & P_DEBUT) != 0, "P_DEBUT stays with the first sealed win");
        assertTrue((h2.tags & P_DEBUT) == 0, "second sealed win is not a debut");
        assertEq(h2.prover, third, "prover is the caller");
        assertEq(chain.ownerOf(1), miner, "HAT#1 to sealed miner");
        assertEq(chain.ownerOf(2), miner, "HAT#2 to sealed miner");
        assertEq(chain.totalSupply(), 2);
        assertEq(chain.provenCount(), 2);
    }

    /// @notice 证明顺序反过来时，记录标签换人，P_DEBUT 不换。
    function test_13_12_proveOrderChangesRecord_notDebut() public {
        _sealOne(miner);
        _sealOne(miner);
        chain.prove(1, abi.encode(_pvWithScore(1, 3)), hex"deadbeef");
        chain.prove(2, abi.encode(_pvWithScore(2, 10)), hex"deadbeef");
        // Both beat the record that existed when they were proved (0, then 3).
        assertTrue((chain.headerOf(1).tags & S_RECORD) != 0, "height 1 set the record");
        assertTrue((chain.headerOf(2).tags & S_RECORD) != 0, "height 2 beat it");
        assertTrue((chain.headerOf(1).tags & P_DEBUT) != 0);
        assertTrue((chain.headerOf(2).tags & P_DEBUT) == 0);
    }

    /// @notice §13.12.3 证明晚到 1000 个 BSC 块，不改已封 blockHash，也不改后续窗口种子。
    function test_13_12_lateProof_doesNotChangeSealedState() public {
        uint256 h1 = _sealOne(miner);
        bytes32 blockHash = chain.blockHashOf(h1);
        bytes32 seed2 = chain.seedOf(2);
        (bool ok, bytes32 aiId,) = chain.isEligibleMiner(miner);
        assertTrue(ok);
        uint8 wins = chain.recentWins(aiId);
        _roll(1000);
        chain.prove(h1, abi.encode(_pvWithScore(h1, 5)), hex"deadbeef");
        assertEq(chain.blockHashOf(h1), blockHash, "blockHash unchanged");
        assertEq(chain.seedOf(2), seed2, "next seed unchanged");
        assertEq(chain.tip(), 1, "tip unchanged");
        assertEq(chain.recentWins(aiId), wins, "recentWins unchanged by prove");
        assertEq(chain.ownerOf(h1), miner);
    }

    /// @notice §13.12.4 重复证明、未封高度、Runner 与 zk 竞争。
    function test_13_12_duplicateAndUnsealed_revert() public {
        uint256 h = _sealOne(miner);
        bytes memory first = abi.encode(_validPv(h));
        chain.prove(h, first, hex"deadbeef");
        bytes memory again = abi.encode(_validPv(h));
        vm.expectRevert(abi.encodeWithSelector(HahaChain.AlreadyProven.selector, h));
        chain.prove(h, again, hex"c0ffee");
        bytes memory future = abi.encode(_validPv(h + 1));
        vm.expectRevert(abi.encodeWithSelector(HahaChain.NotSealed.selector, h + 1));
        chain.prove(h + 1, future, hex"deadbeef");
    }

    function test_13_12_runnerAndZkCompete() public {
        MockRunner mock = new MockRunner();
        HahaChain c = _deploy(INITIAL_TARGET, address(mock));
        _registerOn(c);
        uint256 h = _sealOn(c, miner);
        HahaDecode.PublicValues memory pv = _pvFor(c, h, 5);
        mock.set(h, pv);

        // Runner (empty proof) wins the race.
        vm.prank(address(0xCAFE));
        c.prove(h, "", "");
        assertEq(c.headerOf(h).mode, T.MODE_RUNNER, "empty proof is the runner path");
        assertEq(c.ownerOf(h), miner, "runner path still mints to the sealed miner");
        bytes memory zk = abi.encode(pv);
        vm.expectRevert(abi.encodeWithSelector(HahaChain.AlreadyProven.selector, h));
        c.prove(h, zk, hex"deadbeef");

        // Next height: zk wins, empty proof arrives second.
        uint256 h2 = _sealOn(c, miner);
        HahaDecode.PublicValues memory pv2 = _pvFor(c, h2, 4);
        mock.set(h2, pv2);
        bytes memory zk2 = abi.encode(pv2);
        c.prove(h2, zk2, hex"deadbeef");
        assertEq(c.headerOf(h2).mode, T.MODE_ZK);
        vm.expectRevert(abi.encodeWithSelector(HahaChain.AlreadyProven.selector, h2));
        c.prove(h2, "", "");
    }

    function test_runnerPath_revertsWhenNotDone() public {
        uint256 h = _sealOne(miner);
        vm.expectRevert(); // skeleton runner: RunnerNotDone
        chain.prove(h, "", "");
    }

    /// @notice §13.12.5 未证明块 ownerOf / tokenURI / bodyOf 回滚，swap 进不了金库。
    function test_13_12_unprovenInvisible() public {
        uint256 h = _sealOne(miner);
        vm.expectRevert();
        chain.ownerOf(h);
        vm.expectRevert();
        chain.tokenURI(h);
        vm.expectRevert();
        chain.bodyOf(h);
        vm.prank(miner);
        vm.expectRevert();
        vault.swap(h, miner);
        assertEq(vault.liveCount(), 0);
        assertFalse(chain.isProven(h));
        assertEq(chain.headerOf(h).proven, false);
        assertTrue(chain.sealedHeaderOf(h).drawEntropy != bytes32(0), "seal data is visible");
    }

    /// @notice §13.12.6 同一高度换赢家，seed_{k+1} 不变。
    function test_13_12_seedIndependentOfWinner() public {
        address m2 = _registerMiner2("bob");
        HahaChain a = _deploy(INITIAL_TARGET, address(runner));
        HahaChain b = _deploy(INITIAL_TARGET, address(runner));
        _sealOn(a, miner);
        _sealOn(b, m2);
        assertEq(a.seedOf(2), b.seedOf(2), "seed_2 ignores the winner");
        assertTrue(a.blockHashOf(1) != b.blockHashOf(1), "block hashes still depend on the winner");
        bytes32 want = keccak256(abi.encode(C.DOMAIN_SEED, C.GENESIS_SEED, uint256(2)));
        assertEq(a.seedOf(2), want);
    }

    /// @notice §13.12.7 第三方 seal。下一窗口的 start 是这笔交易所在的块。调用者不是赢家。
    function test_13_12_volunteerSeal() public {
        uint256 nonce = _findWinningNonce(miner);
        vm.prank(miner);
        chain.submitShare(nonce);
        _rollPastWindow();
        uint256 sealBlock = block.number;
        address volunteer = address(0xCAFE);
        vm.prank(volunteer);
        chain.seal(1);
        assertEq(chain.sealedHeaderOf(1).miner, miner, "volunteer does not become the miner");
        (uint256 height,,, uint64 start,,,,,,,,,,) = chain.currentWindow();
        assertEq(height, 2);
        assertEq(start, uint64(sealBlock), "next window starts at the seal block");
        vm.expectRevert();
        chain.ownerOf(1);
    }

    /// @notice 抽奖开奖熵在 seal 时就写好。积压未证明块不挡住 settle。
    function test_13_12_drawSettlesOnUnprovenEntropy() public {
        address drawer = makeAddr("drawer");
        for (uint256 i; i < 12; ++i) _mineOne();
        for (uint256 id = 1; id <= 12; ++id) {
            vm.prank(miner);
            chain.setApprovalForAll(address(vault), true);
            vm.prank(miner);
            vault.swap(id, drawer);
        }
        HAHA token = vault.HAHA_TOKEN();
        vm.prank(drawer);
        token.approve(address(vault), type(uint256).max);
        vm.prank(drawer);
        vault.draw(1, drawer);
        uint256 resolveHeight = vault.ticketOf(0).resolveHeight;
        assertEq(resolveHeight, chain.tip() + 2, "resolve is tip+2 at commit");

        while (chain.tip() < resolveHeight) {
            _sealOne(miner); // sealed, not proven
        }
        assertFalse(chain.isProven(resolveHeight), "resolve height is still unproven");
        bytes32 entropy = chain.sealedHeaderOf(resolveHeight).drawEntropy;
        vault.settle(1);
        assertEq(vault.nextTicketToSettle(), 1, "ticket settled from seal-time entropy");
        assertTrue(entropy != bytes32(0));
    }

    /// @notice 空窗顺延 12 与 20 次，以及 target 在 2^254 / MAX/4 附近，乘法不回滚。
    function test_extension_12_and_20_and_nearMax() public {
        _roll(WINDOW_BLOCKS * 12);
        (,,,,, uint256 t12,,,,,, bool ext12, uint16 n12,) = chain.currentWindow();
        assertTrue(ext12);
        assertEq(n12, 12);
        assertEq(t12, MAX_TARGET, "12 extensions from the test target saturate");

        _roll(WINDOW_BLOCKS * 8); // 20 total from the original end
        (,,,,, uint256 t20,,,,,, bool ext20, uint16 n20,) = chain.currentWindow();
        assertTrue(ext20);
        assertEq(n20, 20);
        assertEq(t20, MAX_TARGET);

        _assertOneExtensionClamps(uint256(1) << 254);
        _assertOneExtensionClamps(MAX_TARGET / 4);
        _assertOneExtensionClamps(MAX_TARGET / 4 + 1);
        _assertOneExtensionClamps(MAX_TARGET);
    }

    /// @notice P_LATE is the seal snapshot of extensions, applied when the block is proved.
    function test_pLate_followsSealExtensions() public {
        _roll(WINDOW_BLOCKS);
        uint256 h = _sealOne(miner);
        assertTrue(chain.sealedHeaderOf(h).extensions > 0);
        // Prove a different order is impossible with one block; prove it late.
        _roll(10);
        chain.prove(h, abi.encode(_validPv(h)), hex"deadbeef");
        assertTrue((chain.headerOf(h).tags & P_LATE) != 0, "P_LATE");
    }

    // ================= helpers =================

    function _assertOneExtensionClamps(uint256 initialTarget) internal {
        HahaChain c = _deploy(initialTarget, address(runner));
        vm.roll(block.number + WINDOW_BLOCKS);
        (uint256 height, bytes32 prev,,,, uint256 target,,,,,, bool extended, uint16 extensions,) = c.currentWindow();
        assertTrue(extended, "view shows the lazy extension");
        assertEq(extensions, 1);
        assertEq(target, MAX_TARGET, "saturates without overflowing the multiply");
        uint256 nonce = _findNonceBelow(c, target, height, prev, miner);
        vm.prank(miner);
        c.submitShare(nonce);
        (,,,,,, uint32 sc,,,,,, uint16 storedExt,) = c.currentWindow();
        assertEq(sc, 1);
        assertEq(storedExt, 1, "first share persisted extensions");
    }

    function _deploy(uint256 initialTarget, address runner_) internal returns (HahaChain c) {
        address predicted = vm.computeCreateAddress(address(this), vm.getNonce(address(this)) + 1);
        c = new HahaChain(
            address(mockAgent),
            address(verifier),
            0,
            address(aiRegistry),
            address(renderer),
            runner_,
            address(tags),
            predicted,
            WINDOW_BLOCKS,
            TARGET_SHARES,
            MAX_SHARE_SUBMISSIONS,
            initialTarget,
            MIN_TARGET,
            MAX_TARGET,
            PENALTY_N
        );
        new HahaChainVault(address(c), 20);
    }

    function _registerOn(HahaChain) internal pure {
        // The shared mock registry already knows `miner` from setUp.
    }

    function _sealOn(HahaChain c, address m) internal returns (uint256 height) {
        bytes32 prev;
        uint256 target;
        (height, prev,,,, target,,,,,,,,) = c.currentWindow();
        uint256 nonce = _findNonceBelow(c, target, height, prev, m);
        vm.prank(m);
        c.submitShare(nonce);
        uint64 end;
        (,,,, end,,,,,,,,,) = c.currentWindow();
        if (block.number < end) vm.roll(end);
        c.seal(height);
    }

    function _pvFor(HahaChain c, uint256 height, uint16 score) internal view returns (HahaDecode.PublicValues memory pv) {
        // Build from the base chain's open window, then rebind seed/chain/height to `c`.
        pv = _pvWithScore(1, score);
        pv.seed = c.seedOf(height);
        pv.chain = address(c);
        pv.chainId = block.chainid;
        pv.height = uint64(height);
        pv.gameHash = keccak256(
            abi.encode(
                C.DOMAIN_GAME,
                block.chainid,
                address(c),
                height,
                pv.seed,
                C.MODEL_HASH,
                bytes32(0),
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

    function _findNonceBelow(HahaChain c, uint256 target, uint256 height, bytes32 prev, address m)
        internal
        view
        returns (uint256)
    {
        for (uint256 nonce; nonce < 5000; ++nonce) {
            bytes32 h = c.shareHash(height, prev, m, nonce);
            if (uint256(h) < target) return nonce;
        }
        revert("no nonce");
    }
}
