// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {Script, console2} from "forge-std/Script.sol";

import {HahaAgent} from "src/hahachain/HahaAgent.sol";
import {SSTORE2} from "src/hahachain/SSTORE2.sol";

/// @notice Deploys the SSTORE2 weights data contract, then HahaAgent. Key: DEPLOYER_PK.
contract DeployHahaAgent is Script {
    bytes32 internal constant MODEL_HASH = 0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550;

    function run() external returns (HahaAgent agent, address weightsData) {
        uint256 pk = vm.envUint("DEPLOYER_PK");
        bytes memory bin = vm.readFileBinary("hahachain-continued/weights/weights-int8.bin");
        require(keccak256(bin) == MODEL_HASH, "weights bin hash mismatch");

        vm.startBroadcast(pk);
        weightsData = SSTORE2.write(bin);
        agent = new HahaAgent(weightsData);
        vm.stopBroadcast();

        require(agent.weights() == weightsData, "weights addr");
        require(agent.modelHash() == MODEL_HASH, "model hash");
        require(weightsData.code.length == 20936, "weights len");

        console2.log("weights data contract", weightsData);
        console2.log("HahaAgent           ", address(agent));
        console2.log("modelHash           ");
        console2.logBytes32(MODEL_HASH);
    }
}
