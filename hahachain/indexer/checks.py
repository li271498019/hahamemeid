# HahaChain indexer — independent re-checks (spec 10.6 I1-I8, 15.2).
#
# These re-derive vault accounting from the raw event ledgers
# (hc_swaps, hc_swap_batches, hc_tickets, hc_draws, hc_haha_transfers),
# NOT from the incrementally maintained hc_vault_state row. If the two
# disagree, the page must show a red alarm (spec 15.2) — it means the
# indexer model is wrong or the chain broke an invariant.
#
#   I1: T + 44e18*D + Don == 1e18*S_all + V
#   I2: T - V == 1e18*S_all - 44e18*D - Don
#   I3: T only grows; T == sum of mints; T >= V >= 0
#   I4: any swapBatch that minted has tokenBalanceAfter == 0
#   I5: liveCount == vaulted slots; liveScoreSum == sum vaulted scores;
#       ownerOf(id) == VAULT <=> isVaulted(id)
#   I6: liveCount >= reservedCount; reserved == sum over open tickets
#       (n - settled_draws)
#   I7: each draw emits exactly 1 NFT; each ticket exactly n, no repeats
#   I8: sum of all HAHA balances == T  (needs full balance scan; this
#       check only verifies the mint side — see README OQ-5)
#
# Also checked here (not in 10.6, needed by the page):
#   C1: seed chain — seed_k == keccak(DOMAIN_SEED, seed_{k-1}, k)
#       (spec 4.1 v1.2), genesis seed == keccak("haha.meme").
#       Re-derived from the genesis seed alone, so a sealed-but-
#       unproven height (no hc_games row) cannot break the chain.
#   C2: no unknown/reserved tag bits set (spec 9.2.1, bits 120-255).
#   C3: blockHash recomputation (spec 4.1) — needs the deployed chain
#       address; skipped with a warning until contracts exist.
#   C4: draw tickets whose resolveHeight has passed but are not settled
#       (warning list, not a failure — settle is permissionless and lags).
#
# Usage: python3 checks.py [--env PATH] [--json]
# Exit 0 = all hard checks pass; exit 1 = any FAIL. Warnings do not
# change the exit code but are printed.

import argparse
import json
import sys

import psycopg2

from abis import DRAW_PRICE, GENESIS_SEED, next_seed
from common import get_config
from tags import removed_bits, unknown_bits

DRAW_PRICE_WEI = DRAW_PRICE


