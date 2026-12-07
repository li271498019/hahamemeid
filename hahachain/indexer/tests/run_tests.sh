#!/bin/bash
# Run the HahaChain indexer test suites.
# Pure-Python suites always run; test_store.py skips unless
# HAHA_CHAIN_TEST_DATABASE_URL points at a haha_chain_indexer_test DB.
set -e
cd "$(dirname "$0")/.."
PY="${HAHA_CHAIN_TEST_PYTHON:-python3}"
"$PY" -m unittest discover -s tests -v "$@"
