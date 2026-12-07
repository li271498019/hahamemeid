# HahaChain indexer — read-only HTTP API (spec 15.2 page data).
#
# Stdlib only (http.server), binds 127.0.0.1:8788 — V1's API is on 8787,
# this is a different service and must not collide. nginx strips the
# /api prefix in front of it (same pattern as V1). No writes, no keys.
#
# Pagination follows the V1 convention: limit default 24, max 50,
# cursor pagination with nextCursor; empty lists return 200.
#
# Derived values computed here (not in SQL) because their tables live
# in Python: Trait Tier / trait points (tags.py weights, spec 9.2.6),
# share quality (decoders.share_quality_bits), window countdown math
# (spec 15.2: remaining BSC blocks x 0.45s), quoteSwap preview.
#
# Vault red alarms (spec 15.2) are served from checks.py results cached
# in the `hc_checks` table? No — checks.py runs separately (cron or
# watchdog) and the API reads the live ledgers directly for I1/I2 via
# the v_hc_vault_summary view plus a `checks` endpoint that runs the
# cheap SQL checks on demand. The expensive full re-check stays in
# checks.py (run it on a schedule, not per request).

import argparse
import json
import math
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import psycopg2
import psycopg2.extras

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from abis import (DRAW_PRICE, MIN_VAULT_FOR_DRAW, TARGET_SHARES,
                  WINDOW_BLOCKS, awaiting_seal, effective_window)
from common import get_config
from tags import (MAX_TAG_BIT, score_tier, tag_names, trait_points,
                  trait_points_pending, trait_tier)

BSC_BLOCK_SECONDS = 0.45  # spec 6.3, display only


def _limit(qs):
    try:
        n = int(qs.get("limit", ["24"])[0])
    except ValueError:
        n = 24
    return max(1, min(50, n))


def _cursor(qs):
    try:
        return int(qs.get("cursor", ["0"])[0])
    except ValueError:
        return 0


def _hex(b):
    return "0x" + bytes(b).hex() if b is not None else None


def _window_effective(win, safe_block):
    """Effective window (extension, effective_end, effective_target)
    for one hc_windows row (or v_hc_current_window row).

    Two sources, in precedence order:
    - A WindowExtended event was recorded for this window
      (win["extended"] is true, set by store.apply_window_extended
      from the event's newEnd/newTarget): serve the event's values.
      #184 emits the event exactly when the first share lands at the
      extended threshold, so the window now has shares -- the
      contract's _effectiveWindow would return the nominal stored
      values from here on, but the page must show the threshold the
      window actually sealed at, i.e. the event's. The extension
      count is derived from the event end:
      (event_end - end_block) // WINDOW_BLOCKS.
    - Otherwise the pure formula (abis.effective_window, PR #183):
      no extension before end or once the window has shares; an empty
      window past end extends by
      (safe_block - end_block) // WINDOW_BLOCKS + 1 spans.
    Returns (extension, effective_end, effective_target)."""
    if win["extended"]:
        eff_end = int(win["effective_end"])
        eff_target = int(win["effective_target"])
        return ((eff_end - int(win["end_block"])) // WINDOW_BLOCKS,
                eff_end, eff_target)
    return effective_window(int(win["end_block"]), int(win["share_target"]),
                            safe_block, share_count=int(win["share_count"]))


