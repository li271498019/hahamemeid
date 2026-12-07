/**
 * HahaChain explorer: LIVE source (indexer API, spec v1.2 §6.1 / §10.2 / §15.2).
 *
 * Talks only to the HahaChain indexer read-only API (hahachain/indexer/api.py).
 * No wallet, no transactions, no contract calls. Base URL defaults to "/api"
 * (nginx strips the prefix and proxies to the indexer, same pattern as the V1
 * API); override with window.HAHA_CHAIN_API_BASE. Deploy note: nginx must route
 * /api/v1/chain/* and /api/v1/vault* to the haha-chain-api service (127.0.0.1:8788)
 * before ?source=live can work on the live site.
 *
 * Endpoint map (all GET, JSON):
 *   snapshot tip      GET /v1/chain/tip            (tip = sealed height; provenCount;
 *                                                    pendingProof = sealed-without-proof heights)
 *   current window    GET /v1/chain/window          (read-time lazy extension, spec §6.3 / #183;
 *                                                    awaitingSeal = shares + reached effective end)
 *   block strip       GET /v1/chain/blocks?limit&cursor   (proven per item)
 *   block detail      GET /v1/chain/blocks/{h}      (game == null => sealed, awaiting proof)
 *   shares            GET /v1/chain/blocks/{h}/shares (limit max 50, no cursor)
 *   vault             GET /v1/vault
 *   vaulted NFTs      GET /v1/vault/nfts?sort=score&limit=50
 *   swap quote        GET /v1/vault/quote?ids=1,2,3 (not used by the page)
 *
 * Pending-proof status (spec v1.2, #198 split seal from prove): a sealed block
 * whose block_detail has game == null (proven == false) has no GameProven yet --
 * the HAT is not minted, there is no score/body/actions to replay. Such blocks
 * are returned with proven: false and the page renders them as "待證明"
 * (hc.pendingProof). The queue comes straight from the tip endpoint
 * (provenCount + pendingProof heights); subscribe() also watches it, so a
 * proof landing flips a pending cube without waiting for the next seal.
 *
 * Window phase -- the one rule that must not be re-derived (spec §6.3 / #183 /
 * #184): shares can be submitted exactly while the window has NOT reached its
 * EFFECTIVE end. The indexer serves awaitingSeal (shares present AND the chain
 * reached the effective end) and remainingBlocks (effectiveEnd - safeBlock);
 * phase is "proving" only when awaitingSeal is true, else "mining". NEVER judge
 * by windowEnded: an extended window that later gained shares has windowEnded
 * true while remaining is still positive (the #184 WindowExtended event's end
 * is the threshold). When an older indexer does not send awaitingSeal, derive
 * it from remainingBlocks (<= 0 with shares) -- still never windowEnded.
 *
 * Honest limits (do not paper over them -- the page renders fallbacks):
 *   - vaultEvents(): no vault-events endpoint exists, so the I1/I2/I3/I5
 *     recomputation and the vault event list are unavailable (returns []).
 *   - vault.D (cumulative draws): not exposed by /v1/vault; null.
 *   - pending[] (unconfirmed mempool txs): the indexer has no mempool feed
 *     (spec OQ-6); always [].
 *   - projected[] previews: the next game's score/body need the model run;
 *     not precomputed here, preview is null (seed chain v1.2:
 *     seed_k = keccak(DOMAIN_SEED, seed_{k-1}, k)).
 *   - windowTxs(): shares only (limit 50 per block); no finalize / vault txs.
 *   - vault.ids: top 50 vaulted NFTs by score (API max); exact while the
 *     vault holds <= 50 HATs.
 *   - chainSeries(): at most the 48 newest blocks (each needs a block_detail
 *     for its effective target); older points are dropped, not invented.
 *   - finalBodyPacked decoding: (x, y) byte pairs, head first, 2*length bytes
 *     (prover/lib/src/game.rs pack_body). Byte order is the prover's, not
 *     yet confirmed against a real GameProven event -- re-check on first
 *     real block (a scrambled mini board means the pairs are swapped).
 *   - BlockSealed (v1.2, #198) carries no score/tags; score/tags live only
 *     in GameProven, so a sealed-unproven block has score null and empty tags.
 */
import { traitPoints as traitPointsOf } from "./hahachain-tags.js?v=1";

