#!/bin/bash
cd /workspace/haha-chain/prover
set -a; . ./lowmem.env.example; set +a
./run_measured2.sh logs/hm20_mem_A_compressed_lowmem.log ./target/release/haha-prove prove --height 3 --mode compressed --out proofs/hm20_h3_compressed_A.json
ELEMENT_THRESHOLD=134217728 ./run_measured2.sh logs/hm20_mem_B_compressed_lowmem_et27.log ./target/release/haha-prove prove --height 3 --mode compressed --out proofs/hm20_h3_compressed_B.json
echo DONE > logs/hm20_mem_done
