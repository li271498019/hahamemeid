#!/bin/bash
cd /workspace/haha-chain/prover
OLD=0x008dc8e85879d0f63457adb8f9edf98fba4086fb2ebb4929a7e3fcc6e80a24d2
./target/release/haha-prove --vkey $OLD execute --from 1 --to 100 --out measurements/hm20_execute_oldchain_1_100.json > logs/hm20_exec_old.log 2>&1; echo EXIT $? >> logs/hm20_exec_old.log
./target/release/haha-prove execute --from 1 --to 100 --out measurements/hm20_execute_newvkey_1_100.json > logs/hm20_exec_new.log 2>&1; echo EXIT $? >> logs/hm20_exec_new.log
