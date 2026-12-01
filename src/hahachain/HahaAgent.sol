// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {SSTORE2} from "./SSTORE2.sol";

/// @title HahaAgent on-chain inference
/// @notice int8 neural network 153 -> 96 -> 56 -> 4. Bit-exact with hahachain-continued/infer_int.py.
contract HahaAgent {
    uint256 public constant IN_DIM = 153;
    uint256 public constant PARAMS = 20444;
    uint256 public constant MAX_STEPS = 12600;

    uint256 internal constant H1 = 96;
    uint256 internal constant H2 = 56;
    uint256 internal constant OUT = 4;
    uint256 internal constant SH = 24;
    int256 internal constant HALF = 1 << 23;

    uint256 internal constant WEIGHTS_LEN = 20936;
    uint256 internal constant OFF_M1 = 8;
    uint256 internal constant OFF_M2 = 16;
    uint256 internal constant OFF_W1 = 24;
    uint256 internal constant OFF_B1 = 14712;
    uint256 internal constant OFF_W2 = 15096;
    uint256 internal constant OFF_B2 = 20472;
    uint256 internal constant OFF_W3 = 20696;
    uint256 internal constant OFF_B3 = 20920;

    bytes32 public immutable modelHash;
    address public immutable weights;

    constructor(address weights_) {
        bytes32 mh = 0xd7751bf5d8dba193f4c13bd6740d05cfb11987ef60550be67cc6756c21276550;
        require(weights_.code.length == WEIGHTS_LEN, "HahaAgent: weights length");
        bytes memory data = new bytes(WEIGHTS_LEN);
        assembly ("memory-safe") {
            extcodecopy(weights_, add(data, 0x20), 0, WEIGHTS_LEN)
        }
        require(keccak256(data) == mh, "HahaAgent: model hash");
        modelHash = mh;
        weights = weights_;
    }

    /// @notice Runs one forward pass. `input` is 153 signed int8 packed into bytes.
    function infer(bytes calldata input) external view returns (int256, int256, int256, int256) {
        require(input.length == IN_DIM, "HahaAgent: input length");
        address w = weights;
        bytes memory data = new bytes(WEIGHTS_LEN);
        assembly ("memory-safe") {
            extcodecopy(w, add(data, 0x20), 0, WEIGHTS_LEN)
        }
        uint256 m1 = _readUint64(data, OFF_M1);
        uint256 m2 = _readUint64(data, OFF_M2);

        int256[H1] memory h1;
        for (uint256 j; j < H1; ++j) {
            int256 acc = _readInt32(data, OFF_B1 + j * 4);
            for (uint256 i; i < IN_DIM; ++i) {
                acc += _readInt8(data, OFF_W1 + j * IN_DIM + i) * _int8(uint8(input[i]));
            }
            h1[j] = _relu(acc, m1);
        }

        int256[H2] memory h2;
        for (uint256 j; j < H2; ++j) {
            int256 acc = _readInt32(data, OFF_B2 + j * 4);
            for (uint256 i; i < H1; ++i) {
                acc += _readInt8(data, OFF_W2 + j * H1 + i) * h1[i];
            }
            h2[j] = _relu(acc, m2);
        }

        int256[OUT] memory y;
        for (uint256 k; k < OUT; ++k) {
            int256 acc = _readInt32(data, OFF_B3 + k * 4);
            for (uint256 j; j < H2; ++j) {
                acc += _readInt8(data, OFF_W3 + k * H2 + j) * h2[j];
            }
            y[k] = acc;
        }
        return (y[0], y[1], y[2], y[3]);
    }

    function _relu(int256 acc, uint256 m) internal pure returns (int256) {
        if (acc <= 0) return 0;
        int256 v = (acc * int256(m) + HALF) >> SH;
        return v > 127 ? int256(127) : v;
    }

    function _int8(uint8 b) internal pure returns (int256) {
        return int256(int8(b));
    }

    function _readInt8(bytes memory data, uint256 off) internal pure returns (int256) {
        return _int8(uint8(data[off]));
    }

    function _readInt32(bytes memory data, uint256 off) internal pure returns (int256) {
        uint256 v = (uint256(uint8(data[off])) << 24)
            | (uint256(uint8(data[off + 1])) << 16)
            | (uint256(uint8(data[off + 2])) << 8)
            | uint256(uint8(data[off + 3]));
        return int256(int32(uint32(v)));
    }

    function _readUint64(bytes memory data, uint256 off) internal pure returns (uint256 v) {
        for (uint256 i; i < 8; ++i) {
            v = (v << 8) | uint256(uint8(data[off + i]));
        }
    }
}
