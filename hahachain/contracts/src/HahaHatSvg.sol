// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {Base64} from "@openzeppelin/contracts/utils/Base64.sol";
import {HahaBuf} from "./HahaBuf.sol";
import {HahaConstants as C} from "./HahaConstants.sol";
import {HahaHatCatalog} from "./HahaHatTable.sol";
import {HahaHatCopy} from "./HahaHatCopy.sol";
import {HahaTypes as T} from "./HahaTypes.sol";

/// @title HahaHatSvg
/// @notice SVG and JSON assembly for one proven HAT.
/// @dev Split from HahaChainRenderer so each runtime stays under the 24KB limit.
///      Created once from the renderer constructor. No admin.
contract HahaHatSvg is HahaBuf {

    string internal constant MID = ' text-anchor="middle"';
    string internal constant END = ' text-anchor="end"';
    string internal constant MONO = ' text-anchor="end" class="m"';

    // 12×12 sprites, two pixels per byte (high nibble first). Palette indexes: see `_pixFill`.
    // Generated from the hat_v0 / art.py gold dog and food tiles (one coat; fur index is not a trait).
    bytes internal constant _HEAD_U =
        hex"001000000100012100001210012111111210001222222100001212212100001122221100000124421000000016610000000000000000000122231000000122231000000122231000";
    bytes internal constant _HEAD_R =
        hex"000000000000000001110000000011221100111122222210222125112110222122246610222122244100333012211000111001100000000000000000000000000000000000000000";
    bytes internal constant _HEAD_D =
        hex"000122231000000122231000000122231000001111111100012222222210012212212210012222222210011122221110000124421000000016610000000000000000000000000000";
    bytes internal constant _HEAD_L =
        hex"000000000000000011100000001122110000012222221111011211521222016642221222001442221222000112210333000001100111000000000000000000000000000000000000";
    bytes internal constant _FOOD =
        hex"000000000000011100001110175510015571175511115571015566665510001566665100001566665100015566665510175511115571175510015571011100001110000000000000";


    function image(
        uint256 height,
        T.Header memory hd,
        bytes memory body,
        bool vaulted,
        bytes memory obstacles,
        uint256 points,
        uint8 scoreTier_,
        uint8 traitTier_,
        uint8[11] memory tagBits,
        uint8 tagCount
    ) external pure returns (string memory) {
        return _svg(height, hd, body, vaulted, obstacles, points, scoreTier_, traitTier_, tagBits, tagCount);
    }

    function meta(
        uint256 height,
        T.Header memory hd,
        string memory svg,
        bool vaulted,
        uint256 points,
        uint8 scoreTier_,
        uint8 traitTier_,
        uint8[11] memory tagBits,
        uint8 tagCount
    ) external pure returns (string memory) {
        return _json(height, hd, svg, vaulted, points, scoreTier_, traitTier_, tagBits, tagCount);
    }

    function _svg(
        uint256 height,
        T.Header memory hd,
        bytes memory body,
        bool vaulted,
        bytes memory obstacles,
        uint256 points,
        uint8 scoreTier_,
        uint8 traitTier_,
        uint8[11] memory tagBits,
        uint8 tagCount
    ) internal pure returns (string memory) {
        Buf memory b = _buf(28672);
        uint256 pts = points;
        uint8 st = scoreTier_;
        uint8 tt = traitTier_;
        (uint8 face, uint8 hx, uint8 hy, bool headOk) = _facing(body);
        bool hasFood = hd.finalFood < 1024;

        _s(
            b,
            '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="1760" viewBox="0 0 600 880" shape-rendering="geometricPrecision"><defs>'
        );
        _s(
            b,
            "<style>text{font-family:'Noto Sans CJK SC',sans-serif}text.m{font-family:ui-monospace,monospace}</style>"
        );
        _s(
            b,
            '<pattern id="chk" width="2" height="2" patternUnits="userSpaceOnUse" patternTransform="scale(12)">'
        );
        _s(b, '<rect width="1" height="1" fill="#100e0c"/><rect x="1" y="1" width="1" height="1" fill="#100e0c"/>');
        _s(
            b,
            '<rect x="1" y="0" width="1" height="1" fill="#1c1814"/><rect x="0" y="1" width="1" height="1" fill="#1c1814"/></pattern>'
        );
        _symbol(b, _headId(face), _headGrid(face));
        if (hasFood) _symbol(b, "food", _FOOD);
        _s(b, "</defs>");

        _s(b, '<rect width="600" height="880" fill="#000000"/>');
        _s(b, '<rect x="8" y="8" width="584" height="864" rx="10" fill="#0c0c0c" stroke="');
        _s(b, _scoreColor(st));
        _s(b, '" stroke-width="3"/><rect x="14" y="14" width="572" height="852" rx="6" fill="none" stroke="');
        _s(b, _scoreShadow(st));
        _s(b, '" stroke-width="1"/>');

        _tx(b, 28, 42, "#ffd56a", "20", "700", "");
        _s(b, "HAHA CHAIN");
        _txEnd(b);
        _tx(b, 188, 42, "#f5c542", "13", "700", "");
        _s(b, "HAT ");
        _raw(b, hex"c2b7");
        _s(b, " HahaAgent v6");
        _txEnd(b);
        _tx(b, 572, 40, "#f6f1e7", "15", "700", ' text-anchor="end"');
        _s(b, unicode"区块 #");
        _uPad(b, height, 5);
        _s(b, " BLOCK");
        _txEnd(b);

        _tx(b, 28, 64, "#c4b5a0", "12", "700", "");
        if (height <= 1) {
            _s(b, unicode"创世 GENESIS");
        } else {
            _s(b, unicode"上一块 #");
            _uPad(b, height - 1, 5);
            _s(b, " PREV");
        }
        _txEnd(b);
        _tx(b, 168, 64, "#f5c542", "12", "700", "");
        _raw(b, hex"e29480e296b6");
        _txEnd(b);
        _tx(b, 188, 64, "#ffd56a", "12", "700", "");
        _s(b, unicode"区块 #");
        _uPad(b, height, 5);
        _s(b, " BLOCK");
        _txEnd(b);
        _tx(b, 330, 64, "#f5c542", "12", "700", "");
        _raw(b, hex"e29480e296b6");
        _txEnd(b);
        _tx(b, 348, 64, "#c4b5a0", "12", "700", "");
        _s(b, unicode"下一块 #");
        _uPad(b, height + 1, 5);
        _s(b, " NEXT");
        _txEnd(b);

        _s(b, '<rect x="96" y="74" width="408" height="408" fill="#24180f" stroke="#8a6a28" stroke-width="2"/>');
        _s(b, '<rect x="108" y="86" width="384" height="384" fill="url(#chk)"/>');

        if (obstacles.length != 0) {
            _s(b, '<path d="');
            _obsPath(b, obstacles);
            _s(b, '" fill="#2c2833" stroke="#3d3848" stroke-width="0.6"/>');
        }
        _snake(b, body);
        if (hasFood) {
            uint256 fx = uint256(hd.finalFood) & 31;
            uint256 fy = uint256(hd.finalFood) >> 5;
            _use(b, "food", 108 + 12 * fx, 86 + 12 * fy);
        }
        if (headOk) {
            _use(b, _headId(face), 108 + 12 * uint256(hx), 86 + 12 * uint256(hy));
        }

        _tx(b, 572, 506, hd.outcome == 4 ? "#9ddeaf" : "#ffb4a8", "14", "700", END);
        _s(b, HahaHatCopy.outcomeLine(hd.outcome));
        _txEnd(b);

        _chips(b, hd.score, pts, st, tt);
        _footer(b, height, hd, tagBits, tagCount);
        _s(b, "</svg>");
        return _finish(b);
    }

    function _chips(Buf memory b, uint16 score, uint256 pts, uint8 st, uint8 tt) internal pure {
        // Three chips only. No tag badges under the score. Text baseline y=506.
        _s(b, '<rect x="28" y="490" width="118" height="24" rx="6" fill="#f5c542"/>');
        _tx(b, 87, 506, "#17131c", "12", "800", MID);
        _s(b, unicode"分数 ");
        _u(b, score);
        _s(b, " SCORE");
        _txEnd(b);

        _s(b, '<rect x="154" y="490" width="108" height="24" rx="6" fill="');
        _s(b, _scoreColor(st));
        _s(b, '"/>');
        _tx(b, 208, 506, "#17131c", "12", "700", MID);
        _s(b, HahaHatCopy.scoreZh(st));
        _s(b, " ");
        _s(b, HahaHatCopy.scoreEn(st));
        _txEnd(b);

        _s(b, '<rect x="270" y="490" width="168" height="24" rx="6" fill="#141414" stroke="');
        _s(b, _traitColor(tt));
        _s(b, '" stroke-width="1.4"/>');
        _tx(b, 354, 506, _traitColor(tt), "12", "700", MID);
        _s(b, HahaHatCopy.traitZh(tt));
        _raw(b, hex"20c2b720");
        _u(b, pts);
        _s(b, unicode"点 ");
        _s(b, HahaHatCopy.traitEn(tt));
        _txEnd(b);
    }

    function _footer(
        Buf memory b,
        uint256 height,
        T.Header memory hd,
        uint8[11] memory tagBits,
        uint8 tagCount
    ) internal pure {
        uint256 rows = 11;
        if (uint256(tagCount) + 1 > rows) rows = uint256(tagCount) + 1;
        _s(b, '<line x1="304" y1="556" x2="304" y2="');
        _u(b, 568 + (rows - 1) * 16 + 6);
        _s(b, '" stroke="#3a3428" stroke-width="1"/>');

        _key(b, 568, unicode"高度", "HEIGHT");
        _uPad(b, height, 5);
        _kvEnd(b);
        _key(b, 584, unicode"种子", "SEED");
        _abbrHash(b, hd.seed);
        _kvEnd(b);
        _key(b, 600, unicode"区块哈希", "BLOCK HASH");
        _abbrOrDash(b, hd.blockHash);
        _kvEnd(b);
        _key(b, 616, unicode"对局哈希", "GAME HASH");
        _abbrOrDash(b, hd.gameHash);
        _kvEnd(b);
        _key(b, 632, unicode"状态根", "STATE ROOT");
        _abbrOrDash(b, hd.stateRoot);
        _kvEnd(b);
        _key(b, 648, unicode"模型哈希", "MODEL HASH");
        _abbrHash(b, C.MODEL_HASH);
        _kvEnd(b);
        _key(b, 664, unicode"矿工", "MINER");
        _abbrAddr(b, hd.miner);
        _kvEnd(b);
        _key(b, 680, unicode"工作量", "WORK");
        if (hd.winningShareHash == bytes32(0)) _raw(b, hex"e28094");
        else {
            _s(b, "log2 ");
            _u(b, _luckBits(hd.shareTarget, hd.winningShareHash));
        }
        _kvEnd(b);
        _key(b, 696, unicode"步数", "STEPS");
        _u(b, hd.steps);
        _s(b, "  ");
        _raw(b, hex"c2b7");
        _s(b, "  ");
        uint256 sec = uint256(hd.steps) / 4;
        _u(b, sec / 60);
        _ch(b, 0x3a);
        _uPad(b, sec % 60, 2);
        _s(b, "  ");
        _raw(b, hex"c2b7");
        _s(b, "  4/s");
        _kvEnd(b);
        _key(b, 712, unicode"长度", "LENGTH");
        _u(b, hd.length);
        _kvEnd(b);
        _key(b, 728, unicode"结果", "RESULT");
        _s(b, HahaHatCopy.outcomeLine(hd.outcome));
        _kvEnd(b);

        _tagColumn(b, tagBits, tagCount);
    }

    function _tagColumn(Buf memory b, uint8[11] memory tagBits, uint8 tagCount) internal pure {
        _tx(b, 316, 568, "#f5c542", "12", "700", "");
        _s(b, unicode"标签");
        _txEnd(b);
        _tx(b, 352, 568, "#8f8170", "9", "600", "");
        _s(b, "TAGS");
        _txEnd(b);
        _tx(b, 572, 568, "#8f8170", "11", "600", END);
        _u(b, tagCount);
        _s(b, unicode" 个标签 tags");
        _txEnd(b);
        for (uint8 i; i < tagCount; ++i) {
            _tagRow(b, 568 + (uint256(i) + 1) * 16, tagBits[i]);
        }
    }

    function _tagRow(Buf memory b, uint256 y, uint8 bit) internal pure {
        _tx(b, 316, y, "#f6f1e7", "12", "700", "");
        _s(b, HahaHatCatalog.zhOf(bit));
        _txEnd(b);
        _tx(b, 400, y, "#c4b5a0", "11", "600", "");
        _s(b, HahaHatCatalog.enOf(bit));
        _txEnd(b);
        _tx(b, 572, y, "#f6f1e7", "11", "700", MONO);
        _s(b, HahaHatCatalog.codeOf(bit));
        _txEnd(b);
    }

    function _key(Buf memory b, uint256 y, string memory zh, string memory en) internal pure {
        _tx(b, 28, y, "#f5c542", "12", "700", "");
        _s(b, zh);
        _txEnd(b);
        _tx(b, 86, y, "#8f8170", "9", "600", "");
        _s(b, en);
        _txEnd(b);
        _s(b, '<text x="148" y="');
        _u(b, y);
        _s(b, '" fill="#f6f1e7" font-size="13" font-weight="600" class="m">');
    }

    function _json(
        uint256 height,
        T.Header memory hd,
        string memory svg,
        bool vaulted,
        uint256 points,
        uint8 scoreTier_,
        uint8 traitTier_,
        uint8[11] memory tagBits,
        uint8 tagCount
    ) internal pure returns (string memory) {
        Buf memory b = _buf(49152);
        _s(b, '{"name":"HAT #');
        _uPad(b, height, 5);
        _s(b, '","description":"HahaChain HAT. Proven snake record.","image":"data:image/svg+xml;base64,');
        _s(b, Base64.encode(bytes(svg)));
        _s(b, '","attributes":[');
        _attrNum(b, "Height", height, true);
        _attrNum(b, "Score", hd.score, false);
        _attrNum(b, "Steps", hd.steps, false);
        _attrStr(b, "Outcome", HahaHatCopy.outcomeLine(hd.outcome), false);
        _s(b, ',{"trait_type":"Miner","value":"');
        _addrFull(b, hd.miner);
        _s(b, '"}');
        if (hd.winningShareHash == bytes32(0)) _attrStr(b, "Work (log2)", "-", false);
        else _attrNum(b, "Work (log2)", _luckBits(hd.shareTarget, hd.winningShareHash), false);
        _attrStr(b, "Proof Mode", hd.mode == 2 ? "onchain" : "zk", false);
        _s(b, ',{"trait_type":"Vaulted","value":');
        _s(b, vaulted ? "true" : "false");
        _s(b, "}");
        _attrStr(b, "Score Tier", HahaHatCopy.scoreEn(scoreTier_), false);
        _attrStr(b, "Trait Tier", HahaHatCopy.traitEn(traitTier_), false);
        _attrNum(b, "Trait Points", points, false);
        _s(b, ',{"trait_type":"Tags","value":');
        _codes(b, tagBits, tagCount);
        _s(b, '}');
        _s(b, ',{"trait_type":"First Of Kind","value":');
        _firstCodes(b, hd.firstTags);
        _s(b, "}]}");
        return _finish(b);
    }

    function _codes(Buf memory b, uint8[11] memory bits, uint8 n) internal pure {
        _ch(b, 0x5b);
        for (uint8 i; i < n; ++i) {
            if (i != 0) _ch(b, 0x2c);
            _ch(b, 0x22);
            _s(b, HahaHatCatalog.codeOf(bits[i]));
            _ch(b, 0x22);
        }
        _ch(b, 0x5d);
    }

    function _firstCodes(Buf memory b, uint256 tags) internal pure {
        _ch(b, 0x5b);
        bool any = false;
        for (uint8 i; i < 120; ++i) {
            if (tags & (uint256(1) << i) == 0) continue;
            string memory code = HahaHatCatalog.codeOf(i);
            if (bytes(code).length == 0) continue;
            if (any) _ch(b, 0x2c);
            any = true;
            _ch(b, 0x22);
            _s(b, code);
            _ch(b, 0x22);
        }
        _ch(b, 0x5d);
    }

    // ================= svg pieces =================

    function _symbol(Buf memory b, string memory id, bytes memory grid) internal pure {
        _s(b, '<symbol id="');
        _s(b, id);
        _s(b, '" viewBox="0 0 12 12" width="12" height="12">');
        for (uint256 r; r < 12; ++r) {
            uint256 c;
            while (c < 12) {
                uint8 col = _pix(grid, r * 12 + c);
                uint256 c2 = c + 1;
                while (c2 < 12 && _pix(grid, r * 12 + c2) == col) {
                    unchecked {
                        c2++;
                    }
                }
                if (col != 0) {
                    _s(b, '<rect x="');
                    _u(b, c);
                    _s(b, '" y="');
                    _u(b, r);
                    _s(b, '" width="');
                    _u(b, c2 - c);
                    _s(b, '" height="1" fill="');
                    _s(b, _pixFill(col));
                    _s(b, '"/>');
                }
                c = c2;
            }
        }
        _s(b, "</symbol>");
    }

    function _obsPath(Buf memory b, bytes memory obs) internal pure {
        for (uint256 i; i < obs.length; i += 2) {
            uint256 cell = (uint256(uint8(obs[i])) << 8) | uint8(obs[i + 1]);
            uint256 x = cell & 31;
            uint256 y = cell >> 5;
            _s(b, "M");
            _u(b, 109 + 12 * x);
            _ch(b, 0x20);
            _u(b, 87 + 12 * y);
            _s(b, "h10v10h-10z");
        }
    }

    function _snake(Buf memory b, bytes memory body) internal pure {
        // Walk the packed (x, y) bytes from the tail. Indexing by byte offset
        // avoids dividing the length and then multiplying that quotient.
        uint256 nbytes = body.length;
        if (nbytes < 2) return;
        if (nbytes % 2 == 1) nbytes -= 1;
        Buf memory p = _buf(nbytes * 8 + 64);
        bool any = false;
        uint256 off = nbytes;
        while (off != 0) {
            unchecked {
                off -= 2;
            }
            uint8 x = uint8(body[off]);
            uint8 y = uint8(body[off + 1]);
            if (x > 31 || y > 31) continue;
            _ch(p, any ? bytes1(uint8(0x4c)) : bytes1(uint8(0x4d))); // L or M
            any = true;
            _u(p, 114 + 12 * uint256(x));
            _ch(p, 0x20);
            _u(p, 92 + 12 * uint256(y));
        }
        if (!any) return;
        string memory d = _finish(p);
        _stroke(b, d, "#17131c", "9.44", "");
        _stroke(b, d, "#f4b928", "7.44", "");
        _stroke(b, d, "#b78b1e", "2.60", ' opacity="0.85"');
    }

    function _stroke(Buf memory b, string memory d, string memory color, string memory w, string memory extra)
        internal
        pure
    {
        _s(b, '<path d="');
        _s(b, d);
        _s(b, '" fill="none" stroke="');
        _s(b, color);
        _s(b, '" stroke-width="');
        _s(b, w);
        _s(b, '" stroke-linecap="round" stroke-linejoin="round"');
        _s(b, extra);
        _s(b, "/>");
    }

    function _use(Buf memory b, string memory id, uint256 x, uint256 y) internal pure {
        _s(b, '<use href="#');
        _s(b, id);
        _s(b, '" x="');
        _u(b, x);
        _s(b, '" y="');
        _u(b, y);
        _s(b, '" width="12" height="12"/>');
    }

    function _tx(
        Buf memory b,
        uint256 x,
        uint256 y,
        string memory fill,
        string memory size,
        string memory weight,
        string memory extra
    ) internal pure {
        _s(b, '<text x="');
        _u(b, x);
        _s(b, '" y="');
        _u(b, y);
        _s(b, '" fill="');
        _s(b, fill);
        _s(b, '" font-size="');
        _s(b, size);
        _s(b, '" font-weight="');
        _s(b, weight);
        _s(b, '"');
        if (bytes(extra).length != 0) _s(b, extra);
        _s(b, ">");
    }

    function _txEnd(Buf memory b) internal pure {
        _s(b, "</text>");
    }

    function _kvEnd(Buf memory b) internal pure {
        _s(b, "</text>");
    }

    function _abbrOrDash(Buf memory b, bytes32 h) internal pure {
        if (h == bytes32(0)) {
            _raw(b, hex"e28094");
            return;
        }
        _abbrHash(b, h);
    }

    function _abbrHash(Buf memory b, bytes32 h) internal pure {
        _s(b, "0x");
        for (uint256 i; i < 4; ++i) _hexByte(b, uint8(h[i]));
        _raw(b, hex"e280a6");
        for (uint256 i = 29; i < 32; ++i) _hexByte(b, uint8(h[i]));
    }

    function _abbrAddr(Buf memory b, address a) internal pure {
        if (a == address(0)) {
            _raw(b, hex"e28094");
            return;
        }
        bytes20 p = bytes20(a);
        _s(b, "0x");
        for (uint256 i; i < 4; ++i) _hexByte(b, uint8(p[i]));
        _raw(b, hex"e280a6");
        for (uint256 i = 17; i < 20; ++i) _hexByte(b, uint8(p[i]));
    }

    function _addrFull(Buf memory b, address a) internal pure {
        bytes20 p = bytes20(a);
        _s(b, "0x");
        for (uint256 i; i < 20; ++i) _hexByte(b, uint8(p[i]));
    }


    // ================= json pieces =================

    function _attrStr(Buf memory b, string memory key, string memory value, bool first) internal pure {
        if (!first) _ch(b, 0x2c);
        _s(b, '{"trait_type":"');
        _s(b, key);
        _s(b, '","value":"');
        _s(b, value);
        _s(b, '"}');
    }

    function _attrNum(Buf memory b, string memory key, uint256 value, bool first) internal pure {
        if (!first) _ch(b, 0x2c);
        _s(b, '{"trait_type":"');
        _s(b, key);
        _s(b, '","value":');
        _u(b, value);
        _s(b, "}");
    }

    // ================= small helpers =================

    function _facing(bytes memory body) internal pure returns (uint8 face, uint8 hx, uint8 hy, bool headOk) {
        face = 1;
        if (body.length < 2) return (face, 0, 0, false);
        uint8 x0 = uint8(body[0]);
        uint8 y0 = uint8(body[1]);
        headOk = x0 < 32 && y0 < 32;
        hx = x0;
        hy = y0;
        if (body.length < 4 || !headOk) return (face, hx, hy, headOk);
        int256 dx = int256(uint256(x0)) - int256(uint256(uint8(body[2])));
        int256 dy = int256(uint256(y0)) - int256(uint256(uint8(body[3])));
        if (dx == 0 && dy == -1) face = 0;
        else if (dx == 1 && dy == 0) face = 1;
        else if (dx == 0 && dy == 1) face = 2;
        else if (dx == -1 && dy == 0) face = 3;
    }

    function _luckBits(uint256 target, bytes32 winningShareHash) internal pure returns (uint256) {
        uint256 h = uint256(winningShareHash);
        if (h == 0 || h >= target) return 0;
        uint256 ratio = target / h;
        uint256 len;
        while (ratio > 0) {
            unchecked {
                len++;
                ratio >>= 1;
            }
        }
        return len;
    }

    function _pix(bytes memory g, uint256 i) internal pure returns (uint8) {
        uint8 v = uint8(g[i >> 1]);
        return (i & 1) == 0 ? v >> 4 : v & 0x0f;
    }

    function _pixFill(uint8 c) internal pure returns (string memory) {
        if (c == 1) return "#17131c";
        if (c == 2) return "#f4b928";
        if (c == 3) return "#b78a1e";
        if (c == 4) return "#fff0b3";
        if (c == 5) return "#fbf7ee";
        if (c == 6) return "#f08da0";
        return "#f5c542";
    }

    function _headId(uint8 face) internal pure returns (string memory) {
        if (face == 0) return "head-u";
        if (face == 2) return "head-d";
        if (face == 3) return "head-l";
        return "head-r";
    }

    function _headGrid(uint8 face) internal pure returns (bytes memory) {
        if (face == 0) return _HEAD_U;
        if (face == 2) return _HEAD_D;
        if (face == 3) return _HEAD_L;
        return _HEAD_R;
    }

    function _scoreColor(uint8 tier) internal pure returns (string memory) {
        if (tier == 0) return "#c4a574";
        if (tier == 1) return "#d5dbe3";
        if (tier == 2) return "#f5c542";
        if (tier == 3) return "#7fe0e6";
        return "#d8f3ff";
    }

    function _scoreShadow(uint8 tier) internal pure returns (string memory) {
        if (tier == 0) return "#3a2a18";
        if (tier == 1) return "#2a2e33";
        if (tier == 2) return "#2a2208";
        if (tier == 3) return "#0c2a2c";
        return "#142028";
    }

    function _traitColor(uint8 tier) internal pure returns (string memory) {
        if (tier == 0) return "#ff8a3d";
        if (tier == 1) return "#9ddeaf";
        if (tier == 2) return "#f08da0";
        if (tier == 3) return "#f6f1e7";
        if (tier == 4) return "#ffd56a";
        return "#d8f3ff";
    }
}