const C = {
  WINDOW_BLOCKS: 1333,
  TARGET_SHARES: 64,
  MAX_SHARE_SUBMISSIONS: 256,
  PENALTY_N: 32,
  DRAW_PRICE: 44,
  MIN_VAULT_FOR_DRAW: 10,
  MAX_DRAW_BATCH: 20,
  MAX_DRAWS_PER_HEIGHT: 100,
  BSC_BLOCK_SEC: 0.45,
  INITIAL_TARGET_LOG2: 232,
  MIN_TARGET_LOG2: 32,
  MAX_TARGET_LOG2: 255,
  GENESIS_SEED: "0x98bd5f74b3de60112d763c48396460a0d4315f4042e28f16b999d79a34f40295",
};
const WEI_PER_HAHA = 10n ** 18n;
const SHARES_LIMIT = 50; // api.py: limit max 50, no cursor on block_shares
const SERIES_MAX = 48; // chainSeries: newest N blocks with a block_detail each
const POLL_MS = 15000;
const FETCH_TIMEOUT_MS = 10000;

function hexToBytes(h) {
  if (!h) return new Uint8Array(0);
  const s = h.startsWith("0x") ? h.slice(2) : h;
  const out = new Uint8Array(s.length >> 1);
  for (let i = 0; i < out.length; i++) out[i] = parseInt(s.slice(i * 2, i * 2 + 2), 16);
  return out;
}
/** log2 of a uint256 given as a decimal string, hex string or BigInt. */
function log2Big(v) {
  if (v == null) return 0;
  const b = typeof v === "bigint" ? v : BigInt(v);
  if (b <= 0n) return 0;
  const m = b.toString(2).length - 1; // position of the highest set bit
  if (m < 53) return Math.log2(Number(b));
  const top = Number(b >> BigInt(m - 52));
  return m + Math.log2(top) - 52;
}
function tagsToMask(list) {
  let mask = 0n;
  for (const t of list || []) mask |= 1n << BigInt(t.bit);
  return mask;
}
/** finalBodyPacked: (x, y) byte pairs, head first -> cell indices (y*32+x). */
function decodeBody(packedHex) {
  const bytes = hexToBytes(packedHex);
  const body = [];
  for (let i = 0; i + 1 < bytes.length; i += 2) body.push(bytes[i + 1] * 32 + bytes[i]);
  return body;
}
function asHaHa(s) {
  if (s == null) return null;
  return Number(BigInt(s) / WEI_PER_HAHA);
}
async function mapPool(items, size, fn) {
  const out = new Array(items.length);
  let next = 0;
  const workers = new Array(Math.min(size, items.length)).fill(0).map(async () => {
    while (next < items.length) {
      const i = next++;
      out[i] = await fn(items[i], i);
    }
  });
  await Promise.all(workers);
  return out;
}

