// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @title HahaRunEncode
/// @notice 153-input heading-frame encoder. Reference `encode` from
///         `hahachain/prover/lib/src/game.rs` (not `encode_fast`). The two are
///         defined to return the same bytes; this one keeps no BFS scratch.
/// @dev Separate contract so the runner runtime stays under EIP-170. Created by
///      `HahaChainRunner`'s constructor. Pure: anyone may call it.
contract HahaRunEncode {
    uint8 internal constant G_OBSTACLE = 1;
    uint8 internal constant G_FOOD = 2;
    uint8 internal constant G_BODY = 3;

    /// @notice Pack 153 signed int8 observations, the `HahaAgent.infer` payload.
    /// @dev `grid` is 1024 cells (0 empty, 1 obstacle, 2 food, 3 body). `body` is
    ///      head-first cell indexes. `food` is -1 when the board has no food.
    function encode(
        bytes calldata grid,
        uint16[] calldata body,
        uint8 heading,
        int32 food,
        uint32 drySteps,
        int16 lastRel
    ) external pure returns (bytes memory obs) {
        require(grid.length == 1024, "HahaRunEncode: grid");
        require(body.length >= 2, "HahaRunEncode: body");
        obs = new bytes(153);

        uint256 head = body[0];
        int256 hx = int256(head & 31);
        int256 hy = int256(head >> 5);
        uint256 length = body.length;
        uint256 tail = body[length - 1];

        int16[] memory age = new int16[](1024);
        for (uint256 i; i < 1024; ) {
            age[i] = -1;
            unchecked {
                ++i;
            }
        }
        for (uint256 s; s < length; ) {
            age[body[s]] = int16(uint16(s));
            unchecked {
                ++s;
            }
        }

        uint256 k;
        for (int256 cy = -4; cy <= 4; ++cy) {
            for (int256 cx = -4; cx <= 4; ++cx) {
                (int256 ox, int256 oy) = _fromHeading(cx, cy, heading);
                _set(obs, k, _classify(grid, age, length, hx + ox, hy + oy));
                unchecked {
                    ++k;
                }
            }
        }
        require(k == 81, "HahaRunEncode: vision");

        for (int256 gy = -4; gy < 4; ++gy) {
            for (int256 gx = -4; gx < 4; ++gx) {
                int256 blocked;
                bool hasFood;
                for (int256 ly; ly < 4; ++ly) {
                    for (int256 lx; lx < 4; ++lx) {
                        (int256 ox, int256 oy) = _fromHeading(gx * 4 + lx, gy * 4 + ly, heading);
                        int256 x = hx + ox;
                        int256 y = hy + oy;
                        if (x < 0 || y < 0 || x >= 32 || y >= 32) {
                            unchecked {
                                ++blocked;
                            }
                            continue;
                        }
                        uint8 v = uint8(grid[uint256((uint256(y) << 5) | uint256(x))]);
                        if (v == G_FOOD) hasFood = true;
                        else if (v == G_OBSTACLE || v == G_BODY) {
                            unchecked {
                                ++blocked;
                            }
                        }
                    }
                }
                _set(obs, k, hasFood ? int256(127) : -(blocked * 127 / 16));
                unchecked {
                    ++k;
                }
            }
        }
        require(k == 145, "HahaRunEncode: coarse");

        if (food < 0) {
            _set(obs, 145, 0);
            _set(obs, 146, 0);
        } else {
            uint256 f = uint256(uint32(food));
            (int256 cdx, int256 cdy) = _toHeading(int256(f & 31) - hx, int256(f >> 5) - hy, heading);
            _set(obs, 145, cdx * 127 / 31);
            _set(obs, 146, cdy * 127 / 31);
        }

        uint8[3] memory rels = [uint8(3), 0, 1];
        for (uint256 j; j < 3; ) {
            uint8 a = (heading + rels[j]) & 3;
            (int256 dx, int256 dy) = _dir(a);
            uint256 n = _floodCount(grid, hx + dx, hy + dy, 64, tail);
            _set(obs, 147 + j, int256(n * 127 / 64));
            unchecked {
                ++j;
            }
        }
        _set(obs, 150, _canReachTail(grid, head, tail));
        uint256 dryQ = drySteps / 2;
        if (dryQ > 127) dryQ = 127;
        _set(obs, 151, int256(dryQ));
        _set(obs, 152, int256(lastRel));
    }

    function _classify(bytes calldata grid, int16[] memory age, uint256 length, int256 x, int256 y)
        private
        pure
        returns (int256)
    {
        if (x < 0 || y < 0 || x >= 32 || y >= 32) return -112;
        uint256 cell = (uint256(y) << 5) | uint256(x);
        int16 seg = age[cell];
        if (seg >= 0) return _bodyCode(uint256(uint16(seg)), length);
        uint8 v = uint8(grid[cell]);
        if (v == G_OBSTACLE) return -112;
        if (v == G_FOOD) return 127;
        return 0;
    }

    /// @dev Head/neck -127, the segment beside the tail -48, the tail 0.
    function _bodyCode(uint256 index, uint256 length) private pure returns (int256) {
        if (index + 1 == length) return 0;
        if (length <= 3 || index <= 1) return -127;
        return -127 + int256((index - 1) * 79) / int256(length - 3);
    }

    function _fromHeading(int256 cx, int256 cy, uint8 heading) private pure returns (int256, int256) {
        uint8 h = heading & 3;
        if (h == 0) return (cx, cy);
        if (h == 1) return (-cy, cx);
        if (h == 2) return (-cx, -cy);
        return (cy, -cx);
    }

    function _toHeading(int256 ox, int256 oy, uint8 heading) private pure returns (int256, int256) {
        uint8 h = heading & 3;
        if (h == 0) return (ox, oy);
        if (h == 1) return (oy, -ox);
        if (h == 2) return (-ox, -oy);
        return (-oy, ox);
    }

    /// @dev 0 up, 1 right, 2 down, 3 left. y grows downward.
    function _dir(uint8 a) private pure returns (int256 dx, int256 dy) {
        if (a == 0) return (0, -1);
        if (a == 1) return (1, 0);
        if (a == 2) return (0, 1);
        return (-1, 0);
    }

    /// @dev Level-order BFS. The count is min(component, cap); visit order does not change it.
    function _floodCount(bytes calldata grid, int256 sx, int256 sy, uint256 cap, uint256 tail)
        private
        pure
        returns (uint256)
    {
        if (sx < 0 || sy < 0 || sx >= 32 || sy >= 32) return 0;
        uint256 start = (uint256(sy) << 5) | uint256(sx);
        uint8 g = uint8(grid[start]);
        if (g == G_OBSTACLE) return 0;
        if (g == G_BODY && start != tail) return 0;
        return _bfs(grid, start, cap, tail, false);
    }

    /// @dev 127 if the tail is dequeued or marked before the cap cuts the search, else 0.
    function _canReachTail(bytes calldata grid, uint256 head, uint256 tail) private pure returns (int256) {
        uint256 n = _bfs(grid, head, 128, tail, true);
        return n == 127 ? int256(127) : int256(0);
    }

    /// @dev `stopAtTail` returns 127 on a hit and 0 on a miss. Otherwise returns the seen count.
    ///      Neighbour order is up, right, down, left, matching `DIRS` in game.rs.
    function _bfs(bytes calldata grid, uint256 start, uint256 cap, uint256 tail, bool stopAtTail)
        private
        pure
        returns (uint256)
    {
        uint256[32] memory seen;
        uint16[] memory q = new uint16[](cap);
        _mark(seen, start);
        q[0] = uint16(start);
        uint256 nseen = 1;
        uint256 fs;
        uint256 fe = 1;
        while (fs < fe && nseen < cap) {
            uint256 neStart = fe;
            uint256 ne = fe;
            bool stop;
            for (uint256 qi = fs; qi < fe && !stop; ) {
                uint256 cell = q[qi];
                if (stopAtTail && cell == tail) return 127;
                int256 x = int256(cell & 31);
                int256 y = int256(cell >> 5);
                for (uint8 d; d < 4; ) {
                    (int256 dx, int256 dy) = _dir(d);
                    int256 nx = x + dx;
                    int256 ny = y + dy;
                    if (nx >= 0 && ny >= 0 && nx < 32 && ny < 32) {
                        uint256 nc = (uint256(ny) << 5) | uint256(nx);
                        if (!_marked(seen, nc)) {
                            uint8 v = uint8(grid[nc]);
                            if (v != G_OBSTACLE && !(v == G_BODY && nc != tail)) {
                                _mark(seen, nc);
                                unchecked {
                                    ++nseen;
                                }
                                q[ne] = uint16(nc);
                                unchecked {
                                    ++ne;
                                }
                                if (nseen >= cap) {
                                    stop = true;
                                    break;
                                }
                            }
                        }
                    }
                    unchecked {
                        ++d;
                    }
                }
                unchecked {
                    ++qi;
                }
            }
            fs = neStart;
            fe = ne;
        }
        if (stopAtTail) return _marked(seen, tail) ? 127 : 0;
        return nseen < cap ? nseen : cap;
    }

    function _marked(uint256[32] memory seen, uint256 i) private pure returns (bool) {
        return (seen[i >> 5] >> (i & 31)) & 1 == 1;
    }

    function _mark(uint256[32] memory seen, uint256 i) private pure {
        seen[i >> 5] |= uint256(1) << (i & 31);
    }

    function _set(bytes memory obs, uint256 i, int256 v) private pure {
        obs[i] = bytes1(uint8(int8(v)));
    }
}
