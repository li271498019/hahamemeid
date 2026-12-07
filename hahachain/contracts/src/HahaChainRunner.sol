// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {HahaDecode} from "./HahaDecode.sol";
import {IHahaAgent} from "./interfaces/IExternal.sol";
import {HahaRunEncode} from "./HahaRunEncode.sol";
import {HahaRunEngine, IHahaChainHook} from "./HahaRunEngine.sol";

/// @title HahaChainRunner
/// @notice Hardcore mode: play one sealed height on-chain, one decision per transaction.
/// @dev The board, encoder and step loop live in contracts this constructor creates
///      (`HahaRunEngine`, `HahaRunEncode`) so each runtime stays under EIP-170.
///      Semantics match `hahachain/prover/lib/src/game.rs` `play` / `new_game` / `encode` /
///      `apply` with no loop fast-forward. `result` is what `HahaChain.prove` reads when
///      `proof` is empty.
///
///      Anyone may call `start` and `step`. Runs for different heights are independent.
///      `step` takes the height because more than one run can be open; the spec's no-arg
///      form cannot choose among them. One call applies one action (encode → infer →
///      argmax → apply). It does not batch.
///
///      Wiring matches the renderer: pass the HahaChain address here, or pass `address(0)`
///      and call `setChain` once after HahaChain exists and lists this runner. `gameHash`
///      mixes `HahaChain.programVkey()` the same way `HahaChain` recomputes it. The vkey
///      value is not frozen.
contract HahaChainRunner {
    IHahaAgent public immutable HAHA_AGENT;
    HahaRunEngine public immutable engine;
    /// @notice HahaChain this runner reads seeds and the verification key from.
    address public chain;
    /// @notice Deployer, allowed to call `setChain` once when `chain` was left unset.
    address public immutable binder;

    error ChainAlreadySet();
    error NotBinder();
    error ChainHasNoCode();
    error RunnerMismatch();

    event RunStarted(uint256 height);
    event RunStepped(uint256 height, uint256 step, uint256 action, int256[4] logits);
    event RunDone(uint256 height, bytes32 gameHash);

    constructor(address hahaAgent, address chain_) {
        HAHA_AGENT = IHahaAgent(hahaAgent);
        HahaRunEncode coder = new HahaRunEncode();
        engine = new HahaRunEngine(hahaAgent, address(coder));
        if (chain_ == address(0)) {
            binder = msg.sender;
        } else {
            chain = chain_;
            binder = address(0);
            engine.bind(chain_);
        }
    }

    /// @notice Bind this runner to the HahaChain that lists it as `RUNNER`. Once only.
    function setChain(address chain_) external {
        if (chain != address(0)) revert ChainAlreadySet();
        if (msg.sender != binder) revert NotBinder();
        if (chain_.code.length == 0) revert ChainHasNoCode();
        if (IHahaChainHook(chain_).RUNNER() != address(this)) revert RunnerMismatch();
        chain = chain_;
        engine.bind(chain_);
    }

    /// @notice Begin a run for a sealed, not-yet-proven height that has no run yet.
    function start(uint256 height) external {
        engine.start(height);
        emit RunStarted(height);
    }

    /// @notice Play one decision of `height`. Anyone may call this.
    /// @dev The `step` in `RunStepped` is the living-step index before the move, the same
    ///      index the guest's step hook records. The fatal action emits too, then `RunDone`.
    function step(uint256 height) external {
        HahaRunEngine.StepView memory s = engine.step(height);
        int256[4] memory logits = [s.y0, s.y1, s.y2, s.y3];
        emit RunStepped(height, s.at, s.action, logits);
        if (s.finished) emit RunDone(height, s.gameHash);
    }

    /// @notice Completed public values, or revert if the run is not finished.
    function result(uint256 height)
        external
        view
        returns (HahaDecode.PublicValues memory pv, HahaDecode.ExtraStats memory stats)
    {
        return engine.result(height);
    }

    /// @notice 153-byte observation the next decision would feed to `HahaAgent.infer`.
    function observe(uint256 height) external view returns (bytes memory) {
        return engine.observe(height);
    }

    function facingOf(uint256 height) external view returns (uint8) {
        return engine.facingOf(height);
    }

    /// @notice Current food cell, or -1 when the board has no food.
    function foodOf(uint256 height) external view returns (int32) {
        return engine.foodOf(height);
    }

    function actionsPackedOf(uint256 height) external view returns (bytes memory) {
        return engine.actionsPackedOf(height);
    }
}