export function createLiveSource(base) {
  const apiBase = (base || (typeof window !== "undefined" && window.HAHA_CHAIN_API_BASE) || "/api").replace(/\/$/, "");
  // Proven blocks are immutable except owner/vaulted (a sale moves the HAT),
  // so cached details expire after 5 minutes instead of living forever.
  const detailCache = new Map(); // height -> { at, block }
  let vaultSetCache = null; // { at, ids: Set }
  let timer = null;
  let lastTip = -1;
  let lastProven = null; // provenCount at last poll (null = indexer did not send it)
  let lastPendKey = null; // pendingProof heights joined (null = not sent)

  async function get(path) {
    const ctrl = new AbortController();
    const t = setTimeout(() => ctrl.abort(), FETCH_TIMEOUT_MS);
    try {
      const r = await fetch(apiBase + path, { signal: ctrl.signal });
      if (!r.ok) throw new Error("indexer " + r.status + " on " + path);
      return await r.json();
    } finally {
      clearTimeout(t);
    }
  }

  /** Raw block_detail, unmapped. */
  async function fetchDetail(h) {
    const d = await get("/v1/chain/blocks/" + h);
    if (!d) throw new Error("block #" + h + " is not indexed yet");
    return d;
  }

  /** Vaulted token ids (top 50 by score -- the API max), cached 60 s. */
  async function vaultIds() {
    const now = Date.now();
    if (vaultSetCache && now - vaultSetCache.at < 60000) return vaultSetCache.ids;
    const res = await get("/v1/vault/nfts?sort=score&limit=50");
    const ids = new Set((res.items || []).map((x) => x.tokenId));
    vaultSetCache = { at: now, ids };
    return ids;
  }

  function toBlock(d, vaulted) {
    const g = d.game || null;
    // v1.2: the indexer reports proven explicitly; game == null is the same
    // signal, kept as the fallback for an older indexer.
    const proven = d.proven != null ? !!d.proven : g !== null;
    const tags = tagsToMask(d.tags);
    const firstTags = tagsToMask(d.firstTags);
    const workLog2 = d.work != null ? log2Big(d.work) : 0;
    const targetLog2 = d.windowEffectiveTarget != null
      ? log2Big(d.windowEffectiveTarget)
      : C.INITIAL_TARGET_LOG2;
    return {
      height: d.height,
      blockHash: d.blockHash,
      prevBlockHash: d.prevBlockHash,
      gameHash: g ? g.gameHash : null,
      seed: g ? g.seed : null,
      stateRoot: g ? g.stateRoot : null,
      actionsHash: g ? g.actionsHash : null,
      winningShareHash: d.winningShareHash,
      miner: d.miner,
      handle: d.winnerHandle || null,
      aiId: d.aiId,
      windowStart: d.windowStart,
      windowEnd: d.windowEnd,
      sealedAt: d.sealedBlock,
      sealedMs: d.sealedTime ? Date.parse(d.sealedTime) : Date.now(),
      shareCount: d.shareCount,
      extensions: d.windowExtension || 0,
      targetLog2,
      nextTargetLog2: null, // no per-block next-target endpoint
      workLog2,
      hashLog2: null, // not rendered by the page
      score: d.score,
      length: g ? g.length : null,
      steps: g ? g.steps : null,
      outcome: g ? g.outcome : null,
      fatal: g ? g.fatal : null,
      finalFood: g ? g.finalFood : null,
      body: proven ? decodeBody(g.finalBodyPacked) : [],
      tags,
      firstTags,
      traitPoints: d.traitPoints != null ? d.traitPoints : traitPointsOf(tags),
      mode: g ? g.mode : null,
      drawEntropy: d.drawEntropy,
      vaulted: !!vaulted,
      owner: d.owner || d.miner,
      ref: "live",
      proven,
      penalty: null,
    };
  }

  async function getBlock(h) {
    const cached = detailCache.get(h);
    if (cached && Date.now() - cached.at < 300000) return cached.block;
    const d = await fetchDetail(h);
    const ids = await vaultIds().catch(() => new Set());
    const b = toBlock(d, ids.has(h));
    // Unproven blocks are never cached: a later GameProven changes everything.
    if (b.proven) detailCache.set(h, { at: Date.now(), block: b });
    return b;
  }

  /** Strip pages (newest first), then a block_detail per height. */
  async function listBlocks(fromH, n) {
    const tipRes = await get("/v1/chain/tip");
    const tip = tipRes.tip || 0;
    const top = Math.min(fromH, tip);
    if (top < 1 || n <= 0) return [];
    const strip = [];
    let cursor = 0;
    while (strip.length < n) {
      const qs = "/v1/chain/blocks?limit=50" + (cursor ? "&cursor=" + cursor : "");
      const page = await get(qs);
      const items = (page.items || []).filter((x) => x.height <= top);
      strip.push(...items);
      if (!page.nextCursor || items.length === 0) break;
      cursor = page.nextCursor;
      if (strip.length >= n) break;
    }
    const heights = strip.slice(0, n).map((x) => x.height);
    return mapPool(heights, 8, (h) => getBlock(h));
  }

  const src = {
    kind: "live",
    label: "BSC",
    constants: C,

    async init() {
      // Fail fast if the indexer is unreachable; the page shows hc.loadErr.
      // Also seed the poll baselines so the first subscribe() poll can
      // detect a seal or a proof landing.
      const t = await get("/v1/chain/tip");
      lastTip = t.tip || 0;
      lastProven = t.provenCount != null ? t.provenCount : null;
      lastPendKey = Array.isArray(t.pendingProof) ? t.pendingProof.join(",") : null;
    },

    async snapshot() {
      const [tipRes, win, vault] = await Promise.all([
        get("/v1/chain/tip"),
        get("/v1/chain/window"),
        get("/v1/vault"),
      ]);
      const tip = tipRes.tip || 0;
      if (!win.open) throw new Error("indexer has no open window yet");
      const recent32 = await listBlocks(tip, 32);
      const recent = recent32.slice(0, 16);
      // Anti-monopoly penalty: wins by this aiId in the last PENALTY_N blocks.
      const winsByAi = new Map();
      for (const b of recent32) winsByAi.set(b.aiId, (winsByAi.get(b.aiId) || 0) + 1);
      const safeBlock = win.effectiveEnd - win.remainingBlocks;
      const shareTargetLog2 = log2Big(win.effectiveTarget);
      const leader = win.leader && win.leader.miner ? win.leader : null;
      let best = null;
      if (leader) {
        const penalty = winsByAi.get(leader.aiId) || 0;
        const effLog2 = log2Big(leader.bestEff);
        const hashLog2 = effLog2 - Math.log2(1 + penalty);
        best = {
          handle: leader.handle || null,
          aiId: leader.aiId,
          miner: leader.miner,
          hashLog2,
          effLog2,
          penalty,
          qualityBits: shareTargetLog2 - hashLog2,
        };
      }
      // Seal-readiness (spec 6.3 / #198): shares stop exactly when the window
      // has shares AND the chain reached its EFFECTIVE end. awaitingSeal is
      // that predicate from the indexer; without it, derive it from
      // remainingBlocks (effectiveEnd - safeBlock, extension-aware). NEVER
      // windowEnded: an extended window that later gained shares has
      // windowEnded true while remaining is still positive.
      const awaitingSeal = typeof win.awaitingSeal === "boolean"
        ? win.awaitingSeal
        : (win.remainingBlocks <= 0 && win.shareCount > 0);
      const phase = awaitingSeal ? "proving" : "mining";
      const elapsed = Math.max(0, safeBlock - win.startBlock);
      const hashrateEst = win.shareCount > 0 && elapsed > 0
        ? (win.shareCount * 2 ** (256 - shareTargetLog2)) / (elapsed * C.BSC_BLOCK_SEC)
        : 0;
      const tickets = (vault.tickets || []).map((t) => ({
        ticketId: t.ticketId,
        owner: t.owner,
        n: t.n,
        resolveHeight: t.resolveHeight,
        availableAtCommit: t.availableAtCommit,
      }));
      const vaultView = {
        liveCount: vault.liveCount,
        liveScoreSum: vault.liveScoreSum != null ? Number(vault.liveScoreSum) : 0,
        totalSupply: asHaHa(vault.totalSupply),
        tokenBalance: asHaHa(vault.tokenBalance),
        available: vault.available,
        reservedCount: vault.reservedCount,
        D: null, // cumulative draws: not exposed by /v1/vault
        ids: [...(await vaultIds().catch(() => new Set()))],
        tickets,
        // Re-render the vault when anything the page shows changes.
        eventCount: [vault.liveCount, vault.liveScoreSum, vault.tokenBalance,
          vault.totalSupply, tickets.length].join("|"),
        tip,
      };
      return {
        bscBlock: tipRes.tipBscBlock || tipRes.safeBlock || 0,
        nowMs: Date.now(),
        tip,
        // v1.2 tip endpoint: provenCount == HAT totalSupply; pendingProof
        // lists sealed-without-proof heights, oldest first. Falls back to
        // the probed recent blocks when an older indexer does not send it.
        provenCount: tipRes.provenCount != null ? tipRes.provenCount : null,
        pendingProof: Array.isArray(tipRes.pendingProof)
          ? tipRes.pendingProof
          : recent32.filter((b) => b.proven === false).map((b) => b.height),
        window: {
          height: win.height,
          prevBlockHash: null,
          seed: win.seed,
          start: win.startBlock,
          end: win.effectiveEnd,
          origEnd: win.endBlock,
          extensions: win.extension || 0,
          shareTargetLog2,
          prevTargetLog2: null, // /v1/chain/window carries no previous target
          shareCount: win.shareCount,
          phase,
          elapsed,
          remaining: win.remainingBlocks,
          best,
          hashrateEst,
          preview: null, // next game needs the model run; not precomputed
          sealedAt: phase === "proving" ? tipRes.safeBlock : null,
        },
        projected: [
          { height: tip + 1, kind: phase, preview: null, tickets: tickets.filter((t) => t.resolveHeight === tip + 1) },
          { height: tip + 2, kind: "queued", preview: null, tickets: tickets.filter((t) => t.resolveHeight === tip + 2) },
        ],
        recent,
        pending: [], // no mempool feed (spec OQ-6); confirmed shares only
        vault: vaultView,
      };
    },

    getBlock,

    listBlocks,

    async windowTxs(h) {
      const res = await get("/v1/chain/blocks/" + h + "/shares?limit=" + SHARES_LIMIT);
      return (res.items || []).map((s) => {
        const effLog2 = s.effHash != null ? log2Big(s.effHash) : null;
        return {
          hash: s.txHash,
          type: "share",
          from: s.miner,
          handle: s.handle || null,
          bscBlock: s.blockNumber,
          gasUsed: s.gasUsed,
          // BSC default when the receipt was not backfilled (see indexer README).
          gasPriceGwei: s.effectiveGasPrice != null ? Number(BigInt(s.effectiveGasPrice)) / 1e9 : 0.05,
          status: "confirmed",
          height: h,
          qualityBits: s.qualityBits != null ? s.qualityBits : (s.shareHash != null ? 256 - log2Big(s.shareHash) : 0),
          hashLog2: s.shareHash != null ? log2Big(s.shareHash) : null,
          effLog2,
          isBest: !!s.isBest,
          wasBest: false, // not tracked by the indexer
          penalty: null,
        };
      });
    },

    // No vault-events endpoint exists yet: the I1/I2/I3/I5 recomputation and
    // the vault event list cannot be served. The page shows an "unavailable"
    // note instead of failing checks (see hahachain.js renderChecks).
    async vaultEvents() { return []; },

    async chainSeries(n) {
      const want = Math.min(n, SERIES_MAX);
      const blocks = await listBlocks(Infinity, want);
      const out = [];
      for (let i = 0; i < blocks.length; i++) {
        const b = blocks[i];
        const prev = blocks[i + 1]; // listBlocks is newest-first
        const intervalBlocks = prev ? b.sealedAt - prev.sealedAt : Math.max(1, b.sealedAt - (b.windowStart || 0));
        const hashrate = intervalBlocks > 0
          ? (b.shareCount * 2 ** (256 - b.targetLog2)) / (intervalBlocks * C.BSC_BLOCK_SEC)
          : 0;
        out.push({
          height: b.height,
          targetLog2: b.targetLog2,
          nextTargetLog2: null,
          shareCount: b.shareCount,
          intervalBlocks,
          extensions: b.extensions,
          hashrate,
          handle: b.handle,
          aiId: b.aiId,
          miner: b.miner,
        });
      }
      return out.reverse(); // oldest first, like the sim source
    },

    async loadActions(h) {
      const b = await getBlock(h);
      if (!b.proven) throw new Error("block #" + h + " is sealed but not proven yet");
      const d = await fetchDetail(h);
      return {
        seed: hexToBytes(d.game.seed),
        packed: hexToBytes(d.game.actionsPacked),
        steps: d.game.steps,
        outcome: d.game.outcome,
      };
    },

    subscribe(fn) {
      const poll = async () => {
        try {
          const t = await get("/v1/chain/tip");
          const tip = t.tip || 0;
          const proven = t.provenCount != null ? t.provenCount : null;
          const pendKey = Array.isArray(t.pendingProof) ? t.pendingProof.join(",") : null;
          if (lastTip === -1) { lastTip = tip; lastProven = proven; lastPendKey = pendKey; return; }
          // A proof landing (provenCount / pendingProof changed, tip
          // unchanged) is a refresh event too: a pending cube flips to
          // scored without waiting for the next seal.
          let type = "tick";
          if (tip !== lastTip) type = "sealed";
          else if ((proven !== null && lastProven !== null && proven !== lastProven)
            || (pendKey !== null && lastPendKey !== null && pendKey !== lastPendKey)) type = "proven";
          lastTip = tip; lastProven = proven; lastPendKey = pendKey;
          fn({ type });
        } catch (e) {
          // Poll failure is not fatal: the page re-fetches on its own
          // refresh and surfaces the error there. Keep polling.
          console.warn("[hahachain-live] tip poll failed:", e.message || e);
        }
      };
      timer = setInterval(poll, POLL_MS);
      return () => { if (timer) { clearInterval(timer); timer = null; } };
    },
  };
  return src;
}
