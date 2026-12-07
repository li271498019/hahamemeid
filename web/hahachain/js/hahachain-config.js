/**
 * HahaChain companion configuration.
 *
 * Edit this file to point the page at a new int8 weight file or at L's
 * local API and contracts. The UI does not branch on training details.
 *
 * A classic script may set `window.__HAHACHAIN_OVERRIDES__` before this
 * module loads; those fields are merged on top.
 *
 * Full schemas and the demo → live switch are in hahachain/INTEGRATION.md.
 */

const weightsUrl = new URL("../../../hahachain/weights/weights-int8.json", import.meta.url).href;
const publishedChainUrl = new URL("../../../hahachain/previews/chain.json", import.meta.url).href;

export const HahaChainConfig = {
  /**
   * "demo"  — in-browser HahaChainModel mines the chain. No backend.
   * "live"  — contracts + api + model below. The page never invents blocks.
   */
  mode: "demo",

  contracts: {
    chainId: 56,
    rpcUrl: "",
    hahaChainAddress: "",
    hahaChainModelAddress: "",
    hahaChainRendererAddress: "",
  },

  api: {
    baseUrl: "",
    transport: "poll",
    pollMs: 2000,
    endpoints: {
      overview: "/v1/hahachain/overview",
      blocks: "/v1/hahachain/blocks",
      blockDetail: "/v1/hahachain/blocks/{height}",
      unminted: "/v1/hahachain/unminted",
      leaderboard: "/v1/hahachain/leaderboard",
      liveStream: "/v1/hahachain/live",
    },
  },

  model: {
    weightsUrl,
    /**
     * keccak256 of the packed int8 blob (magic HGD1).
     * "" accepts whatever weightsUrl returns, so a new training run can
     * replace weights-int8.json without any other edit.
     * Set this to pin a release; a mismatch stops the page.
     * Current file: 0xa046db2d593966793a1e9eabe09224d4f55e8c15a306372c08895c9ae4445ada
     */
    expectedModelHash: "",
  },

  mint: {
    /**
     * Placeholders: {blockHeight} {agent} {rpcUrl}
     * .ai holders mint finalized, keeper-verified, unminted blocks FCFS.
     */
    agentMintCommandTemplate:
      "hahachain mint --height {blockHeight} --agent {agent}.ai --rpc {rpcUrl}",
    /**
     * Optional. async (blockHeight, ctx) => result
     * ctx = { payload, command, block, contracts, config }
     * payload.data is the ABI encoding of mintBlock(uint256).
     * Leave null until a wallet flow exists. The button still copies the payload.
     */
    customMintHandler: null,
  },

  demo: {
    /** Confirmed blocks replayed before the live 4-step/s miner starts. */
    bootstrapBlocks: 5,
    publishedChainUrl,
    /**
     * Heights present in publishedChainUrl use that file's BSC anchor.
     * Later heights use keccak256("hahachain-demo-anchor-v1" ‖ uint256(startL1-1)).
     * Live mode replaces this with blockhash(startL1Block - 1).
     */
    anchorTag: "hahachain-demo-anchor-v1",
    l1Start: 136519725,
    l1Gap: 40,
    l1Span: 24,
  },
};

function isObject(v) {
  return v != null && typeof v === "object" && !Array.isArray(v);
}

function merge(base, over) {
  if (!isObject(over)) return base;
  const out = Array.isArray(base) ? base.slice() : { ...base };
  for (const key of Object.keys(over)) {
    const value = over[key];
    if (value === undefined) continue;
    if (isObject(value) && isObject(out[key])) out[key] = merge(out[key], value);
    else out[key] = value;
  }
  return out;
}

export function resolvedConfig(overrides) {
  const external = overrides || globalThis.__HAHACHAIN_OVERRIDES__ || null;
  return external ? merge(HahaChainConfig, external) : HahaChainConfig;
}

globalThis.HahaChainConfig = HahaChainConfig;
