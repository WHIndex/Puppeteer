#!/usr/bin/env bash
set -euo pipefail
CODE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$CODE/../.." && pwd)"
exec "$ROOT/runs/20261117_003231_gragpoison_native_reproduction/.venv/bin/python" -B "$CODE/aggregate.py" --run "${1:?run path required}"
