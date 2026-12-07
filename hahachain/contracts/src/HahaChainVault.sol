// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import {IERC721} from "@openzeppelin/contracts/token/ERC721/IERC721.sol";
import {IERC20} from "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import {HahaConstants as C} from "./HahaConstants.sol";
import {HahaTypes as T} from "./HahaTypes.sol";
import {HAHA} from "./HAHA.sol";

/// @notice The HahaChain contract, for reading headers / drawEntropy.
interface IHahaChainView {
    function tip() external view returns (uint256);
    function headerOf(uint256 h) external view returns (T.Header memory);
    function ownerOf(uint256 id) external view returns (address);
}

/// @title HahaChainVault
/// @notice One-way HAT -> HAHA swap and 44-HAHA raffle. No admin. The vault deploys the
///         HAHA token in its constructor and is its sole minter.
contract HahaChainVault is ReentrancyGuard {
    /// @notice The HahaChain NFT contract.
    IERC721 public immutable HAT;
    /// @notice The HAHA token (deployed by this vault).
    HAHA public immutable HAHA_TOKEN;

    uint256 public immutable DRAW_PRICE; // 44e18
    uint256 public immutable MIN_VAULT_FOR_DRAW; // 10
    uint256 public immutable MAX_DRAW_BATCH; // 20
    uint256 public immutable MAX_DRAWS_PER_HEIGHT; // 100
    uint256 public immutable MAX_SWAP_BATCH; // measured

    // ---- Vault inventory ----
    uint256 public liveCount; // HATs currently in vault
    uint256 public reservedCount; // HATs reserved by unsettled draws
    uint256 public liveScoreSum; // sum of scores of HATs in vault

    /// @notice Slot table: append-only. Each vaulted HAT occupies one slot; a slot index
    ///         is never reused. A Fenwick tree tracks "occupied" slots.
    struct Slot {
        uint256 id; // tokenId
        uint16 score;
    }
    Slot[] internal _slots; // slot index -> (id, score); empty slots have id == 0
    // Fenwick tree over occupied slots (1 = occupied). Tree size = _slots.length.
    uint256[] internal _fenwick;
    // tokenId -> (slot index + 1), so 0 means "not vaulted". Enables O(1) removal.
    mapping(uint256 => uint256) internal _slotIndexPlusOne;

    // ---- Tickets ----
    struct Ticket {
        address owner;
        address to;
        uint256 n;
        uint256 resolveHeight;
        uint256 availableAtCommit;
        uint256 settledDraws;
    }
    uint256 public nextTicketId;
    mapping(uint256 => Ticket) internal _tickets;
    uint256 public nextTicketToSettle; // smallest ticketId not fully settled
    mapping(uint256 => uint256) internal _drawsAtHeight; // resolveHeight -> committed draws

    // ---- Errors ----
    error EmptyBatch();
    error BatchTooLarge();
    error DuplicateId(uint256 id);
    error NotOwner(uint256 id);
    error ZeroTo();
    error VaultTooSmall(uint256 available, uint256 n);
    error HeightCapReached();
    error NothingToSettle();
    error NotYetResolved();

    // ---- Events ----
    event Swapped(address indexed owner, address indexed to, uint256 indexed id, uint16 score);
    event BatchSwapped(
        address indexed owner,
        address indexed to,
        uint256 count,
        uint256 payout,
        uint256 fromBalance,
        uint256 minted,
        uint256 liveCountAfter,
        uint256 liveScoreSumAfter,
        uint256 tokenBalanceAfter
    );
    event DrawCommitted(
        uint256 indexed ticketId,
        address indexed owner,
        address indexed to,
        uint256 n,
        uint256 resolveHeight,
        uint256 availableAtCommit,
        uint256 paid
    );
    event PrizeAwarded(uint256 indexed ticketId, uint256 drawIndex, uint256 indexed id, address indexed to);
    event DrawSettled(uint256 indexed ticketId, bytes32 entropy, uint256 liveCountAfter, uint256 liveScoreSumAfter);

    /// @notice The HahaChain contract (for reading headers / drawEntropy).
    IHahaChainView public immutable CHAIN;

    constructor(address chain, uint256 maxSwapBatch) {
        CHAIN = IHahaChainView(chain);
        HAT = IERC721(chain);
        HAHA_TOKEN = new HAHA(address(this));
        DRAW_PRICE = C.DRAW_PRICE;
        MIN_VAULT_FOR_DRAW = C.MIN_VAULT_FOR_DRAW;
        MAX_DRAW_BATCH = C.MAX_DRAW_BATCH;
        MAX_DRAWS_PER_HEIGHT = C.MAX_DRAWS_PER_HEIGHT;
        MAX_SWAP_BATCH = maxSwapBatch;
        // 1-based Fenwick tree: index 0 is unused padding.
        _fenwick.push(0);
    }

    // ================= Swap (NFT -> token, one-way) =================

    /// @dev reentrancy-no-eth (L160/L189): 所有外部入口都走 nonReentrant。swap 单数入口
    ///      与 swapBatch 一样走 _swapBatch；swapBatch/draw/settle 已加 nonReentrant，
    ///      这里给 swap 也补上，堵住单数入口的重入面。以下 L160 的 mint / L189 的
    ///      transferFrom 均为无钩子操作（HAHA 是标准 ERC20，无 onTokenReceived；NFT
    ///      转出用 transferFrom 无 onERC721Received 回调），故本函数内无外部回调点。
    function swap(uint256 id, address to) external nonReentrant {
        uint256[] memory ids = new uint256[](1);
        ids[0] = id;
        _swapBatch(ids, to);
    }

    function swapBatch(uint256[] calldata ids, address to) external nonReentrant {
        _swapBatch(ids, to);
    }

    function _swapBatch(uint256[] memory ids, address to) internal {
        uint256 n = ids.length;
        if (n == 0) revert EmptyBatch();
        if (n > MAX_SWAP_BATCH) revert BatchTooLarge();
        if (to == address(0) || to == address(this)) revert ZeroTo();

        // ---- Checks: strictly increasing, no duplicates, ownership, score ----
        uint256 payout = 0;
        for (uint256 i = 0; i < n; ++i) {
            if (i > 0 && ids[i] <= ids[i - 1]) revert DuplicateId(ids[i]);
            if (HAT.ownerOf(ids[i]) != msg.sender) revert NotOwner(ids[i]);
            uint16 score = _scoreOf(ids[i]);
            payout += uint256(score) * 1e18;
        }

        // ---- Effects: append slots + counters BEFORE any external call (CEI) ----
        //      _appendSlot / liveCount / liveScoreSum are pure storage writes; the NFT is
        //      still held by msg.sender here. On any later revert the whole tx rolls back,
        //      so the ledger stays consistent.
        for (uint256 i = 0; i < n; ++i) {
            uint16 score = _scoreOf(ids[i]);
            _appendSlot(ids[i], score);
            liveCount += 1;
            liveScoreSum += score;
        }

        // ---- Interactions: pull NFTs (external call into HahaChain, no callback) ----
        //      transferFrom (not safeTransferFrom) so there is no onERC721Received hook.
        for (uint256 i = 0; i < n; ++i) {
            HAT.transferFrom(msg.sender, address(this), ids[i]);
            emit Swapped(msg.sender, to, ids[i], _scoreOf(ids[i]));
        }

        // Pay: first from vault balance, mint the shortfall.
        uint256 fromBalance = HAHA_TOKEN.balanceOf(address(this));
        uint256 minted = 0;
        if (fromBalance >= payout) {
            fromBalance = payout;
        } else {
            minted = payout - fromBalance;
            // HAHA is a plain OZ ERC20 with no hooks; _mint triggers no external call.
            HAHA_TOKEN.mint(to, minted);
            fromBalance = HAHA_TOKEN.balanceOf(address(this)); // should be 0
        }
        if (fromBalance > 0) {
            require(HAHA_TOKEN.transfer(to, fromBalance), "transfer failed");
        }

        emit BatchSwapped(
            msg.sender,
            to,
            n,
            payout,
            fromBalance,
            minted,
            liveCount,
            liveScoreSum,
            HAHA_TOKEN.balanceOf(address(this))
        );
    }

    // ================= Draw (raffle) =================

    function draw(uint256 n, address to) external nonReentrant returns (uint256 ticketId) {
        if (n == 0 || n > MAX_DRAW_BATCH) revert BatchTooLarge();
        if (to == address(0) || to == address(this)) revert ZeroTo();

        uint256 available = liveCount - reservedCount;
        if (available < n + MIN_VAULT_FOR_DRAW) revert VaultTooSmall(available, n);

        uint256 resolveHeight = CHAIN.tip() + 2;
        if (_drawsAtHeight[resolveHeight] + n > MAX_DRAWS_PER_HEIGHT) revert HeightCapReached();

        uint256 paid = n * DRAW_PRICE;

        // ---- Effects: write all state BEFORE the external transferFrom (CEI) ----
        //      The ticket / reservedCount / _drawsAtHeight writes are pure storage updates.
        //      On any later revert (e.g. transferFrom failing on insufficient allowance) the
        //      whole tx rolls back, so the ledger stays consistent.
        ticketId = nextTicketId;
        nextTicketId += 1;
        _tickets[ticketId] =
            Ticket({owner: msg.sender, to: to, n: n, resolveHeight: resolveHeight, availableAtCommit: available, settledDraws: 0});
        reservedCount += n;
        _drawsAtHeight[resolveHeight] += n;

        // ---- Interaction: pull HAHA from msg.sender (external call, no hook) ----
        require(HAHA_TOKEN.transferFrom(msg.sender, address(this), paid), "transfer failed");

        emit DrawCommitted(ticketId, msg.sender, to, n, resolveHeight, available, paid);
    }

    function settle(uint256 maxDraws) external nonReentrant {
        if (maxDraws == 0) revert NothingToSettle();

        uint256 processed = 0;
        while (nextTicketToSettle < nextTicketId && processed < maxDraws) {
            Ticket storage t = _tickets[nextTicketToSettle];
            if (CHAIN.tip() < t.resolveHeight) revert NotYetResolved();

            bytes32 entropy = _drawEntropyOf(t.resolveHeight);
            while (t.settledDraws < t.n) {
                uint256 d = t.settledDraws;
                uint256 remaining = t.availableAtCommit - d;
                uint256 j =
                    uint256(keccak256(abi.encode(C.DOMAIN_DRAW_PICK, entropy, nextTicketToSettle, d))) % remaining;
                uint256 id = _pickSlot(j);
                _removeSlot(id);
                reservedCount -= 1;
                liveCount -= 1;
                liveScoreSum -= _scoreOf(id);
                t.settledDraws += 1;
                HAT.transferFrom(address(this), t.to, id);
                emit PrizeAwarded(nextTicketToSettle, d, id, t.to);
            }
            emit DrawSettled(nextTicketToSettle, entropy, liveCount, liveScoreSum);
            nextTicketToSettle += 1;
            processed += 1;
        }
        if (processed == 0) revert NothingToSettle();
    }

    // ================= Slot table (Fenwick) =================

    function _appendSlot(uint256 id, uint16 score) internal {
        _slots.push(Slot({id: id, score: score}));
        // 1-based index of the new node.
        uint256 idx = _slots.length;
        // Fenwick node i covers the range (i - lowbit(i), i]. On creation we set it to the
        // number of occupied slots in exactly that range, so no upward propagation is ever
        // needed. With all prior nodes already correct this equals:
        //   1 (the new slot itself) + prefixSum(idx - 1) - prefixSum(idx - lowbit(idx)).
        uint256 low = idx & (~idx + 1);
        uint256 nodeVal = 1 + _fenwickSum(idx - 1) - _fenwickSum(idx - low);
        _fenwick.push(nodeVal);
        _slotIndexPlusOne[id] = idx;
    }

    function _removeSlot(uint256 id) internal {
        uint256 idx = _slotIndexPlusOne[id];
        if (idx == 0) revert("slot not found");
        _slots[idx - 1].id = 0;
        _slotIndexPlusOne[id] = 0;
        _fenwickAdd(idx, -1);
    }

    /// @dev Only ever called with delta = -1 (removal). The loop bound is the tree size
    ///      (== _slots.length, all nodes already exist), so there is no grow logic here.
    function _fenwickAdd(uint256 idx, int256 delta) internal {
        uint256 n = _fenwick.length - 1; // last 1-based node index
        while (idx <= n) {
            if (delta > 0) _fenwick[idx] += uint256(delta);
            else _fenwick[idx] -= uint256(-delta);
            idx += idx & (~idx + 1); // idx += lowbit(idx)
        }
    }

    function _pickSlot(uint256 j) internal view returns (uint256) {
        // Find the (j+1)-th occupied slot (0-based j).
        uint256 k = j + 1; // 1-based count
        uint256 lo = 1;
        uint256 hi = _slots.length;
        // Binary search for smallest idx such that prefix sum >= k.
        while (lo < hi) {
            uint256 mid = (lo + hi) / 2;
            if (_fenwickSum(mid) >= k) hi = mid;
            else lo = mid + 1;
        }
        return _slots[lo - 1].id;
    }

    function _fenwickSum(uint256 idx) internal view returns (uint256) {
        uint256 s = 0;
        while (idx > 0) {
            s += _fenwick[idx];
            idx -= idx & (~idx + 1);
        }
        return s;
    }

    // ================= Views =================

    function isVaulted(uint256 id) external view returns (bool) {
        return HAT.ownerOf(id) == address(this);
    }

    function vaultedIds(uint256 offset, uint256 limit) external view returns (uint256[] memory) {
        uint256[] memory out = new uint256[](limit);
        uint256 found = 0;
        for (uint256 i = offset; i < _slots.length && found < limit; ++i) {
            if (_slots[i].id != 0) {
                out[found] = _slots[i].id;
                found += 1;
            }
        }
        // Trim.
        uint256[] memory trimmed = new uint256[](found);
        for (uint256 i = 0; i < found; ++i) trimmed[i] = out[i];
        return trimmed;
    }

    function quoteSwap(uint256[] calldata ids) external view returns (uint256 payout, uint256 fromBalance, uint256 minted) {
        for (uint256 i = 0; i < ids.length; ++i) {
            payout += uint256(_scoreOf(ids[i])) * 1e18;
        }
        uint256 bal = HAHA_TOKEN.balanceOf(address(this));
        fromBalance = bal >= payout ? payout : bal;
        minted = payout - fromBalance;
    }

    function ticketOf(uint256 ticketId) external view returns (Ticket memory) {
        return _tickets[ticketId];
    }

    /// @notice Return a ticket's committed draws and settled draws (for I6 accounting / indexer).
    function ticketUnsettled(uint256 ticketId) external view returns (uint256 n, uint256 settledDraws) {
        Ticket memory t = _tickets[ticketId];
        return (t.n, t.settledDraws);
    }

    function tokenBalance() external view returns (uint256) {
        return HAHA_TOKEN.balanceOf(address(this));
    }

    // ================= Internal helpers =================

    function _scoreOf(uint256 id) internal view returns (uint16) {
        return CHAIN.headerOf(id).score;
    }

    function _drawEntropyOf(uint256 height) internal view returns (bytes32) {
        return CHAIN.headerOf(height).drawEntropy;
    }
}
