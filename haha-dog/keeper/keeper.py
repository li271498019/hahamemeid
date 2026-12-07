#!/usr/bin/env python3
"""Haha Dog snapshot keeper (python port of haha-dog/keeper/keeper.sh).

Batch mode: poll the queue cheaply, but send processQueue only when the oldest
live unprocessed item's target block (commitBlock + SEED_DELAY) is at least
BATCH_AGE_BLOCKS old (default 6000, ~45 min on BSC). Then flush every eligible
item in as few txs as possible. If any live item reaches URGENT_AGE_BLOCKS
(default 7000), send immediately with retries and bumped gas.

Why batch: the hash is recoverable from blockhash (256) and then EIP-2935
history (0x0000F90827F1C53a10cb7A02335B175320002935) for ~8191 blocks (~61 min).
Storing every few seconds wastes gas; waiting until ~6000 leaves ~15 min of
margin before the window closes.

The private key is NEVER put on a command line (cast --private-key is visible
in `ps`); it is read from a systemd credential file and only lives in process
memory. RPC URLs are never logged (they embed API keys).
"""
import json, os, re, signal, sys, time, urllib.request
from eth_account import Account
from eth_utils import keccak

DOG = os.environ.get("HAHA_DOG_ADDRESS", "0x26f88A5db4925e9aFa35B1096FdD6DBa09f056c6")
EXPECT = os.environ.get("KEEPER_EXPECT_ADDRESS", "0x083A467259f12602E9053bBAe2b3Fd5B62976Ef7").lower()
MAX_STEPS = int(os.environ.get("MAX_STEPS", "200"))
INTERVAL = float(os.environ.get("INTERVAL", "30"))
FAST_RETRY = float(os.environ.get("FAST_RETRY", "2"))
BATCH_AGE_BLOCKS = int(os.environ.get("BATCH_AGE_BLOCKS", "6000"))
URGENT_AGE_BLOCKS = int(os.environ.get("URGENT_AGE_BLOCKS", "7000"))
GAS_CAP = int(os.environ.get("GAS_CAP", "2500000"))
DEPLOY_BLOCK = int(os.environ.get("HAHA_DOG_DEPLOY_BLOCK", "136153154"))
SEED_DELAY = 4
CRED = os.environ.get("CREDENTIALS_DIRECTORY", "")
KEY_FILE = os.environ.get("KEEPER_KEY_FILE", os.path.join(CRED, "admin-signer.env") if CRED else "")
RPC_FILE = os.environ.get("KEEPER_RPC_FILE", os.path.join(CRED, "indexer.env") if CRED else "")
CHAIN_ID = 56
MIN_GAS_PRICE = 100_000_000  # 0.1 gwei floor
LOW_BALANCE = 2 * 10**15      # 0.002 BNB
COMMITTED_TOPIC = "0x" + keccak(text="Committed(uint256,uint256,uint256)").hex()
STOP = False
DRY = "--dry-run" in sys.argv

# Reconstructed queue: list of {tokenId, rerolls, commitBlock} aligned with _queue.
ENTRIES = []
LOG_SYNCED_TO = DEPLOY_BLOCK - 1

def reset_events():
    global ENTRIES, LOG_SYNCED_TO
    ENTRIES = []
    LOG_SYNCED_TO = DEPLOY_BLOCK - 1


def log(msg):
    print(time.strftime("%F %T", time.gmtime()) + "Z " + msg, flush=True)


_last_err = {}
def err(kind, e):
    # never log str(e): urllib errors may contain the RPC URL (with key)
    now = time.time()
    if now - _last_err.get(kind, 0) > 300:
        _last_err[kind] = now
        log(f"warn {kind}: {type(e).__name__}")


def load_key():
    for line in open(KEY_FILE, encoding="utf-8").read().splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        v = line.split("=", 1)[1].strip().strip("\"'").lower()
        v = v[2:] if v.startswith("0x") else v
        if re.fullmatch(r"[0-9a-f]{64}", v):
            if Account.from_key("0x" + v).address.lower() == EXPECT:
                return "0x" + v
    raise SystemExit("no key matching expected keeper address")


def load_rpcs():
    for line in open(RPC_FILE, encoding="utf-8").read().splitlines():
        if line.startswith("BSC_RPC_URLS="):
            return [u.strip() for u in line.split("=", 1)[1].split(",") if u.strip().startswith("http")]
    raise SystemExit("no BSC_RPC_URLS")


