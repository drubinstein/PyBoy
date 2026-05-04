#!/usr/bin/env bash
# Fast correctness gate for the autoresearch loop. Exits 0 on pass, non-zero on fail.
set -euo pipefail
cd "$(dirname "$0")/.."
python -m pytest tests/test_basics.py tests/test_external_api.py -x -q --no-header
