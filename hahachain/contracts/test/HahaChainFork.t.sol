// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {Test} from "forge-std/Test.sol";
import {stdJson} from "forge-std/StdJson.sol";
import {HahaConstants as C} from "../src/HahaConstants.sol";
import {IBinanceAiRegistry} from "../src/interfaces/IBinanceAiRegistry.sol";

/// @notice §13.5 分叉测试 + §13.6 的 fork infer 对账。
///         RPC 读取：优先环境变量 BSC_RPC_URL，缺省用公开的 bsc-dataseed（不需要密钥），
///         这样 CI 里的分叉测试会真正跑起来而不是 skip（B 在 PR #177 的指示）。
///         若要自建节点，用环境变量 BSC_RPC_URL（不要写进仓库）。
contract HahaChainForkTest is Test {
    using stdJson for string;

    string internal constant DEFAULT_RPC = "https://bsc-dataseed.bnbchain.org";
    address internal constant AGENT = 0x5EbfAAB62168C4349391ba8c3285320A906dD026;
    address internal constant SP1_VERIFIER = 0xb69f2584CBcFf99a58C4e7002E8b89Af54a6f4e2;
    // 真实 .ai 注册表（SPACE ID Agent ID），见 spec §2 / 记忆中的部署地址。
    address internal constant AI_REGISTRY = 0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F;

    string internal constant STEPS = "../prover/fixtures/game-vectors/steps.json";
    string internal constant H3_VKEY = "../prover/fixtures/h3.vkey";
    string internal constant H3_PV = "../prover/fixtures/h3.publicValues.hex";
    string internal constant H3_PROOF = "../prover/fixtures/h3.proof.hex";

    function _rpc() internal returns (string memory) {
        return vm.envOr("BSC_RPC_URL", DEFAULT_RPC);
    }

    // ---- §13.5 分叉测试：已部署 HahaAgent 的 modelHash + SP1 verifier ----

    function test_fork_hahaAgent_modelHash() public {
        vm.createSelectFork(_rpc());
        IHahaAgent agent = IHahaAgent(AGENT);
        assertEq(agent.modelHash(), C.MODEL_HASH, "deployed modelHash matches frozen constant");
    }

    function test_fork_sp1Verifier_version() public {
        vm.createSelectFork(_rpc());
        ISP1Verifier v = ISP1Verifier(SP1_VERIFIER);
        // 真实 verifier 的 VERSION() 返回 "v6.1.0"（prover-interface.md §2）。
        string memory ver = v.VERSION();
        assertEq(ver, "v6.1.0", "SP1 verifier version");
    }

    /// @notice 真实 .ai 注册表只读分叉测试（B 在 PR #179 的审查建议）。
    ///         只做只读调用，验证注册表确实在 0x60B9…022F 上且接口可用，不做任何状态修改。
    ///         注意：真实注册表是 ERC721 语义，对零地址（ownerOf(0)、ownerOfHandle("")、
    ///         handleOf(address(0))）会 revert（ERC721InvalidOwner / ERC721NonexistentToken）。
    ///         所以这里只用确定不 revert 的只读查询：balanceOf(非零地址) 与 code 存在性。
    function test_fork_aiRegistry_readOnly() public {
        vm.createSelectFork(_rpc());
        IBinanceAiRegistry reg = IBinanceAiRegistry(AI_REGISTRY);

        // 关键断言：注册表 code 存在（非 EOA，确为已部署合约）。
        assertTrue(AI_REGISTRY.code.length > 0, "ai registry must have code");

        // balanceOf 对任意非零地址均不 revert（返回该地址持有的 .ai 数量，无 .ai 时为 0）。
        reg.balanceOf(address(0xdead));
        reg.balanceOf(address(0xbeef));

        // handleOf 对「无 handle 的普通非零地址」返回空串、不 revert（SPACE ID 语义）。
        string memory h = reg.handleOf(address(0xdead));
        assertEq(bytes(h).length, 0, "address with no handle has empty handle");
    }

    /// @notice 真实 .ai 持有者跑 aiIdentityOf 三步校验并断言结果（B 在 PR #184 的审查要求）。
    ///         用 spec §7.1 实测的 "binance" handle 定位真实持有者，逐项断言
    ///         handleOf / ownerOfHandle / ownerOf(keccak(handle)) 三者一致（即 aiIdentityOf 返回 ok）。
    function test_fork_aiIdentityOf_realHolder() public {
        vm.createSelectFork(_rpc());
        IBinanceAiRegistry reg = IBinanceAiRegistry(AI_REGISTRY);

        // spec §7.1：ownerOfHandle("binance") = 0x5E3f…75eA（真实持有者）。
        address holder = reg.ownerOfHandle("binance");
        assertTrue(holder != address(0), "binance handle has a real holder");

        // 三步校验（HahaAiIdentity.aiIdentityOf 语义，spec §7.2）：
        //   ok ⇔ handleOf(holder) 非空 ∧ ownerOfHandle(handle) == holder
        //        ∧ ownerOf(keccak256(handle)) == holder
        string memory handle = reg.handleOf(holder);
        assertTrue(bytes(handle).length > 0, "handleOf(holder) non-empty");
        assertEq(keccak256(bytes(handle)), keccak256("binance"), "handleOf(holder) == binance");

        address hOwner = reg.ownerOfHandle(handle);
        assertEq(hOwner, holder, "ownerOfHandle(handle) == holder");

        bytes32 aiId = keccak256(bytes(handle));
        assertEq(reg.ownerOf(uint256(aiId)), holder, "ownerOf(keccak(handle)) == holder");
        assertTrue(reg.balanceOf(holder) >= 1, "holder holds >= 1 .ai");
    }

    function test_fork_sampleProof_verifies() public {
        vm.createSelectFork(_rpc());
        ISP1Verifier v = ISP1Verifier(SP1_VERIFIER);
        bytes32 vkey = vm.parseBytes32(vm.readLine(H3_VKEY));
        bytes memory pv = vm.parseBytes(vm.readLine(H3_PV));
        bytes memory proof = vm.parseBytes(vm.readLine(H3_PROOF));

        // 有效证明不 revert。
        v.verifyProof(vkey, pv, proof);

        // 篡改 publicValues 最后一字节后必须 revert。
        pv[pv.length - 1] ^= 0x01;
        vm.expectRevert();
        v.verifyProof(vkey, pv, proof);
    }

    // ---- §13.6 fork infer 对账：抽样 steps.json 检查点 ----

    /// @notice 用检查点里的 obs 调已部署 HahaAgent.infer，4 个 logit 必须与向量一致。
    ///         抽样：test-v2 第 0 局第 0 步（冒烟），以及快进不一致种子 230 的第 0 步。
    function test_fork_infer_testv2_0_step0() public {
        vm.createSelectFork(_rpc());
        IHahaAgent agent = IHahaAgent(AGENT);
        string memory j = vm.readFile(STEPS);

        bytes memory obs = j.readBytes(".games[0].checkpoints[0].obs");
        assertEq(obs.length, 153, "obs is 153 bytes");
        assertEq(keccak256(obs), j.readBytes32(".games[0].checkpoints[0].obsHash"), "obsHash matches");

        _assertLogitsMatch(agent, j, ".games[0].checkpoints[0]");
    }

    /// @notice 快进不一致种子 230（§3.1 关键用例）在 fork 上的 infer 对账。
    function test_fork_infer_seed230() public {
        vm.createSelectFork(_rpc());
        IHahaAgent agent = IHahaAgent(AGENT);
        string memory j = vm.readFile(STEPS);

        uint256 idx = _findGameById(j, "testv2-230");
        string memory p = string.concat(".games[", vm.toString(idx), "].checkpoints[0]");
        bytes memory obs = j.readBytes(string.concat(p, ".obs"));
        assertEq(obs.length, 153, "obs 153 bytes");
        _assertLogitsMatch(agent, j, p);
    }

    /// @notice 创世链第 3 块（chain-3）在 fork 上的 infer 对账。
    function test_fork_infer_chain3() public {
        vm.createSelectFork(_rpc());
        IHahaAgent agent = IHahaAgent(AGENT);
        string memory j = vm.readFile(STEPS);

        uint256 idx = _findGameById(j, "chain-3");
        string memory p = string.concat(".games[", vm.toString(idx), "].checkpoints[0]");
        bytes memory obs = j.readBytes(string.concat(p, ".obs"));
        assertEq(obs.length, 153, "obs 153 bytes");
        _assertLogitsMatch(agent, j, p);
    }

    function _assertLogitsMatch(IHahaAgent agent, string memory j, string memory checkpointPath) internal view {
        bytes memory obs = j.readBytes(string.concat(checkpointPath, ".obs"));
        (int256 y0, int256 y1, int256 y2, int256 y3) = agent.infer(obs);
        int256 w0 = vm.parseJsonInt(j, string.concat(checkpointPath, ".logits[0]"));
        int256 w1 = vm.parseJsonInt(j, string.concat(checkpointPath, ".logits[1]"));
        int256 w2 = vm.parseJsonInt(j, string.concat(checkpointPath, ".logits[2]"));
        int256 w3 = vm.parseJsonInt(j, string.concat(checkpointPath, ".logits[3]"));
        assertEq(y0, w0, "logit0 mismatch");
        assertEq(y1, w1, "logit1 mismatch");
        assertEq(y2, w2, "logit2 mismatch");
        assertEq(y3, w3, "logit3 mismatch");
    }

    function _findGameById(string memory j, string memory id) internal view returns (uint256) {
        uint256 n = j.readUint(".count");
        for (uint256 i = 0; i < n; ++i) {
            string memory got = j.readString(string.concat(".games[", vm.toString(i), "].id"));
            if (keccak256(bytes(got)) == keccak256(bytes(id))) return i;
        }
        revert("game id not found");
    }
}

interface IHahaAgent {
    function infer(bytes calldata input) external view returns (int256, int256, int256, int256);
    function modelHash() external view returns (bytes32);
}

interface ISP1Verifier {
    function verifyProof(bytes32 vkey, bytes calldata pv, bytes calldata proof) external view;
    function VERSION() external view returns (string memory);
}