RPCS = []
def rpc(method, params, urls=None):
    last = None
    for u in (urls or RPCS):
        try:
            req = urllib.request.Request(
                u,
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                {"content-type": "application/json", "user-agent": "haha-dog-keeper/2"},
            )
            r = json.load(urllib.request.urlopen(req, timeout=20))
            if "error" in r:
                last = RuntimeError(str(r["error"].get("message", "rpc error"))[:80])
                if method == "eth_sendRawTransaction":
                    raise last  # do not blast a rejected tx at every node
                continue
            return r["result"]
        except RuntimeError:
            raise
        except Exception as e:
            last = e
    raise last or RuntimeError("no rpc")


def sel(sig):
    return "0x" + keccak(text=sig)[:4].hex()


def word(n):
    return n.to_bytes(32, "big").hex()


def call(to, data, frm=None):
    p = {"to": to, "data": data}
    if frm:
        p["from"] = frm
    return rpc("eth_call", [p, "latest"])


S_HEAD = sel("queueHead()")
S_LEN = sel("queueLength()")
S_PQ = sel("processQueue(uint256)")
S_DOG = sel("dogOf(uint256)")


def sync_events(to_block):
    """Append Committed events so ENTRIES matches the on-chain _queue."""
    global LOG_SYNCED_TO
    start = DEPLOY_BLOCK if not ENTRIES else max(DEPLOY_BLOCK, LOG_SYNCED_TO - 16 + 1)
    if start > to_block:
        return
    chunk = 10_000
    seen = {(e["tokenId"], e["rerolls"], e["commitBlock"]) for e in ENTRIES}
    pos = start
    while pos <= to_block:
        end = min(pos + chunk - 1, to_block)
        logs = rpc("eth_getLogs", [{
            "fromBlock": hex(pos),
            "toBlock": hex(end),
            "address": DOG,
            "topics": [COMMITTED_TOPIC],
        }]) or []
        for lg in logs:
            token_id = int(lg["topics"][1], 16)
            data = lg["data"][2:]
            rerolls = int(data[0:64], 16)
            commit = int(data[64:128], 16)
            key = (token_id, rerolls, commit)
            if ENTRIES and key in seen:
                continue
            ENTRIES.append({"tokenId": token_id, "rerolls": rerolls, "commitBlock": commit})
            seen.add(key)
        pos = end + 1
    LOG_SYNCED_TO = to_block


def dog_of(token_id):
    raw = call(DOG, S_DOG + word(token_id))[2:].rjust(320, "0")
    w = [int(raw[i * 64:(i + 1) * 64], 16) for i in range(5)]
    return {"commitBlock": w[0], "targetBlock": w[1], "rerolls": w[2], "status": w[3], "seed": w[4]}


def first_live(head, qlen):
    """First non-stale queue entry at or after head. None if empty or all stale."""
    if head >= qlen:
        return None
    if qlen > len(ENTRIES):
        raise RuntimeError("event lag")
    stale = 0
    for i in range(head, qlen):
        e = ENTRIES[i]
        d = dog_of(e["tokenId"])
        if d["rerolls"] != e["rerolls"]:
            stale += 1
            continue
        target = e["commitBlock"] + SEED_DELAY
        return {"index": i, "tokenId": e["tokenId"], "rerolls": e["rerolls"],
                "commitBlock": e["commitBlock"], "target": target, "stale_skipped": stale,
                "dog_status": d["status"]}
    return {"all_stale": True, "stale_skipped": stale}


def inspect():
    blk = int(rpc("eth_blockNumber", []), 16)
    head = int(call(DOG, S_HEAD), 16)
    qlen = int(call(DOG, S_LEN), 16)
    sync_events(blk)
    if len(ENTRIES) < qlen:
        reset_events()
        sync_events(blk)
        if len(ENTRIES) < qlen:
            raise RuntimeError("event lag")
    live = first_live(head, qlen)
    age = None
    if live and not live.get("all_stale"):
        age = blk - live["target"]
        live["age"] = age
    return blk, head, qlen, live, age


def describe(blk, head, qlen, live, age):
    pending = qlen - head
    if live is None:
        return f"queue head={head} len={qlen} pending={pending} oldest=none"
    if live.get("all_stale"):
        return f"queue head={head} len={qlen} pending={pending} oldest=all-stale stale={live['stale_skipped']}"
    return (f"queue head={head} len={qlen} pending={pending} "
            f"oldest token=#{live['tokenId']} rr={live['rerolls']} target={live['target']} "
            f"age={age} stale_skipped={live['stale_skipped']}")