class Checker:
    def __init__(self, conn, vault_address):
        self.conn = conn
        self.vault = (vault_address or "").lower()
        self.results = []  # (name, status, detail)

    def _one(self, sql, args=()):
        with self.conn.cursor() as cur:
            cur.execute(sql, args)
            return cur.fetchone()[0]

    def _rows(self, sql, args=()):
        with self.conn.cursor() as cur:
            cur.execute(sql, args)
            return cur.fetchall()

    def record(self, name, ok, detail):
        self.results.append((name, "PASS" if ok else "FAIL", detail))

    def warn(self, name, detail):
        self.results.append((name, "WARN", detail))

    # ---- 10.6 identities ----
    def check_i1_i2(self):
        s_all = self._one("SELECT COALESCE(SUM(score),0) FROM hc_swaps")
        b = self._one("SELECT COALESCE(SUM(from_balance),0) "
                      "FROM hc_swap_batches")
        minted = self._one("SELECT COALESCE(SUM(minted),0) "
                           "FROM hc_swap_batches")
        d = self._one("SELECT COALESCE(SUM(n),0) FROM hc_tickets")
        t = self._one("SELECT COALESCE(SUM(amount),0) FROM hc_haha_transfers "
                      "WHERE from_addr = %s", (bytes(20),))
        total_in = self._one(
            "SELECT COALESCE(SUM(amount),0) FROM hc_haha_transfers "
            "WHERE to_addr = %s", (bytes.fromhex(self.vault[2:]),))
        don = total_in - DRAW_PRICE_WEI * d
        v = total_in - b  # V = 44e18*D + Don - B  (10.6)
        lhs1 = t + DRAW_PRICE_WEI * d + don
        rhs1 = 10**18 * s_all + v
        self.record("I1", lhs1 == rhs1,
                    "T=%s D=%s Don=%s | 1e18*S_all=%s V=%s (lhs-rhs=%s)"
                    % (t, d, don, 10**18 * s_all, v, lhs1 - rhs1))
        lhs2 = t - v
        rhs2 = 10**18 * s_all - DRAW_PRICE_WEI * d - don
        self.record("I2", lhs2 == rhs2,
                    "T-V=%s | 1e18*S_all-44e18*D-Don=%s (diff=%s)"
                    % (lhs2, rhs2, lhs2 - rhs2))
        self.record("I3", t >= v >= 0,
                    "T=%s V=%s (T>=V>=0, no burns exist per spec 10.1)"
                    % (t, v))
        # I3 mint side: every mint is a Transfer from 0x0, and total
        # minted via swapBatches must equal T (only Vault mints, 10.1).
        self.record("I3-minted", t == minted,
                    "T=%s vs sum(BatchSwapped.minted)=%s" % (t, minted))
        # I1/I2 also cross-check the live vault_state row.
        row = self._rows(
            "SELECT live_count, live_score_sum, token_balance, "
            "reserved_count, total_supply, total_swapped_score, "
            "total_from_balance, total_minted, total_draws, total_haha_in "
            "FROM hc_vault_state WHERE id = 1")
        if row:
            (lc, lss, tb, rc, ts, tss, tfb, tm, td, thi) = row[0]
            self.record("vault-state", (ts == t and tss == s_all
                                        and tfb == b and tm == minted
                                        and td == d and thi == total_in
                                        and tb == v),
                        "vault_state vs ledgers: T %s/%s, S_all %s/%s, "
                        "B %s/%s, Mn %s/%s, D %s/%s, in %s/%s, V %s/%s"
                        % (ts, t, tss, s_all, tfb, b, tm, minted, td, d,
                           thi, total_in, tb, v))

    def check_i4(self):
        bad = self._rows(
            "SELECT tx_hash, log_index, minted, token_balance_after "
            "FROM hc_swap_batches WHERE minted > 0 "
            "AND token_balance_after <> 0")
        self.record("I4", not bad,
                    "%d batches minted with non-zero balance after "
                    "(must be 0, spec 10.3)" % len(bad))

    def check_i5(self):
        lc, lss = self._rows(
            "SELECT live_count, live_score_sum FROM hc_vault_state "
            "WHERE id = 1")[0]
        n, s = self._rows(
            "SELECT COUNT(*), COALESCE(SUM(score),0) FROM hc_vault_nfts "
            "WHERE vaulted")[0]
        self.record("I5-count", lc == n,
                    "live_count=%s vs vaulted rows=%s" % (lc, n))
        self.record("I5-sum", lss == s,
                    "live_score_sum=%s vs sum vaulted scores=%s" % (lss, s))
        bad = self._rows(
            "SELECT COUNT(*) FROM hc_owners o JOIN hc_vault_nfts v "
            "ON v.token_id = o.token_id WHERE "
            "(v.vaulted AND o.owner <> %s) OR "
            "(NOT v.vaulted AND o.owner = %s)",
            (bytes.fromhex(self.vault[2:]), bytes.fromhex(self.vault[2:])))[0][0]
        self.record("I5-owner", bad == 0,
                    "%d ids where owner==vault disagrees with isVaulted"
                    % bad)

    def check_i6(self):
        lc, rc = self._rows(
            "SELECT live_count, reserved_count FROM hc_vault_state "
            "WHERE id = 1")[0]
        open_res = self._one(
            "SELECT COALESCE(SUM(n - settled_draws),0) FROM hc_tickets "
            "WHERE status <> 'settled'")
        self.record("I6", lc >= rc and rc == open_res,
                    "live=%s reserved=%s open-ticket reserved=%s"
                    % (lc, rc, open_res))

    def check_i7(self):
        bad_tickets = self._rows(
            "SELECT ticket_id, n, (SELECT COUNT(*) FROM hc_draws d "
            "WHERE d.ticket_id = t.ticket_id) FROM hc_tickets t "
            "WHERE status = 'settled' AND n <> "
            "(SELECT COUNT(*) FROM hc_draws d "
            "WHERE d.ticket_id = t.ticket_id)")
        self.record("I7-count", not bad_tickets,
                    "%d settled tickets with draw count != n"
                    % len(bad_tickets))
        dup = self._one(
            "SELECT COUNT(*) FROM (SELECT token_id FROM hc_draws "
            "GROUP BY token_id HAVING COUNT(*) > 1) x")
        self.record("I7-unique", dup == 0,
                    "%d tokenIds drawn more than once" % dup)

    # ---- extra page checks ----
    def check_seeds(self):
        # v1.2 seed chain (spec 4.1): seed_k is a pure function of the
        # genesis seed and k. Advance one expected value from genesis
        # instead of chaining through gameHash, so gaps are fine: a
        # sealed-but-unproven height has no hc_games row, and the
        # chain must still verify for every height that does.
        rows = self._rows(
            "SELECT g.height, g.seed FROM hc_games g "
            "ORDER BY g.height")
        bad = []
        want = GENESIS_SEED  # seed_1
        want_h = 1
        for height, seed in rows:
            h = int(height)
            if h < 1:
                bad.append((h, "height < 1"))
                continue
            while want_h < h:
                want = next_seed(want, want_h + 1)
                want_h += 1
            if bytes(seed) != want:
                bad.append((h, "seed != seed-chain value"))
        self.record("C1-seeds", not bad,
                    "%d heights checked, %d mismatches: %s"
                    % (len(rows), len(bad), bad[:5]))

    def check_tags(self):
        # #198: tags are authoritative in hc_games (GameProven is the
        # only event that carries them); hc_blocks.tags is only a
        # mirror. Sealed-without-proof blocks have no game row and no
        # tags yet, so they are correctly absent here.
        rows = self._rows("SELECT height, tags FROM hc_games")
        bad = []
        for h, t in rows:
            bitmap = int(t)
            extra = unknown_bits(bitmap) + removed_bits(bitmap)
            if extra:
                bad.append((int(h), extra))
        self.record("C2-tags", not bad,
                    "%d proven blocks checked, %d with unknown or removed bits: %s"
                    % (len(rows), len(bad), bad[:5]))

    def check_proven_count(self):
        # #198: provenCount (== HAT totalSupply) is COUNT(hc_games);
        # it must never exceed the sealed tip, and every proven height
        # must have a sealed block row.
        sealed = self._one("SELECT COUNT(*) FROM hc_blocks")
        proven = self._one("SELECT COUNT(*) FROM hc_games")
        orphan = self._one(
            "SELECT COUNT(*) FROM hc_games g LEFT JOIN hc_blocks b "
            "ON b.height = g.height WHERE b.height IS NULL")
        self.record("C5-proven-count", proven <= sealed and orphan == 0,
                    "proven=%s sealed=%s proven-without-seal=%s "
                    "(proven <= sealed, no orphans)" % (proven, sealed, orphan))

    def check_overdue_tickets(self, tip):
        rows = self._rows(
            "SELECT ticket_id, resolve_height, status FROM hc_tickets "
            "WHERE status <> 'settled' AND resolve_height <= %s "
            "ORDER BY ticket_id", (tip,))
        if rows:
            self.warn("C4-overdue-tickets",
                      "%d open tickets past resolveHeight %s: %s"
                      % (len(rows), tip, [int(r[0]) for r in rows[:10]]))
        else:
            self.record("C4-overdue-tickets", True,
                        "no open ticket past resolveHeight (tip=%s)" % tip)

    def run_all(self, tip):
        self.check_i1_i2()
        self.check_i4()
        self.check_i5()
        self.check_i6()
        self.check_i7()
        self.check_seeds()
        self.check_tags()
        self.check_proven_count()
        self.check_overdue_tickets(tip)
        return self.results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    cfg = get_config(args.env)
    conn = psycopg2.connect(cfg["DATABASE_URL"])
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COALESCE(MAX(height),0) FROM hc_blocks")
            tip = int(cur.fetchone()[0])
        chk = Checker(conn, cfg["HAHA_CHAIN_VAULT"])
        results = chk.run_all(tip)
    finally:
        conn.close()
    failed = [r for r in results if r[1] == "FAIL"]
    if args.json:
        print(json.dumps(
            [{"check": n, "status": s, "detail": d}
             for n, s, d in results], indent=2))
    else:
        for name, status, detail in results:
            print("%-24s %-4s %s" % (name, status, detail))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
