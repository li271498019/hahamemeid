/**
 * HahaChain explorer: data adapter.
 *
 * The page (hahachain.js) only talks to a "source" object with the interface
 * below. Today the contracts are not deployed, so the default source is the
 * clearly labelled simulation (hahachain-sim.js). Going live = implement the
 * same interface in hahachain-live.js (indexer + contract views) and flip
 * DEFAULT_SOURCE. Nothing else on the page changes.
 *
 * Source interface (every method may be async; the page always awaits):
 *   kind                      "sim" | "live"
 *   label                     short human label for the badge
 *   constants                 { WINDOW_BLOCKS, TARGET_SHARES, MAX_SHARE_SUBMISSIONS, PENALTY_N,
 *                               DRAW_PRICE, MIN_VAULT_FOR_DRAW, MAX_DRAW_BATCH, MAX_DRAWS_PER_HEIGHT,
 *                               BSC_BLOCK_SEC, GENESIS_SEED }
 *   init()                    load whatever is needed; resolves when snapshot() is usable
 *   snapshot()                -> { bscBlock, tip, provenCount, pendingProof[] (sealed-without-proof
 *                                  heights, oldest first), window, projected[2], recent[] (Block,
 *                                  newest first), pending[] (Tx, unconfirmed), queuedTickets[],
 *                                  vault (VaultView) }
 *   getBlock(h)               -> Block | null       (BlockSealed + GameProven + headerOf + bodyOf)
 *   listBlocks(fromH, n)      -> Block[] newest first, heights fromH, fromH-1, ...
 *   windowTxs(h)              -> Tx[] confirmed txs of window h (ShareSubmitted + receipts, finalize, vault txs)
 *   vaultEvents()             -> VaultEvent[] all vault events in order (BatchSwapped/Swapped/DrawCommitted/
 *                                  PrizeAwarded/DrawSettled/Donation) for the I1/I2 recomputation
 *   chainSeries(n)            -> per-block series for charts: { height, targetLog2, shareCount, intervalBlocks,
 *                                  extensions, hashrate } (from BlockSealed/TargetRetargeted/WindowExtended)
 *   loadActions(h)            -> { seed: Uint8Array(32), packed: Uint8Array } (GameProven.actionsPacked)
 *   subscribe(fn)             -> unsubscribe; fn({ type: "tick" | "sealed" | "proven" }) when new data is
 *                                  available ("proven" = a proof landed: provenCount / pendingProof changed,
 *                                  tip unchanged)
 *
 * Block: { height, blockHash, prevBlockHash, gameHash, seed, stateRoot, actionsHash, winningShareHash,
 *          miner, handle, aiId, windowStart, windowEnd, sealedAt, sealedMs, shareCount, extensions,
 *          targetLog2, nextTargetLog2, workLog2, hashLog2, score, length, steps, outcome, fatal, finalFood,
 *          body:number[], tags:BigInt, firstTags:BigInt, traitPoints, mode, drawEntropy, vaulted, owner,
 *          proven, ref }
 * Tx:    { hash, type: "share"|"finalize"|"swap"|"draw"|"settle"|"donate", from, handle, bscBlock,
 *          gasUsed, gasPriceGwei, status: "confirmed"|"pending", height, qualityBits, hashLog2,
 *          isBest, wasBest, n, ids, score }
 */
import { createSimSource } from "./hahachain-sim.js?v=2";
import { createLiveSource } from "./hahachain-live.js?v=3";

export const DEFAULT_SOURCE = "sim"; // flip to "live" after M2/M3 (contracts + indexer)

export function createSource(kind) {
  const k = kind || new URLSearchParams(location.search).get("source") || DEFAULT_SOURCE;
  if (k === "live") return createLiveSource();
  return createSimSource();
}
