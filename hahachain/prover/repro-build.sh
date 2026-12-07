#!/usr/bin/env bash
# HahaChain reproducible guest build (SP1 v6.1.0, docker).
# Builds the guest ELF for the current prover/ tree and prints its vkey.
# Run from hahachain/prover/.
#
# Determinism: the build runs inside ghcr.io/succinctlabs/sp1:v6.1.0, where
# CARGO_HOME is fixed at /root/.cargo, so the paths embedded in the ELF do
# not depend on the operator's machine. Verified 2026-12-07 (see
# hahachain/docs/repro-build-20261207.md): two docker builds from different
# checkout dirs and different host CARGO_HOME values produced byte-identical
# ELFs (sha256 81c2a83d...), with /root/cargo-alt and the checkout dir
# appearing 0 times in strings. No --remap-path-prefix is needed.
#
# Usage: ./repro-build.sh [OUTPUT_DIR]   (default: ./elf-out)
# Requires: docker, cargo-prove (SP1 v6.1.0). Never run `cargo update`.
# NOTE: `cargo prove vkey` needs ~3.5-5 GB RAM. On a small machine (e.g. the
# 1.9 GiB prod server) add a temporary swapfile first, or compute the vkey
# on a bigger machine. On the prod server, run with the docker resource-limit
# shim first on PATH so the build keeps to 50% (1 CPU / 1 GiB).
set -eu
cd "$(dirname "$0")"
OUT="${1:-./elf-out}"
export CARGO_HOME="${CARGO_HOME:-$HOME/.cargo}"
echo "CARGO_HOME (host; the docker build does not embed it): $CARGO_HOME"
echo "cargo-prove: $(cargo prove --version)"
echo "docker: $(docker --version)"
mkdir -p "$OUT"
cargo prove build --docker --locked -p hahachain-program --output-directory "$OUT"
ELF="$OUT/hahachain-program"
[ -f "$ELF" ] || { echo "ELF NOT FOUND in $OUT"; exit 1; }
ls -l "$ELF"
sha256sum "$ELF"
echo "--- strings check: the checkout dir must not appear in the ELF ---"
CHECKOUT="$(pwd)"
COUNT=$(strings "$ELF" | grep -cF "$CHECKOUT" || true)
echo "checkout-dir occurrences: $COUNT"
if [ "$COUNT" != "0" ]; then echo "FAIL: checkout path leaked into ELF"; exit 1; fi
echo "container /root/.cargo occurrences (fixed container path, expected >0): $(strings "$ELF" | grep -c '/root/.cargo' || true)"
echo "--- vkey ---"
cargo prove vkey --elf "$ELF"
