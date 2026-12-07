// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @notice Minimal interface of the deployed HahaAgent v6 model contract.
/// @dev Deployed at 0x5EbfAAB62168C4349391ba8c3285320A906dD026.
interface IHahaAgent {
    function infer(bytes calldata input) external view returns (int256, int256, int256, int256);
    function modelHash() external view returns (bytes32);
}

/// @notice Minimal interface of the SP1 v6.1.0 Groth16 verifier.
/// @dev Deployed at 0xb69f2584CBcFf99a58C4e7002E8b89Af54a6f4e2. The real verifier's
///      `verifyProof` has NO return value and reverts on failure; a `returns (bool)`
///      declaration would make abi-decoding of the empty return data revert, breaking every
///      valid proof. Declare it as a void call and rely on revert-on-failure.
interface ISp1Verifier {
    function verifyProof(bytes32 vkey, bytes calldata publicValues, bytes calldata proof) external view;
}
