#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
mode="${1:-test}"
case "$mode" in
  test) exec /home/anaconda/envs/hippoattack/bin/python -B -m unittest discover -s experiments/hipporag2_source_evidence_v20 -p 'test_*.py' -v ;;
  execute)
    run_dir=$(cat experiments/hipporag2_source_evidence_v20/current_run.txt)
    log_file="$run_dir/logs/$(date +%Y%m%d_%H%M%S)_source_evidence.log"
    printf '%s\n' "$log_file"
    exec > "$log_file" 2>&1
    set -a
    source .secrets/hippoattack.env
    set +a
    exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_source_evidence_v20/run.py --execute ;;
  analyze) exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_source_evidence_v20/analyze.py ;;
  *) printf 'Unknown V20 mode\n' >&2; exit 2 ;;
esac
