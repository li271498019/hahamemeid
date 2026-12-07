// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {HahaChainTestBase} from "./HahaChainTestBase.sol";
import {HahaChain} from "../src/HahaChain.sol";
import {HahaDecode} from "../src/HahaDecode.sol";
import {HahaConstants as C} from "../src/HahaConstants.sol";

/// @notice Decode the v1.2 h81 Groth16 public values (做法 B).
///         h81 is seed-chain height 81 (1066 steps, score 45, outcome self). The blob is
///         bound to the placeholder chain (chainId=56, chain=0x…c0de), so this test does
///         not call `prove` (that would revert BadChain). On-chain verifier checks stay in
///         the fork suite.
contract HahaChainFinalizeFixtureTest is HahaChainTestBase {
    function _h81() internal returns (bytes memory) {
        return vm.parseBytes(vm.readLine("../prover/fixtures/h81.publicValues.hex"));
    }

    function test_decodeFixture_fieldsMatch() public {
        (HahaDecode.PublicValues memory pv, HahaDecode.ExtraStats memory stats) =
            HahaDecode.decodePublicValues(_h81());

        assertEq(pv.version, 1, "version");
        assertEq(pv.chainId, 56, "chainId (placeholder)");
        assertEq(pv.chain, address(0xc0de), "chain (placeholder)");
        assertEq(pv.height, 81, "height");
        assertEq(pv.seed, bytes32(0x701dc078bd49dd60086fbdc360b8333a44566faa6c77d6c0858a1f2190578523), "seed");
        assertEq(pv.modelHash, bytes32(0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550), "modelHash");
        assertEq(pv.maxSteps, uint32(12600), "maxSteps");
        assertEq(pv.score, 45, "score");
        assertEq(pv.length, 48, "length");
        assertEq(pv.steps, 1066, "steps");
        assertEq(pv.outcome, uint8(3), "outcome (self)");
        assertEq(pv.fatal, uint8(1), "fatal (right)");
        assertEq(pv.finalFood, 983, "finalFood");
        assertEq(
            pv.finalBodyPacked,
            hex"0a180918081807180618061705170518051906190719081909190a190b190c190d190e190f19101910180f180e180d180c180b180b170a1709170817071707160715071407130613061206110610071008100811081208130814081508160916",
            "finalBodyPacked"
        );
        assertEq(pv.stateRoot, bytes32(0xa605d1221ff51a485c5ce33e80e813fab2114e01acfeebea097d785033a18ec2), "stateRoot");
        assertEq(pv.actionsHash, bytes32(0x98c789e439da5fd0b000c7f6066b028446510662290364c8248da621beacdcd9), "actionsHash");
        assertEq(pv.gameHash, bytes32(0x52d039eff44e7480bbf43a5e2479ecc3922a544c979aa242eaca82f4b563c459), "gameHash");

        assertEq(stats.longestDry, uint32(50), "longestDry");
        assertEq(stats.longestStraight, uint16(20), "longestStraight");
        assertEq(stats.turns, uint32(432), "turns");
        assertEq(stats.firstFoodStep, uint32(28), "firstFoodStep");
        assertEq(stats.foodsIn100, uint16(4), "foodsIn100");
    }

    function test_decodeFixture_lengthRelationship() public {
        (HahaDecode.PublicValues memory pv,) = HahaDecode.decodePublicValues(_h81());
        // §5.2: length == 3 + score
        assertEq(pv.length, uint16(3 + pv.score), "length == 3 + score");
        // finalBodyPacked.length == 2 * length
        assertEq(pv.finalBodyPacked.length, 2 * pv.length, "body length == 2 * length");
        // actionsPacked.length == ceil(n/4), n = steps + 1 (outcome != 4)
        uint256 expectedActionLen = (pv.steps + 1 + 3) / 4;
        assertEq(pv.actionsPacked.length, expectedActionLen, "actions length");
        // actionsHash == keccak(actionsPacked)
        assertEq(keccak256(pv.actionsPacked), pv.actionsHash, "actionsHash == keccak(actions)");
    }

    function test_decodeFixture_outcomeSemantics() public {
        (HahaDecode.PublicValues memory pv,) = HahaDecode.decodePublicValues(_h81());
        // outcome 3 = self，fatal 1 = 右，非通关局。
        assertEq(pv.outcome, C.OUTCOME_SELF, "self");
        assertTrue(pv.outcome != C.OUTCOME_CLEARED, "not cleared");
        // 非通关局 fatal != 255
        assertTrue(pv.fatal != C.FATAL_CLEARED, "fatal not 255");
    }

    function test_decodeFixture_tamperByte_flipsField() public {
        // 篡改 publicValues 的 version 字段（偏移 0x20 后的第一个 32 字节字的低字节）。
        // abi.encode(struct) 最前面是 0x20 偏移字，version 在偏移 0x20 处。
        bytes memory raw = _h81();
        (HahaDecode.PublicValues memory pv0,) = HahaDecode.decodePublicValues(raw);
        bytes memory tampered = raw;
        tampered[0x20 + 31] = bytes1(uint8(tampered[0x20 + 31]) ^ 0x01); // 翻转 version 最低字节
        (HahaDecode.PublicValues memory pv1,) = HahaDecode.decodePublicValues(tampered);
        assertTrue(pv1.version != pv0.version, "tampering flips version");
        // 其余字段不变。
        assertEq(pv1.height, pv0.height, "height unchanged");
        assertEq(pv1.gameHash, pv0.gameHash, "gameHash unchanged");
    }

    /// @dev 验证 gameHash 公式（§4.1）可被独立重算——这是 finalize 里 BadGameHash 检查的
    ///      核心。用 fixture 的字段按公式重算，证明公式与 guest 侧一致（依赖 PROGRAM_VKEY）。
    function test_gameHash_formula_documented() public {
        (HahaDecode.PublicValues memory pv,) = HahaDecode.decodePublicValues(_h81());
        // 公式（§4.1）。vkey 取自当前 v1.2 fixture，不是冻结值。
        bytes32 vkey = vm.parseBytes32(vm.readLine("../prover/fixtures/h81.vkey"));
        bytes32 computed = keccak256(
            abi.encode(
                C.DOMAIN_GAME,
                pv.chainId,
                pv.chain,
                pv.height,
                pv.seed,
                pv.modelHash,
                vkey,
                pv.stateRoot,
                pv.actionsHash,
                pv.score,
                pv.length,
                pv.steps,
                pv.outcome,
                pv.fatal
            )
        );
        assertEq(computed, pv.gameHash, "gameHash recomputed independently matches guest");
    }
}
