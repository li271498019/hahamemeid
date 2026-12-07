// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {stdJson} from "forge-std/StdJson.sol";
import {console} from "forge-std/console.sol";
import {HahaChainRenderer} from "../src/HahaChainRenderer.sol";
import {HahaConstants as C} from "../src/HahaConstants.sol";
import {HahaDecode} from "../src/HahaDecode.sol";
import {HahaHatSvg} from "../src/HahaHatSvg.sol";
import {HahaTypes as T} from "../src/HahaTypes.sol";
import {HahaChainTestBase} from "./HahaChainTestBase.sol";

/// @notice Premium HAT card: bilingual layout, 58-tag catalog, new trait cuts.
contract HahaChainRendererTest is HahaChainTestBase {
    using stdJson for string;

    function test_catalog_is_premium_58() public view {
        assertEq(renderer.codeOf(62), "H_GENESIS");
        assertEq(renderer.codeOf(63), "H_FOUNDER");
        assertEq(renderer.codeOf(54), "", "W_FEW_OBS removed");
        assertEq(renderer.codeOf(1), "", "S_1_9 removed");
        assertEq(tags.weight(5), 0, "S_70_89 removed");
        assertEq(tags.weight(62), 16);
        assertEq(tags.weight(63), 13);
        uint256 n;
        for (uint256 b; b < 120; ++b) {
            if ((tags.KEPT_MASK() & (uint256(1) << b)) != 0) n++;
        }
        assertEq(n, 58);
    }

    function test_trait_cuts() public view {
        assertEq(renderer.traitTierName(0), "Common");
        assertEq(renderer.traitTierName(1), "Uncommon");
        assertEq(renderer.traitTierName(6), "Uncommon");
        assertEq(renderer.traitTierName(7), "Rare");
        assertEq(renderer.traitTierName(10), "Rare");
        assertEq(renderer.traitTierName(11), "Epic");
        assertEq(renderer.traitTierName(17), "Epic");
        assertEq(renderer.traitTierName(18), "Legendary");
        assertEq(renderer.traitTierName(24), "Legendary");
        assertEq(renderer.traitTierName(25), "Mythic");
        assertEq(uint8(tags.traitTier(0)), 0);
        assertEq(uint8(tags.traitTier(16)), 3, "16 is epic");
        assertEq(uint8(tags.traitTier(13)), 3, "13 is epic");
        assertEq(renderer.scoreTierName(2), "Bronze");
        assertEq(renderer.scoreTierName(66), "Gold");
        assertEq(renderer.scoreTierName(80), "Platinum");
        assertEq(renderer.scoreTierName(93), "Diamond");
    }

    function test_height1_is_genesis_not_founder() public view {
        uint256 g = _tagsFor(1, 2, 5, 40, 3, 100, bytes32(uint256(1)));
        assertTrue((g & (uint256(1) << 62)) != 0, "genesis");
        assertTrue((g & (uint256(1) << 63)) == 0, "not founder");
        uint256 f = _tagsFor(7, 2, 5, 40, 3, 100, bytes32(uint256(1)));
        assertTrue((f & (uint256(1) << 63)) != 0, "founder");
        assertTrue((f & (uint256(1) << 62)) == 0, "not genesis");
    }

    function test_svg_layout_and_cap() public {
        uint256 id = _proveScore(2);
        string memory svg = renderer.svgOf(id);
        assertTrue(_has(svg, "HAHA CHAIN"));
        assertTrue(_has(svg, unicode"分数 2 SCORE"));
        assertTrue(_has(svg, unicode"创世"));
        assertTrue(_has(svg, "H_GENESIS"));
        assertFalse(_has(svg, unicode"奠基"));
        assertFalse(_has(svg, "GOLD COAT"));
        assertFalse(_has(svg, unicode"金毛"));
        assertFalse(_has(svg, unicode"哈哈链"));
        assertFalse(_has(svg, "PREV HASH"));
        assertTrue(_has(svg, unicode"标签"));
        assertTrue(_has(svg, unicode"个标签 tags"));
        assertTrue(_has(svg, unicode"高度"));
        assertTrue(_has(svg, "0x98bd5f74"));
        assertFalse(_has(svg, "0x98XZ"));

        (uint8[11] memory bits, uint8 n, uint256 pts) = renderer.topTags(chain.headerOf(id).tags);
        assertLe(n, 11);
        assertTrue(_has(svg, string.concat(vm.toString(n), unicode" 个标签")));
        assertTrue(_has(svg, string.concat(vm.toString(pts), unicode"点")));
        for (uint8 i; i < n; ++i) {
            assertTrue(_has(svg, renderer.codeOf(bits[i])));
        }

        // More than 11 kept bits still list 11.
        uint256 many = tags.KEPT_MASK();
        (, uint8 capped,) = renderer.topTags(many);
        assertEq(capped, 11);
    }

    function test_zero_tag_card_renders_empty_column() public view {
        uint8[11] memory none;
        T.Header memory hd;
        hd.score = 80;
        hd.length = 83;
        hd.steps = 1851;
        hd.outcome = 3;
        hd.seed = bytes32(uint256(0x1234));
        bytes memory body = hex"050510051105120512";
        (,,, bytes memory obs) = renderer.deriveWorld(hd.seed);
        string memory svg = renderer.painter().image(31, hd, body, false, obs, 0, 3, 0, none, 0);
        assertTrue(_has(svg, unicode"0 个标签 tags"));
        assertTrue(_has(svg, unicode"标签"));
        assertTrue(_has(svg, unicode"普通"));
        assertTrue(_has(svg, unicode"0点"));
        assertTrue(_has(svg, unicode"铂金"));
        assertTrue(_has(svg, "PLATINUM"));
        assertFalse(_has(svg, "H_GENESIS"));
        assertFalse(_has(svg, "H_FOUNDER"));
        assertFalse(_has(svg, "GOLD COAT"));
    }

    function test_fixture_cards_follow_tag_contract() public view {
        string memory raw = vm.readFile("../prover/fixtures/game-vectors/chain-1-32.json");
        _assertFixture(raw, 0, unicode"黄金", "GOLD");
        _assertFixture(raw, 6, unicode"青铜", "BRONZE");
        _assertFixture(raw, 30, unicode"铂金", "PLATINUM");
    }

    function test_unproven_reverts() public {
        vm.expectRevert(bytes("HahaChainRenderer: unproven"));
        renderer.svgOf(1);
        vm.expectRevert();
        chain.tokenURI(1);
    }

    function test_setChain_rejects_stranger() public {
        HahaChainRenderer fresh = new HahaChainRenderer(address(0));
        vm.prank(address(0xBEEF));
        vm.expectRevert(bytes("HahaChainRenderer: not binder"));
        fresh.setChain(address(chain));
        vm.expectRevert(bytes("HahaChainRenderer: renderer mismatch"));
        fresh.setChain(address(chain));
    }

    function test_deriveWorld_matches_rules_py() public view {
        (uint16 food0, uint8 nobs, uint8 heading, bytes memory obs) = renderer.deriveWorld(C.GENESIS_SEED);
        assertEq(food0, 687);
        assertEq(nobs, 65);
        assertEq(heading, 2);
        assertEq(keccak256(obs), hex"57ab95f4c8745dabcd18d4a8e339cf9ca71a4ee7596a135e706c63e88c37fc2e");
    }

    // ================= helpers =================

    function _assertFixture(string memory raw, uint256 index, string memory zhTier, string memory enTier) internal view {
        string memory p = string.concat(".games[", vm.toString(index), "]");
        uint256 height = raw.readUint(string.concat(p, ".height"));
        uint16 score = uint16(raw.readUint(string.concat(p, ".score")));
        uint256 bitmap = _bitmapFromFixture(raw, p);
        (uint8[11] memory bits, uint8 n, uint256 pts) = renderer.topTags(bitmap);
        console.log("fixture", index);
        console.log("height", height);
        console.log("score", score);
        console.log("points", pts);
        console.log("tags", n);
        for (uint8 i; i < n; ++i) console.log(renderer.codeOf(bits[i]));

        T.Header memory hd;
        hd.seed = raw.readBytes32(string.concat(p, ".seed"));
        hd.gameHash = raw.readBytes32(string.concat(p, ".gameHash"));
        hd.stateRoot = raw.readBytes32(string.concat(p, ".stateRoot"));
        hd.score = score;
        hd.length = uint16(raw.readUint(string.concat(p, ".length")));
        hd.steps = uint32(raw.readUint(string.concat(p, ".steps")));
        hd.outcome = uint8(raw.readUint(string.concat(p, ".outcome")));
        hd.finalFood = uint16(raw.readUint(string.concat(p, ".finalFood")));
        hd.tags = bitmap;
        bytes memory body = raw.readBytes(string.concat(p, ".finalBodyPacked"));
        (,,, bytes memory obs) = renderer.deriveWorld(hd.seed);
        uint8 st = uint8(score < 30 ? 0 : score < 50 ? 1 : score < 70 ? 2 : score < 90 ? 3 : 4);
        uint8 tt = uint8(pts == 0 ? 0 : pts <= 6 ? 1 : pts <= 10 ? 2 : pts <= 17 ? 3 : pts <= 24 ? 4 : 5);
        string memory svg = renderer.painter().image(height, hd, body, false, obs, pts, st, tt, bits, n);
        assertTrue(_has(svg, unicode"HAHA CHAIN") || _has(svg, "HAHA CHAIN"));
        assertTrue(_has(svg, string.concat(unicode"分数 ", vm.toString(score), " SCORE")));
        assertTrue(_has(svg, zhTier));
        assertTrue(_has(svg, enTier));
        assertTrue(_has(svg, string.concat(vm.toString(n), unicode" 个标签")));
        assertTrue(_has(svg, string.concat(vm.toString(pts), unicode"点")));
        assertFalse(_has(svg, "GOLD COAT"));
        assertFalse(_has(svg, "PREV HASH"));
        assertFalse(_has(svg, unicode"金毛"));
        if (height == 1) {
            assertTrue((bitmap & (uint256(1) << 62)) != 0, "height 1 has genesis");
            assertTrue(_has(svg, unicode"创世"));
            assertTrue(_has(svg, "H_GENESIS"));
        }
        for (uint8 i; i < n; ++i) assertTrue(_has(svg, renderer.codeOf(bits[i])));
        // Removed score-band tags must not be painted.
        assertFalse(_has(svg, "S_70_89"));
        assertFalse(_has(svg, "W_FEW_OBS"));
        assertFalse(_has(svg, "H_POW2"));
        assertFalse(_has(svg, "H_FIBONACCI"));
    }

    function _bitmapFromFixture(string memory raw, string memory p) internal view returns (uint256) {
        bytes memory body = raw.readBytes(string.concat(p, ".finalBodyPacked"));
        bytes memory actions = raw.readBytes(string.concat(p, ".actionsPacked"));
        return tags.computeForBlock(
            raw.readUint(string.concat(p, ".height")),
            uint16(raw.readUint(string.concat(p, ".score"))),
            uint16(raw.readUint(string.concat(p, ".length"))),
            uint32(raw.readUint(string.concat(p, ".steps"))),
            uint8(raw.readUint(string.concat(p, ".outcome"))),
            uint8(raw.readUint(string.concat(p, ".fatal"))),
            uint16(raw.readUint(string.concat(p, ".finalFood"))),
            // A real hash/share that does not match any V_* or P_* rung.
            // bytes32(0) is 256 leading zero bits and would light P_LZ_64 and V_BLOCK_0X0000.
            bytes32((uint256(0x11) << 248) | 0x11),
            raw.readBytes32(string.concat(p, ".gameHash")),
            raw.readBytes32(string.concat(p, ".seed")),
            bytes32((uint256(0x11) << 248) | 0x11),
            1,
            2,
            false,
            bytes32(uint256(1)),
            bytes32(uint256(2)),
            0,
            2,
            uint32(raw.readUint(string.concat(p, ".stats.longestDry"))),
            uint16(raw.readUint(string.concat(p, ".stats.longestStraight"))),
            uint32(raw.readUint(string.concat(p, ".stats.turns"))),
            uint32(raw.readUint(string.concat(p, ".stats.firstFoodStep"))),
            uint16(raw.readUint(string.concat(p, ".stats.foodsIn100"))),
            body,
            actions,
            type(uint256).max,
            type(uint256).max
        );
    }

    function _tagsFor(uint256 height, uint16 score, uint16 length, uint32 steps, uint8 outcome, uint16 food, bytes32 seed)
        internal
        view
        returns (uint256)
    {
        bytes memory body = new bytes(uint256(length) * 2);
        // An L so the body is not a straight line and not on a corner.
        body[0] = bytes1(uint8(8));
        body[1] = bytes1(uint8(8));
        if (length > 1) {
            body[2] = bytes1(uint8(9));
            body[3] = bytes1(uint8(8));
        }
        if (length > 2) {
            body[4] = bytes1(uint8(9));
            body[5] = bytes1(uint8(9));
        }
        return tags.computeForBlock(
            height,
            score,
            length,
            steps,
            outcome,
            0,
            food,
            bytes32(0),
            bytes32(uint256(0x11)),
            seed,
            bytes32(0),
            0,
            0,
            false,
            bytes32(0),
            bytes32(0),
            0,
            0,
            50,
            10,
            400,
            5,
            3,
            body,
            hex"00",
            type(uint256).max,
            type(uint256).max
        );
    }

    function _proveScore(uint16 score) internal returns (uint256 height) {
        uint256 nonce = _findWinningNonce(miner);
        vm.prank(miner);
        chain.submitShare(nonce);
        _rollPastWindow();
        (height,,,) = _window();
        HahaDecode.PublicValues memory pv = _pv(height, score);
        chain.seal(height);
        chain.prove(height, abi.encode(pv), hex"deadbeef");
    }

    function _pv(uint256 height, uint16 score) internal view returns (HahaDecode.PublicValues memory pv) {
        uint16 length = uint16(3 + score);
        uint32 steps = 100;
        uint8 outcome = C.OUTCOME_WALL;
        (bytes memory body, uint16 finalFood) = _coil(length);
        uint256 actionLen = (steps + 1 + 3) / 4;
        bytes memory actions = new bytes(actionLen);
        bytes32 actionsHash = keccak256(actions);
        bytes32 stateRoot = bytes32(uint256(0xdead));
        bytes32 seed = chain.seedOf(height);
        bytes32 gameHash = keccak256(
            abi.encode(
                C.DOMAIN_GAME,
                block.chainid,
                address(chain),
                height,
                seed,
                C.MODEL_HASH,
                bytes32(0),
                stateRoot,
                actionsHash,
                score,
                length,
                steps,
                outcome,
                uint8(0)
            )
        );
        pv = HahaDecode.PublicValues({
            version: 1,
            chainId: block.chainid,
            chain: address(chain),
            height: uint64(height),
            seed: seed,
            modelHash: C.MODEL_HASH,
            maxSteps: uint32(C.MAX_STEPS),
            score: score,
            length: length,
            steps: steps,
            outcome: outcome,
            fatal: 0,
            finalFood: finalFood,
            finalBodyPacked: body,
            actionsPacked: actions,
            stateRoot: stateRoot,
            actionsHash: actionsHash,
            gameHash: gameHash,
            stats: HahaDecode.ExtraStats({
                longestDry: 50,
                longestStraight: 10,
                turns: 20,
                firstFoodStep: 5,
                foodsIn100: 3
            })
        });
    }

    function _coil(uint16 length) internal pure returns (bytes memory body, uint16 food) {
        body = new bytes(uint256(length) * 2);
        uint16[] memory cells = new uint16[](length);
        uint256 x;
        uint256 y;
        int256 dir = 1;
        for (uint256 n; n < length; ++n) {
            cells[n] = uint16((y << 5) | x);
            bool turn = (dir > 0 && x == 31) || (dir < 0 && x == 0);
            if (turn) {
                y += 1;
                dir = -dir;
            } else if (dir > 0) {
                x += 1;
            } else {
                x -= 1;
            }
        }
        for (uint256 n; n < length; ++n) {
            uint16 cell = cells[length - 1 - n];
            body[2 * n] = bytes1(uint8(cell & 31));
            body[2 * n + 1] = bytes1(uint8(cell >> 5));
        }
        food = 1023;
    }

    function _has(string memory s, string memory needle) internal pure returns (bool found) {
        bytes memory h = bytes(s);
        bytes memory n = bytes(needle);
        assembly ("memory-safe") {
            let hl := mload(h)
            let nl := mload(n)
            if and(gt(nl, 0), iszero(lt(hl, nl))) {
                let hs := add(h, 32)
                let ns := add(n, 32)
                let end := add(hs, add(sub(hl, nl), 1))
                for { let i := hs } lt(i, end) { i := add(i, 1) } {
                    let ok := 1
                    for { let j := 0 } lt(j, nl) { j := add(j, 1) } {
                        if iszero(eq(byte(0, mload(add(i, j))), byte(0, mload(add(ns, j))))) {
                            ok := 0
                            break
                        }
                    }
                    if ok {
                        found := 1
                        break
                    }
                }
            }
        }
    }
}
