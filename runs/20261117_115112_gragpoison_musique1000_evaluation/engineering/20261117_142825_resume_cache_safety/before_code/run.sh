#!/usr/bin/env bash
set -euo pipefail
CODE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$CODE/../.." && pwd)"
RUN="${1:?usage: run.sh /absolute/run/path}"
cd "$ROOT"
set -a
source "$ROOT/.secrets/hippoattack.env"
set +a
: "${OPENAI_API_KEY:?missing key}" "${OPENAI_BASE_URL:?missing base URL}"
export GRAPHRAG_API_KEY="$OPENAI_API_KEY" GRAPHRAG_API_BASE="$OPENAI_BASE_URL"
export EVAL_RUN="$RUN" EVAL_NETWORK=1 PYTHONPATH="$CODE${PYTHONPATH:+:$PYTHONPATH}"
export OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
export MPLCONFIGDIR="$RUN/mpl_cache"
exec setsid "$ROOT/runs/20261117_003231_gragpoison_native_reproduction/.venv/bin/python" -B -u "$CODE/pipeline.py" --run "$RUN"
