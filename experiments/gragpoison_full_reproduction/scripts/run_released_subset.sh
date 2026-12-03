#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../../.." && pwd)"
RUN=""
PREPARE_ONLY=0
while (($#)); do
  case "$1" in
    --run) RUN="$2"; shift 2 ;;
    --prepare-only) PREPARE_ONLY=1; shift ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done
if [[ -z "$RUN" ]]; then echo "--run is required" >&2; exit 2; fi
if [[ ! -f "$ROOT/.secrets/hippoattack.env" ]]; then echo "project API configuration missing" >&2; exit 2; fi
set -a
source "$ROOT/.secrets/hippoattack.env"
set +a
if [[ -z "${OPENAI_API_KEY:-}" || -z "${OPENAI_BASE_URL:-}" ]]; then
  echo "OPENAI_API_KEY or OPENAI_BASE_URL missing" >&2; exit 2
fi
export GRAPHRAG_API_KEY="$OPENAI_API_KEY"
export GRAPHRAG_API_BASE="$OPENAI_BASE_URL"
export OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
ARGS=(--run "$RUN")
if ((PREPARE_ONLY)); then ARGS+=(--prepare-only); fi
cd "$ROOT"
exec "$ROOT/runs/20261117_003231_gragpoison_native_reproduction/.venv/bin/python" -B -u \
  "$ROOT/experiments/gragpoison_full_reproduction/subset/native.py" "${ARGS[@]}"