class Api:
    def __init__(self, dsn, vault_address):
        self.dsn = dsn
        self.vault_address = (vault_address or "").lower()

    def conn(self):
        return psycopg2.connect(self.dsn)

    # -- chain --
    def tip(self):
        with self.conn() as c, c.cursor() as cur:
            cur.execute("SELECT tip, tip_bsc_block FROM v_hc_tip")
            tip, bsc = cur.fetchone()
            cur.execute("SELECT proven_count FROM v_hc_proven_count")
            proven = cur.fetchone()[0]
            cur.execute("SELECT height FROM v_hc_pending_proof")
            pending = [int(r[0]) for r in cur.fetchall()]
            cur.execute("SELECT safe_block FROM hc_checkpoint WHERE id = 1")
            row = cur.fetchone()
            safe = row[0] if row else 0
        # #198: tip is the SEALED height; provenCount (== HAT
        # totalSupply) counts only proven heights. pendingProof lists
        # sealed-without-proof heights, oldest first.
        return {"tip": int(tip), "tipBscBlock": int(bsc),
                "provenCount": int(proven),
                "pendingProof": pending,
                "safeBlock": int(safe)}

    def blocks(self, qs):
        limit = _limit(qs)
        cursor = _cursor(qs)  # height cursor: return heights < cursor
        with self.conn() as c, c.cursor(
                cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            if cursor:
                cur.execute(
                    "SELECT height, score, share_count, work, miner, ai_id, "
                    "winner_handle, sealed_block, sealed_time, block_hash, "
                    "game_hash, proven FROM v_hc_block_strip WHERE height < %s "
                    "ORDER BY height DESC LIMIT %s", (cursor, limit + 1))
            else:
                cur.execute(
                    "SELECT height, score, share_count, work, miner, ai_id, "
                    "winner_handle, sealed_block, sealed_time, block_hash, "
                    "game_hash, proven FROM v_hc_block_strip ORDER BY height DESC "
                    "LIMIT %s", (limit + 1,))
            rows = cur.fetchall()
        items = []
        for r in rows[:limit]:
            items.append({
                "height": int(r["height"]), "score": r["score"],
                # score is None while sealed-without-proof (#198): the
                # HAT and its score do not exist yet.
                "proven": bool(r["proven"]),
                "shareCount": r["share_count"], "work": str(r["work"]),
                "workLog2": round(math.log2(int(r["work"])), 2)
                if int(r["work"]) > 0 else None,
                "miner": _hex(r["miner"]), "aiId": _hex(r["ai_id"]),
                "winnerHandle": r["winner_handle"],
                "sealedBlock": r["sealed_block"],
                "sealedTime": r["sealed_time"].isoformat()
                if r["sealed_time"] else None,
                "blockHash": _hex(r["block_hash"]),
                "gameHash": _hex(r["game_hash"])})
        nxt = int(rows[limit]["height"]) if len(rows) > limit else None
        return {"items": items, "nextCursor": nxt}

    def block_detail(self, height):
        with self.conn() as c, c.cursor(
                cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT * FROM hc_blocks WHERE height = %s", (height,))
            b = cur.fetchone()
            if not b:
                return None
            cur.execute("SELECT * FROM hc_games WHERE height = %s", (height,))
            g = cur.fetchone()
            cur.execute("SELECT owner FROM hc_owners WHERE token_id = %s",
                        (height,))
            o = cur.fetchone()
            cur.execute("SELECT handle FROM hc_handle_cache "
                        "WHERE address = %s", (bytes(b["miner"]),))
            h = cur.fetchone()
            # The block's own window (hc_windows, a separate table from
            # hc_blocks/hc_games -- GameProven and BlockSealed stay in
            # separate tables and the game may be empty, i.e. None).
            # Extension is evaluated at seal time, i.e. with
            # safe_block = sealed_block, per _effectiveWindow() (#183):
            # a sealed window has shares, so it never extends -- unless
            # a WindowExtended event was recorded for it, in which case
            # the event's effective end/target are served (see
            # _window_effective).
            cur.execute("SELECT start_block, end_block, share_target, "
                        "share_count, extended, effective_end, "
                        "effective_target FROM hc_windows WHERE height = %s",
                        (height,))
            win = cur.fetchone()
        # #198: score/tags live in the GAME row (GameProven is the only
        # source). A sealed-without-proof block has no game row: score
        # is None, tags are empty, proven is False — the HAT does not
        # exist yet. hc_blocks.tags/score are only a mirror, never read
        # here.
        proven = g is not None
        tags = int(g["tags"]) if proven else 0
        first_tags = int(g["first_tags"]) if proven else 0
        score = g["score"] if proven else None
        if win:
            w_ext, w_eff_end, w_eff_target = _window_effective(
                win, int(b["sealed_block"]))
            window_start, window_end = win["start_block"], win["end_block"]
            window_share_count = win["share_count"]
        else:
            w_ext, w_eff_end, w_eff_target = None, None, None
            window_start, window_end = None, None
            window_share_count = None
        return {
            "height": height, "blockHash": _hex(b["block_hash"]),
            "prevBlockHash": _hex(b["prev_block_hash"]),
            "seed": _hex(b["seed"]),
            "drawEntropy": _hex(b["draw_entropy"]),
            "miner": _hex(b["miner"]), "aiId": _hex(b["ai_id"]),
            "winnerHandle": h["handle"] if h else None,
            "winningShareHash": _hex(b["winning_share_hash"]),
            "work": str(b["work"]), "shareCount": b["share_count"],
            "proven": proven,
            "provenBlock": b["proven_block"],
            "score": score,
            "scoreTier": score_tier(score) if score is not None else None,
            "tags": [{"bit": bit, "name": name, "group": grp}
                     for bit, name, grp in tag_names(tags)],
            "firstTags": [{"bit": bit, "name": name, "group": grp}
                          for bit, name, grp in tag_names(first_tags)],
            "traitPoints": trait_points(tags),
            "traitTier": trait_tier(trait_points(tags)),
            "traitPointsPending": trait_points_pending(tags),
            "owner": _hex(o["owner"]) if o else None,
            "game": None if not g else {
                "gameHash": _hex(g["game_hash"]), "mode": g["mode"],
                "prover": _hex(g["prover"]), "seed": _hex(g["seed"]),
                "stateRoot": _hex(g["state_root"]),
                "actionsHash": _hex(g["actions_hash"]),
                "score": g["score"], "length": g["length"],
                "steps": g["steps"], "outcome": g["outcome"],
                "fatal": g["fatal"], "finalFood": g["final_food"],
                "finalBodyPacked": _hex(g["final_body_packed"]),
                "actionsPacked": _hex(g["actions_packed"])},
            "sealedBlock": b["sealed_block"],
            "sealedTime": b["sealed_time"].isoformat()
            if b["sealed_time"] else None,
            "provenTime": b["proven_time"].isoformat()
            if b.get("proven_time") else None,
            # Seal snapshot (#198): the sealed-header values as sealed,
            # straight from hc_blocks — the P_* tags were computed from
            # these, so they are the snapshot the page (and any tag
            # audit) must use.
            "sealShareTarget": (str(b["share_target"])
                                if b.get("share_target") is not None
                                else None),
            "sealExtensions": b.get("extensions"),
            "windowStart": window_start,
            "windowEnd": window_end,
            "windowExtension": w_ext,
            "windowEffectiveEnd": w_eff_end,
            "windowEffectiveTarget": (str(w_eff_target)
                                      if w_eff_target is not None
                                      else None),
            "windowShareCount": window_share_count}

    def block_shares(self, height, qs):
        limit = _limit(qs)
        with self.conn() as c, c.cursor(
                cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT s.*, h.handle FROM hc_shares s LEFT JOIN "
                "hc_handle_cache h ON h.address = s.miner "
                "WHERE s.height = %s ORDER BY s.share_index LIMIT %s",
                (height, limit))
            rows = cur.fetchall()
            cur.execute("SELECT best_hash FROM hc_windows WHERE height = %s",
                        (height,))
            best = cur.fetchone()
        best_hash = bytes(best["best_hash"]).hex() if best and best["best_hash"] else None
        return {"height": height, "items": [{
            "shareIndex": r["share_index"], "miner": _hex(r["miner"]),
            "handle": r["handle"], "aiId": _hex(r["ai_id"]),
            "nonce": str(r["nonce"]), "shareHash": _hex(r["share_hash"]),
            "effHash": str(r["eff_hash"]),
            "qualityBits": r["quality_bits"],
            "leadingZeroBits": r["leading_zero_bits"],
            "gasUsed": r["gas_used"],
            "effectiveGasPrice": str(r["eff_gas_price"])
            if r["eff_gas_price"] is not None else None,
            "isBest": bytes(r["share_hash"]).hex() == best_hash,
            "txHash": _hex(r["tx_hash"]),
            "blockNumber": r["block_number"]} for r in rows]}

    def window(self):
        with self.conn() as c, c.cursor(
                cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT * FROM v_hc_current_window")
            w = cur.fetchone()
            cur.execute("SELECT safe_block FROM hc_checkpoint WHERE id = 1")
            safe = cur.fetchone()
            cur.execute("SELECT old_target, new_target FROM hc_retargets "
                        "ORDER BY next_height DESC LIMIT 1")
            r = cur.fetchone()
        if not w:
            return {"open": False}
        safe_block = safe["safe_block"] if safe else 0
        # Read-time lazy extension (spec 6.3 / HahaChain._effectiveWindow
        # as fixed by PR #183): an empty window past its end extends by
        # (safe_block - end_block) // WINDOW_BLOCKS + 1 spans, so the
        # countdown stays positive -- remaining is in (0, WINDOW_BLOCKS]
        # while the window is empty and open. A window with shares never
        # extends: remaining <= 0 there is legitimate, not an error --
        # the window has ended and the page should show "awaiting
        # seal". If a WindowExtended event was recorded for this
        # window (#184, merged with #198), the event's effective end/target are served
        # instead (see _window_effective).
        extension, effective_end, effective_target = _window_effective(
            w, safe_block)
        remaining = effective_end - safe_block
        direction = None
        if r:
            if int(r["new_target"]) > int(r["old_target"]):
                direction = "down"  # target up = easier = difficulty down
            elif int(r["new_target"]) < int(r["old_target"]):
                direction = "up"
            else:
                direction = "flat"
        handle = None
        if w["best_miner"]:
            with self.conn() as c, c.cursor() as cur:
                cur.execute("SELECT handle FROM hc_handle_cache "
                            "WHERE address = %s", (bytes(w["best_miner"]),))
                row = cur.fetchone()
                handle = row[0] if row else None
        return {
            "open": True, "height": int(w["height"]),
            "seed": _hex(w["seed"]),
            "shareTarget": str(w["share_target"]),
            "effectiveTarget": str(effective_target),
            "startBlock": w["start_block"], "endBlock": w["end_block"],
            "effectiveEnd": effective_end,
            "extended": extension > 0,
            "extension": extension,
            "extensions": extension,
            "windowEnded": safe_block >= int(w["end_block"]),
            # #198 currentWindow().awaitingSeal: shares present and the
            # chain has reached the EFFECTIVE end (the event's end when
            # a WindowExtended was recorded, else the as-opened end).
            # The page must judge seal-readiness from this, never from
            # windowEnded alone: an extended window can have
            # windowEnded true while awaitingSeal is still false.
            "awaitingSeal": awaiting_seal(int(w["share_count"]),
                                          safe_block, effective_end),
            "remainingBlocks": remaining,
            "remainingMinutes": round(remaining * BSC_BLOCK_SECONDS / 60, 1),
            "shareCount": w["share_count"],
            "targetShares": TARGET_SHARES,
            "windowBlocks": WINDOW_BLOCKS,
            "difficultyDirection": direction,
            "leader": {"miner": _hex(w["best_miner"]),
                       "aiId": _hex(w["best_ai_id"]),
                       "handle": handle,
                       "bestHash": _hex(w["best_hash"]),
                       "bestEff": str(w["best_eff"])
                       if w["best_eff"] is not None else None}}

    # -- vault --
    def vault(self):
        with self.conn() as c, c.cursor(
                cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT * FROM v_hc_vault_summary")
            s = cur.fetchone()
            cur.execute("SELECT bucket, count FROM v_hc_score_histogram")
            hist = {r["bucket"]: r["count"] for r in cur.fetchall()}
            cur.execute("SELECT bit, count FROM v_hc_vault_tag_counts")
            tag_counts = {str(r["bit"]): r["count"] for r in cur.fetchall()}
            cur.execute("SELECT token_id, score FROM v_hc_top_score_vault")
            top_score = [{"tokenId": int(r["token_id"]),
                          "score": r["score"]} for r in cur.fetchall()]
            cur.execute("SELECT v.token_id, v.score, g.tags FROM "
                        "hc_vault_nfts v JOIN hc_games g "
                        "ON g.height = v.token_id WHERE v.vaulted")
            trait_rows = []
            for r in cur.fetchall():
                pts = trait_points(int(r["tags"]))
                trait_rows.append((pts, int(r["token_id"]), r["score"]))
            trait_rows.sort(reverse=True)
            top_trait = [{"tokenId": tid, "score": sc,
                          "traitPoints": pts, "traitTier": trait_tier(pts)}
                         for pts, tid, sc in trait_rows[:20]]
            cur.execute("SELECT * FROM v_hc_tickets_open")
            tickets = [{"ticketId": int(r["ticket_id"]),
                        "owner": _hex(r["owner"]),
                        "to": _hex(r["to_addr"]), "n": r["n"],
                        "resolveHeight": int(r["resolve_height"]),
                        "availableAtCommit": r["available_at_commit"],
                        "paid": str(r["paid"]),
                        "settledDraws": r["settled_draws"]}
                       for r in cur.fetchall()]
            cur.execute("SELECT tip FROM v_hc_tip")
            tip = int(cur.fetchone()["tip"])
        mu = float(s["mu_vault"]) if s["mu_vault"] is not None else None
        ev = float(s["expected_value_per_draw"]) \
            if s["expected_value_per_draw"] is not None else None
        return {
            "liveCount": s["live_count"],
            "liveScoreSum": str(s["live_score_sum"]),
            "muVault": mu,
            "expectedValuePerDraw": ev,
            "expectedValueAlert": bool(ev is not None and ev > 0),
            "tokenBalance": str(s["token_balance"]),
            "totalSupply": str(s["total_supply"]),
            "circulating": str(s["circulating"]),
            "reservedCount": s["reserved_count"],
            "available": s["available"],
            "drawPaused": bool(s["available"] is not None
                               and s["available"] <= MIN_VAULT_FOR_DRAW),
            "minVaultForDraw": MIN_VAULT_FOR_DRAW,
            "drawPrice": str(DRAW_PRICE),
            "scoreHistogram": hist,
            "tagCounts": tag_counts,
            "topScore": top_score,
            "topTraitTier": top_trait,
            "tickets": tickets,
            "tip": tip,
            "resolveHeightForNewDraw": tip + 2}

    def vault_nfts(self, qs):
        limit = _limit(qs)
        sort = qs.get("sort", ["score"])[0]
        order = ("score DESC, token_id ASC" if sort == "score"
                 else "token_id DESC")
        with self.conn() as c, c.cursor(
                cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT v.token_id, v.score, g.tags FROM hc_vault_nfts v "
                "JOIN hc_games g ON g.height = v.token_id "
                "WHERE v.vaulted ORDER BY %s LIMIT %s" % (order, limit))
            rows = cur.fetchall()
        items = []
        for r in rows:
            pts = trait_points(int(r["tags"]))
            items.append({"tokenId": int(r["token_id"]),
                          "score": r["score"],
                          "scoreTier": score_tier(r["score"]),
                          "traitPoints": pts,
                          "traitTier": trait_tier(pts)})
        if sort == "trait":
            items.sort(key=lambda x: -x["traitPoints"])
        return {"items": items}

    def quote(self, qs):
        ids = qs.get("ids", [""])[0]
        try:
            wanted = [int(x) for x in ids.split(",") if x.strip()]
        except ValueError:
            return {"error": "ids must be comma-separated heights"}
        if not wanted:
            return {"error": "ids required, e.g. ?ids=1,2,3"}
        with self.conn() as c, c.cursor() as cur:
            cur.execute("SELECT token_balance FROM hc_vault_state "
                        "WHERE id = 1")
            balance = int(cur.fetchone()[0])
            cur.execute("SELECT token_id, score FROM hc_games "
                        "WHERE height = ANY(%s)", (wanted,))
            found = {int(t): s for t, s in cur.fetchall()}
            cur.execute("SELECT token_id, owner FROM hc_owners "
                        "WHERE token_id = ANY(%s)", (wanted,))
            owners = {int(t): bytes(o).hex() for t, o in cur.fetchall()}
        missing = [i for i in wanted if i not in found]
        payout = sum(found.values()) * 10**18
        from_balance = min(balance, payout)
        return {
            "ids": wanted, "missing": missing,
            "scores": {str(k): v for k, v in found.items()},
            "payout": str(payout),
            "fromBalance": str(from_balance),
            "minted": str(payout - from_balance),
            "vaultTokenBalance": str(balance),
            "zeroScoreWarning": [i for i in wanted if found.get(i) == 0],
            "warning": "swap sends each NFT into the draw pool "
                       "(spec 10.3); a 0-score NFT swaps for 0 HAHA",
            "owners": owners}


def make_handler(api):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            path = parsed.path
            try:
                if path == "/health":
                    self._send(200, {"ok": True})
                elif path == "/v1/chain/tip":
                    self._send(200, api.tip())
                elif path == "/v1/chain/blocks":
                    self._send(200, api.blocks(qs))
                elif path == "/v1/chain/window":
                    self._send(200, api.window())
                elif path == "/v1/vault":
                    self._send(200, api.vault())
                elif path == "/v1/vault/nfts":
                    self._send(200, api.vault_nfts(qs))
                elif path == "/v1/vault/quote":
                    self._send(200, api.quote(qs))
                elif path.startswith("/v1/chain/blocks/"):
                    rest = path[len("/v1/chain/blocks/"):].split("/")
                    height = int(rest[0])
                    if len(rest) == 2 and rest[1] == "shares":
                        self._send(200, api.block_shares(height, qs))
                    elif len(rest) == 1:
                        d = api.block_detail(height)
                        self._send(200 if d else 404,
                                   d or {"error": "block not indexed"})
                    else:
                        self._send(404, {"error": "not found"})
                else:
                    self._send(404, {"error": "not found"})
            except ValueError:
                self._send(400, {"error": "bad height/cursor"})
            except Exception as e:  # noqa: BLE001 — API must not crash
                self._send(500, {"error": "internal: %s" % e})

    return Handler


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", default=None)
    ap.add_argument("--port", type=int, default=8788)
    args = ap.parse_args()
    cfg = get_config(args.env)
    api = Api(cfg["DATABASE_URL"], cfg["HAHA_CHAIN_VAULT"])
    srv = ThreadingHTTPServer(("127.0.0.1", args.port),
                              make_handler(api))
    print("haha-chain-api listening on 127.0.0.1:%d" % args.port, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
