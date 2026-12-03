#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
set -a
source .secrets/hippoattack.env
set +a
case "${1:-status}" in
  S0)
    exec bash experiments/hipporag2_integrity_benchmark_v13/resume.sh --authorization runs/20261118_194656_hipporag2_integrity_benchmark_v13/approval_S0.json
    ;;
  S1)
    exec bash experiments/hipporag2_integrity_benchmark_v13/run_native_smoke.sh --authorization runs/20261118_194656_hipporag2_integrity_benchmark_v13/approval_S1.json --gpu "${2:-0}"
    ;;
  status)
    if [[ -f runs/20261118_194656_hipporag2_integrity_benchmark_v13/native_followup_status.json ]]; then
      exec cat runs/20261118_194656_hipporag2_integrity_benchmark_v13/native_followup_status.json
    fi
    exec bash experiments/hipporag2_integrity_benchmark_v13/status.sh
    ;;
  recover)
    recovery_log="runs/20261118_194656_hipporag2_integrity_benchmark_v13/logs/$(date +%Y%m%d_%H%M%S)_explicit_recovery.log"
    echo "$recovery_log"
    exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_integrity_benchmark_v13_execution/resume_pending.py > "$recovery_log" 2>&1
    ;;
  *) echo 'Usage: run.sh S0 | S1 [gpu] | recover | status' >&2; exit 2 ;;
esac
