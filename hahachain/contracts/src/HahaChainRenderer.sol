// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {Base64} from "@openzeppelin/contracts/utils/Base64.sol";
import {HahaHatCatalog} from "./HahaHatTable.sol";
import {HahaHatSvg} from "./HahaHatSvg.sol";
import {HahaTypes as T} from "./HahaTypes.sol";

/// @notice Chain reads used to paint a proven HAT. `bodyOf` is the SSTORE2 final body only.
interface IHahaChainView {
    function headerOf(uint256 h) external view returns (T.Header memory);
    function bodyOf(uint256 h) external view returns (bytes memory);
    function ownerOf(uint256 tokenId) external view returns (address);
    // Names match HahaChain's public immutables.
    // slither-disable-next-line naming-convention
    function VAULT() external view returns (address);
    // slither-disable-next-line naming-convention
    function RENDERER() external view returns (address);
    // slither-disable-next-line naming-convention
    function TAGS() external view returns (address);
}

interface IHahaTagsView {
    function KEPT_MASK() external view returns (uint256);
    function traitPoints(uint256 bitmap) external pure returns (uint256);
    function weight(uint256 bit) external pure returns (uint8);
    function scoreTier(uint16 score) external pure returns (uint8);
    function traitTier(uint256 points) external pure returns (uint8);
}

