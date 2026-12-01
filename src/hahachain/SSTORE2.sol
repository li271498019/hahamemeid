// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @notice Minimal SSTORE2: stores arbitrary bytes as a contract's runtime code.
library SSTORE2 {
    error DeployFailed();

    /// @notice Deploys `data` as the runtime code of a new contract.
    /// @dev The init code is `PUSH2 len; PUSH1 14; PUSH1 0; CODECOPY; PUSH2 len; PUSH1 0; RETURN`,
    ///      followed by `data` at offset 14. The deployed runtime code is exactly `data`.
    function write(bytes memory data) internal returns (address pointer) {
        uint256 len = data.length;
        require(len <= 0xffff, "SSTORE2: too large");
        bytes memory initcode = new bytes(len + 14);
        initcode[0] = 0x61;
        initcode[1] = bytes1(uint8(len >> 8));
        initcode[2] = bytes1(uint8(len & 0xff));
        initcode[3] = 0x60;
        initcode[4] = 0x0e;
        initcode[5] = 0x60;
        initcode[6] = 0x00;
        initcode[7] = 0x39;
        initcode[8] = 0x61;
        initcode[9] = bytes1(uint8(len >> 8));
        initcode[10] = bytes1(uint8(len & 0xff));
        initcode[11] = 0x60;
        initcode[12] = 0x00;
        initcode[13] = 0xf3;
        for (uint256 i; i < len; ++i) {
            initcode[i + 14] = data[i];
        }
        assembly ("memory-safe") {
            pointer := create(0, add(initcode, 0x20), mload(initcode))
        }
        if (pointer == address(0)) revert DeployFailed();
    }

    /// @notice Reads the full runtime code of `pointer` as bytes.
    function read(address pointer) internal view returns (bytes memory data) {
        uint256 len = pointer.code.length;
        data = new bytes(len);
        assembly ("memory-safe") {
            extcodecopy(pointer, add(data, 0x20), 0, len)
        }
    }
}
