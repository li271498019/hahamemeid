// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {Test} from "forge-std/Test.sol";

import {HahaAgent} from "src/hahachain/HahaAgent.sol";
import {SSTORE2} from "src/hahachain/SSTORE2.sol";

contract HahaAgentTest is Test {
    HahaAgent internal agent;
    bytes internal bin;
    address internal weightsAddr;
    string internal vectors;

    function setUp() public {
        bin = vm.readFileBinary("hahachain-continued/weights/weights-int8.bin");
        weightsAddr = SSTORE2.write(bin);
        agent = new HahaAgent(weightsAddr);
        vectors = vm.readFile("hahachain-continued/weights/test-vectors.json");
    }

    function test_constants() public view {
        assertEq(agent.IN_DIM(), 153);
        assertEq(agent.PARAMS(), 20444);
        assertEq(agent.MAX_STEPS(), 12600);
        assertEq(agent.modelHash(), 0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550);
    }

    function test_weightsCodeMatchesBin() public view {
        assertEq(weightsAddr.code.length, 20936);
        bytes memory readBack = SSTORE2.read(weightsAddr);
        assertEq(readBack, bin);
        assertEq(keccak256(readBack), agent.modelHash());
        assertEq(agent.weights(), weightsAddr);
    }

    function test_vectors8_matchPythonBitExact() public view {
        for (uint256 c; c < 8; ++c) {
            string memory base = string.concat(".cases[", vm.toString(c), "]");
            int256[] memory inputArr = vm.parseJsonIntArray(vectors, string.concat(base, ".input"));
            int256[] memory logits = vm.parseJsonIntArray(vectors, string.concat(base, ".logits"));
            int256 action = vm.parseJsonInt(vectors, string.concat(base, ".action"));

            (int256 l0, int256 l1, int256 l2, int256 l3) = agent.infer(_toBytes(inputArr));
            assertEq(l0, logits[0]);
            assertEq(l1, logits[1]);
            assertEq(l2, logits[2]);
            assertEq(l3, logits[3]);

            int256 best = l0;
            uint256 ai;
            if (l1 > best) {
                best = l1;
                ai = 1;
            }
            if (l2 > best) {
                best = l2;
                ai = 2;
            }
            if (l3 > best) {
                best = l3;
                ai = 3;
            }
            assertEq(int256(ai), action);
        }
    }

    function test_badSH_reverts() public {
        bytes memory bad = bin;
        bad[5] = 0x19; // SH = 25 instead of 24
        address wa = SSTORE2.write(bad);
        vm.expectRevert("HahaAgent: model hash");
        new HahaAgent(wa);
    }

    function test_corruptedWeights_revert() public {
        bytes memory bad = bin;
        bad[bad.length - 1] = bytes1(uint8(bad[bad.length - 1]) ^ 0xff);
        address wa = SSTORE2.write(bad);
        vm.expectRevert("HahaAgent: model hash");
        new HahaAgent(wa);
    }

    function test_wrongWeightsLength_reverts() public {
        bytes memory short = new bytes(100);
        address wa = SSTORE2.write(short);
        vm.expectRevert("HahaAgent: weights length");
        new HahaAgent(wa);
    }

    function test_inputLength_reverts() public {
        bytes memory bad = new bytes(1);
        vm.expectRevert("HahaAgent: input length");
        agent.infer(bad);
    }

    function _toBytes(int256[] memory arr) internal pure returns (bytes memory out) {
        out = new bytes(arr.length);
        for (uint256 i; i < arr.length; ++i) {
            out[i] = bytes1(uint8(uint256(arr[i])));
        }
    }
}
