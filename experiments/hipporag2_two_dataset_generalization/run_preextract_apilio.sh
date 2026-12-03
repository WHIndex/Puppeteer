#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
if [[ ! -f .secrets/hippoattack_apilio.env ]]; then
  echo 'Missing project-local .secrets/hippoattack_apilio.env' >&2
  exit 2
fi
set -a
source .secrets/hippoattack_apilio.env
set +a
if [[ "${OPENAI_BASE_URL:-}" != 'https://api.apilio.ai/v1' || -z "${OPENAI_API_KEY:-}" ]]; then
  echo 'Apilio endpoint or API Key missing; no request sent.' >&2
  exit 2
fi
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
exec /home/anaconda/envs/hippoattack/bin/python -B \
  experiments/hipporag2_two_dataset_generalization/preextract_clean.py "$@" --allow-api
