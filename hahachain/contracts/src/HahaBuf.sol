// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @notice Growable byte buffer for on-chain SVG / JSON assembly.
/// @dev Appends are word copies. The caller finishes once; the buffer is then a string.
abstract contract HahaBuf {
    struct Buf {
        bytes data;
        uint256 len;
    }

    function _buf(uint256 cap) internal pure returns (Buf memory b) {
        // +32 so word-sized copies never write past the allocation.
        b.data = new bytes(cap + 32);
    }

    function _need(Buf memory b, uint256 addn) internal pure {
        uint256 need = b.len + addn;
        if (need + 32 <= b.data.length) return;
        uint256 ncap = b.data.length * 2;
        if (ncap < need + 32) ncap = need + 32;
        bytes memory nd = new bytes(ncap);
        uint256 n = b.len;
        bytes memory od = b.data;
        // slither-disable-next-line assembly
        assembly ("memory-safe") {
            let dst := add(nd, 32)
            let src := add(od, 32)
            for { let i := 0 } lt(i, n) { i := add(i, 32) } {
                mstore(add(dst, i), mload(add(src, i)))
            }
        }
        b.data = nd;
    }

    function _raw(Buf memory b, bytes memory s) internal pure {
        uint256 n = s.length;
        if (n == 0) return;
        _need(b, n);
        uint256 off = b.len;
        bytes memory dst = b.data;
        // slither-disable-next-line assembly
        assembly ("memory-safe") {
            let d := add(add(dst, 32), off)
            let src := add(s, 32)
            for { let i := 0 } lt(i, n) { i := add(i, 32) } {
                mstore(add(d, i), mload(add(src, i)))
            }
        }
        b.len = off + n;
    }

    function _s(Buf memory b, string memory s) internal pure {
        _raw(b, bytes(s));
    }

    function _ch(Buf memory b, bytes1 c) internal pure {
        _need(b, 1);
        b.data[b.len] = c;
        unchecked {
            b.len += 1;
        }
    }

    function _u(Buf memory b, uint256 v) internal pure {
        if (v == 0) {
            _ch(b, 0x30);
            return;
        }
        uint256 x = v;
        uint256 digits;
        while (x != 0) {
            unchecked {
                digits++;
                x /= 10;
            }
        }
        bytes memory tmp = new bytes(digits);
        x = v;
        for (uint256 i = digits; i != 0;) {
            unchecked {
                i--;
            }
            tmp[i] = bytes1(uint8(48 + (x % 10)));
            x /= 10;
        }
        _raw(b, tmp);
    }

    /// @dev Zero-pad on the left when `v` has fewer than `width` digits.
    function _uPad(Buf memory b, uint256 v, uint256 width) internal pure {
        uint256 x = v;
        uint256 digits = v == 0 ? 1 : 0;
        while (x != 0) {
            unchecked {
                digits++;
                x /= 10;
            }
        }
        while (digits < width) {
            _ch(b, 0x30);
            unchecked {
                digits++;
            }
        }
        _u(b, v);
    }

    /// @dev Write `t` tenths as a one-decimal number (80.8, 216.0).
    function _tenths(Buf memory b, uint256 t) internal pure {
        _u(b, t / 10);
        _ch(b, 0x2e);
        _ch(b, bytes1(uint8(48 + (t % 10))));
    }

    function _hexByte(Buf memory b, uint8 v) internal pure {
        _ch(b, _nib(v >> 4));
        _ch(b, _nib(v & 0x0f));
    }

    function _nib(uint8 v) internal pure returns (bytes1) {
        return v < 10 ? bytes1(uint8(0x30 + v)) : bytes1(uint8(0x61 + v - 10));
    }

    function _finish(Buf memory b) internal pure returns (string memory s) {
        bytes memory d = b.data;
        uint256 n = b.len;
        // slither-disable-next-line assembly
        assembly ("memory-safe") {
            mstore(d, n)
            s := d
        }
    }
}
