#!/bin/bash
# Same four-argument contract as the other worker scripts; no Conda required.
set -euo pipefail
SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd)
exec python3 "$SCRIPT_DIR/../python_scripts/cohere_process.py" "$@"
