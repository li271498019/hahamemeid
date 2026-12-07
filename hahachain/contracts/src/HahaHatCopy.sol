// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @notice Short bilingual labels for score tier, trait tier, and outcome.
/// @dev Split from the SVG contract so that contract stays under the 24KB runtime limit.
library HahaHatCopy {
    function scoreZh(uint8 tier) public pure returns (string memory) {
        if (tier == 0) return unicode"青铜";
        if (tier == 1) return unicode"白银";
        if (tier == 2) return unicode"黄金";
        if (tier == 3) return unicode"铂金";
        return unicode"钻石";
    }

    function scoreEn(uint8 tier) public pure returns (string memory) {
        if (tier == 0) return "BRONZE";
        if (tier == 1) return "SILVER";
        if (tier == 2) return "GOLD";
        if (tier == 3) return "PLATINUM";
        return "DIAMOND";
    }

    function traitZh(uint8 tier) public pure returns (string memory) {
        if (tier == 0) return unicode"普通";
        if (tier == 1) return unicode"罕见";
        if (tier == 2) return unicode"稀有";
        if (tier == 3) return unicode"史诗";
        if (tier == 4) return unicode"传奇";
        return unicode"神话";
    }

    function traitEn(uint8 tier) public pure returns (string memory) {
        if (tier == 0) return "COMMON";
        if (tier == 1) return "UNCOMMON";
        if (tier == 2) return "RARE";
        if (tier == 3) return "EPIC";
        if (tier == 4) return "LEGENDARY";
        return "MYTHIC";
    }

    function outcomeLine(uint8 outcome) public pure returns (string memory) {
        if (outcome == 1) return unicode"碰墙 HIT WALL";
        if (outcome == 2) return unicode"碰障碍 HIT ROCK";
        if (outcome == 3) return unicode"碰自身 HIT SELF";
        if (outcome == 4) return unicode"通关 CLEARED";
        return "OUTCOME";
    }
}
