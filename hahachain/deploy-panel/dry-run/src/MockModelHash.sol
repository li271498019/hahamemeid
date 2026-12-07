// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @notice Local anvil stand-in. Etched at the production HahaAgent address so the
///         HahaChain constructor can read modelHash(). Never deploy this on BSC.
contract MockModelHash {
    function modelHash() external pure returns (bytes32) {
        return 0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550;
    }
}
