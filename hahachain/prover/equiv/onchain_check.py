"""eth_call HahaAgent.infer(bytes) on BSC mainnet (read-only) for steps dumped by the Rust
guest crate (dump-steps), and compare the 4 logits. Also checks the SSTORE2 weights bytes
and modelHash against prover/weights-int8.bin.  usage: onchain_check.py steps.json out.json"""
import json, os, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from Crypto.Hash import keccak
RPCS = ([os.environ["BSC_RPC_URL"]] if os.environ.get("BSC_RPC_URL") else []) + ["https://bsc-dataseed.bnbchain.org", "https://bsc-dataseed1.binance.org", "https://bsc-rpc.publicnode.com"]
AGENT = "0x5EbfAAB62168C4349391ba8c3285320A906dD026"
WEIGHTS = "0x122d18B815008B8743CaFBC769d037B1a240320A"
def k(b): h = keccak.new(digest_bits=256); h.update(b); return h.digest()
SEL = k(b"infer(bytes)")[:4]
def rpc(m, p, n=0):
    url = RPCS[n % len(RPCS)]
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, json.dumps({"jsonrpc": "2.0", "id": 1, "method": m, "params": p}).encode(), {"Content-Type": "application/json"}), timeout=60)
        d = json.loads(r.read())
        if "result" not in d: raise RuntimeError(d)
        return d["result"]
    except Exception as e:
        if n > 8: raise
        time.sleep(1 + n); return rpc(m, p, n + 1)
def call(row):
    ob = bytes.fromhex(row["obs"])
    data = SEL + (32).to_bytes(32, "big") + len(ob).to_bytes(32, "big") + ob + b"\0" * ((32 - len(ob) % 32) % 32)
    res = rpc("eth_call", [{"to": AGENT, "data": "0x" + data.hex(), "gas": hex(30_000_000)}, "latest"])
    b = bytes.fromhex(res[2:])
    return [int.from_bytes(b[i*32:(i+1)*32], "big", signed=True) for i in range(4)]
if __name__ == "__main__":
    rows = json.load(open(sys.argv[1]))
    blk = int(rpc("eth_blockNumber", []), 16)
    code = bytes.fromhex(rpc("eth_getCode", [WEIGHTS, "latest"])[2:])
    local = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "weights-int8.bin"), "rb").read()
    mh = rpc("eth_call", [{"to": AGENT, "data": "0x" + k(b"modelHash()")[:4].hex()}, "latest"])
    print("block", blk, "weights code == local bin:", code == local, "len", len(code), "modelHash", mh)
    with ThreadPoolExecutor(8) as ex: chain = list(ex.map(call, rows))
    mism = [dict(seed=r["seed"], step=r["step"], rust=r["logits"], chain=c) for r, c in zip(rows, chain) if r["logits"] != c]
    out = dict(bsc_block=blk, weights_code_equal=code == local, modelHash=mh, compared=len(rows),
               seeds=sorted(set(r["seed"] for r in rows)), mismatches=mism)
    json.dump(out, open(sys.argv[2], "w"), indent=1)
    print("compared", len(rows), "mismatches", len(mism))
