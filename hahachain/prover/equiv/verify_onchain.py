"""Read-only eth_call of SP1 v6.1.0 Groth16 verifier on BSC mainnet:
verifyProof(bytes32 programVKey, bytes publicValues, bytes proofBytes). Reverts on failure.
Also runs a negative test (one flipped publicValues byte must revert).
usage: verify_onchain.py proof.json out.json"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from onchain_check import rpc, k
VERIFIER = "0xb69f2584CBcFf99a58C4e7002E8b89Af54a6f4e2"
def enc(vkey, pv, proof):
    def dyn(b): return len(b).to_bytes(32, "big") + b + b"\0" * ((32 - len(b) % 32) % 32)
    head = vkey + (96).to_bytes(32, "big")
    a = dyn(pv)
    head += (96 + len(a)).to_bytes(32, "big")
    return k(b"verifyProof(bytes32,bytes,bytes)")[:4] + head + a + dyn(proof)
def call(data, n=0):
    import urllib.request
    from onchain_check import RPCS
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [{"to": VERIFIER, "data": "0x" + data.hex()}, "latest"]}).encode()
    r = json.loads(urllib.request.urlopen(urllib.request.Request(RPCS[0], body, {"Content-Type": "application/json"}), timeout=60).read())
    est = json.loads(urllib.request.urlopen(urllib.request.Request(RPCS[0], json.dumps({"jsonrpc": "2.0", "id": 2, "method": "eth_estimateGas", "params": [{"to": VERIFIER, "data": "0x" + data.hex()}]}).encode(), {"Content-Type": "application/json"}), timeout=60).read())
    return r, est
if __name__ == "__main__":
    p = json.load(open(sys.argv[1]))
    vkey = bytes.fromhex(p["vkey"][2:]); pv = bytes.fromhex(p["publicValues"][2:]); proof = bytes.fromhex(p["proof"][2:])
    ver = rpc("eth_call", [{"to": VERIFIER, "data": "0x" + k(b"VERSION()")[:4].hex()}, "latest"])
    vh = rpc("eth_call", [{"to": VERIFIER, "data": "0x" + k(b"VERIFIER_HASH()")[:4].hex()}, "latest"])
    good, est = call(enc(vkey, pv, proof))
    bad_pv = bytearray(pv); bad_pv[-1] ^= 1
    bad, _ = call(enc(vkey, bytes(bad_pv), proof))
    out = dict(verifier=VERIFIER, VERSION=bytes.fromhex(ver[2:])[64:].rstrip(b"\0").decode(errors="replace"), VERIFIER_HASH=vh,
               proof_prefix="0x" + proof[:4].hex(), valid_call=good, estimateGas=int(est["result"], 16) if "result" in est else est,
               tampered_call=bad)
    json.dump(out, open(sys.argv[2], "w"), indent=1); print(json.dumps(out, indent=1))
