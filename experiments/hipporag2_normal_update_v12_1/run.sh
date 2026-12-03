#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
export PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
if [[ "${1:-}" == "run" || "${1:-}" == "recover-once" || "${1:-}" == "resume-recovered" || "${1:-}" == "resume-fast-audit" || "${1:-}" == prefill* ]]; then
    set -a
    source .secrets/hippoattack.env
    set +a
fi
if [[ "${1:-}" == "prefill-openie-test" || "${1:-}" == "prefill-openie" ]]; then
    exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_normal_update_v12_1/prefill_openie.py "$@"
fi
if [[ "${1:-}" == "prefill-test" || "${1:-}" == "prefill-pending" ]]; then
    exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_normal_update_v12_1/prefill_pending.py "$@"
fi
if [[ "${1:-}" == "pause-validation" || "${1:-}" == "resume-fast-audit" ]]; then
    exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_normal_update_v12_1/performance_resume.py "$@"
fi
if [[ "${1:-}" == "recover-once" || "${1:-}" == "resume-recovered" ]]; then
    exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_normal_update_v12_1/recovery.py "$@"
fi
exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_normal_update_v12_1/entry.py "$@"
