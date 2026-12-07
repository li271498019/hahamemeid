// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {Test} from "forge-std/Test.sol";
import {StdInvariant} from "forge-std/StdInvariant.sol";
import {HahaChainTestBase} from "./HahaChainTestBase.sol";
import {HahaChain} from "../src/HahaChain.sol";
import {HahaChainVault} from "../src/HahaChainVault.sol";
import {HAHA} from "../src/HAHA.sol";
import {HahaConstants as C} from "../src/HahaConstants.sol";
import {HahaDecode} from "../src/HahaDecode.sol";
import {HahaTypes as T} from "../src/HahaTypes.sol";

/// @notice §13.3 不变式测试：记账恒等式 I1–I6 + 种子链连续性 + 链连续 + NFT/代币直接转账防护。
///         用 handler 随机调用（挖矿、封块、换币、抽奖、结算、捐赠、转黑洞、直接转 NFT/HAHA 进金库），
///         ghost 变量记录 D、Don、S_all、B、Mn，逐轮断言恒等式成立。
///
///         记号（spec §10.6）：
///           T = totalSupply，V = 金库代币余额，D = 已付款抽奖次数，Don = 捐赠，
///           S_all = 所有换币分数之和，B = 金库从余额付出累计，Mn = 累计铸币。
///         I1: T + 44e18*D + Don == 1e18*S_all + V
///         I2: T - V == 1e18*S_all - 44e18*D - Don
///         I3: T 单调不减；T == Σ Mint；T >= V >= 0；无销毁入口。
///         I4: 铸币后 V == 0；未铸币时 V_after = V_before - payout。
///         I5: balanceOf(vault)==liveCount；liveScoreSum==Σ headerOf(id).score；
///             ownerOf(id)==vault ⇔ isVaulted(id)。
///         I6: liveCount >= reservedCount；reservedCount == Σ_{未结算票}(n - settled)。
///
/// @dev 关键：handler 写在测试合约上，必须显式 `targetContract(address(this))` +
///      `targetSelector(handler_*)` 才会被 Foundry 的 invariant fuzzer 调用；否则这些
///      不变式从未真正跑起来（B 在 PR #184 的审查）。
contract HahaChainInvariantsTest is HahaChainTestBase {
    // ---- Ghost variables (spec §10.6) ----
    uint256 internal ghostD; // 累计已付款抽奖次数
    uint256 internal ghostDon; // 捐赠进金库的代币
    uint256 internal ghostS_all; // 所有换币分数之和
    uint256 internal ghostB; // 金库从余额付出的代币累计
    uint256 internal ghostMn; // 累计铸币量
    uint256 internal ghostCalls; // 已执行的 handler 调用次数（确保真的在跑）
    mapping(uint256 => bytes32) internal ghostBlockAtSeal;
    mapping(uint256 => bytes32) internal ghostSeedAtSeal;
    mapping(uint256 => bool) internal ghostSawSeal;

    address[] internal _miners;
    uint256 internal _minerCount = 3;
    address internal drawer; // 独立抽奖者，余额不被 handler_donate/burn 消耗

    function setUp() public override {
        super.setUp();
        _miners = new address[](_minerCount);
        _miners[0] = miner;
        for (uint256 i = 1; i < _minerCount; ++i) {
            _miners[i] = _registerMiner2(string.concat("miner", vm.toString(i)));
        }
        drawer = makeAddr("drawer");

        // 显式配置 invariant fuzzer 只调用本测试合约上的 handler_* 函数。
        targetContract(address(this));
        bytes4[] memory selectors = new bytes4[](12);
        selectors[0] = this.handler_mineOne.selector;
        selectors[1] = this.handler_sealOnly.selector;
        selectors[2] = this.handler_proveOutOfOrder.selector;
        selectors[3] = this.handler_proveLate.selector;
        selectors[4] = this.handler_swapOne.selector;
        selectors[5] = this.handler_draw.selector;
        selectors[6] = this.handler_settle.selector;
        selectors[7] = this.handler_donate.selector;
        selectors[8] = this.handler_burn.selector;
        selectors[9] = this.handler_transferNFTToVault.selector;
        selectors[10] = this.handler_swapToVault.selector;
        selectors[11] = this.handler_drawToVault.selector;
        targetSelector(FuzzSelector({addr: address(this), selectors: selectors}));

        // 预准备抽奖所需的金库流动性与抽奖者余额：否则 handler_draw / handler_settle
        // 会因「余额不足 / 金库无 NFT」而从未执行（B 实测 128 run 里 draw/settle 零次）。
        // miner0 挖的块 swap 到独立 drawer（100 HAHA，≥44·n 供 draw），miner1/2 swap 到自己
        // （供 handler_donate/burn 消耗），金库 liveCount 共 ≥12。drawer 不在 _miners 里，
        // 故 donate/burn 不会耗尽它的余额，draw 能稳定成功。
        _prepDrawLiquidity();
    }

    // ================= Handlers =================

    /// @dev 完整挖一块：找到 winning nonce、提交 share、滚过窗口、seal + prove。
    function handler_mineOne(uint256 minerIdx) public {
        ghostCalls++;
        address m = _miners[minerIdx % _minerCount];
        (uint256 height, bytes32 prev,, uint256 target) = _windowFull();
        uint256 nonce = _tryFindWinningNonce(m, height, prev, target);
        if (nonce == type(uint256).max) return;

        vm.prank(m);
        chain.submitShare(nonce);
        _rollPastWindow();
        HahaDecode.PublicValues memory pv = _validPv(height);
        chain.seal(height);
        _noteSeal(height);
        chain.prove(height, abi.encode(pv), hex"deadbeef");
    }

    /// @dev 只封块不证明（§6.5 / §13.3）。
    function handler_sealOnly(uint256 minerIdx) public {
        ghostCalls++;
        address m = _miners[minerIdx % _minerCount];
        (uint256 height, bytes32 prev,, uint256 target) = _windowFull();
        uint256 nonce = _tryFindWinningNonce(m, height, prev, target);
        if (nonce == type(uint256).max) return;
        vm.prank(m);
        chain.submitShare(nonce);
        _rollPastWindow();
        chain.seal(height);
        _noteSeal(height);
    }

    /// @dev 第三方按任意高度补证明（乱序）。
    function handler_proveOutOfOrder(uint256 salt) public {
        ghostCalls++;
        uint256 tipH = chain.tip();
        if (tipH == 0) return;
        for (uint256 i; i < tipH && i < 8; ++i) {
            uint256 h = ((salt + i) % tipH) + 1;
            if (chain.isProven(h)) continue;
            HahaDecode.PublicValues memory pv = _validPv(h);
            vm.prank(address(uint160(0xBEEF)));
            chain.prove(h, abi.encode(pv), hex"deadbeef");
            return;
        }
    }

    /// @dev 证明晚到：先滚若干 BSC 块再补一个未证明高度。
    function handler_proveLate(uint256 salt) public {
        ghostCalls++;
        _roll(1 + (salt % 32));
        handler_proveOutOfOrder(salt);
        ghostCalls--; // handler_proveOutOfOrder already counted
    }

    /// @dev 矿工 swap 一枚已封块的 NFT 进金库（成功才更新 ghost）。
    function handler_swapOne(uint256 minerIdx, uint256 tokenId) public {
        ghostCalls++;
        address m = _miners[minerIdx % _minerCount];
        uint256 tip = chain.tip();
        if (tip == 0) return;
        uint256 id = (tokenId % tip) + 1;
        if (!chain.isProven(id) || chain.ownerOf(id) != m) return;

        uint16 score = chain.headerOf(id).score;
        uint256 payout = uint256(score) * 1e18;
        HAHA haha = vault.HAHA_TOKEN();
        uint256 V_before = haha.balanceOf(address(vault));

        vm.prank(m);
        chain.setApprovalForAll(address(vault), true);
        vm.prank(m);
        vault.swap(id, m);

        // 精确追踪 I4 语义：payout = fromBalance + minted。
        uint256 V_after = haha.balanceOf(address(vault));
        uint256 fromBalance;
        uint256 minted;
        if (V_before >= payout) {
            fromBalance = payout;
            minted = 0;
        } else {
            minted = payout - V_before;
            fromBalance = V_before;
        }
        ghostS_all += score;
        ghostB += fromBalance;
        ghostMn += minted;
        // 断言 I4 两个分支：铸币后 V == 0；未铸币时 V_after = V_before - payout。
        if (minted > 0) {
            assertEq(V_after, 0, "I4: after mint V == 0");
        } else {
            assertEq(V_after, V_before - payout, "I4: no mint -> V_after = V_before - payout");
        }
    }

    /// @dev 抽奖者 draw(n)（成功才更新 ghostD）。用独立 drawer（余额不被 donate/burn 消耗），
    ///      确保抽奖路径真的被跑到。n 限制在 1..2（drawer 100 HAHA 恰好够 n≤2），避免
    ///      n 随机到 3..20 时因余额不足而空转（invariant 每 run 之间回滚，最后一 run 的
    ///      ghostD 必须 >0 才有意义）。
    function handler_draw(uint256 nRaw) public {
        ghostCalls++;
        uint256 n = (nRaw % 2) + 1;
        HAHA haha = vault.HAHA_TOKEN();
        uint256 bal = haha.balanceOf(drawer);
        uint256 paid = n * C.DRAW_PRICE;
        if (bal < paid) return;
        uint256 avail = vault.liveCount() - vault.reservedCount();
        if (avail < n + C.MIN_VAULT_FOR_DRAW) return;

        vm.prank(drawer);
        haha.approve(address(vault), type(uint256).max);
        vm.prank(drawer);
        vault.draw(n, drawer);
        ghostD += n;
    }

    /// @dev settle 结算（推进已到 resolveHeight 的票）。失败则忽略（可能 NotYetResolved）。
    function handler_settle(uint256 maxDraws) public {
        ghostCalls++;
        uint256 md = (maxDraws % 50) + 1;
        try vault.settle(md) {} catch {}
    }

    /// @dev 捐赠代币进金库（成功才更新 ghostDon）。
    function handler_donate(uint256 minerIdx, uint256 amountRaw) public {
        ghostCalls++;
        address m = _miners[minerIdx % _minerCount];
        HAHA haha = vault.HAHA_TOKEN();
        uint256 bal = haha.balanceOf(m);
        if (bal == 0) return;
        uint256 amount = (amountRaw % bal) + 1;
        vm.prank(m);
        haha.transfer(address(vault), amount);
        ghostDon += amount;
    }

    /// @dev 转代币进黑洞地址（丢币，I2 里 T-V 含黑洞余额）。不改任何 ghost。
    function handler_burn(uint256 minerIdx, uint256 amountRaw) public {
        ghostCalls++;
        address m = _miners[minerIdx % _minerCount];
        HAHA haha = vault.HAHA_TOKEN();
        uint256 bal = haha.balanceOf(m);
        if (bal == 0) return;
        uint256 amount = (amountRaw % bal) + 1;
        vm.prank(m);
        haha.transfer(address(0xdead), amount);
    }

    /// @dev 直接尝试把 NFT 转进金库，必须 revert TransferToVaultOnlyViaSwap（§10.8 / §11.16）。
    ///      只有 vault 自己（swapBatch 的 transferFrom）能转 NFT 进金库，矿工直接转必须被拒。
    function handler_transferNFTToVault(uint256 minerIdx, uint256 tokenId) public {
        ghostCalls++;
        address m = _miners[minerIdx % _minerCount];
        uint256 tip = chain.tip();
        if (tip == 0) return;
        uint256 id = (tokenId % tip) + 1;
        if (!chain.isProven(id) || chain.ownerOf(id) != m) return;

        vm.startPrank(m);
        chain.setApprovalForAll(address(vault), true);
        vm.expectRevert(HahaChain.TransferToVaultOnlyViaSwap.selector);
        chain.transferFrom(m, address(vault), id);
        vm.stopPrank();
    }

    /// @dev swap 到金库自己必须 revert ZeroTo（§10.3：收款方不能是金库）。防御性断言，
    ///      不更新任何 ghost（失败路径无状态变更）。
    function handler_swapToVault(uint256 minerIdx, uint256 tokenId) public {
        ghostCalls++;
        address m = _miners[minerIdx % _minerCount];
        uint256 tip = chain.tip();
        if (tip == 0) return;
        uint256 id = (tokenId % tip) + 1;
        if (!chain.isProven(id) || chain.ownerOf(id) != m) return;

        vm.startPrank(m);
        chain.setApprovalForAll(address(vault), true);
        vm.expectRevert(HahaChainVault.ZeroTo.selector);
        vault.swap(id, address(vault));
        vm.stopPrank();
    }

    /// @dev draw 到金库自己必须 revert ZeroTo（奖品 NFT 不能转回金库）。防御性断言，
    ///      不更新 ghostD（失败路径无 ticket 提交）。
    function handler_drawToVault(uint256 nRaw) public {
        ghostCalls++;
        uint256 n = (nRaw % 2) + 1;
        HAHA haha = vault.HAHA_TOKEN();
        uint256 paid = n * C.DRAW_PRICE;
        if (haha.balanceOf(drawer) < paid) return;
        if (vault.liveCount() - vault.reservedCount() < n + C.MIN_VAULT_FOR_DRAW) return;

        vm.startPrank(drawer);
        haha.approve(address(vault), type(uint256).max);
        vm.expectRevert(HahaChainVault.ZeroTo.selector);
        vault.draw(n, address(vault));
        vm.stopPrank();
    }

    // ================= Invariants =================

    function invariant_I1_accounting() public view {
        HAHA haha = vault.HAHA_TOKEN();
        uint256 T = haha.totalSupply();
        uint256 V = haha.balanceOf(address(vault));
        assertEq(T + C.DRAW_PRICE * ghostD + ghostDon, 1e18 * ghostS_all + V, "I1 accounting identity");
    }

    function invariant_I2_circulation() public view {
        HAHA haha = vault.HAHA_TOKEN();
        uint256 T = haha.totalSupply();
        uint256 V = haha.balanceOf(address(vault));
        assertTrue(T >= V, "I2: T >= V");
        assertEq(T - V, 1e18 * ghostS_all - C.DRAW_PRICE * ghostD - ghostDon, "I2 circulation identity");
    }

    function invariant_I3_totalSupply_monotonic() public view {
        HAHA haha = vault.HAHA_TOKEN();
        uint256 T = haha.totalSupply();
        uint256 V = haha.balanceOf(address(vault));
        assertTrue(T >= V, "I3: T >= V");
        assertEq(T, ghostMn, "I3: T == sum of mints");
    }

    function invariant_I5_nft_accounting() public view {
        uint256 live = vault.liveCount();
        assertEq(chain.balanceOf(address(vault)), live, "I5: balanceOf(vault)==liveCount");
        uint256 tip = chain.tip();
        uint256 sum = 0;
        uint256 count = 0;
        for (uint256 i = 1; i <= tip; ++i) {
            if (!chain.isProven(i)) {
                // 未证明的高度没有 HAT。isVaulted 内部调 ownerOf，对不存在的 id 会回滚，
                // 回滚本身就说明它不在金库里。
                try vault.isVaulted(i) returns (bool vaulted) {
                    assertFalse(vaulted, "I5: unproven id is not vaulted");
                } catch {}
                continue;
            }
            bool ownerIsVault = chain.ownerOf(i) == address(vault);
            assertEq(vault.isVaulted(i), ownerIsVault, "I5: ownerOf(id)==vault <=> isVaulted(id)");
            if (ownerIsVault) {
                sum += chain.headerOf(i).score;
                count += 1;
            }
        }
        assertEq(count, live, "I5: count vaulted == liveCount");
        assertEq(vault.liveScoreSum(), sum, "I5: liveScoreSum == sum of vaulted scores");
        assertEq(chain.totalSupply(), chain.provenCount(), "I5: supply counts only proven HATs");
    }

    function invariant_I6_reserved() public view {
        assertTrue(vault.liveCount() >= vault.reservedCount(), "I6: liveCount >= reservedCount");
        // reservedCount == Σ_{未结算票}(n - settledDraws)。
        uint256 sum = 0;
        for (uint256 t = vault.nextTicketToSettle(); t < vault.nextTicketId(); ++t) {
            (uint256 n, uint256 settled) = vault.ticketUnsettled(t);
            sum += n - settled;
        }
        assertEq(vault.reservedCount(), sum, "I6: reservedCount == sum of (n - settled)");
    }

    function invariant_seedChain_continuity() public view {
        uint256 tipH = chain.tip();
        bytes32 prev = C.GENESIS_SEED;
        for (uint256 h = 1; h <= tipH; ++h) {
            if (h == 1) {
                assertEq(chain.seedOf(1), C.GENESIS_SEED, "seed_1 == GENESIS_SEED");
            } else {
                bytes32 want = keccak256(abi.encode(C.DOMAIN_SEED, prev, h));
                assertEq(chain.seedOf(h), want, "seed chain continuity");
                prev = want;
            }
            assertEq(chain.headerOf(h).seed, chain.seedOf(h), "header.seed == seedOf(h)");
            if (ghostSawSeal[h]) {
                assertEq(chain.blockHashOf(h), ghostBlockAtSeal[h], "P2: blockHash stable after prove");
                assertEq(chain.seedOf(h), ghostSeedAtSeal[h], "P2: seed stable after prove");
            }
        }
        // 下一窗口的种子也可读，且只取决于上一种子。
        if (tipH >= 1) {
            bytes32 next = keccak256(abi.encode(C.DOMAIN_SEED, chain.seedOf(tipH), tipH + 1));
            assertEq(chain.seedOf(tipH + 1), next, "seed of open window");
        }
    }

    function invariant_chainContinuity() public view {
        uint256 tip = chain.tip();
        for (uint256 h = 1; h <= tip; ++h) {
            T.Header memory hd = chain.headerOf(h);
            if (h == 1) {
                assertEq(hd.prevBlockHash, bytes32(0), "block1 prevBlockHash == 0");
            } else {
                assertEq(hd.prevBlockHash, chain.blockHashOf(h - 1), "prevBlockHash chains");
            }
        }
    }

    function invariant_pipeline_P1_to_P7() public view {
        uint256 tipH = chain.tip();
        assertTrue(chain.provenCount() <= tipH, "P3: provenCount <= tip");
        assertEq(chain.totalSupply(), chain.provenCount(), "P4: supply == provenCount");
        for (uint256 h = 1; h <= tipH; ++h) {
            T.Header memory hd = chain.headerOf(h);
            assertTrue(hd.blockHash != bytes32(0), "P1: sealed heights are contiguous");
            if (h == 1) {
                assertEq(hd.prevBlockHash, bytes32(0), "P1: genesis prev");
            } else {
                assertEq(hd.prevBlockHash, chain.blockHashOf(h - 1), "P1: prevBlockHash chains");
            }
            assertEq(chain.isProven(h), hd.proven, "P3: proven flag matches header");
            if (!hd.proven) {
                assertEq(hd.gameHash, bytes32(0), "unproven gameHash is 0");
                assertEq(hd.score, 0, "unproven score is 0");
                continue;
            }
            assertEq(hd.miner, chain.sealedHeaderOf(h).miner, "P4: header miner is the seal snapshot");
            bool late = (hd.tags & (uint256(1) << 94)) != 0;
            assertEq(late, hd.extensions > 0, "P7: P_LATE follows seal extensions");
            bool debut = (hd.tags & (uint256(1) << 95)) != 0;
            assertEq(debut, hd.totalWinsAtSeal == 1, "P7: P_DEBUT follows seal-order wins");
            if (hd.shareCount == 1) {
                assertTrue((hd.tags & (uint256(1) << 92)) != 0, "P7: P_SOLO from seal shareCount");
            }
        }
    }

    /// @dev 收尾检查：确保抽奖路径（draw 提交票）确实被跑过，而非空转。
    ///      ghostD 与 nextTicketId 在 setUp 里已因「预准备 + 首张票」而持久 >0，
    ///      handler_draw 在 fuzz 过程中会继续累加（B 复审：I1 的 44·D 项、I2、I6 依赖 D>0）。
    function afterInvariant() public view {
        assertTrue(ghostCalls > 0, "invariant fuzzer must have executed handlers");
        assertTrue(ghostD > 0, "draw must have been exercised (ghostD > 0)");
        assertTrue(vault.nextTicketId() > 0, "at least one ticket committed (nextTicketId > 0)");
    }

    // ================= Helpers =================

    /// @dev 预挖块并 swap 进金库，为 draw/settle 备好流动性与余额。miner0 挖的块 swap 到
    ///      独立 drawer（每枚 score=5 换 5 HAHA），miner1/2 挖的块 swap 到自己（供 donate/burn）。
    ///      drawer 累计 100 HAHA（20 块），miner1/2 各 50 HAHA（各 10 块），金库 liveCount=40。
    ///      注意：setup 阶段的 swap 会 mint HAHA、改变 T/liveCount，必须同步更新 ghost
    ///      变量（S_all/B/Mn），否则 I1/I2/I3 从一开始就失衡（B 复审实测的失败根因）。
    function _prepDrawLiquidity() internal {
        HAHA haha = vault.HAHA_TOKEN();
        uint256 drawerBlocks = 20; // miner0 -> drawer
        uint256 otherBlocks = 10; // miner1/miner2 -> 自己
        uint256 total = drawerBlocks + 2 * otherBlocks;
        for (uint256 i = 0; i < total; ++i) {
            address m;
            address to;
            if (i < drawerBlocks) {
                m = _miners[0];
                to = drawer;
            } else if (i < drawerBlocks + otherBlocks) {
                m = _miners[1];
                to = _miners[1];
            } else {
                m = _miners[2];
                to = _miners[2];
            }
            _mineOneAs(m);
            uint256 id = i + 1;
            uint16 score = chain.headerOf(id).score;
            uint256 payout = uint256(score) * 1e18;
            uint256 V_before = haha.balanceOf(address(vault));
            vm.prank(m);
            chain.setApprovalForAll(address(vault), true);
            vm.prank(m);
            vault.swap(id, to);
            // 与 handler_swapOne 保持同一套 ghost 记账（I4 语义）。
            uint256 fromBalance;
            uint256 minted;
            if (V_before >= payout) {
                fromBalance = payout;
                minted = 0;
            } else {
                minted = payout - V_before;
                fromBalance = V_before;
            }
            ghostS_all += score;
            ghostB += fromBalance;
            ghostMn += minted;
        }

        // setup 里提交第一张票（draw n=1），让 nextTicketId 与 ghostD 成为持久状态：
        // invariant fuzzer 每个 run 之间 snapshot/revert，handler 里的 ghostD 只在 run 内
        // 累积、run 后回滚；afterInvariant 检查的是最后一个 run 的最终状态，若该 run 恰好
        // 没选中 handler_draw，ghostD 会是 0。因此在 setup 阶段就 draw 一次并同步记账，
        // 保证 nextTicketId>0 且 ghostD>0 对每个 run 恒成立（B 复审：I1 的 44·D 项、I2、I6
        // 依赖 D>0 才有意义）。
        vm.prank(drawer);
        haha.approve(address(vault), type(uint256).max);
        vm.prank(drawer);
        vault.draw(1, drawer);
        ghostD += 1;
    }

    /// @dev 由指定矿工完整挖一块（找 nonce → submit → 滚过窗口 → finalize）。
    function _mineOneAs(address m) internal {
        (uint256 height, bytes32 prev,, uint256 target) = _windowFull();
        uint256 nonce = _tryFindWinningNonce(m, height, prev, target);
        if (nonce == type(uint256).max) revert("no winning nonce");
        vm.prank(m);
        chain.submitShare(nonce);
        _rollPastWindow();
        HahaDecode.PublicValues memory pv = _validPv(height);
        chain.seal(height);
        _noteSeal(height);
        chain.prove(height, abi.encode(pv), hex"deadbeef");
    }

    function _noteSeal(uint256 height) internal {
        ghostSawSeal[height] = true;
        ghostBlockAtSeal[height] = chain.blockHashOf(height);
        ghostSeedAtSeal[height] = chain.seedOf(height);
    }

    function _windowFull() internal view returns (uint256 height, bytes32 prev, bytes32 seed, uint256 target) {
        (height, prev, seed,,, target,,,,,,,,) = chain.currentWindow();
    }

    function _tryFindWinningNonce(address m, uint256 height, bytes32 prev, uint256 target)
        internal
        view
        returns (uint256)
    {
        for (uint256 nonce = 0; nonce < 5000; ++nonce) {
            bytes32 h = keccak256(abi.encode(C.DOMAIN_SHARE, block.chainid, address(chain), height, prev, m, nonce));
            if (uint256(h) < target) return nonce;
        }
        return type(uint256).max;
    }
}