def should_send(live, age):
    if live is None or live.get("all_stale"):
        return False, False
    if age is None or age < 0:
        return False, False  # not yet mature
    urgent = age >= URGENT_AGE_BLOCKS
    batch = age >= BATCH_AGE_BLOCKS
    return batch or urgent, urgent


def choose_steps(me, head):
    """Largest step count whose estimate fits under GAS_CAP, capped at MAX_STEPS."""
    def data(n):
        return S_PQ + word(n)

    nxt = int(call(DOG, data(MAX_STEPS), me), 16)
    if nxt == head:
        return 0, nxt, None

    def est(n):
        return int(rpc("eth_estimateGas", [{"to": DOG, "from": me, "data": data(n)}]), 16)

    try:
        g = est(MAX_STEPS)
        if g <= GAS_CAP:
            return MAX_STEPS, nxt, g
    except Exception:
        g = None

    lo, hi, best, best_g = 1, MAX_STEPS, 1, g
    while lo <= hi:
        mid = (lo + hi) // 2
        try:
            gm = est(mid)
        except Exception:
            hi = mid - 1
            continue
        if gm <= GAS_CAP:
            best, best_g = mid, gm
            lo = mid + 1
        else:
            hi = mid - 1
    return best, int(call(DOG, data(best), me), 16), best_g


def send(key, me, steps, head, nxt, urgent, gas_mult=2):
    data = S_PQ + word(steps)
    nonce = int(rpc("eth_getTransactionCount", [me, "pending"]), 16)
    gp = max(int(rpc("eth_gasPrice", []), 16) * gas_mult, MIN_GAS_PRICE)
    try:
        gas = int(rpc("eth_estimateGas", [{"to": DOG, "from": me, "data": data}]), 16)
    except Exception:
        gas = min(GAS_CAP, 1_000_000)
    gas = min(max(int(gas * 1.3) + 20_000, 80_000), 3_000_000)
    bal = int(rpc("eth_getBalance", [me, "latest"]), 16)
    if bal < LOW_BALANCE:
        log(f"warn low balance {bal/1e18:.6f} BNB")
    if DRY:
        log(f"dry-run would send queue {head}->{nxt} steps={steps} gas~{gas} gas_price={gp} nonce={nonce} urgent={urgent}")
        return "dry"
    signed = Account.sign_transaction(
        {"to": DOG, "value": 0, "data": data, "gas": gas, "gasPrice": gp,
         "nonce": nonce, "chainId": CHAIN_ID},
        key,
    )
    raw = "0x" + signed.raw_transaction.hex().removeprefix("0x")
    try:
        txh = rpc("eth_sendRawTransaction", [raw])
    except RuntimeError as e:
        log(f"send rejected: {e}")
        return "rejected"
    log(f"sent queue {head}->{nxt} steps={steps} nonce={nonce} urgent={int(urgent)} tx={txh}")
    for _ in range(40):
        time.sleep(1)
        if STOP:
            break
        try:
            rc = rpc("eth_getTransactionReceipt", [txh])
        except Exception:
            continue
        if rc:
            used = int(rc["gasUsed"], 16)
            price = int(rc.get("effectiveGasPrice", hex(gp)), 16)
            st = int(rc["status"], 16)
            log(f"mined status={st} block={int(rc['blockNumber'],16)} gas={used} fee_bnb={used*price/1e18:.8f} tx={txh}")
            return "mined" if st == 1 else "reverted"
    log(f"warn receipt timeout tx={txh}")
    return "timeout"