/// @title HahaChainRenderer
/// @notice On-chain HAT tokenURI (JSON + SVG) for a proven height.
/// @dev Visual composition follows `hahachain/docs/b/hm25/src/hat_v0.py` (v0 card):
///      ink/gold frame, checker board, brick wall, obstacles re-derived from the seed
///      (`rules.new_game`), rounded snake from the stored body, 12×12 gold dog head and
///      food sprites, score chip, score tier, trait tier, up to six tag badges, footer.
///      v1.2 drops the PREV HASH row (`prevGameHash` is gone). Trait points sum frozen
///      SI weights only; `W_FEW_OBS` is SC and does not score.
///
///      Not stored on the body pointer, so not drawn: the action trail / heatmap
///      (`actionsPacked` is only in `GameProven`). The miner line is the address;
///      the `.ai` handle is not in the header. `BLOCK HASH` / `MINER` / `WORK` come
///      from the sealed header (`WORK` is `bitLength(shareTarget / winningShareHash)`,
///      the same figure as `HahaTags` P_LUCK).
///
///      Wiring: construct with the chain address, or with `address(0)` and call
///      `setChain` once from the deployer after HahaChain exists. That is the
///      CREATE path tests already use. A full CREATE2 redesign is not required.
///      SVG assembly lives in `HahaHatSvg`, created in this constructor, so both
///      runtimes stay under the 24KB limit.
contract HahaChainRenderer {
    address public chain;
    /// @notice Deployer, allowed to call `setChain` once when `chain` was left unset.
    address public immutable binder;
    HahaHatSvg public immutable painter;

    constructor(address chain_) {
        painter = new HahaHatSvg();
        if (chain_ == address(0)) {
            binder = msg.sender;
        } else {
            chain = chain_;
            binder = address(0);
        }
    }

    /// @notice Bind this renderer to the HahaChain that lists it as `RENDERER`. Once only.
    function setChain(address chain_) external {
        require(chain == address(0), "HahaChainRenderer: chain set");
        require(msg.sender == binder, "HahaChainRenderer: not binder");
        require(chain_.code.length != 0, "HahaChainRenderer: chain has no code");
        require(IHahaChainView(chain_).RENDERER() == address(this), "HahaChainRenderer: renderer mismatch");
        chain = chain_;
    }

    /// @notice ERC-721 tokenURI. Reverts for an unproven id, same as `HahaChain.tokenURI`.
    function tokenURI(uint256 tokenId) external view returns (string memory) {
        (string memory json,) = _render(tokenId);
        return string.concat("data:application/json;base64,", Base64.encode(bytes(json)));
    }

    /// @notice Raw SVG for a proven HAT. Reverts if the id is not proven.
    function svgOf(uint256 tokenId) external view returns (string memory svg) {
        (, svg) = _render(tokenId);
    }

    /// @notice Metadata JSON before the outer base64 wrap.
    function jsonOf(uint256 tokenId) external view returns (string memory json) {
        (json,) = _render(tokenId);
    }

    /// @notice Premium trait tier names. Cuts match HahaTags: 0 / 1–6 / 7–10 / 11–17 / 18–24 / ≥25.
    function traitTierName(uint256 points) external pure returns (string memory) {
        if (points == 0) return "Common";
        if (points <= 6) return "Uncommon";
        if (points <= 10) return "Rare";
        if (points <= 17) return "Epic";
        if (points <= 24) return "Legendary";
        return "Mythic";
    }

    function scoreTierName(uint16 score) external pure returns (string memory) {
        if (score < 30) return "Bronze";
        if (score < 50) return "Silver";
        if (score < 70) return "Gold";
        if (score < 90) return "Platinum";
        return "Diamond";
    }

    function codeOf(uint8 bit) external pure returns (string memory) {
        return HahaHatCatalog.codeOf(bit);
    }

    /// @notice Tags the card will list for `bitmap`, after the premium mask and the 11 cap.
    function topTags(uint256 bitmap) external view returns (uint8[11] memory bits, uint8 n, uint256 points) {
        IHahaTagsView t = IHahaTagsView(IHahaChainView(chain).TAGS());
        uint256 shown = bitmap & t.KEPT_MASK();
        points = t.traitPoints(shown);
        (bits, n) = _topTags(shown, t);
    }

    /// @notice Obstacles, first food, and opening heading for `seed`.
    /// @dev Same placement as `rules.new_game`: snake of length 3, then food, then 50–100 rocks.
    ///      `obstacles` is cell ids (`y << 5 | x`) packed big-endian, ascending.
    function deriveWorld(bytes32 seed)
        public
        pure
        returns (uint16 food0, uint8 nobs, uint8 heading, bytes memory obstacles)
    {
        food0 = 0xFFFF;
        heading = uint8(uint256(keccak256(abi.encodePacked(seed, "dir"))) % 4);
        // slither-disable-next-line uninitialized-local
        uint256[4] memory occ;
        (int256 dx, int256 dy) = _step((uint256(heading) + 2) % 4);
        for (uint256 seg; seg < 3; ++seg) {
            int256 x = int256(16) + dx * int256(seg);
            int256 y = int256(16) + dy * int256(seg);
            _set(occ, (uint256(y) << 5) | uint256(x));
        }

        uint256 k = 0;
        for (uint256 attempt; attempt < 8192; ++attempt) {
            bytes32 dig = keccak256(abi.encodePacked(seed, "food", k));
            unchecked {
                k++;
            }
            uint8 x = uint8(dig[0]) % 32;
            uint8 y = uint8(dig[1]) % 32;
            uint256 cell = (uint256(y) << 5) | x;
            if (!_has(occ, cell)) {
                food0 = uint16(cell);
                _set(occ, cell);
                break;
            }
        }

        uint256 n = 50 + (uint256(keccak256(abi.encodePacked(seed, "nobs"))) % 51);
        // slither-disable-next-line uninitialized-local
        uint16[100] memory cells;
        uint256 placed = 0;
        uint256 i = 0;
        while (placed < n) {
            require(i < 2e5, "HahaChainRenderer: obstacles");
            bytes32 dig = keccak256(abi.encodePacked(seed, "obstacle", i));
            unchecked {
                i++;
            }
            uint8 x = uint8(dig[0]) % 32;
            uint8 y = uint8(dig[1]) % 32;
            if (x >= 15 && x <= 17 && y >= 15 && y <= 17) continue;
            uint256 cell = (uint256(y) << 5) | x;
            if (_has(occ, cell)) continue;
            _set(occ, cell);
            cells[placed] = uint16(cell);
            unchecked {
                placed++;
            }
        }
        for (uint256 a = 1; a < placed; ++a) {
            uint16 key = cells[a];
            uint256 j = a;
            while (j > 0 && cells[j - 1] > key) {
                cells[j] = cells[j - 1];
                unchecked {
                    j--;
                }
            }
            cells[j] = key;
        }
        obstacles = new bytes(placed * 2);
        for (uint256 a; a < placed; ++a) {
            obstacles[2 * a] = bytes1(uint8(cells[a] >> 8));
            obstacles[2 * a + 1] = bytes1(uint8(cells[a]));
        }
        nobs = uint8(placed);
    }

    // ================= render =================

    function _render(uint256 tokenId) internal view returns (string memory json, string memory svg) {
        (T.Header memory hd, bytes memory body, bool vaulted) = _load(tokenId);
        (,,, bytes memory obstacles) = deriveWorld(hd.seed);
        IHahaTagsView t = IHahaTagsView(IHahaChainView(chain).TAGS());
        uint256 shown = hd.tags & t.KEPT_MASK();
        uint256 pts = t.traitPoints(shown);
        uint8 st = t.scoreTier(hd.score);
        uint8 tt = t.traitTier(pts);
        (uint8[11] memory tagBits, uint8 tagCount) = _topTags(shown, t);
        svg = painter.image(tokenId, hd, body, vaulted, obstacles, pts, st, tt, tagBits, tagCount);
        json = painter.meta(tokenId, hd, svg, vaulted, pts, st, tt, tagBits, tagCount);
    }

    /// @notice Up to 11 kept tags, highest weight first, then lowest bit.
    function _topTags(uint256 bitmap, IHahaTagsView tags)
        internal
        pure
        returns (uint8[11] memory out, uint8 n)
    {
        uint8[58] memory bits;
        uint8 total;
        for (uint256 b; b < 120; ++b) {
            if ((bitmap & (uint256(1) << b)) == 0) continue;
            if (total == 58) break;
            bits[total] = uint8(b);
            unchecked {
                ++total;
            }
        }
        for (uint8 i = 1; i < total; ++i) {
            uint8 key = bits[i];
            uint8 kw = tags.weight(key);
            uint8 j = i;
            while (j > 0) {
                uint8 prev = bits[j - 1];
                uint8 pw = tags.weight(prev);
                if (pw > kw || (pw == kw && prev < key)) break;
                bits[j] = prev;
                unchecked {
                    --j;
                }
            }
            bits[j] = key;
        }
        n = total > 11 ? 11 : total;
        for (uint8 i; i < n; ++i) out[i] = bits[i];
    }

    function _load(uint256 tokenId)
        internal
        view
        returns (T.Header memory hd, bytes memory body, bool vaulted)
    {
        require(chain != address(0), "HahaChainRenderer: chain unset");
        IHahaChainView c = IHahaChainView(chain);
        require(c.RENDERER() == address(this), "HahaChainRenderer: renderer mismatch");
        hd = c.headerOf(tokenId);
        require(hd.proven, "HahaChainRenderer: unproven");
        body = c.bodyOf(tokenId);
        vaulted = c.ownerOf(tokenId) == c.VAULT();
    }

    function _step(uint256 dir) internal pure returns (int256 dx, int256 dy) {
        if (dir == 0) return (0, -1);
        if (dir == 1) return (1, 0);
        if (dir == 2) return (0, 1);
        return (-1, 0);
    }

    function _set(uint256[4] memory m, uint256 i) internal pure {
        m[i >> 8] |= uint256(1) << (i & 255);
    }

    function _has(uint256[4] memory m, uint256 i) internal pure returns (bool) {
        return m[i >> 8] & (uint256(1) << (i & 255)) != 0;
    }

}