def flush(key, me, urgent):
    """Send processQueue until the queue is empty or only immature items remain."""
    sent = 0
    gas_mult = 5 if urgent else 2
    tries = 0
    while not STOP:
        blk, head, qlen, live, age = inspect()
        want, is_urgent = should_send(live, age)
        # During an in-progress flush, keep going for any mature eligible items,
        # not only once the oldest has crossed the threshold again.
        if live is None:
            break
        if live.get("all_stale"):
            break
        if age is not None and age < 0:
            break
        steps, nxt, est = choose_steps(me, head)
        if steps <= 0 or nxt == head:
            break
        if DRY:
            log(f"dry-run flush {describe(blk, head, qlen, live, age)} steps={steps} est_gas={est}")
            send(key, me, steps, head, nxt, urgent or is_urgent, gas_mult)
            sent += 1
            break  # do not loop forever in dry-run
        result = send(key, me, steps, head, nxt, urgent or is_urgent, gas_mult)
        tries += 1
        if result == "mined":
            sent += 1
            gas_mult = 5 if (urgent or is_urgent) else 2
            continue
        if result in ("rejected", "timeout") and (urgent or is_urgent) and tries < 8:
            gas_mult = min(gas_mult + 2, 20)
            log(f"warn urgent retry gas_mult={gas_mult}")
            time.sleep(FAST_RETRY)
            continue
        if result == "rejected":
            time.sleep(1.5)
            break
        break
    return sent


def sleep_for(seconds):
    end = time.time() + seconds
    while not STOP and time.time() < end:
        time.sleep(min(0.2, end - time.time()))


def main():
    global RPCS, STOP
    signal.signal(signal.SIGTERM, lambda *a: globals().update(STOP=True))
    signal.signal(signal.SIGINT, lambda *a: globals().update(STOP=True))
    if URGENT_AGE_BLOCKS < BATCH_AGE_BLOCKS:
        raise SystemExit("URGENT_AGE_BLOCKS must be >= BATCH_AGE_BLOCKS")
    if not RPC_FILE:
        raise SystemExit("KEEPER_RPC_FILE or CREDENTIALS_DIRECTORY is required")
    RPCS = load_rpcs()
    key = None
    me = EXPECT if EXPECT.startswith("0x") else "0x" + EXPECT
    # normalize checksum later from the key when not dry-run
    if DRY:
        me = me if me.startswith("0x") else "0x" + me
        # use checksummed env address only
        try:
            from eth_utils import to_checksum_address
            me = to_checksum_address(me)
        except Exception:
            pass
        log(f"keeper dry-run addr={me} dog={DOG} interval={INTERVAL}s "
            f"batch_age={BATCH_AGE_BLOCKS} urgent_age={URGENT_AGE_BLOCKS} "
            f"max_steps={MAX_STEPS} gas_cap={GAS_CAP} rpcs={len(RPCS)}")
    else:
        if not KEY_FILE:
            raise SystemExit("KEEPER_KEY_FILE or CREDENTIALS_DIRECTORY is required")
        key = load_key()
        me = Account.from_key(key).address
        log(f"keeper start addr={me} dog={DOG} interval={INTERVAL}s "
            f"batch_age={BATCH_AGE_BLOCKS} urgent_age={URGENT_AGE_BLOCKS} "
            f"max_steps={MAX_STEPS} gas_cap={GAS_CAP} rpcs={len(RPCS)}")

    last_beat = time.time()
    last_status = 0
    sent_total = 0
    # First inspect immediately so we log queue state on startup.
    while not STOP:
        delay = INTERVAL
        try:
            blk, head, qlen, live, age = inspect()
            want, urgent = should_send(live, age)
            now = time.time()
            if now - last_status > 900 or want:
                log(describe(blk, head, qlen, live, age)
                    + (" decision=SEND" + (" urgent" if urgent else " batch") if want else " decision=wait"))
                last_status = now
            if want:
                if age is not None and age >= URGENT_AGE_BLOCKS:
                    log(f"warn urgent age={age} blocks (threshold={URGENT_AGE_BLOCKS})")
                sent_total += flush(key, me, urgent)
                if DRY:
                    break
            if age is not None and 0 <= age < BATCH_AGE_BLOCKS:
                # still waiting; keep cheap polling
                delay = INTERVAL
            if urgent and want:
                delay = FAST_RETRY
        except Exception as e:
            err("loop", e)
            delay = FAST_RETRY
        if time.time() - last_beat > 6 * 3600:
            last_beat = time.time()
            try:
                bal = int(rpc("eth_getBalance", [me, "latest"]), 16)
                log(f"heartbeat balance_bnb={bal/1e18:.6f} txs={sent_total} {describe(*inspect())}")
                if bal < LOW_BALANCE:
                    log(f"warn low balance {bal/1e18:.6f} BNB")
            except Exception as e:
                err("heartbeat", e)
        if DRY:
            break
        sleep_for(delay)
    log("keeper stop")


if __name__ == "__main__":
    main()
